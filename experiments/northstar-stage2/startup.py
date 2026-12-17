"""Investigate one intermittent legacy spool regression using the unchanged synthetic test input."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from rollback import BASE, SOURCE, unpack_old
sys.path.insert(0,str(BASE))
from tests.capture import event, make_repo, write_settings
from northstar_agent_memory.capture import spool
from northstar_agent_memory.core import db


CLOSURE = r"""
import hashlib, json, sys
from pathlib import Path
from northstar_agent_memory.capture import hook
from northstar_agent_memory.core import vault
from northstar_agent_memory import config
from northstar_agent_memory.legacy_storage import require_spool
from northstar_agent_memory.capture import secrets
base = Path(sys.argv[1]).resolve()
def sha(path):
    path = Path(path).resolve()
    assert path.is_relative_to(base), path
    return hashlib.sha256(path.read_bytes().replace(b"\r\n",b"\n")).hexdigest()
print(json.dumps({k:sha(m.__file__) for k,m in sys.modules.items() if k.startswith("northstar_agent_memory") and getattr(m,"__file__",None)}))
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,required=True)
    args = parser.parse_args()
    if args.out.exists() or not __debug__:
        raise RuntimeError("requires assertions and a fresh output")
    with tempfile.TemporaryDirectory(prefix="northstar-startup-") as temp:
        folder = Path(temp)
        src = {"baseline":unpack_old(folder),"candidate":BASE/"src"}
        os.environ.update(NORTHSTAR_HOME=temp,NORTHSTAR_NO_KEYCHAIN="1",NORTHSTAR_TEST_MODE="1",NORTHSTAR_CAPTURE_NO_SPAWN="1")
        os.environ.pop("NORTHSTAR_HIDDEN_RUN",None)
        for key in ("ANTHROPIC_API_KEY","CODEX_API_KEY","OPENAI_API_KEY","CODEX_ACCESS_TOKEN"):
            os.environ.pop(key,None)
        def environment(tag):
            return dict(os.environ,PYTHONPATH=str(src[tag]))
        modules = {tag:json.loads(subprocess.check_output(
            [sys.executable,"-B","-c",CLOSURE,str(path)],cwd=folder,env=environment(tag),
            timeout=45,encoding="utf-8")) for tag,path in src.items()}
        report = {"baseline":SOURCE,"synthetic":True,"module_hashes":modules,
                  "same_startup_dependencies":modules["baseline"]==modules["candidate"],"trials":[]}
        for i in range(5):
            for tag in (list(src) if i%2==0 else list(reversed(src))):
                trial = folder/f"{i}-{tag}"
                os.environ["NORTHSTAR_HOME"] = str(trial/"northstar-home")
                personal = trial/"personal"
                repo = make_repo(personal)
                write_settings(personal)
                db.require_encryption(trial/"northstar-home"/"data")
                spool.write_encryption_stamp()
                case = json.dumps(event("UserPromptSubmit",repo,prompt="hello there"))
                start = time.perf_counter()
                proc = subprocess.run([sys.executable,"-B","-m","northstar_agent_memory.capture.hook","UserPromptSubmit"],
                    input=case,text=True,cwd=trial,env=environment(tag),capture_output=True,timeout=30)
                elapsed = time.perf_counter()-start
                payload = [r.payload.get("prompt") for r in spool.read_pending() if not spool.is_marker(r)]
                log = spool.log_path()
                info = log.read_text(encoding="utf-8") if log.is_file() else ""
                result = dict(version=tag,seconds=round(elapsed,3),saved=payload==["hello there"],
                              silent=(proc.returncode,proc.stdout,proc.stderr)==(0,"",""),under_two=elapsed<2,
                              watchdog="watchdog:" in info,stage_start="during start" in info)
                report["trials"].append(result)
                print(json.dumps(result),flush=True)
        with args.out.open("x",encoding="utf-8") as stream:
            json.dump(report,stream,indent=2,sort_keys=True)
            stream.write("\n")
        print("same startup modules and hashes:",report["same_startup_dependencies"])


if __name__=="__main__":
    main()
