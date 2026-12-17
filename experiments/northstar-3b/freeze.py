"""Build an independent, content-addressed Northstar 3B snapshot. No clone needed for restore."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BASE = "6c4d78d3e32c20a1cd01a976b506e33798727a83"
OLD = "1a1ad1932dd39c3bc3d7708fbb55d43bb746f90d47d316a499ead4ad83d50368"
OLD_KIT = "fb0dbf9f504a0576a72fbb631e1c5416834a9fc1e16beff3f0d674c43cd3f41a"
PREFIX = "experiments/northstar-3b/"
INDEX = PREFIX + "manifest.json"
PACKAGE = "src/northstar_agent_memory/"
SCREEN = "screens/"
MANIFEST = ROOT / INDEX
OLDINDEX = "experiments/northstar-22/manifest.json"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def lf(path):
    return path.read_bytes().replace(b"\r\n", b"\n")


def git(*args):
    return subprocess.check_output(["git",*args],cwd=ROOT)


def runtime():
    base = ROOT / PACKAGE
    h = hashlib.sha256()
    for p in sorted(p for p in base.rglob("*") if p.suffix in {".py",".sql",".js",".html",".css"}):
        h.update(p.relative_to(base).as_posix().encode()+b"\0")
        h.update(hashlib.sha256(lf(p)).digest())
    return h.hexdigest()


def safe(name):
    p = PurePosixPath(name)
    if (not p.parts or name != p.as_posix() or p.is_absolute() or "\\" in name or ":" in name
        or any(ord(c)<32 for c in name)
        or any(x in {"..","."} or x.rstrip(" .")!=x or x.lower() in {".git",".venv",".local"}
               or x.upper().split(".")[0] in {"CON","PRN","AUX","NUL",
                   *(f"COM{i}" for i in range(10)),*(f"LPT{i}" for i in range(10))} for x in p.parts)):
        raise ValueError("unsafe member")
    return name


def body(name,screens):
    if name.startswith(SCREEN):
        base, path = screens, screens/name[len(SCREEN):]
        if path.suffix != ".png" or not path.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError("unexpected screenshot")
    else:
        base, path = ROOT, ROOT/name
    if path.is_symlink() or not path.resolve(strict=True).is_relative_to(base.resolve()):
        raise ValueError("linked member")
    if name.startswith(SCREEN):
        return path.read_bytes()
    data = lf(path)
    data.decode("utf8")
    return data


def checkout(screens):
    assert git("rev-parse","HEAD").decode().strip()==BASE
    assert digest((ROOT/".local/Northstar-22-kit.zip").read_bytes()) == OLD_KIT
    prior = read(ROOT/OLDINDEX)
    assert prior["runtime_sha256_lf"]==OLD
    pristine = ROOT/".local/threeb/old"
    assert digest(lf(pristine/OLDINDEX))==digest(lf(ROOT/OLDINDEX))
    files = set(git("ls-files","-z","--cached","--others","--exclude-standard").decode().split("\0"))-{"",INDEX}
    assert not set(prior["files"])-files
    for folder in ("old-ui-screens","first-ui-screens","ui-screens"):
        shots = list((screens/folder).glob("*.png"))
        assert shots
        files.update(SCREEN+folder+"/"+p.name for p in shots)
    result = {}
    for name in sorted(files):
        safe(name)
        data = body(name,screens)
        checksum = digest(data)
        if name.startswith(SCREEN):
            kind="browser"
        elif (pristine/name).is_file() and digest(lf(pristine/name))==checksum:
            kind="preserved"
        else:
            assert name.startswith((PACKAGE,PREFIX,"tests/product/test_3b")) or name in (
                "README.md","ROADMAP.md","research/northstar-3b.md"),name
            assert Path(name).suffix in {".md",".py",".json",".jsonl",".js",".css",".txt",".html"}, name
            assert not re.search(rb"(?i)(?:[A-Z]:[\\/]+Users[\\/]+|BEGIN[ ]PRIVATE KEY|sk-[a-zA-Z0-9]{24})",data),name
            kind="modified" if (pristine/name).is_file() else "new"
        result[name]=dict(sha256=checksum,bytes=len(data),change=kind)
    return dict(base=BASE,base_runtime=OLD,base_kit=OLD_KIT,runtime_sha256_lf=runtime(),
                checksums="LF for UTF-8 text, binary for PNG",files=result)


def verify(meta,screens):
    if (meta["base"]!=BASE or meta["base_runtime"]!=OLD or meta["base_kit"]!=OLD_KIT
            or runtime()!=meta["runtime_sha256_lf"]):
        raise ValueError("source mismatch")
    for name,entry in meta["files"].items():
        if digest(body(safe(name),screens))!=entry["sha256"]:
            raise ValueError("file mismatch "+name)
    existing = {(p.relative_to(ROOT)).as_posix() for p in (ROOT/PACKAGE).rglob("*")
                if p.is_file() and "__pycache__" not in p.parts}
    assert existing == {p for p in meta["files"] if p.startswith(PACKAGE)}, "unlisted product files"
    print("verified",runtime(),Counter(r["change"] for r in meta["files"].values()))


def pack(meta,screens,dest):
    with ZipFile(dest,"x") as z:
        for name in sorted([INDEX,*meta["files"]]):
            item=ZipInfo(name,(2026,12,12,0,0,0))
            item.compress_type=ZIP_DEFLATED
            data=body(name,screens)
            assert name==INDEX or digest(data)==meta["files"][name]["sha256"]
            z.writestr(item,data)
    print("zip sha256",digest(dest.read_bytes()))


def restore(archive,sha,dest):
    from io import BytesIO
    if dest.exists() or dest.is_symlink() or not dest.parent.is_dir():
        raise FileExistsError("choose an unused directory under an existing parent")
    data=archive.read_bytes()
    if digest(data)!=sha.lower():
        raise ValueError("wrong archive digest")
    with ZipFile(BytesIO(data)) as z:
        paths=z.namelist()
        if INDEX not in paths or len(paths)!=len({safe(n).casefold() for n in paths}):
            raise ValueError("missing index or colliding members")
        meta=json.loads(z.read(INDEX))
        if (set(paths)!={INDEX,*meta["files"]} or meta["base"]!=BASE or meta["base_runtime"]!=OLD
            or INDEX in meta["files"] or z.testzip() is not None):
            raise ValueError("wrong base or member list")
        for name,entry in meta["files"].items():
            if digest(z.read(name))!=entry["sha256"] or len(z.read(name))!=entry["bytes"]:
                raise ValueError("wrong member hash")
        dest.mkdir()
        for name in paths:
            path=dest/name
            path.parent.mkdir(exist_ok=True,parents=True)
            if not path.resolve().is_relative_to(dest.resolve()):
                raise ValueError("unsafe target")
            with path.open("xb") as stream:
                stream.write(z.read(name))
    print("Independent source restored",len(paths),"files")


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("requires assertions")
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--freeze",action="store_true")
    p.add_argument("--screens",type=Path)
    p.add_argument("--pack",type=Path)
    p.add_argument("--restore",nargs=3,metavar=("ARCHIVE","SHA256","NEW_FOLDER"))
    p.add_argument("--runtime",action="store_true")
    options=p.parse_args()
    if options.restore:
        src,sha,new=options.restore
        restore(Path(src),sha,Path(new))
    elif options.runtime:
        print(runtime())
    else:
        screenshots = options.screens or (ROOT/"screens" if (ROOT/"screens").exists() else ROOT/".local/threeb/transport")
        if options.freeze:
            manifest=checkout(screenshots)
            verify(manifest,screenshots)
            with MANIFEST.open("x",encoding="utf8",newline="\n") as stream:
                json.dump(manifest,stream,indent=2,ensure_ascii=False)
                stream.write("\n")
        manifest=read(MANIFEST)
        verify(manifest,screenshots)
        if options.pack:
            pack(manifest,screenshots,options.pack)
