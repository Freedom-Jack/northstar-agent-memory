"""Compare legacy spool *subprocesses* on the frozen Stage 2 source and this checkout.

Only synthetic temporary profiles are used. No registered hook, model or vendor program runs.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
from statistics import median
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]
from tests.capture import event, make_repo, write_settings
from northstar_agent_memory.capture import spool
from northstar_agent_memory.core import db

FROZEN = "6cf237f9938d551121bd8ee2bcdc034bc1ccb4ba238fd5b00ef27b9fb7e47e41"
BASE = """
from pathlib import Path
import sys, time
src = Path(sys.argv.pop(1))
sys.path.insert(0, str(src))
import northstar_agent_memory as package
assert Path(package.__file__).resolve().is_relative_to(src)
"""
IMPORT = BASE + """
import json
from northstar_agent_memory.capture import hook
assert hook.cap_for(["UserPromptSubmit"]) == 1
t = time.perf_counter()
from northstar_agent_memory.core import vault
elapsed = time.perf_counter() - t
assert Path(vault.__file__).resolve().is_relative_to(src)
print(json.dumps({"ms":round(elapsed * 1000, 3),
                  "modules":sorted(n for n in sys.modules if n.startswith("northstar_agent_memory.core"))}))
"""
TURN = BASE + """
import runpy
delay = float(sys.argv.pop(1))
if delay:
    from northstar_agent_memory.capture import scope
    original = scope.capture_scope
    def delayed(*args, **kwargs):
        time.sleep(delay)
        return original(*args, **kwargs)
    scope.capture_scope = delayed
runpy.run_module("northstar_agent_memory.capture.hook",run_name="__main__")
"""


def sha(path):
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n"))


def runtime(src):
    package = src / "northstar_agent_memory"
    h = hashlib.sha256()
    for path in sorted(p for p in package.rglob("*") if p.suffix in {".py", ".sql", ".html", ".css", ".js"}):
        h.update(path.relative_to(package).as_posix().encode() + b"\0")
        h.update(sha(path).digest())
    return h.hexdigest()


def files(src):
    root = src / "northstar_agent_memory"
    return {p.relative_to(root).as_posix():sha(p).hexdigest()
            for p in sorted(root.rglob("*.py")) if p.parts[-2] in {"core","config","capture"} or
            p.name in {"__init__.py","legacy_storage.py","paths.py","policy.py"} and p.parent==root}


def turn(src, folder, delay):
    os.environ["NORTHSTAR_HOME"] = str(folder / "northstar-home")
    personal = folder / "personal"
    repo = make_repo(personal)
    write_settings(personal)
    db.require_encryption(folder / "northstar-home" / "data")
    spool.write_encryption_stamp()
    payload = json.dumps(event("UserPromptSubmit", repo, prompt="hello there"))
    start = time.perf_counter()
    proc = subprocess.run([sys.executable,"-I","-B","-c",TURN,str(src),str(delay),"UserPromptSubmit"],
                          input=payload,text=True,capture_output=True,cwd=folder,timeout=30)
    seconds = time.perf_counter() - start
    records = spool.read_pending()
    markers = [r for r in records if spool.is_marker(r)]
    messages = [r for r in records if not spool.is_marker(r)]
    saved = [r.payload.get("prompt") for r in messages] == ["hello there"]
    log = spool.log_path()
    info = log.read_text(encoding="utf-8") if log.exists() else ""
    stage = re.search(r"watchdog: .*?during (\w+) ",info)
    return dict(seconds=round(seconds,4),silent=(proc.returncode,proc.stdout,proc.stderr)==(0,"",""),
                under_two=seconds<2,markers=len(markers),messages=len(messages),saved=saved,
                linked=saved and len(markers)==1 and messages[0].raw.get("after_marker")==markers[0].id,
                watchdog=stage[1] if stage else None,errors="error" in info)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline",type=Path,required=True,help="old candidate's restored src directory")
    parser.add_argument("--reference-only",action="store_true")
    parser.add_argument("--out",type=Path,required=True)
    args = parser.parse_args()
    if args.out.exists() or sys.platform!="win32" or not __debug__:
        raise RuntimeError("Windows, assertions and a new output path required")
    sources = {"frozen":args.baseline.resolve()}
    assert runtime(sources["frozen"]) == FROZEN
    if not args.reference_only:
        sources["current"] = ROOT / "src"
    snapshots = {name:files(src) for name,src in sources.items()}
    report = {"platform":platform.platform(),"python":sys.version,"sha256_lf":sha(Path(__file__)).hexdigest(),
              "frozen":FROZEN,"sources":snapshots,"groups":{}}
    groups = report["groups"]
    for key in ("OPENAI_API_KEY","ANTHROPIC_API_KEY","CODEX_API_KEY","CODEX_ACCESS_TOKEN","NORTHSTAR_HIDDEN_RUN"):
        os.environ.pop(key,None)
    with tempfile.TemporaryDirectory(prefix="ns-hook-") as temp:
        base = Path(temp)
        os.environ.update(NORTHSTAR_HOME=temp,NORTHSTAR_NO_KEYCHAIN="1",NORTHSTAR_TEST_MODE="1",NORTHSTAR_CAPTURE_NO_SPAWN="1")
        for name in sources:
            groups[name] = {"import":[],"events":[]}
        def order(i):
            return list(reversed(sources)) if i%2 else list(sources)
        for i in range(5):
            for name in order(i):
                data = subprocess.check_output([sys.executable,"-I","-B","-c",IMPORT,str(sources[name])],
                                               encoding="utf-8",cwd=base,timeout=30)
                groups[name]["import"].append(json.loads(data))
        for delay,count in ((0,10),(0.90,5),(1.15,5)):
            for i in range(count):
                for name in order(i):
                    record = turn(sources[name],base/f"{delay}-{name}-{i}",delay)
                    groups[name]["events"].append(dict(delay=delay,**record))
    for name,group in groups.items():
        assert snapshots[name]==files(sources[name]), "candidate modules changed during comparison"
        group["import_median_ms"] = median(r["ms"] for r in group["import"])
        group["summary"] = {}
        for delay in (0,0.90,1.15):
            rows = [r for r in group["events"] if r["delay"]==delay]
            group["summary"][str(delay)] = dict(count=len(rows),saved=sum(r["saved"] for r in rows),
                silent=sum(r["silent"] for r in rows),under_two=sum(r["under_two"] for r in rows),
                linked=sum(r["linked"] for r in rows),timeouts=sum(bool(r["watchdog"]) for r in rows),
                median_seconds=round(median(r["seconds"] for r in rows),4))
        print(name,group["import_median_ms"],group["summary"],flush=True)
    with args.out.open("x",encoding="utf-8") as out:
        json.dump(report,out,ensure_ascii=False,indent=2)
        out.write("\n")


if __name__=="__main__":
    main()
