"""Create once, verify and reproducibly pack only the reviewed text overlay."""
import argparse
from collections import Counter
from importlib.util import spec_from_file_location, module_from_spec
import json
from pathlib import Path
import platform
import re
import sys
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
MANIFEST=HERE/"manifest.json"
PATH=MANIFEST.relative_to(ROOT).as_posix()
OLD="experiments/northstar-repair/manifest.json"
BASE="6c4d78d3e32c20a1cd01a976b506e33798727a83"
OLD_MANIFEST="5096a799598ba54a3f8a3533e9862479caadb558d3cb9fe91b60cfbcc9a94d27"
OLD_ZIP="3b466bb3ed9e2dac435d68b17ef4b05341a18de7a2b23ebe0b720b6fbc1d4bd4"
OLD_RUNTIME="364bf4c80f5c2a69c50e33144d2493f58847f247bceacbc866cc7b43874cdc7c"
spec=spec_from_file_location("frozen_stage2",ROOT/"experiments/northstar-stage2/freeze.py")
baseline=module_from_spec(spec)
spec.loader.exec_module(baseline)
lf,digest,rel,git=baseline.lf,baseline.digest,baseline.rel,baseline.git
SCOPE={"src/northstar_agent_memory/"+p for p in (
    "analogy.py","comparison.py","connectors/codex_run.py","maintenance/extract.py",
    "product.py","reader_ui.py","sessions.py","ui/reader.css","ui/reader.html","ui/reader.js",
    "compression.py","fragments.py","discovery.py","ranking.py","trajectory.py")}


def read(name):
    return json.loads((HERE/name).read_text(encoding="utf8"))


def files():
    assert git("rev-parse","HEAD").strip()==BASE
    assert digest(lf(ROOT/OLD))==OLD_MANIFEST and read(ROOT/OLD)["runtime_sha256_lf"]==OLD_RUNTIME
    frozen=read(ROOT/OLD)["files"]
    saved=lf(HERE/"before.txt").decode("utf8").splitlines()
    assert len(saved)==len(frozen)+1 and set(saved)=={r["status"]+" "+p for p,r in frozen.items()}|{"?? "+OLD}
    changed={x[3:]:x[:2] for x in git("status","--porcelain=v1","-uall","-z").split("\0")
             if x and x[3:]!=PATH}
    assert all(changed[p]==r["status"] for p,r in frozen.items()) and changed[OLD]=="??"
    result={}
    for name,status in sorted(changed.items()):
        assert status in ("??"," M"),(name,status)
        data=lf(rel(name))
        data.decode("utf8")
        checksum=digest(data)
        if name==OLD or (name in frozen and checksum==frozen[name]["sha256_lf"]):
            category="preserved"
        elif name in ("README.md","ROADMAP.md"):
            prior,n=re.subn(rb"\n<!-- s22:start -->\n.*?<!-- s22:end -->\n",b"",data,flags=re.S)
            assert n==1 and digest(prior)==frozen[name]["sha256_lf"]
            category="appendix"
        elif name in SCOPE:
            category="runtime"
        else:
            assert name not in frozen and (name.startswith(("experiments/northstar-22/",
                     "tests/product/test_s22_")) or name=="research/northstar-22.md"),name
            assert Path(name).suffix in (".md",".py",".json",".jsonl",".txt"),name
            category="evaluation"
        if category!="preserved":
            assert not re.search(rb"(?i)(?:[A-Z]:[\\/]+Users[\\/]+|BEGIN[ ]PRIVATE KEY|sk-[a-zA-Z0-9]{24})",data),name
        result[name]=dict(status=status,origin=category,sha256_lf=checksum)
    assert {n for n,r in result.items() if r["origin"]=="runtime"}==SCOPE
    return result


def identity():
    return dict(head=BASE,base_overlay_sha256=OLD_ZIP,base_manifest_sha256_lf=OLD_MANIFEST,
                base_runtime=OLD_RUNTIME,runtime_sha256_lf=baseline.runtime(),
                locked_dependencies_sha256_lf=digest(lf(ROOT/"uv.lock")),files=files(),
                excludes=[PATH,".local/",".venv/",".git/"])


def verify(data):
    actual=identity()
    assert {k:data[k] for k in actual}==actual, "unexpected working tree, file or source change"
    sha=data["runtime_sha256_lf"]
    compatibility=read("compatibility-integrated.json")
    journey=read("journey/integrated.json")
    assert compatibility["passed"] and compatibility["edge"] and compatibility["stable_checkout"]
    assert all(step["passed"] for step in compatibility["steps"].values()) and len(compatibility["steps"])==9
    assert sum(compatibility["steps"]["regression"]["passed_by_module"].values())==95
    migrations=compatibility["steps"]["rollback"]["result"]["checks"]
    assert len(migrations)==29 and all(migrations.values())
    tests=lf(HERE/"regression.txt").decode("utf8").splitlines()
    assert re.fullmatch(r"3518 passed, 31 skipped in .+",tests[-1])
    assert compatibility["end"]["runtime_sha256_lf"]==sha
    assert journey["candidate"]==journey["end"] and journey["end"]["runtime_sha256_lf"]==sha
    assert not journey["live_calls"] and not journey["notices"] and journey["cleaned"] and "failure" not in journey
    assert all(read("boundaries-integrated.json").values()) and len(read("boundaries-integrated.json"))==21
    assert read("generation-counts.json")["attempted_upper_bound"]<=140
    assert not read("versions-integrated.json")["errors"] and len(read("versions-integrated.json")["controls"])==7
    feedback=read("dialogue/feedback-ui.json")
    assert feedback["candidate"]==journey["candidate"] and not feedback["errors"]
    assert feedback["script"]==digest(lf(HERE/"dialogue/feedback_ui.py"))
    before,after=(v["feedback"] for v in feedback["views"])
    assert before["最近结果"]==after["最近结果"] and before["本人发言"]==after["本人发言"]
    assert before["回看结果"]["text"]!=after["回看结果"]["text"]
    assert "本人更正 · 原发言来自助手" in after["回看结果"]["label"]
    assert all(read("dialogue/delivery-confirmed.json")["same_source_at_end"].values())
    assert len(read("dialogue/same-turn-confirmed.json")["cases"])==25
    assert all(row["ok"] for row in read("dialogue/same-turn-confirmed.json")["cases"])
    scoped=read("dialogue/same-turn-vault.json")
    assert scoped["encrypted"] and not scoped["failed"] and len(scoped["cases"])==25
    assert scoped["trajectory"]==read("dialogue/same-turn-confirmed.json")["trajectory"]
    assert all(row["all_rows"] and row["exact"] for row in scoped["cases"])
    assert read("journey/controls-integrated.json")["trajectory"]==digest(lf(ROOT/"src/northstar_agent_memory/trajectory.py"))
    controls=read("journey/controls-integrated.json")["controls"]
    assert len(controls)==16 and all(not v[-1] for v in controls.values())
    print("verified",sha,dict(Counter(r["origin"] for r in data["files"].values())))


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
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--freeze",action="store_true")
    parser.add_argument("--pack",type=Path)
    a=parser.parse_args()
    if a.freeze:
        data=identity()
        data["validation_environment"]=dict(python=sys.version,system=platform.system(),os=platform.version(),
                                           machine=platform.machine(),browser=read("versions-integrated.json")["browser"])
        verify(data)
        with MANIFEST.open("x",encoding="utf8",newline="\n") as out:
            json.dump(data,out,indent=2,ensure_ascii=False)
            out.write("\n")
    current=read("manifest.json")
    verify(current)
    if a.pack:
        pack(a.pack,current)
