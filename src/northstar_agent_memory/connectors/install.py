"""Build and merge only the entries owned by one Northstar project binding."""

import base64
import json
import os
import shlex
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

from .exports import identity
from .hooks import CODE_HOSTS

# These are locations, never key bytes. The profile and its encrypted data are
# addressed separately by the project binding.
LINUX_MCP_ENV = ["NORTHSTAR_VAULT_KEY_FILE", "CREDENTIALS_DIRECTORY", "XDG_CONFIG_HOME"]


def _command(argv):
    if os.name == "nt":
        # Hook launchers may interpret shell metacharacters. Other arguments are fixed or base64.
        if any(c in argv[0] for c in '%!^&|<>`$()\r\n"'):
            raise ValueError("choose a Python installation path without shell metacharacters")
        return subprocess.list2cmdline(argv)
    return shlex.join(argv)


def binding(root, project, workspace, host, session, allow_edit=False):
    if host not in (*CODE_HOSTS, "chatgpt-chat", "claude-chat"):
        raise ValueError("unknown host")
    if not project or not session:
        raise ValueError("a project and a reader profile are required")
    command = [sys.executable, "-m", "northstar_agent_memory.connectors"]
    args = ["serve", "--project", project, "--session", session, "--data", str(root.resolve())]
    if host in CODE_HOSTS:
        args.extend(["--hook-host",host])
    if allow_edit:
        args.append("--allow-edit")
    spec = {"command": command[0], "args": command[1:] + args}
    if sys.platform == "linux":
        if host == "codex":
            spec["env_vars"] = LINUX_MCP_ENV
        elif host == "claude-code":
            spec["env"] = {name: "${"+name+"}" for name in LINUX_MCP_ENV if os.environ.get(name)}
    key = "northstar-" + identity(project, session)[:10]
    if host == "chatgpt-chat":
        return {"stdio": spec, "transport": "Secure MCP Tunnel", "tool_server": key}
    out = {"mcpServers": {key: spec}}
    if host in CODE_HOSTS:
        blob = json.dumps([str(root.resolve()), project, str(workspace.resolve()), host, session]).encode()
        packed = base64.urlsafe_b64encode(blob).decode()
        hook = {"hooks": [{"type": "command", "command": _command(command + ["hook", "--binding", packed])}]}
        events = ["UserPromptSubmit", "Stop", "Interrupt", "SessionEnd"]
        if host=="claude-code":
            events.append("StopFailure")
        out["hooks"] = {e: [hook] for e in events}
    return out


def _json_config(raw, patch, remove):
    config = json.loads(raw or "{}")
    if not isinstance(config, dict):
        raise ValueError("host config must be a JSON object")
    for name, entries in patch.items():
        group = config.setdefault(name, {})
        for k, value in entries.items():
            if name == "hooks":
                before = group.get(k, [])
                after = [v for v in before if v not in value]
                if not remove:
                    after.extend(value)
                if after:
                    group[k] = after
                else:
                    group.pop(k, None)
            elif remove:
                if group.get(k) == value:
                    del group[k]
            elif k not in group or group[k] == value:
                group[k] = value
            else:
                raise ValueError("server name already has different settings; remove its original binding first")
        if not group:
            config.pop(name)
    if config == json.loads(raw or "{}"):
        return raw
    return (json.dumps(config, ensure_ascii=False, indent=2) + "\n").encode()


def _toml_config(raw, key, spec, remove):
    base = raw.decode("utf-8-sig")
    stanza = ("\n[mcp_servers." + key + "]\ncommand = " + json.dumps(spec["command"], ensure_ascii=False)
              + "\nargs = " + json.dumps(spec["args"], ensure_ascii=False) + "\n")
    if spec.get("env_vars"):
        stanza += "env_vars = " + json.dumps(spec["env_vars"]) + "\n"
    existing = tomllib.loads(base).get("mcp_servers", {}).get(key)
    if remove:
        return base.replace(stanza, "", 1).encode() if stanza in base else raw
    if existing is not None:
        if existing != spec:
            raise ValueError("Codex server name already has different settings")
        return raw
    result = base + stanza
    tomllib.loads(result)
    return result.encode()


def _replace(path, data):
    path.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as file:
        tmp = Path(file.name)
        file.write(data)
    try:
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def install(spec, host, workspace, *, desktop_settings=None, remove=False):
    """Merge into local host configs; install/uninstall are idempotent, retryable operations."""
    if host == "chatgpt-chat":
        raise ValueError("create the ChatGPT private tunnel using the generated stdio binding")
    key, server = next(iter(spec["mcpServers"].items()))
    json_files = {}
    toml_files = {}
    if host == "codex":
        toml_files[workspace / ".codex/config.toml"] = (key, server)
        json_files[workspace / ".codex/hooks.json"] = {"hooks": spec["hooks"]}
    elif host == "claude-code":
        json_files[workspace / ".mcp.json"] = {"mcpServers": spec["mcpServers"]}
        json_files[workspace / ".claude/settings.local.json"] = {"hooks": spec["hooks"]}
    elif desktop_settings:
        json_files[Path(desktop_settings)] = {"mcpServers": spec["mcpServers"]}
    else:
        raise ValueError("supply Claude Desktop's settings file with --desktop-settings")
    changes = []
    for path in [*json_files, *toml_files]:
        before = path.read_bytes() if path.exists() else b""
        current = before
        # An explicit install or uninstall can recognize the exact former
        # generated stanza. Never replace a customized server of the same name.
        args=server["args"]
        if host in CODE_HOSTS and "--hook-host" in args:
            i=args.index("--hook-host")
            legacy={**server,"args":args[:i]+args[i+2:]}
            if path in toml_files:
                current=_toml_config(current,key,legacy,True)
            elif "mcpServers" in json_files[path]:
                current=_json_config(current,{"mcpServers":{key:legacy}},True)
        after = (_json_config(current, json_files[path], remove) if path in json_files
                 else _toml_config(current, *toml_files[path], remove))
        if before != after:
            changes.append((path, before, after))
    for path, before, after in changes:
        if (path.read_bytes() if path.exists() else b"") != before:
            raise ValueError(f"settings changed during installation: {path}")
        _replace(path, after)
    return {"changed": [str(path) for path, _, _ in changes], "server": key, "removed": remove}
