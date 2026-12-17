"""Opt-in, read-only Windows diagnostics. No transcript, path, credential or account output."""
from contextlib import closing
from importlib.metadata import distributions
import base64
import json
from pathlib import Path
import subprocess
import sys
import tomllib
from threading import Timer

base = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(base / "src"))
from northstar_agent_memory.capture.scope import project_id
from northstar_agent_memory.core import vault


def hooks():
    with subprocess.Popen(["codex.exe", "app-server"], stdin=-1, stdout=-1,
                          stderr=subprocess.DEVNULL, cwd=base, text=True, encoding="utf-8") as proc:
        timer = Timer(25, proc.kill)
        timer.start()
        try:
            def send(method, params, number=None):
                data = {"method": method, "params": params}
                if number:
                    data["id"] = number
                proc.stdin.write(json.dumps(data) + "\n")
                proc.stdin.flush()
                if number:
                    for line in proc.stdout:
                        reply = json.loads(line)
                        if reply.get("id") == number:
                            return reply["result"]
                    raise RuntimeError("no reply from host")
            send("initialize", {"clientInfo": {"name": "ns_diagnostic", "version": "1"},
                                "capabilities": {"experimentalApi": True}}, 1)
            send("initialized", {})
            result = send("hooks/list", {"cwds": [str(base)]}, 2)
            rows = result["data"][0]
            return {"errors": len(rows.get("errors", [])), "hooks": [
                {k: v for k, v in r.items() if k in ("event", "eventName", "enabled", "trustStatus",
                                                      "trust", "isTrusted", "status", "source")}
                for r in rows["hooks"] if "northstar_agent_memory.connectors hook" in r.get("command", "")]}
        finally:
            timer.cancel()
            proc.terminate()


def check():
    if sys.platform != "win32":
        raise RuntimeError("this check is Windows specific")
    config = tomllib.loads((base / ".codex/config.toml").read_text(encoding="utf-8-sig"))
    [(name, obj)] = [(n, s) for n, s in config["mcp_servers"].items() if n.startswith("northstar-")]
    args = obj["args"]
    def arg(key):
        return args[args.index("--" + key) + 1]
    root = Path(arg("data")).resolve()
    assert root == (Path.home() / "AppData/Local/Northstar/data").resolve() and vault.enrolled(root)
    project, reader = arg("project"), arg("session")
    assert project == project_id(base, data_root=root)
    bound = json.loads((base / ".codex/hooks.json").read_text(encoding="utf-8-sig"))["hooks"]
    bindings = [json.loads(base64.urlsafe_b64decode(handler["command"].split("--binding ")[-1]))
                for items in bound.values() for item in items for handler in item["hooks"]
                if "northstar_agent_memory.connectors hook" in handler.get("command", "")]
    def cli(*argv):
        return subprocess.check_output(["codex.exe", *argv], cwd=base, stderr=subprocess.DEVNULL,
                                       encoding="utf-8", timeout=30)
    host = json.loads(cli("mcp", "get", name, "--json"))
    installed = Path(obj["command"]).parent.parent / "Lib" / "site-packages"
    versions = [d.version for d in distributions(path=[str(installed)]) if d.name=="northstar-agent-memory"]
    print(json.dumps({"version": cli("--version").strip(), "mcp_enabled": host["enabled"],
                      "registered_versions":versions,
                      "argv_match": host["transport"]["args"] == args, "workspace_id_match": True,
                      "hook_binding_match": len(bindings) == 4 and all(
                          x == [str(root), project, str(base), "codex", reader] for x in bindings),
                      "read_only_server": "--allow-edit" not in args}), flush=True)
    print(json.dumps(hooks()), flush=True)
    with closing(vault.connect(root / "profile.db", root=root, read_only=True)) as db:
        db.execute("PRAGMA query_only=ON")
        path, c, u, r = db.execute("SELECT path,capture,update_on,read_on FROM project WHERE id=?",
                                   (project,)).fetchone()
        print(json.dumps({"path_match": Path(path).resolve() == base, "capture": c, "update": u, "read": r,
                          "muted": db.execute("SELECT count(*) FROM muted WHERE project=? AND session=?",
                                              (project, reader)).fetchone()[0],
                          "filtered": db.execute("SELECT count(*) FROM reader_filter WHERE project=? "
                                                 "AND reader IN ('',?) AND restricted=1", (project, reader)).fetchone()[0]}))
    with closing(vault.connect(root / "history.db", root=root, read_only=True)) as db:
        db.execute("PRAGMA query_only=ON")
        print(json.dumps({"project_chats": db.execute("SELECT count(*) FROM source WHERE tenant_id='local' "
                                                      "AND kind='chat' AND scope=?", (project,)).fetchone()[0]}))


if __name__ == "__main__":
    check()
