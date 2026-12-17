"""Apply one known local Northstar overlay to a NEW detached clone. No profile handling."""
import argparse
from pathlib import Path, PurePosixPath
import hashlib
import json
import os
import subprocess
from zipfile import ZipFile

BASE="6c4d78d3e32c20a1cd01a976b506e33798727a83"


def restore(repo,bundle,expected,destination):
    repo=repo.resolve(strict=True)
    if destination.exists() or destination.is_symlink() or not destination.parent.is_dir():
        raise FileExistsError("choose an unused path under an existing folder")
    dest=destination.resolve()
    if hashlib.sha256(bundle.read_bytes()).hexdigest()!=expected.lower():
        raise ValueError("unexpected zip digest")
    with ZipFile(bundle) as z:
        repair="experiments/northstar-repair/manifest.json"
        manifest=repair if repair in z.namelist() else "experiments/northstar-stage2/manifest.json"
        m=json.loads(z.read(manifest))
        paths=set(m["files"])|{manifest}
        if (m["head"]!=BASE or z.testzip() is not None or paths!=set(z.namelist())
                or len(paths)!=len(z.namelist()) or len({n.casefold() for n in paths})!=len(paths)):
            raise ValueError("unexpected manifest or archive")
        for name in paths:
            path=PurePosixPath(name)
            if (path.is_absolute() or name!=path.as_posix() or "\\" in name or ":" in name or
                    any(v.lower()==".git" or v==".." or v.rstrip(" .")!=v for v in path.parts)):
                raise ValueError("unsafe archive name")
            if name!=manifest and hashlib.sha256(z.read(name)).hexdigest()!=m["files"][name]["sha256_lf"]:
                raise ValueError("unexpected file hash")
        subprocess.run(["git","clone","--local","--no-hardlinks","--no-checkout","--",repo,dest],check=True)
        subprocess.run(["git","checkout","--detach",BASE],cwd=dest,check=True)
        for name in sorted(paths):
            target=dest/name
            if not target.resolve().is_relative_to(dest) or target.is_symlink():
                raise ValueError("unexpected checkout link")
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(z.read(name))
    print("Detached overlay restored. Run the corresponding freeze.py in the new checkout.")
    return dest


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("bundle",type=Path)
    p.add_argument("sha256",help="trusted hash from delivery record")
    p.add_argument("destination",type=Path)
    p.add_argument("--repo",type=Path,default=Path.cwd())
    a=p.parse_args()
    restore(a.repo,a.bundle,a.sha256,a.destination)
