"""Content-verified portable source. Restore in a new folder using only Python's stdlib."""
import argparse
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import subprocess
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

NAME = "Northstar-Trace-05"
BASE = "7737b2bd6cebf3a73501278854a14cc2fd9970572bab5e2da846d6e71eeba068"
INDEX = "TRACE-MANIFEST.json"


def check(condition, why):
    if not condition:
        raise ValueError(why)


def valid(names):
    seen = set()
    for name in names:
        p = PurePosixPath(name)
        check(p.parts and not p.is_absolute() and p.as_posix()==name and name.casefold() not in seen
              and not re.search(r'[\x00-\x1f\\:"<>|?*]',name), "invalid or duplicate path")
        for part in p.parts:
            check(part not in {"..","."} and part.rstrip(" .")==part and
                  part.casefold() not in {".git",".venv",".local"} and
                  not re.fullmatch(r"CON|NUL|AUX|PRN|(?:COM|LPT)[1-9¹²³]",part.split(".")[0].rstrip(),re.I)
                  and not getattr(os.path,"isreserved",lambda _:False)(part), "unsafe component")
        seen.add(name.casefold())


def digest(data):
    return sha256(data).hexdigest()


def runtime(blobs):
    key = sha256()
    prefix = "src/northstar_agent_memory/"
    for name, data in sorted(blobs.items(),key=lambda pair:PureWindowsPath(pair[0])):
        if name.startswith(prefix) and Path(name).suffix in {".py",".sql",".html",".css",".js"}:
            key.update(name[len(prefix):].encode()+b"\0"+sha256(data).digest())
    return key.hexdigest()


def read(path):
    raw = path.read_bytes()
    if path.suffix==".png":
        check(raw.startswith(b"\x89PNG\r\n\x1a\n"), "invalid screenshot")
        return raw
    raw.decode("utf8")
    return raw.replace(b"\r\n",b"\n")


def build(base, dest):
    root = Path(__file__).resolve().parents[2]
    check(digest(base.read_bytes())==BASE,"unexpected baseline")
    with ZipFile(base) as old:
        baseline = {name:digest(old.read(name)) for name in old.namelist()}
        check(baseline.pop("READ-MANIFEST.json")=="78489475810a4348de11ba78966b02c9bbb481e9ced63806f5140678d75e3d29",
              "unexpected earlier file list")
        media = {name:old.read(name) for name in baseline if name.startswith("screens/")}
    def git(*args):
        return subprocess.check_output(["git","--no-optional-locks",*args],cwd=root).decode()
    head = git("rev-parse","HEAD").strip()
    paths = set(git("ls-files","--cached","--others","--exclude-standard","-z").split("\0"))-{""}
    # Some browser builds create a diagnostic file in the launch directory.
    # Leave it on disk, outside portable source and screenshots.
    if "debug.log" in paths and "debug.log" not in baseline:
        check(not git("ls-files","--cached","--","debug.log"),"unexpected tracked log")
        paths.remove("debug.log")
    check(not set(baseline)-paths-set(media),"missing original files")
    valid(sorted(paths | set(media) | {INDEX}))
    check(not paths.intersection(media) and INDEX not in paths,"reserved entry")
    blobs = dict(media)
    changes = {}
    for name in sorted(paths):
        path = root/name
        check(not path.is_symlink() and path.resolve(strict=True)==path,"unexpected linked source")
        data = read(path)
        if digest(data)!=baseline.get(name):
            check(name.startswith(("experiments/trace/","src/northstar_agent_memory/","tests/connectors/","tests/product/"))
                  or name in {"README.md","ROADMAP.md","research/trace.md","docs/GOAL.md","docs/ACCEPTANCE.md"},"unreviewed change "+name)
            check(path.suffix in {".py",".md",".css",".js",".cjs",".json",".html",".png",".txt"},
                  "unexpected extension "+name)
            if path.suffix!=".png":
                check(not re.search(rb'(?i)(?:[a-z]:[\\/]+users[\\/]+|BEGIN[ ]PRIVATE KEY|sk-[A-Za-z0-9]{25,}|127\.0\.0\.1:\d+/#\w{20,})',data),
                      "possible private content "+name)
            changes[name] = "modified" if name in baseline else "added"
        blobs[name] = data
    meta = dict(base_zip_sha256=BASE,head=head,runtime=runtime(blobs),changes=changes,
                files={k:digest(v) for k,v in sorted(blobs.items())})
    blobs[INDEX] = (json.dumps(meta,indent=2,ensure_ascii=False)+"\n").encode()
    dest.mkdir(parents=True,exist_ok=False)
    bundle = dest/(NAME+".zip")
    with ZipFile(bundle,"x") as out:
        for name,data in sorted(blobs.items()):
            item = ZipInfo(name,(2026,12,13,0,0,0))
            item.create_system = 3
            item.external_attr = 0o100644 << 16
            item.compress_type = ZIP_DEFLATED
            out.writestr(item,data)
    (dest/"snapshot.py").write_bytes(blobs["experiments/trace/snapshot.py"])
    (dest/INDEX).write_bytes(blobs[INDEX])
    sums = "".join(f"{digest(path.read_bytes())}  {path.name}\n" for path in sorted(dest.iterdir()))
    (dest/"SHA256SUMS").write_bytes(sums.encode())
    print(sums,"runtime",meta["runtime"],"changed",len(changes),"members",len(blobs))


def restore(bundle,expected,dest):
    data = bundle.read_bytes()
    check(digest(data)==expected.lower(),"incorrect SHA-256")
    check(not os.path.lexists(dest) and dest.parent.is_dir(),"choose a new destination")
    with ZipFile(BytesIO(data)) as z:
        valid(z.namelist())
        meta = json.loads(z.read(INDEX))
        check(meta["base_zip_sha256"]==BASE and INDEX not in meta["files"]
              and set(z.namelist())=={*meta["files"],INDEX},"manifest mismatch")
        files = {p:z.read(p) for p in meta["files"]}
        check(meta["files"]=={p:digest(b) for p,b in files.items()} and
              runtime(files)==meta["runtime"],"content mismatch")
        files[INDEX] = z.read(INDEX)
    dest.mkdir()
    for name,content in files.items():
        target = dest/name
        target.parent.mkdir(parents=True,exist_ok=True)
        check(target.resolve().is_relative_to(dest.resolve()),"unexpected destination")
        with target.open("xb") as output:
            output.write(content)
        check(target.read_bytes()==content,"post-write verification failed")
    print("restored",len(files),"runtime",meta["runtime"])


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    cmd = parser.add_subparsers(required=True,dest="command")
    pack = cmd.add_parser("build")
    pack.add_argument("base",type=Path)
    pack.add_argument("destination",type=Path)
    unpack = cmd.add_parser("restore")
    unpack.add_argument("bundle",type=Path)
    unpack.add_argument("sha256")
    unpack.add_argument("destination",type=Path)
    args = parser.parse_args()
    if args.command=="build":
        build(args.base,args.destination)
    else:
        restore(args.bundle,args.sha256,args.destination)
