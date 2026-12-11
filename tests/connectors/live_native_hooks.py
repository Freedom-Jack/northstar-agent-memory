"""Normal Codex hook trust probe with transient CLI configuration and a synthetic, disposable workspace."""

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from northstar_agent_memory import product
from northstar_agent_memory.connectors.install import binding
from northstar_agent_memory.core.history import SQLiteHistoryStore


def main():
    exe = shutil.which("codex.exe" if os.name == "nt" else "codex")
    if not exe:
        raise SystemExit("Codex unavailable")
    with tempfile.TemporaryDirectory(prefix="northstar-native-hooks-") as tmp:
        root, work = Path(tmp)/"data", Path(tmp)/"empty"
        work.mkdir()
        os.environ["NORTHSTAR_HOME"] = tmp
        project = product.register(root, work)
        spec = binding(root, project, work, "codex", "synthetic")
        cmd = [exe, "exec", "--ignore-user-config", "--ephemeral", "--skip-git-repo-check",
               "--sandbox", "read-only", "--json", "-C", str(work), "-c", 'model_reasoning_effort="low"']
        for event, handlers in spec["hooks"].items():
            command = handlers[0]["hooks"][0]["command"]
            cmd.extend(["-c", "hooks." + event + "=[{ hooks=[{type=\"command\",command="
                        + json.dumps(command)+"}]}]"])
        env = {k:v for k,v in os.environ.items() if k not in ("OPENAI_API_KEY","CODEX_API_KEY","NORTHSTAR_HIDDEN_RUN")}
        proc = subprocess.run(cmd+["-"], input="My goal is to name a fictional trail. Answer in two words.",
                              cwd=work, env=env, capture_output=True, encoding="utf-8", errors="replace", timeout=90)
        events = []
        for line in proc.stdout.splitlines():
            try:
                events.append(json.loads(line))
            except ValueError:
                pass
        with SQLiteHistoryStore(root) as history:
            roles = [r[0] for r in history.conn.execute("select speaker from message order by seq")]
        diagnostics = (proc.stdout+proc.stderr).lower()
        print(json.dumps({"host_exit":proc.returncode, "event_types":[e.get("type") for e in events],
                          "observed_roles":roles, "source_texts_not_logged":True,
                          "trust_or_hook_diagnostics":[word for word in ("trust","review","hooks","unknown field","invalid config")
                                                       if word in diagnostics],
                          "native_capture_verified":roles==["user","assistant"]}, indent=2))
        return int(proc.returncode!=0)


if __name__ == "__main__":
    raise SystemExit(main())
