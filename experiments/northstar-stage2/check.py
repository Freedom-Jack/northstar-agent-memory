"""Offline checks for the Windows development candidate. No calls to a model or a personal vault."""
from pathlib import Path
import argparse
import json
import os
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def knowledge(data):
    # The fixture is freshly imported on each run. Retain occurrence time, quote
    # offsets, source and message IDs, role, content version, and order.
    data.pop("ms")
    data.pop("python")
    for sample in data["api"].values():
        for item in sample["items"]:
            for key in ("id","scope","recorded_at"):
                del item[key]
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--edge",action="store_true",help="requires local Playwright and Edge")
    opts = parser.parse_args()
    if not __debug__ or sys.platform!="win32":
        raise RuntimeError("this verification includes the Windows vault")
    def run(script,*args):
        print(script,flush=True)
        subprocess.run([sys.executable,"-B","-I","-X","utf8",HERE/script,*args],cwd=ROOT,
                       stdout=subprocess.DEVNULL,check=True)
    for key in ("NORTHSTAR_COMPARE","NORTHSTAR_DIRECTION","NORTHSTAR_HIDDEN_RUN","NORTHSTAR_CURRENT_SOURCE"):
        os.environ.pop(key,None)
    run("freeze.py")
    with tempfile.TemporaryDirectory(prefix="northstar-recheck-") as folder:
        tmp = Path(folder)
        os.environ.update(NORTHSTAR_HOME=folder)
        run("paired.py")
        run("direction_eval.py","--check",HERE/"direction-checked.json")
        run("direction_product.py","--check",HERE/"direction-product.json")
        run("knowledge.py",tmp/"knowledge.json")
        assert knowledge(read(tmp/"knowledge.json"))==knowledge(read(HERE/"knowledge-retest.json"))
        run("replay.py")
        run("rollback.py","--out",tmp/"rollback.json")
        rebuilt = read(tmp/"rollback.json")
        assert rebuilt["passed"] and rebuilt["checks"]==read(HERE/"rollback.json")["checks"]
        args = ["--browser","msedge"] if opts.edge else []
        run("trial.py","--check",*args)
        run("host.py","--out",tmp/"sim.json",*args)
        sim = read(tmp/"sim.json")
        assert sim["passed"] and sim["mode"]=="simulated_codex_real_stdio"
        assert sim["candidate"]==read(HERE/"host-live.json")["candidate"]
    print("offline verification passed")


if __name__=="__main__":
    main()
