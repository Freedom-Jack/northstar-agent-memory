"""Make a restorable local E001 candidate before launching paired maintenance treatments."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import sys


def main(name):
    root=Path(__file__).resolve().parents[2]
    target=root/".local"/"eval-snapshots"/name
    target.mkdir(parents=True,exist_ok=False)
    files=[*root.joinpath("src").rglob("*.py"),*root.joinpath("src").rglob("*.toml"),*root.joinpath("src").rglob("*.sql"),
           *root.joinpath("experiments/cases").glob("direction-*.json"),root/"pyproject.toml",root/"uv.lock"]
    files.extend(Path(__file__).with_name(f) for f in ("e001.py","e001_regression.py","e001_grade.py","e001_summary.py","e001_freeze.py"))
    entries={}
    for path in sorted(files):
        rel=path.relative_to(root)
        dest=target/rel
        dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(path,dest)
        entries[rel.as_posix()]=hashlib.sha256(dest.read_bytes()).hexdigest()
    record={"utc":datetime.now(timezone.utc).isoformat(),"snapshot":name,"sha256":entries}
    (target/"manifest.json").write_text(json.dumps(record,indent=2),encoding="utf-8")
    print(target,hashlib.sha256((target/"manifest.json").read_bytes()).hexdigest())


if __name__=="__main__":
    main(sys.argv[1])
