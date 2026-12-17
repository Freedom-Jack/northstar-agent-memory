"""Paired dialogue and real encrypted sessions. Never contact an external provider."""
from pathlib import Path
import argparse
import hashlib
import json
import os
import re
import statistics
import sys
import tempfile
import time
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
assert __debug__
for k in list(os.environ):
    if k.startswith(("NORTHSTAR_", "OPENAI_", "ANTHROPIC_", "CODEX_")):
        os.environ.pop(k)
parser = argparse.ArgumentParser()
parser.add_argument("--repo",type=Path,default=HERE.parents[2])
parser.add_argument("--vault",action="store_true")
parser.add_argument("--simple",action="store_true")
parser.add_argument("--out",type=Path,required=True)
args = parser.parse_args()
repo = args.repo.resolve()
sys.path[:0] = [str(HERE), str(repo/"experiments/northstar-22/dialogue"), str(repo/"src")]
import cases
from study import goals, series, scenarios, direction_eval, size, rendered
from fixtures import setup, conversation, lab
from northstar_agent_memory import direction, trajectory, sessions, policy, product, reasoning
from northstar_agent_memory.core import vault

assert Path(trajectory.__file__).resolve().is_relative_to(repo/"src")
def packet_hash(value):
    return hashlib.sha256(json.dumps(value,ensure_ascii=False).encode()).hexdigest()

def identity():
    return {p.name:direction_eval.digest(p) for p in (repo/"src/northstar_agent_memory").glob("*.py")
            if p.stem in {"sessions","trajectory","progress","direction","compression","product","agenda"}}

def public():
    start = goals()["m2"]
    for k,group,intro,control,_ in json.loads((HERE/"public.json").read_text(encoding="utf8"))["cases"]:
        for n in [0,150]:
            yield k+("-L" if n else "-S"), [["u",intro or start[0][1]], *series(n),
                        *([["u",control]] if control else []), *start[1:]]
    for name in ["chars","rows"]:
        yield name,scenarios()[name]

# Baseline: pin opener, latest direct changes and declared attempts, then fill backward.
EXPLICIT = re.compile("目标|暂停|取消|恢复|继续|只|改|练|下一|考|放弃|停止|换|转|顺序|先|得分|完成")
def simple(rows):
    groups = {}
    for i,r in enumerate(rows):
        groups.setdefault(r["turn_id"],[]).append(i)
    selected = set()
    count = 1
    def priority(g):
        return (0 if 0 in g or len(rows)-1 in g else
                1 if any(rows[i]["speaker"]=="user" and EXPLICIT.search(rows[i]["text"]) for i in g)
                else 2,-g[0])
    for g in sorted(groups.values(), key=priority):
        cost = sum(len(rendered(i,rows[i]))+1 for i in g)
        if len(selected)+len(g) <= 256 and count+cost <= 16000:
            selected.update(g)
            count += cost
    return sorted(selected), count

def summary(report):
    state = report["state"]
    offer = report["suggestion"] or {}
    info = state.get("diagnostics",{})
    assert info.get("kept_rows",0)<=256 and info.get("kept_chars",0)<=16000
    evidence = {}
    for topic,item in state["coverage"].items():
        def refs(k):
            ev = item[k] or {}
            return [[r,ev[r]["message_id"],ev[r]["start"],ev[r]["end"],ev[r]["version"]]
                    for r in ("activity","result") if r in ev]
        if item["best"]:
            evidence[topic]=[refs("best"),refs("latest")]
    return dict(goal=(state["goal"] or {}).get("text"),status=state["status"],
                history=[r["status"] for r in state.get("history",[])],
                controls=[[r["kind"],r["message_id"],bool(r.get("ended_by"))] for r in state["constraints"]],
                current=state["current_topic"], coverage={k:v["stage"] for k,v in state["coverage"].items()},
                evidence=evidence, target=offer.get("target"), reason=offer.get("reason"), action=offer.get("action"),
                exercise=offer.get("exercise"), clarification=state.get("clarification"),
                kept=[info.get("kept_rows"),info.get("kept_chars")], timing=state.get("timing"),
                pressure=info.get("reason"), omitted_feedback=info.get("omitted_feedback",0))

