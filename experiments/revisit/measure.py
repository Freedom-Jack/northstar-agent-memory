"""Offline comparison. Actual project-bound stdio MCP tools, no answering model."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import sample


def sha(b):
    return hashlib.sha256(b).hexdigest()


def runtime(package):
    base = package/"northstar_agent_memory"
    digest = hashlib.sha256()
    for p in sorted(p for p in base.rglob("*") if p.suffix in {".py",".sql",".html",".css",".js"}):
        digest.update(p.relative_to(base).as_posix().encode()+b"\0")
        digest.update(hashlib.sha256(p.read_bytes().replace(b"\r\n",b"\n")).digest())
    return digest.hexdigest()


def words(text):
    result = set(re.findall("[a-z0-9]+",text.casefold()))
    for chunk in re.findall("[一-鿿]+",text):
        result.update(chunk[i:i+2] for i in range(max(1,len(chunk)-1)))
    return result


def plain(story, query):
    utterances = list(dict.fromkeys(t for visit in story["visits"] for t in visit if isinstance(t,str)))
    hits = [(len(words(query)&words(t)),i,t) for i,t in enumerate(utterances)]
    return [t for count,_,t in sorted(hits,reverse=True) if count][:1]


def ask(package, root, pid, query):
    args = [sys.executable,"-B","-I","-X","utf8","-c",
            "import sys;sys.path.insert(0,sys.argv.pop(1));import northstar_agent_memory as ns;ns.main()",
            str(package),"connect","serve","--project",pid,"--session","next","--data",str(root)]
    calls = {"handoff":("handoff",{}),"overview":("overview",{}),
             **{m:("recall",dict(query=query,mode=m)) for m in ("pull","push","resume")},
             "compare":("compare",dict(query=query)),
             "skip":("recall",dict(query="这次从零重新想，别沿用旧安排。"+query,mode="resume"))}
    messages = [{"id":1,"method":"initialize","params":{"protocolVersion":"2025-11-25",
                 "clientInfo":{"name":"revisit","version":"1"},"capabilities":{}}},
                {"method":"notifications/initialized"}]
    for i,(name,params) in enumerate(calls.values(),2):
        messages.append(dict(id=i,method="tools/call",params=dict(name=name,arguments=params)))
    data = "".join(json.dumps(dict(jsonrpc="2.0",**msg),ensure_ascii=False)+"\n" for msg in messages)
    proc = subprocess.run(args,input=data,text=True,encoding="utf8",capture_output=True,timeout=150,check=True)
    replies = [json.loads(line) for line in proc.stdout.splitlines()]
    assert [r["id"] for r in replies]==list(range(1,len(calls)+2))
    result = {}
    for key,reply in zip(calls,replies[1:],strict=True):
        assert "error" not in reply and not reply["result"].get("isError"), reply
        result[key] = json.loads(reply["result"]["content"][0]["text"])
    return result


def score(case,raw,packet):
    state = packet["handoff"]["state"]
    rows = state.get("decision",[])+state.get("conclusion",[])
    active = case["active"]
    current = [row["text"] for row in rows]
    def has_first(items):
        return any(key in (items or [""])[0] for key in active) if active else None
    old = [k for k in ("handoff","pull","push","resume","compare")
           if any(phrase in str(packet[k]) for phrase in case["old"])]
    match = len(current)==len(active) and all(sum(key in text for text in current)==1 for key in active)
    match &= bool(state.get("needs_confirmation"))==case.get("pending",False)
    if case.get("withdrawn"):
        match &= bool(state.get("decision_change"))
    if case.get("reason"):
        match &= any(active[0] in r["text"] and case["reason"] in
                     (r["text"]+" "+(r.get("context_evidence") or {}).get("text","")) for r in rows)
    pull = packet["pull"]["items"]
    return dict(id=case["slug"],empty_first=has_first([]),plain_first=has_first(raw),
                pull_first=has_first([r["text"] for r in pull]),handoff=bool(match and "handoff" not in old),
                old_in=old,skip=not packet["skip"].get("items") and packet["skip"].get("status")=="read_off",
                plain=raw,first=[r["text"] for r in pull[:1]],decisions=current,
                pending=[r["text"] for r in state.get("needs_confirmation",[])],
                withdrawals=[r["text"] for r in state.get("decision_change",[])])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output",type=Path)
    parser.add_argument("--src",type=Path,default=HERE.parents[1]/"src")
    args = parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=False)
    package = args.src.resolve(strict=True)
    start = time.monotonic()
    version = runtime(package)
    corpus = {s["slug"]:s for s in sample.stories()}
    cases = json.loads((HERE/"development.json").read_bytes())
    inputs = {p.name:sha(p.read_bytes().replace(b"\r\n",b"\n")) for p in
              (HERE/"stories.json",HERE/"development.json",HERE/"PROTOCOL.md",Path(__file__),HERE/"sample.py")}
    scores = []
    with tempfile.TemporaryDirectory(prefix="northstar-comparison-") as directory:
        area = Path(directory).resolve()
        root = sample.setup(area,package)
        from northstar_agent_memory import product
        for case in cases:
            key = case["slug"]
            story = corpus.get(key) or dict(slug=key,medium="export",visits=case["visits"],
                                             order=case.get("order",range(len(case["visits"]))),title="")
            pid = sample.register(root,area/key)
            empty = product.tool_call(root,pid,"recall",dict(query=case["query"],mode="pull"))
            assert empty["items"]==[]
            raw = plain(story,case["query"])
            received = sample.capture(root,pid,area,story)
            packet = ask(package,root,pid,case["query"])
            scores.append(score(case,raw,packet))
            (args.output/(key+".json")).write_text(json.dumps(dict(empty=empty,received=received,**packet),
                                                        ensure_ascii=False,indent=2),encoding="utf8")
            print(key, scores[-1]["handoff"],scores[-1]["old_in"],flush=True)
    assert version==runtime(package), "source changed during comparison"
    totals = {k:[sum(r[k] is True for r in scores),sum(r[k] is not None for r in scores)]
              for k in ("empty_first","plain_first","pull_first","handoff","skip")}
    totals["old_visible"] = [sum(bool(r["old_in"]) for r in scores),sum(bool(c["old"]) for c in cases)]
    report = dict(runtime=version,inputs=inputs,elapsed=round(time.monotonic()-start,2),totals=totals,rows=scores)
    (args.output/"report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    print(totals,flush=True)


if __name__=="__main__":
    main()
