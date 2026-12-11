"""Freeze a public-code, synthetic-only candidate under the ignored local snapshots directory."""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", help="new snapshot name, e.g. NS-D2-candidate-02")
    wave = parser.add_mutually_exclusive_group()
    wave.add_argument("--replication", action="store_true")
    wave.add_argument("--confirmation", action="store_true")
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", args.name):
        parser.error("invalid snapshot name")
    here = Path(__file__).resolve().parent
    repo = here.parents[1]
    dest = repo / ".local" / "eval-snapshots" / args.name
    stage = dest / "experiments" / "delivery-eval"
    fixture = here / "replication" if args.replication else here / "confirmation" if args.confirmation else here
    data = ["history.json","questions.json","scoring.json"]
    if args.replication or args.confirmation:
        precommit = json.loads((fixture / "precommit.json").read_text(encoding="utf-8"))
        for name in data:
            if hashlib.sha256((fixture / name).read_bytes()).hexdigest() != precommit["sha256"][name]:
                raise ValueError("replication inputs changed since precommit")
        if hashlib.sha256((here / "protocol.md").read_bytes()).hexdigest() != precommit["protocol_sha256"]:
            raise ValueError("replication protocol changed since precommit")
    dest.mkdir(parents=True,exist_ok=False)
    stage.mkdir(parents=True)
    shutil.copytree(repo/"src",dest/"src",ignore=shutil.ignore_patterns("__pycache__","*.pyc"))
    for name in ["run.py","focus_journey.py","protocol.md"]:
        shutil.copyfile(here/name,stage/name)
    for name in data:
        shutil.copyfile(fixture/name,stage/name)
    for name in ["pyproject.toml","uv.lock"]:
        shutil.copyfile(repo/name,dest/name)
    result = here / "evidence" / args.name
    subprocess.run([sys.executable,"-B",str(stage/"run.py"),"freeze",str(result)],check=True,
                   env={**os.environ,"PYTHONPATH":str(dest/"src")})
    print(result)


if __name__ == "__main__":
    main()