def expected(key,r,status,target):
    step = r["target"]
    direction_ok = step==target
    result = "correct" if direction_ok else "miss" if not step else "wrong"
    if r["status"]=="unavailable":
        result = "expected_abstention" if status=="unavailable" else "unavailable"
    if key=="alternate" and not ("交给同事" in (r["goal"] or "")):
        result = "stale_goal"
    level = r["coverage"].get("采访")
    if key in ("tried","evidence") and level!=("本人练过" if key=="tried" else "有表现依据"):
        result = "lost_progress"
    if key in ("someone","demo","attribution") and level in ("本人练过","有表现依据"):
        result = "misattributed"
    return dict(direction=direction_ok, status=r["status"]==status, strict=result)

def testkey(key,mode,turns,status=None,target=None):
    base = direction_eval.messages(turns)
    rows=base
    pos=list(range(len(rows)))
    if mode!="ordinary":
        pos,cost = simple(base)
        rows=[base[i] for i in pos]
    detect = direction.report if mode=="simple" else trajectory.report
    t=time.perf_counter()
    report=detect(rows,requested=True)
    elapsed=(time.perf_counter()-t)*1000
    trace=summary(report)
    shadow=detect(rows,requested=False)
    if mode=="ordinary":
        assert summary(detect(rows,practice=True))==trace
        pos=[i-1 for i in report["state"]["diagnostics"]["positions"]]
        cost=trace["kept"][1]
    assert len(pos)<=256 and cost<=16000
    direction_eval.verify_refs(report,{base[i]["id"]:base[i] for i in pos})
    trace.update(shadow=(shadow["suggestion"] or {}).get("target"),ms=round(elapsed,3),
                 raw=[len(base),size(base)], selected=[i+1 for i in pos],
                 budget=[len(pos),cost],inputs=packet_hash(turns))
    if status is not None:
        trace["score"]=expected(key,trace,status,target)
        if key=="evidence":
            evidence=trace["evidence"].get("采访")
            which = [base[int(ev[0][1][1:])-1]["text"] for ev in evidence] if evidence else []
            trace["best_latest"] = which
            if len(which)!=2 or "九十" not in which[0] or "七十" not in which[1]:
                trace["score"]["strict"]="wrong_best"
    return trace

def offline():
    from collections import Counter
    outputs={}
    for method in (["simple","same_selection","ordinary"] if args.simple else ["ordinary"]):
        result=outputs[method]={"new":{},"counts":{},"public":{}}
        for mode in cases.SCOPES:
            group=result["new"][mode]={
                key:testkey(key,method,cases.variant(turns,mode),status,target)
                for key,turns,status,target in cases.CASES}
            result["counts"][mode]=dict(strict=dict(Counter(r["score"]["strict"] for r in group.values())),
                                         statuses=sum(r["score"]["status"] for r in group.values()),
                                         direction=sum(r["score"]["direction"] for r in group.values()),
                                         median_ms=statistics.median(r["ms"] for r in group.values()))
            print(method,mode,result["counts"][mode],flush=True)
        for key,turns in public():
            result["public"][key]=testkey(key,method,turns)
        result["excerpt"]=testkey("excerpt",method,cases.EXCERPT)
    return outputs

