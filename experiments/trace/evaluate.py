"""Compare frozen ordinary tool deliveries on synthetic speech, never on a personal library.

Run with --baseline <04/src> --candidate <preblind/src> --out <new directory>.
Each worker imports only speech and titles, never scoring labels. Each query
uses a fresh MCP process. Pull defaults, scoped exclusion, the workspace switch,
plain retrieval and opt-in assistant access are distinct reads.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
from time import perf_counter

HERE=Path(__file__).resolve().parent
CASES=HERE/"cases.json"


def save(file,data):
    with file.open("x",encoding="utf-8") as f:
        json.dump(data,f,ensure_ascii=False,indent=2)


def manifest(src):
    return {p.relative_to(src).as_posix():sha256(p.read_bytes()).hexdigest()
            for p in sorted(src.rglob("*")) if p.is_file() and "__pycache__" not in p.parts}


def excerpts(data):
    """Keep item order, then additional visible excerpts in workspace detail/trace.

    Exclude technical metadata, non-selected alternatives, and loose associations.
    No guessing at a source based on matching the text alone.
    """
    for r in data.get("items",[]):
        yield "items",r
    w=data.get("workspace") or {}
    for r in (w.get("detail") or {}).get("rows",[]):
        yield "detail",r
    trace=w.get("trace") or {}
    for p in trace.get("points",[]):
        yield "points",p["goal"]
        for r in p["observations"]:
            yield "points",r
    for r in trace.get("timeline",[]):
        yield "timeline",r


def run(area,src,visits,question,default_only=False):
    sys.path.insert(0,str(HERE))
    from fixture import setup,project
    start=perf_counter()
    root,pid,_,sids=setup(area,src,visits)
    from northstar_agent_memory import policy
    data=dict(sources=sids,import_ms=round(1000*(perf_counter()-start),2),arms={})
    def pull(name,**kwargs):
        args=dict(query=question,mode="pull",**kwargs)
        t=perf_counter()
        result=project.feed.call(src,root,pid,{"pull":("recall",args)})["pull"]
        data["arms"][name]=dict(ms=round(1000*(perf_counter()-t),2),result=result,
            arguments=args,workspace=os.environ["NORTHSTAR_WORKSPACE"])
    pull("default")
    if not default_only:
        os.environ["NORTHSTAR_WORKSPACE"]="0"
        pull("workspace_off")
        os.environ["NORTHSTAR_WORKSPACE"]="1"
        pull("plain",plain=True)
        pull("with_assistant",include_assistant=True)
    refs=dict.fromkeys((r["source_id"],r["message_id"]) for arm in data["arms"].values()
                       for _,r in excerpts(arm["result"]) if r.get("source_id") and r.get("message_id"))
    calls={i:("source",dict(source_id=s,message_id=m)) for i,(s,m) in enumerate(refs)}
    t=perf_counter()
    data["opened"]=list(project.feed.call(src,root,pid,calls).values()) if calls else []
    data["open_ms"]=round(1000*(perf_counter()-t),2)
    if not default_only:
        policy.select_sources(root,pid,[],reader="fresh")
        pull("sources_off")
    return data


def capture(src,dest,case,default_only):
    payload={k:case[k] for k in ("visits","question")}
    cmd=[sys.executable,"-B","-I","-X","utf8",str(Path(__file__).resolve()),
         "--worker",str(src),"--out",str(dest)]
    if default_only:
        cmd.append("--default-only")
    subprocess.run(cmd,input=json.dumps(payload),text=True,encoding="utf8",check=True,timeout=480)
    print(dest.name,flush=True)



def locate(case):
    ids={(n,speaker,text):f"{n+1}/{j+1}/{speaker}"
         for n,v in enumerate(case["visits"]) for j,pair in enumerate(v["turns"])
         for speaker,text in zip(("user","assistant"),pair,strict=True)}
    def owners(fragment):
        matches=[loc for (_,_,text),loc in ids.items() if fragment in text]
        assert len(matches)==1
        return matches[0]
    return ids,{f:owners(f) for key in ("must","avoid") for f in case[key]}


def measure(case,data):
    ids,owners=locate(case)
    sources={sid:i for i,sid in enumerate(data["sources"])}
    opened={(doc["source_id"],m["id"]):ids[sources[doc["source_id"]],m["speaker"],m["text"]]
            for doc in data["opened"] for m in doc["messages"]}
    must=set(owners[f] for f in case["must"])
    avoid=set(owners[f] for f in case["avoid"])
    out={}
    for name,arm in data["arms"].items():
        result=arm["result"]
        body=json.dumps(result,ensure_ascii=False)
        workspace=result.get("workspace") or {}
        detail=workspace.get("detail") or {}
        trace=workspace.get("trace") or {}
        spans=[]
        for where,row in excerpts(result):
            ref=(row.get("source_id"),row.get("message_id"))
            source=opened.get(ref)
            spans.append(dict(part=where,origin=source,text=row.get("text",""),
                              role=row.get("role"),actor=row.get("actor") or row.get("attribution"),
                              historical=row.get("historical",False)))
        # Do not use a newly opened quote to inflate directly delivered text.
        ordered=list(dict.fromkeys(s["origin"] for s in spans if s["origin"]))
        first=ordered[:6]
        def direct(f):
            return any(s["origin"]==owners[f] and f in s["text"] for s in spans)
        hits=[f for f in case["must"] if direct(f) and owners[f] in first]
        out[name]=dict(
            ms=arm["ms"],json_bytes=len(body.encode("utf8")),mode=trace.get("mode") or workspace.get("status"),
            assessment=detail.get("assessment"),headline=trace.get("headline") or detail.get("headline"),
            first=first,opened=len(first),refs=len(must.intersection(first)),all_refs=must.issubset(first),
            fragments=len(hits),all_fragments=len(hits)==len(case["must"]),
            missing=[f for f in case["must"] if f not in hits],
            missing_refs=sorted(must.difference(first)),unverified=sum(s["origin"] is None for s in spans),
            distractor_refs=sorted(avoid.intersection(first)),
            distractor_spans=[f for f in case["avoid"] if direct(f)],
            anywhere_avoid=[f for f in case["avoid"] if f in body],
            anywhere_must=[f for f in case["must"] if f in body],
            spans=spans)
    return dict(name=case["name"],required=len(must),required_spans=len(case["must"]),
                owners=owners,import_ms=data["import_ms"],open_ms=data["open_ms"],arms=out)


def score(output,cases):
    versions=json.loads((output/"versions.json").read_bytes())
    assert versions["cases_sha256"]==sha256(CASES.read_bytes()).hexdigest()
    scored={tree:[measure(c,json.loads((output/f"{tree}-{c['name']}.json").read_bytes())) for c in cases]
            for tree in versions["trees"]}
    totals={}
    for tree,rows in scored.items():
        totals[tree]=dict()
        for arm in rows[0]["arms"]:
            x=[r["arms"][arm] for r in rows]
            m={k:sum(r[k] for r in x) for k in
               ("opened","refs","all_refs","fragments","all_fragments","unverified")}
            for k in ("distractor_refs","distractor_spans","anywhere_avoid","anywhere_must"):
                m[k]=sum(len(r[k]) for r in x)
            m.update(cases=len(rows),possible_refs=sum(r["required"] for r in rows),
                     possible_fragments=sum(r["required_spans"] for r in rows),
                     median_ms=round(statistics.median(r["ms"] for r in x),1),
                     median_json_bytes=round(statistics.median(r["json_bytes"] for r in x)))
            totals[tree][arm]=m
            print(tree,arm,m["refs"],m["fragments"],m["all_refs"],m["distractor_refs"],m["median_ms"])
    save(output/"scores.json",dict(totals=totals,cases=scored))


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out",type=Path,required=True)
    cli.add_argument("--worker",type=Path,help=argparse.SUPPRESS)
    cli.add_argument("--baseline",type=Path)
    cli.add_argument("--candidate",type=Path)
    cli.add_argument("--jobs",type=int,default=2)
    cli.add_argument("--score",action="store_true")
    cli.add_argument("--default-only",action="store_true",help="Recheck the candidate and source links only.")
    opts=cli.parse_args()
    output=opts.out.resolve()
    if opts.worker:
        with tempfile.TemporaryDirectory(prefix="northstar-trace-") as tmp:
            save(output,run(Path(tmp).resolve(),opts.worker.resolve(),default_only=opts.default_only,
                            **json.load(sys.stdin)))
        return
    cases=json.loads(CASES.read_bytes())
    if not opts.score:
        if not opts.candidate or not opts.baseline and not opts.default_only:
            cli.error("provide --baseline and --candidate")
        trees=dict(candidate=opts.candidate.resolve())
        if not opts.default_only:
            trees={"baseline":opts.baseline.resolve(),**trees}
        output.mkdir(parents=True,exist_ok=False)
        versions={key:manifest(src) for key,src in trees.items()}
        save(output/"versions.json",dict(cases_sha256=sha256(CASES.read_bytes()).hexdigest(),
                                        jobs=opts.jobs,trees=versions))
        with ThreadPoolExecutor(max_workers=opts.jobs) as pool:
            jobs=[pool.submit(capture,src,output/f"{name}-{case['name']}.json",case,opts.default_only)
                  for case in cases for name,src in trees.items()]
            for job in jobs:
                job.result()
        assert all(manifest(src)==versions[name] for name,src in trees.items())
    score(output,cases)


if __name__=="__main__":
    main()
