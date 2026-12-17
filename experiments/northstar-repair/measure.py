"""Offline by default. --live consumes a finite number of existing ChatGPT subscription calls for synthetic data."""
import argparse
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import time
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from fixtures import *
from northstar_agent_memory.models.harness_codex import CodexExec
from northstar_agent_memory.models.port import ModelResult, Usage

SAVED=HERE/"receipts"
LIMIT=72  # separate 5-slot explicit practice repair, 3 reserved for host and native probe
_REAL = CodexExec.complete


def digest(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode()).hexdigest()


def dump(path,obj):
    path.parent.mkdir(exist_ok=True,parents=True)
    with path.open("x",encoding="utf-8",newline="\n") as out:
        json.dump(obj,out,ensure_ascii=False,indent=2)
        out.write("\n")


def recorded(port,request,live=False):
    model=port.config["models"]["openai"][request.role]
    req=dict(model=model,effort=request.effort,system=request.system,schema=request.schema,
             data=json.loads(request.messages[0]["content"]),purpose=request.purpose)
    sha=digest(req)
    path=SAVED/(sha+".json")
    if not path.exists():
        if not live:
            raise AssertionError("no matching frozen request: "+sha)
        # Atomic claim of a numbered slot and a per-input marker. Do not retry on failure.
        repair = request.system == progress._PRACTICE
        for i in (range(73,78) if repair else range(1,LIMIT+1)):
            slot=SAVED/f"{i:02d}.attempt"
            try:
                dump(slot,{"hash":sha,"purpose":request.purpose})
                break
            except FileExistsError:
                continue
        else:
            raise RuntimeError("evaluation allowance exhausted")
        dump(SAVED/(sha+".input"),req)
        try:
            started=time.monotonic()
            res=_REAL(port,request)
            dump(path,dict(input_hash=sha,model=model,effort=request.effort,answer=res.parsed,
                           usage=asdict(res.usage),seconds=round(time.monotonic()-started,3)))
        except Exception as exc:
            dump(SAVED/(sha+".failed"),{"error":type(exc).__name__})
            raise
    receipt=read(path)
    assert digest(read(SAVED/(sha+".input")))==sha==receipt["input_hash"]
    parsed=receipt["answer"]
    return ModelResult(text=json.dumps(parsed,ensure_ascii=False),parsed=parsed,usage=Usage(**receipt["usage"]),
                       cost_usd=0,latency_s=receipt["seconds"],family="openai",model=model,served_model=model,
                       stop_reason=None,request_id=None,from_record=True)


def stimuli(suite,tmp,ids=()):
    if suite in ("goal","practice"):
        for k,turns in goals().items():
            if ids and k not in ids:
                continue
            root,p,_=setup(tmp/k,[conversation(turns),conversation([["u","我的目标是安排周末的徒步路线。"]],"other")])
            def evidence():
                return sessions._messages(root,p,"r","main")[1]
            messages=evidence()
            check=lambda: evidence()==messages and policy.enabled(root,p,"read","r")
            yield k,root,p,(progress.packet if suite=="goal" else progress.practice_packet)(messages),check
        return
    root,p,_=setup(tmp/"kg",prefixless() if suite=="prefix" else group())
    def evidence():
        return comparison.evidence_pool(root,p,{},"owner")
    cards=evidence()
    assert len(cards)==(2 if suite=="prefix" else 16),len(cards)
    check=lambda: evidence()==cards and policy.enabled(root,p,"read","owner")
    asks=list(queries()) if suite!="prefix" else [("plain","给新同事第一天先讲全貌，还是先做小任务？",None),
                                                 ("rewrite",SPEC["pairs"][0][6],None)]
    for k,q,sid in asks:
        if ids and k not in ids:
            continue
        anchor=next((r for r in cards if r["source_id"]==sid),None)
        if anchor:
            q=anchor["text"]
        if suite in ("ideal","narrow"):
            if k not in ("k1","k2","k3","k4","k5","k6"):
                continue
            if suite=="ideal":
                # Privileged diagnostics only. Never passed to full-window retrieval.
                ids_given=read(HERE/"audit/s2-knowledge.json")["results"][k]["want"]
                rows=[r for r in cards if r["source_id"] in ids_given]
            else:
                rows=analogy.window(q,cards,anchor,2)
        else:
            rows=analogy.window(q,cards,anchor)
        packet=analogy.packet(q,rows,anchor)
        if suite=="ideal":
            # Frozen first diagnostic used the initial interpretation instructions.
            packet["system"]=read(SAVED/"61b69220f75ea339bbf73cf46e440450626105ef307e67656ec0cf7256e178b7.input")["system"]
        yield k,root,p,packet,check


def run(suite,live,ids):
    with tempfile.TemporaryDirectory(prefix="ns-measure-") as temp:
        for key,root,p,packet,guard in stimuli(suite,Path(temp),ids):
            log=[]
            def collect(port,req):
                r=recorded(port,req,live)
                log.append(dict(hash=digest(dict(model=r.model,effort=req.effort,system=req.system,schema=req.schema,
                                             data=json.loads(req.messages[0]["content"]),purpose=req.purpose)),
                                seconds=r.latency_s))
                return r
            with patch.object(CodexExec,"complete",collect):
                result=reasoning.interpret(root,p,"progress" if suite in ("goal","practice") else "compare",packet,guard)
            assert log and result is not None
            folder=HERE/"runs"/suite
            out=folder/(key+".json")
            if out.exists():
                assert read(out)==log[0]
            else:
                if not live:
                    raise RuntimeError("receipt index missing")
                dump(out,log[0])
            print(suite,key,result.get("show",result.get("decision")),result.get("target",""),log[0]["seconds"],flush=True)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite",choices=["ideal","narrow","full","prefix","goal","practice"])
    parser.add_argument("--live",action="store_true")
    parser.add_argument("--ids",nargs="+",default=[])
    a=parser.parse_args()
    run(a.suite,a.live,a.ids)