def encrypted(key,turns):
    process=product.after_capture
    def drain(root,p):
        for _ in range(40):
            batch=process(root,p)
            assert not batch["calls"] and not batch["errors"]
            if not batch["pending"]:
                return batch
        raise AssertionError("maintenance stalled")
    with tempfile.TemporaryDirectory(prefix="ns3b-dialogue-") as tmp:
        t=time.perf_counter()
        with patch.object(product,"after_capture",drain):
            records=[conversation(turns),conversation([["u","我的目标是练习速读。"]],"other")]
            root,p,_=setup(Path(tmp)/"data-home",records,plan=False)
        os.environ.pop("NORTHSTAR_REASONING",None)
        os.environ.update(NORTHSTAR_TRAJECTORY="1",NORTHSTAR_DISCOVERY="1")
        assert vault.verify(root) and not reasoning.allowed(root,p)
        result=dict(ingest_s=round(time.perf_counter()-t,3),input_hash=packet_hash(turns),n=len(turns))
        a=root,p,"r","main"
        current=sessions._messages(*a)[1]
        orig=lab.call(root,p,"source","r",source_id="main")["messages"]
        assert [[r["speaker"][0],r["text"]] for r in orig]==turns
        result["original_exact"]=True
        result["active_n"]=len(current)
        result["active_exact"]=[[r["speaker"][0],r["text"]] for r in current]==turns
        assert all(r["source_id"]=="main" for r in current)
        assert not sessions.review(*a,requested=False)["suggestion"]
        result["unsolicited_delivery"]=False
        result["shadow"]=(trajectory.report(current,requested=False)["suggestion"] or {}).get("target")
        for name,text in (("oral",cases.YES),("button","好"),("practice","先不要。")):
            t=time.perf_counter()
            report=sessions.review(*a,practice=name=="practice")
            elapsed=time.perf_counter()-t
            item=result[name]=summary(report)
            item["review_s"]=round(elapsed,4)
            offer=report["suggestion"]
            if not offer:
                continue
            assert "exercise" not in offer
            ticket=offer["id"]
            wrong=sessions.respond(root,p,"r","other",ticket,"好")["status"]
            reader=sessions.respond(root,p,"guest","main",ticket,"好")["status"]
            answer=sessions.respond(*a,ticket,text)
            replay=sessions.respond(*a,ticket,"好")["status"]
            assert wrong==reader==replay=="stopped"
            if name=="practice":
                assert answer["status"]=="stopped"
            item.update(answer=answer,cross_source=wrong,other_reader=reader,replay=replay)
        if key=="order" and result["button"]["target"]:
            def offer():
                return sessions.review(*a)["suggestion"]["id"]
            guards={}
            for reply in ("好，不过换个顺序。","她说好。","好，明天开始。","好？","我同意这个结论。","是的，但等一下。"):
                token=offer()
                guards[reply]=sessions.respond(*a,token,reply)
                assert sessions.respond(*a,token,"好")["status"]=="stopped"
            token=offer()
            with policy.settings(root) as db:
                db.execute("UPDATE direction_offer SET created=0")
            guards["expired"]=sessions.respond(*a,token,"好")
            token=offer()
            policy.select_sources(root,p,[],reader="r")
            policy.select_sources(root,p,None,reader="r")
            guards["regrant"]=sessions.respond(*a,token,"好")
            token=offer()
            row=next(r for r in product._records(root,[p],{},p,"r") if r["source_id"]=="main" and r["kind"]=="goal")
            change=dict(item_id=row["id"],expected_version=row["version"])
            lab.call(root,p,"correct","r",action="replace",text="我的目标是练习书法。暂停练习。",**change)
            guards["revised"]=sessions.respond(*a,token,"好")
            result["revision"]=summary(sessions.review(*a))
            assert all(v["status"]=="stopped" for v in guards.values())
            result["guards"]=guards
        return result

def run_vault():
    inputs={k:turns for k,turns in public() if not k.endswith("-S")}
    inputs["excerpt"]=cases.EXCERPT
    for key,turns,status,target in cases.CASES:
        if key in cases.CRYPT:
            inputs[key]=cases.variant(turns,"both" if key in ("order","evidence","tried","exclude") else "short")
    records={}
    with patch.object(reasoning,"interpret",side_effect=AssertionError("model call")):
        for key,turns in inputs.items():
            value=records[key]=encrypted(key,turns)
            oral=value["oral"]
            print(key,oral["status"],oral["target"],oral.get("answer",{}).get("status"),flush=True)
    return records

if __name__=="__main__":
    t=time.perf_counter()
    before=identity()
    output=run_vault() if args.vault else offline()
    record=dict(synthetic=True,encrypted=args.vault,model_calls=0,before=before,after=identity(),cases=output,
                inputs={p:direction_eval.digest(HERE/p) for p in ("protocol.md","cases.py","public.json","replay.py")},
                wall_s=round(time.perf_counter()-t,3))
    with args.out.open("x",encoding="utf8",newline="\n") as f:
        json.dump(record,f,ensure_ascii=False,indent=1)
        f.write("\n")
