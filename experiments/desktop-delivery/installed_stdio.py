"""Check the configured Northstar stdio entries from the installed interpreter."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tomllib

from northstar_agent_memory import __version__, paths, policy
from northstar_agent_memory.connectors.install import binding


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workspace", type=Path)
    parser.add_argument("receipt", type=Path)
    args = parser.parse_args()
    workspace = args.workspace.resolve(strict=True)
    root = paths.data_root()
    project, = [p for p in policy.projects(root) if Path(p["path"]).resolve() == workspace]
    config = tomllib.loads((workspace / ".codex/config.toml").read_text(encoding="utf-8"))
    claude = json.loads((workspace / ".mcp.json").read_text(encoding="utf-8"))
    requests = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-11-25", "capabilities": {},
            "clientInfo": {"name": "installed-stdio-probe", "version": "1"}}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
    ]
    payload = "".join(json.dumps(request) + "\n" for request in requests)
    receipt = {"installed_version": __version__, "platform": sys.platform, "model_calls": 0, "entries": {}}
    for host, entries in (("codex", config["mcp_servers"]), ("claude-code", claude["mcpServers"])):
        key, = [name for name in entries if name.startswith("northstar-")]
        spec = entries[key]
        supplied = spec["args"]
        session = supplied[supplied.index("--session") + 1]
        expected = binding(root, project["id"], workspace, host, session, "--allow-edit" in supplied)
        bound = expected["mcpServers"][key]
        if not os.path.samefile(spec["command"], sys.executable) or supplied != bound["args"]:
            raise ValueError("workspace entry differs from the registered user installation")
        proc = subprocess.run([spec["command"], *supplied], cwd=workspace, input=payload,
                              capture_output=True, text=True, encoding="utf-8", check=True, timeout=30)
        replies = {row["id"]: row["result"] for row in map(json.loads, proc.stdout.splitlines())}
        assert replies[1]["serverInfo"] == {"name": "northstar", "version": __version__}
        names = {tool["name"] for tool in replies[2]["tools"]}
        assert {"overview", "recall", "source", "handoff", "focus"} <= names
        receipt["entries"][host] = {"registered_command_matched": True, "initialize": True,
                                    "server_version": __version__, "advertised_tools": len(names)}
    args.receipt.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(receipt))


if __name__ == "__main__":
    main()
