"""Verify without network or installation. Pack only the listed, reviewed text overlay."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import platform
import re
import sqlite3
import subprocess
import sys
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MANIFEST = HERE / "manifest.json"
BASE = "6c4d78d3e32c20a1cd01a976b506e33798727a83"
PATH = MANIFEST.relative_to(ROOT).as_posix()


def read(file):
    return json.loads((HERE/file).read_text(encoding="utf-8"))


def lf(path):
    return path.read_bytes().replace(b"\r\n",b"\n")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def git(*args):
    return subprocess.check_output(["git",*args], cwd=ROOT).decode("utf-8")


def rel(path):
    p = ROOT/path
    if "\\" in path or not p.resolve().is_relative_to(ROOT) or p.is_symlink() or not p.is_file():
        raise ValueError(path)
    return p


def changes():
    status = git("status","--porcelain=v1","-uall","-z")
    return {row[3:]:row[:2] for row in status.split("\0") if row and row[3:]!=PATH}


def runtime():
    root = ROOT/"src/northstar_agent_memory"
    result = hashlib.sha256()
    for path in sorted(p for p in root.rglob("*") if p.suffix in {".py",".sql",".js",".html",".css"}):
        result.update(path.relative_to(root).as_posix().encode()+b"\0")
        result.update(hashlib.sha256(lf(path)).digest())
    return result.hexdigest()


def initial():
    before = read("before.json")
    assert before["head"]==BASE
    return {name[3:]:checksum for name,checksum in before["initial"].items()}


def identity():
    first = initial()
    assert git("rev-parse","HEAD").strip()==BASE
    result = {}
    for path,code in sorted(changes().items()):
        assert code in (" M","??"),(code,path)
        if path in ("README.md","ROADMAP.md"):
            owner = "shared"
        elif path in first:
            owner = "phase1"
        else:
            assert path.startswith(("experiments/northstar-stage2/","src/northstar_agent_memory/","tests/")) or path=="research/northstar-stage2.md"
            owner = "stage2"
        content = lf(rel(path))
        content.decode("utf-8")
        result[path] = {"status":code,"origin":owner,"sha256_lf":digest(content)}
    return {"head":BASE,"branch_at_capture":git("branch","--show-current").strip(),
            "environment":{"system":platform.system(),"os":platform.version(),"machine":platform.machine(),
                           "python":sys.version,"sqlite":sqlite3.sqlite_version,
                           "codex":read("host-live.json")["codex"],"edge":read("host-live.json")["browser"],
                           "sqlcipher":read("rollback.json")["sqlcipher"]},
            "models":{"paired":["gpt-6-luna","low",6],"explicit_codex":["host default","low",3],
                      "native_codex":["host default","low",1],"served_model":"unknown",
                      "maintenance":"local","retrieval":"local","automatic_direction":False},
            "runtime_sha256_lf":runtime(),"locked_dependencies_sha256_lf":digest(lf(ROOT/"uv.lock")),
            "excludes":[PATH,".local/",".venv/",".git/"],"files":result}


def verify(data):
    assert data["head"]==BASE
    first = initial()
    for path,reference in first.items():
        content = lf(rel(path))
        if path in ("README.md","ROADMAP.md"):
            content,n = re.subn(rb"<!-- stage2:start -->\n.*?<!-- stage2:end -->\n",b"",content,flags=re.S)
            assert n==1
        assert digest(content)==reference, ("phase1 changed",path)
    assert first.keys()<=data["files"].keys()
    for path,record in data["files"].items():
        assert digest(lf(rel(path)))==record["sha256_lf"], path
    if (ROOT/".git").exists():
        assert git("rev-parse","HEAD").strip()==BASE
        assert changes()=={k:r["status"] for k,r in data["files"].items()}, "unexpected worktree differences"
    assert digest(lf(ROOT/"uv.lock"))==data["locked_dependencies_sha256_lf"]
    assert runtime()==data["runtime_sha256_lf"]
    for tag in ("host-sim-checked","host-live","native"):
        report = read(tag+".json")
        assert report["candidate"]["runtime_sha256_lf"]==runtime()
        assert report["script_sha256_lf"]==digest(lf(HERE/("native.py" if tag=="native" else "host.py")))
        if tag!="native":
            assert report["passed"] and all(report["checks"].values())
    assert all(read("rollback.json")["checks"].values())
    print("verified",runtime(),dict(Counter(r["origin"] for r in data["files"].values())))


def pack(output,data):
    with ZipFile(output,"x") as archive:
        for name in sorted([*data["files"],PATH]):
            item = ZipInfo(name,(2026,12,11,0,0,0))
            item.compress_type = ZIP_DEFLATED
            archive.writestr(item,lf(rel(name)))
    with ZipFile(output) as archive:
        assert archive.testzip() is None and len(archive.namelist())==len(data["files"])+1
    print("zip sha256",digest(output.read_bytes()))


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--freeze",action="store_true",help="create manifest once on the source checkout")
    parser.add_argument("--pack",type=Path,help="new zip of the verified text overlay only")
    a = parser.parse_args()
    if a.freeze:
        data = identity()
        verify(data)
        with MANIFEST.open("x",encoding="utf-8",newline="\n") as out:
            json.dump(data,out,ensure_ascii=False,indent=2)
            out.write("\n")
    data = read("manifest.json")
    verify(data)
    if a.pack:
        pack(a.pack,data)
