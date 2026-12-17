"""One synthetic ephemeral Codex chat. No installation, trust edit or MCP server."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

from northstar_agent_memory import product
from northstar_agent_memory.core import vault
from northstar_agent_memory.connectors.install import binding
from northstar_agent_memory.core.history import SQLiteHistoryStore
from northstar_agent_memory.models.harness_codex import DROPPED_ENV, require_codex_subscription

sys.path.insert(0,str(Path(__file__).resolve().parent))
from host import identity


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", required=True)
    parser.add_argument("--out", type=Path, required=True)
    opts = parser.parse_args()
    if opts.out.exists() or not __debug__ or sys.platform != "win32":
        raise RuntimeError("requires fresh receipt and a Windows synthetic vault")
    exe = Path(shutil.which("codex.exe"))
    candidate = identity()
    assert candidate["checkout"]
    with tempfile.TemporaryDirectory(prefix="northstar-native-stage2-") as tmp:
        root, work = Path(tmp)/"data", Path(tmp)/"empty"
        work.mkdir()
        for key in (*DROPPED_ENV,"ANTHROPIC_API_KEY","NORTHSTAR_TEST_MODE","NORTHSTAR_HIDDEN_RUN"):
            os.environ.pop(key,None)
        os.environ.update(NORTHSTAR_HOME=tmp, NORTHSTAR_DIRECTION="1", NORTHSTAR_COMPARE="1")
        vault.enroll(root)
        assert vault.verify(root)
        project = product.register(root,work)
        config = {"harness":{"require_plan_login":True,"isolate_codex_config":True,"profile_root":str(root)}}
        overrides = require_codex_subscription(config,exe)
        spec = binding(root,project,work,"codex","synthetic")
        cmd = [str(exe),"exec","--ignore-user-config","--ephemeral","--skip-git-repo-check",
               "--sandbox","read-only","--json","-C",str(work),*overrides,"-c",'model_reasoning_effort="low"']
        for event,handlers in spec["hooks"].items():
            command = handlers[0]["hooks"][0]["command"]
            cmd.extend(["-c","hooks."+event+'=[{hooks=[{type="command",command='+json.dumps(command)+"}]}]"])
        result = dict(candidate=candidate,script_sha256_lf=hashlib.sha256(Path(__file__).read_bytes().replace(b"\r\n",b"\n")).hexdigest(),
                      started_utc=datetime.now(timezone.utc).isoformat(),ephemeral=True,
                      existing_plan=True,attempts=1,host_default_model=True,effort="low")
        started = time.monotonic()
        with opts.out.open("x", encoding="utf-8") as out:
            try:
                proc = subprocess.run(cmd+["-"],input="My goal is to name a fictional trail. Answer in two words.",
                                      cwd=work,capture_output=True,encoding="utf-8",errors="replace",timeout=180)
                events = []
                for line in proc.stdout.splitlines():
                    try:
                        events.append(json.loads(line))
                    except ValueError:
                        pass
                diagnostics = (proc.stdout+proc.stderr).lower()
                result.update(exit=proc.returncode,events=[e.get("type") for e in events],
                              usage=[e["usage"] for e in events if e.get("usage")],
                              signals=[w for w in ("trust","review","hooks","unknown field","invalid config")
                                       if w in diagnostics])
            except subprocess.TimeoutExpired:
                result["timeout"] = True
            with SQLiteHistoryStore(root) as db:
                roles = [r[0] for r in db.conn.execute("SELECT speaker FROM message ORDER BY seq")]
            result.update(roles=roles,native_capture=roles==["user","assistant"],seconds=round(time.monotonic()-started,2))
            json.dump(result,out,indent=2)
            out.write("\n")
            print(json.dumps(result))


if __name__=="__main__":
    main()
