"""Compare the same local entries with unrelated titles, absent noise or known membership."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import sys
import tempfile
from time import monotonic

HERE = Path(__file__).resolve().parent
sys.path[:0]=[str(HERE),str(HERE.parent/"threads")]
from cases import TESTS,ASK,example
import feed


def clean_text(rows):
    return [r["text"] for r in rows if r.get("role") not in {"other","prior"} and not r.get("evidence_pending")]


def hits(texts,keywords):
    return [any(x in t for t in texts) for x in keywords]


def check(case,condition,area,src,root,out):
    from northstar_agent_memory import policy,product,workspace,outcomes
    from northstar_agent_memory.retrieval import tokens
    name,wanted,token,_=case
    samples,noise,needed=example(case,condition)
    pid=feed.sample.register(root,area/(condition+'-'+name))
    captures=feed.add(root,pid,area,samples)
    bad={captures[i]['source_id'] for i in noise}
    policy.set_control(root,pid,"read",False,session="closed")
    off=product.tool_call(root,pid,"recall",dict(mode="pull",query=ASK),session="closed")
    received=feed.call(src,root,pid,dict(pull=("recall",dict(query=ASK,mode="pull")),
                        work=("workspace",dict(query=ASK)),handoff=("handoff",dict(query=ASK))))
    # Evaluate the evidence stage independently of the automatic grouping.
    rows=[r for g in workspace._read(root,pid,{},"fresh").values() for r in g["rows"]]
    oracle=[dict(r) for r in rows if r["source_id"] not in bad and r["role"]!="other"]
    oracle.sort(key=lambda r:r.get("occurred_at") or r["recorded_at"])
    expected=outcomes.assess(oracle)
    answer=received["pull"]
    detail=answer["workspace"].get("detail") or {}
    evidence=detail.get("rows",[])
    related=[r for r in evidence if r.get("role") not in {"prior","other"} and not r.get("evidence_pending")]
    texts=clean_text(related)
    raw=[t for visit in samples for t in visit["turns"] if isinstance(t,str)]
    order=sorted(reversed(raw),key=lambda t:len(tokens(t)&tokens(ASK)),reverse=True)
    raw=[t for t in order if tokens(t)&tokens(ASK)][:6]
    used=[r["text"] for r in related if r["source_id"] in bad]
    status=detail.get("assessment")
    observed=[r.get("observation") for r in related if token in r["text"]]
    snippets=hits(texts,needed)
    distinct={"help":"assisted","untried":"untried","parts":"implementation","failed":"failed","done":"completed"}
    row=dict(name=name,condition=condition,wanted=wanted,status=status,headline=detail.get("headline"),
             gaps=detail.get("gaps"),observed=observed,
             correct=status==wanted and all(snippets) and not used,
             distinct=distinct[name] in observed if name in distinct else None,
             noise=used,found=snippets,raw=all(hits(raw,needed)),pull6=all(hits(clean_text(answer["items"][:6]),needed)),
             off=off.get("status")=="read_off" and not off.get("items"),oracle=expected[0],oracle_correct=expected[0]==wanted,
             same=all(received[k].get("workspace",received[k]).get("detail")==answer["workspace"].get("detail")
                      for k in ("work","handoff")))
    path=out/(condition+"-"+name+".json")
    path.write_text(json.dumps(dict(summary=row,baseline=raw,off=off,received=received,
                    given=oracle,original_rows=rows),ensure_ascii=False),encoding="utf8")
    print(condition,name,status,expected[0],snippets,row["correct"],row["distinct"],flush=True)
    return row


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    parser.add_argument("--src",type=Path,default=HERE.parents[1]/"src")
    parser.add_argument("--condition",nargs="+",default=["natural","clean","random","same","blank","long"])
    parser.add_argument("--case",nargs="+")
    args=parser.parse_args()
    args.output.mkdir(exist_ok=False,parents=True)
    src=args.src.resolve(strict=True)
    runtime=runpy.run_path(str(HERE.parent/"revisit"/"measure.py"))["runtime"]
    version=runtime(src)
    start=monotonic()
    with tempfile.TemporaryDirectory(prefix="ns-intent-")as temp:
        area=Path(temp)
        root=feed.setup(area,src)
        os.environ.pop("NORTHSTAR_WORKSPACE",None)
        rows=[]
        for condition in args.condition:
            for case in TESTS:
                if args.case and case[0] not in args.case:
                    continue
                if condition in ("same","blank") and case[0] not in ("done","failed","dark-done"):
                    continue
                if condition=="long" and case[0]!="done":
                    continue
                rows.append(check(case,condition,area,src,root,args.output))
    assert runtime(src)==version
    totals={}
    for condition in args.condition:
        group=[r for r in rows if r["condition"]==condition]
        totals[condition]={k:[sum(bool(r[k]) for r in group),sum(r[k] is not None for r in group)]
            for k in ("off","raw","pull6","correct","distinct","oracle_correct","same")}
        totals[condition]["noise"]=[sum(bool(r["noise"])for r in group),len(group)]
    inputs={p.name:hashlib.sha256(p.read_bytes().replace(b"\r\n",b"\n")).hexdigest()
            for p in [HERE/"PROTOCOL.md",HERE/"demo.json",HERE/"cases.py",Path(__file__),HERE.parent/"threads"/"feed.py"]}
    report=dict(runtime=version,inputs=inputs,totals=totals,rows=rows,elapsed=round(monotonic()-start,2))
    (args.output/"report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    print(totals)


if __name__=="__main__":
    main()
