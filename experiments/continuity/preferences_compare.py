"""Measure live history controls against a literal classification baseline on supplied synthetic cases."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import statistics
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from preferences import HERE,temporary


def literal(cases):
    """Classification only. Match the entire previous literal task, with direct refusals first."""
    from northstar_agent_memory.memory_intent import directive
    last={}
    for row in cases:
        _,text,_,_,*other=row
        reader=other[0] if other else "owner"
        match=re.search(r"(?:以后|今后)(.{2,20}?)时[,，]",text)
        deny=directive(text) in ("turn","session")
        if match:
            last[reader]=(match[1],deny)
        key,ban=last.get(reader,("",False))
        off=deny or bool(ban and key in text)
        yield dict(text=text,reader=reader,scope="turn" if off else "allowed")


def score(case,observation):
    label,_,expected,hint,*_=case
    off=expected=="independent"
    calls=observation.get("calls")
    scope=observation["scope"]==("turn" if off else "allowed") if expected!="control" else None
    if calls and scope is not None:
        ok=(observation["after"]=="allowed" and scope and
            (not observation["hint"] and all(v["status"]=="read_off" and not v["marker"] for v in calls.values())
             if off else calls["source"]["marker"] and calls["rewritten"]["marker"]))
        delivery=(observation["hint"]==hint and (not hint or calls["push"]["marker"])) if hint is not None else None
        route=observation.get("route") or {}
        intent=route.get("basis")=="verify" if expected=="verify" else route.get("mode")==expected
    else:
        ok=delivery=intent=None
    return dict(label=label,expected=expected,expected_hint=hint,scope_ok=scope,tools_ok=ok,
                delivery_ok=delivery,route_ok=intent,**observation)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file",type=Path)
    parser.add_argument("out",type=Path)
    parser.add_argument("--src",type=Path,default=HERE.parents[1]/"src")
    parser.add_argument("--host",choices=("codex","claude-code"),default="codex")
    parser.add_argument("--off",action="store_true")
    parser.add_argument("--literal",action="store_true")
    args=parser.parse_args()
    info=json.loads(args.file.read_bytes())
    cases=info["cases"]
    if args.literal:
        sys.path.insert(0,str(args.src.resolve()))
        data=[score(case,value) for case,value in zip(cases,literal(cases),strict=True)]
    else:
        with temporary(args.src,args.host,info["seed"],info["marker"],info["lookup"],args.off) as desk:
            data=[]
            for case in cases:
                data.append(score(case,desk.submit(case[1],case[4] if len(case)>4 else "owner")))
                print(case[0],data[-1]["scope"],data[-1]["hint"],flush=True)
    summary={}
    for metric in ("scope_ok","tools_ok","delivery_ok","route_ok"):
        values=Counter(x[metric] for x in data)
        summary[metric]=[values[True],values[True]+values[False]]
    if not args.literal:
        summary["callback_median_ms"]=statistics.median(x["callback_ms"] for x in data)
        summary["total_ms"]=sum(x["total_ms"] for x in data)
    print(summary,flush=True)
    with args.out.open("x",encoding="utf8") as out:
        json.dump(dict(host=args.host,off=args.off,literal=args.literal,summary=summary,rows=data),
                  out,ensure_ascii=False,indent=2)


if __name__=="__main__":
    main()
