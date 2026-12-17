"""Verify the delivered overlay and repeat offline controls, optionally also check external images."""
import argparse
from pathlib import Path
import hashlib
import json
import subprocess
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]


def call(script,*args):
    subprocess.run([sys.executable,"-B","-I","-X","utf8",HERE/script,*args],cwd=ROOT,check=True)


def check(screens,trial):
    call("freeze.py")
    call("check_restore.py")
    call("knowledge/verify.py")
    call("dialogue/verify_dialogue.py")
    call("dialogue/same_turn.py")
    call("verify.py")
    journey=HERE/"journey/integrated.json"
    call("journey/verify.py",journey,"--compare-inputs",HERE/"journey/local.json",
         *(("--screens",screens) if screens else ()))
    if screens:
        versions=json.loads((HERE/"versions-integrated.json").read_text(encoding="utf8"))
        assert len(versions["screens"])==2
        feedback=json.loads((HERE/"dialogue/feedback-ui.json").read_text(encoding="utf8"))
        assert len(feedback["screens"])==2
        for name,sha in (versions["screens"] | feedback["screens"]).items():
            assert Path(name).name==name and hashlib.sha256((screens/name).read_bytes()).hexdigest()==sha
        print("Screenshots for the three browser flows verified")
    if trial:
        call("dialogue/same_turn_vault.py")
        call("trial.py","--check")
        call("../northstar-repair/boundaries.py")
    print("All requested checks passed.")


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--screens",type=Path)
    ap.add_argument("--trial",action="store_true",help="also run two real Windows encrypted controls")
    a=ap.parse_args()
    if not __debug__:
        raise RuntimeError("assertions required")
    check(a.screens.resolve() if a.screens else None,a.trial)
