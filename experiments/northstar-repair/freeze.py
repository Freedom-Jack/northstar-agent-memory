"""Verify the entire unpublished overlay, optionally create it once or reproduce its ZIP."""
import argparse
from collections import Counter
from importlib.util import spec_from_file_location,module_from_spec
from pathlib import Path
import json
import platform
import re
import sys
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
MANIFEST=HERE/"manifest.json"
PATH=MANIFEST.relative_to(ROOT).as_posix()
OLD="experiments/northstar-stage2/manifest.json"
BASE="6c4d78d3e32c20a1cd01a976b506e33798727a83"
OLD_MANIFEST="cc7f7777fd4813ff9fe3b7d0527d120ae17bcd331c69c9f2737c94ac44eaba34"
OLD_ZIP="bd6cc2dfd6ef3a25985f514ae4c783679bb88c681fef9b968560492ddebb555c"
spec=spec_from_file_location("frozen_stage2",ROOT/OLD.replace("manifest.json","freeze.py"))
baseline=module_from_spec(spec)
spec.loader.exec_module(baseline)
lf,digest,rel,git=baseline.lf,baseline.digest,baseline.rel,baseline.git


def read(name):
    return json.loads((HERE/name).read_text(encoding="utf8"))


def files():
    assert git("rev-parse","HEAD").strip()==BASE
    assert digest(lf(ROOT/OLD))==OLD_MANIFEST
    frozen=read(ROOT/OLD)["files"]
    changed={x[3:]:x[:2] for x in git("status","--porcelain=v1","-uall","-z").split("\0") if x and x[3:]!=PATH}
    assert frozen.keys()<=changed.keys() and OLD in changed
    result={}
    for name,status in sorted(changed.items()):
        assert status in ("??"," M"),(name,status)
        data=lf(rel(name))
        data.decode("utf8")
        checksum=digest(data)
        if name==OLD or (name in frozen and checksum==frozen[name]["sha256_lf"]):
            category="preserved"
        elif name in ("README.md","ROADMAP.md"):
            prior,n=re.subn(rb"<!-- repair:start -->\n.*?<!-- repair:end -->\n",b"",data,flags=re.S)
            assert n==1 and digest(prior)==frozen[name]["sha256_lf"]
            category="appendix"
        elif name in frozen:
            assert name.startswith("src/northstar_agent_memory/") and frozen[name]["origin"]=="stage2",name
            category="revised"
        else:
            assert name.startswith(("experiments/northstar-repair/","tests/core/test_repair_",
                       "tests/product/test_repair_","src/northstar_agent_memory/")) or name in (
                       ".gitignore","research/northstar-repair.md"),name
            assert name==".gitignore" or Path(name).suffix in (
                       ".md",".py",".input",".attempt",".json",".txt"),name
            assert not re.search(rb"(?i)(?:[A-Z]:[\\/]+Users[\\/]+|BEGIN[ ]PRIVATE KEY|sk-[a-zA-Z0-9]{24})",data),name
            category="repair"
        result[name]=dict(status=status,origin=category,sha256_lf=checksum)
    return result


def identity():
    return dict(head=BASE,base_overlay_sha256=OLD_ZIP,base_manifest_sha256_lf=OLD_MANIFEST,
                base_runtime=read(ROOT/OLD)["runtime_sha256_lf"],
                runtime_sha256_lf=baseline.runtime(),locked_dependencies_sha256_lf=digest(lf(ROOT/"uv.lock")),
                files=files(),excludes=[PATH,".local/",".venv/",".git/"])


def verify(data):
    assert {key:data[key] for key in identity_keys}==identity()
    sha=data["runtime_sha256_lf"]
    assert read("compatibility-final.json")["passed"] and read("compatibility-final.json")["end"]["runtime_sha256_lf"]==sha
    assert read("live-reader.json")["candidate"]["runtime_sha256_lf"]==sha
    assert read("live-reader.json")["originals_opened"]==2
    assert all(read("boundaries.json").values()) and len(read("boundaries.json"))==21
    assert read("scores.json")["total_calls"]==80
    from score import summarize
    assert read("scores.json")==summarize()
    print("verified",sha,dict(Counter(v["origin"] for v in data["files"].values())))


identity_keys=("head","base_overlay_sha256","base_manifest_sha256_lf","base_runtime",
               "runtime_sha256_lf","locked_dependencies_sha256_lf","files","excludes")


def pack(dest,manifest):
    with ZipFile(dest,"x") as archive:
        for name in sorted([PATH,*manifest["files"]]):
            item=ZipInfo(name,(2026,12,12,0,0,0))
            item.compress_type=ZIP_DEFLATED
            body=lf(rel(name))
            if name!=PATH:
                assert digest(body)==manifest["files"][name]["sha256_lf"]
            archive.writestr(item,body)
    with ZipFile(dest) as archive:
        assert archive.testzip() is None and len(archive.namelist())==len(manifest["files"])+1
    print("zip sha256",digest(dest.read_bytes()))


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    sys.path.insert(0,str(HERE))
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--freeze",action="store_true")
    parser.add_argument("--pack",type=Path)
    a=parser.parse_args()
    if a.freeze:
        data=identity()
        data["validation_environment"]=dict(python=sys.version,system=platform.system(),os=platform.version(),
                 machine=platform.machine(),browser=read("live-reader.json")["browser"])
        verify(data)
        with MANIFEST.open("x",encoding="utf8",newline="\n") as out:
            json.dump(data,out,indent=2,ensure_ascii=False)
            out.write("\n")
    current=read("manifest.json")
    verify(current)
    if a.pack:
        pack(a.pack,current)
