"""Verify the current source, the frozen observations and (optionally) a fresh synthetic run."""
from collections import Counter
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import freeze
from freeze import ROOT, digest, read


def rows(path):
    return [json.loads(x) for x in path.read_text(encoding="utf8").splitlines()]


def state(path):
    before=rows(HERE/"before.jsonl")
    current=rows(path)
    assert len(before)==len(current)==22
    def inputs(record):
        return [(r["text"],r["origin"],r["id"],r["occurred_at"],r["speaker"]) for r in record["originals"]]
    for old,r in zip(before,current,strict=True):
        assert inputs(old)==inputs(r)
        for key in ("group","question","expected","flags","baselines"):
            assert old[key]==r[key]
        raw = {m["id"]:m for m in r["originals"]}
        assert r["score"]=="correct" and not any(r["stale"].values())
        for key in ("handoff","map","resume"):
            assert sorted(v["text"] for v in r["paths"][key])==r["expected"], r["question"]
        if "uncertain" in r["flags"]:
            assert r["conflict"]
        for v in [*r["history"],*r["paths"]["handoff"],*r["changes"]]:
            source = raw[v["message_id"]]
            assert v["text"] in source["text"] and v["speaker"]==source["speaker"]
            if witness:=v.get("change_evidence"):
                assert raw[witness["message_id"]]["speaker"]=="user"
            if v["attribution"]=="adopted_assistant":
                assert witness and v["speaker"]=="assistant"
        if "late" in r["flags"]:
            assert not r["prior"]
        # An as-of query before a later source was written must not lose its basis.
        if any(r["stale"].values()):
            raise AssertionError("stale selection")
        if any(old["stale"].values()) and "thread" not in r["flags"] and "late" not in r["flags"]:
            assert r["originals"][0]["text"] in [v["text"] for v in r["prior"]]
    for group in ("public","new"):
        selected = [r for r in current if r["group"]==group]
        simple = {key:sum(sorted(r["baselines"][key])==r["expected"] for r in selected)
                  for key in selected[0]["baselines"]}
        print(group,len(selected),simple,"2.2",Counter(r["score"] for r in before if r["group"]==group),
              "3B",Counter(r["score"] for r in selected))


def negative():
    with tempfile.TemporaryDirectory(prefix="synthetic-malformed-") as t:
        base=Path(t)
        z=base/"probe.zip"
        dest=base/"dest"
        bad=("nohash","wrong-base","wrong-member","extra","duplicate","../outside","C:/file",
             "/abs",".git/config","a//b","a/./b","a. ","a:stream","a\\b","NUL.txt","a/../b")
        for key in bad:
            members=[key] if key not in bad[:5] else ["a"]
            if key=="duplicate":
                members.append("A")
            data=dict(base=freeze.BASE if key!="wrong-base" else "0"*40,
                      base_runtime=freeze.OLD,files={k:dict(bytes=1,sha256=digest(b"1")) for k in members})
            with zipfile.ZipFile(z,"w") as archive:
                archive.writestr(freeze.INDEX,json.dumps(data))
                for name in members:
                    archive.writestr(name,b"2" if key=="wrong-member" else b"1")
                if key=="extra":
                    archive.writestr("extra",b"2")
            sha=digest(z.read_bytes())
            try:
                freeze.restore(z,"0"*64 if key=="nohash" else sha,dest)
            except ValueError:
                assert not dest.exists()
            else:
                raise AssertionError(key)
        dest.mkdir()
        (dest/"marker").write_bytes(b"keep")
        try:
            freeze.restore(z,sha,dest)
        except FileExistsError:
            assert (dest/"marker").read_bytes()==b"keep"
        else:
            raise AssertionError("existing path")
        print("refused restores",len(bad)+1)


def exercise(script,*args):
    subprocess.run([sys.executable,"-B","-I","-X","utf8",script,*args],cwd=ROOT,check=True)


def controls(where):
    boundary=read(where/"boundaries.json")
    assert len(boundary)==21 and all(boundary.values())
    reopen=read(where/"restart.json")
    assert reopen["stale_quarantined"] and reopen["cleaned"] and reopen["encrypted"]
    assert reopen["active"]==reopen["restart"]==reopen["fresh_copy"]==reopen["regranted"]
    for kind in ("active","denied","forgotten"):
        assert all(not r["old"] for r in reopen[kind].values())
        assert reopen[kind]["handoff"]["retained"]
    print("21 boundaries plus cross-process reopen and rebuild")


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    p=argparse.ArgumentParser()
    p.add_argument("--fresh",type=Path,help="new folder for encrypted checks, no model")
    p.add_argument("--screens",type=Path)
    p.add_argument("--preflight",action="store_true",help="development check before packaging only")
    args=p.parse_args()
    assert Path.cwd().resolve()==ROOT
    for key in list(os.environ):
        if key.startswith(("NORTHSTAR_","ANTHROPIC_","OPENAI_","CODEX_")):
            os.environ.pop(key)
    os.environ.update(HF_HUB_OFFLINE="1",UV_OFFLINE="1")
    screens = args.screens or (ROOT/"screens" if (ROOT/"screens").exists() else ROOT/".local/threeb/transport")
    if not args.preflight:
        freeze.verify(read(freeze.MANIFEST),screens)
    negative()
    state(HERE/"confirmed.jsonl")
    controls(HERE)
    migration=read(HERE/"rollback.json")
    assert migration["passed"] and all(migration["checks"].values()) and len(migration["checks"])==29
    print("migration and rollback",len(migration["checks"]),"checks")
    exercise(HERE/"learning/raw.py")
    exercise(HERE/"learning/verify.py")
    exercise(HERE/"dialogue/verify.py")
    exercise(HERE/"transport/verify.py","--screens",screens)
    exercise(HERE/"transport/structure.py")
    if args.fresh:
        folder=args.fresh.resolve()
        folder.mkdir()
        exercise(HERE/"restart.py",folder/"restart.json")
        exercise(HERE.parent/"northstar-repair/boundaries.py","--out",folder/"boundaries.json")
        controls(folder)
        exercise(HERE/"state.py",folder/"confirmed.jsonl")
        state(folder/"confirmed.jsonl")
        exercise(HERE.parent/"northstar-22/trial.py","--check")
        exercise(HERE/"learning/measure.py","--out",folder/"study.json")
        exercise(HERE/"learning/verify.py","--fresh",folder/"study.json")
        for name in ("pipeline","progress"):
            exercise(HERE/f"transport/{name}.py","--out",folder/f"{name}.json")
        exercise(HERE/"transport/verify.py","--screens",screens,
                 "--replay",folder/"pipeline.json","--replay-progress",folder/"progress.json")
    print("verified",freeze.runtime(),"No external model requests.")
