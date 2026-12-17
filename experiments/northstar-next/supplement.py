"""Post-hoc diagnostics. All stimuli remain development data. No live model."""
import sys
from pathlib import Path
from contextlib import closing
from unittest.mock import patch
from types import SimpleNamespace
from collections import defaultdict
import argparse
import re
import sqlite3

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lab import temporary, project_at, ingest, stamp, call, write
from inference import HERE
from inference import read
from links import retrieve,tags_from
from direction import project
from northstar_agent_memory import forgetting, policy
from northstar_agent_memory.core.working import SQLiteWorkingStore


def expansion():
    tags = tags_from(HERE/"first")
    cards = read("baseline/links.json")["cards"]
    pools = {}
    for old,new in ((0,0),(1,0),(0,1),(1,1)):
        allowed = {k:v if ((k.startswith("s") and old) or (k.startswith("q") and new))
                   else dict(idea="",keys="") for k,v in tags.items()}
        pools[f"old{old}_new{new}"] = {q[0]:retrieve(q,cards,tags=allowed) for q in read("incoming.json")}
    return pools


def render():
    """Ablation at a fixed retrieved pool. Preserve the full list even when comparison declines."""
    selected = {r["id"]:r for r in read("first/link-views.json")["answer"]["rows"]}
    packets = read("baseline/packets.json")
    report = {}
    authors = {"adopted_assistant":"AI 建议，本人明确采纳","user_stated":"本人",
               "archived_user_turn":"本人原话，未分类"}
    for q,title,text in read("incoming.json"):
        items = packets[q]["views"]
        hit = selected[q]
        groups = defaultdict(list)
        raw = []
        for r in items:
            ref = f"〔{r['id']} · {r['date']} · v{r['version']} · {authors[r['author']]}〕"
            raw.append(r["text"] + ref)
            groups[r["topic"]].append(r["text"]+ref+" 自动提炼的适用条件待核实。"+r["limit"])
        topic = "\n".join(f"关于「{k}」，有这些记录。"+" ".join(v) for k,v in groups.items())
        case = ""
        shown = []
        for i,r in enumerate(items):
            if r["id"] == hit["source"] and hit["boundary"] and hit["why"]:
                case = "待核对 · "+hit["relation"]+"\n"+raw[i]+"\n"+hit["why"]+"\n"+hit["boundary"]
                shown.append(r["id"])
                break
        ids = [r["id"] for r in items]
        report[q] = {"new":title+" · "+text,"search":[ids,"\n".join(raw)],
                     "article":[ids,topic],"compare":[shown,case]}
    return report


def propose(view,request):
    # For short prompts the only available history is the displayed progress. No hidden full-history state.
    if "进度" in view:
        view = project([["u",view["目标"]],*view["进度"]])["session"]
    seen = view["最高已有证据和行号"]
    log = view["事件（行号、主题、状态、原话、回应）"]
    if not seen or view["用户限制"] or len(log)<3:
        return None
    recent = log[-3:]
    axis = recent[-1][1]
    if len({r[1] for r in recent})>1:
        return None
    # A repeated missing justification or explanation is a clue, never a count-only redirect.
    lost = all(re.search("下降|降到|更差|恶化",r[-1]) for r in recent[-2:])
    repeated = sum(bool(re.search("还缺|仍|还是|只有|没说明", r[-1])) for r in recent) >= 2
    basis = [[r[0],r[3],r[4]] for r in recent]
    if lost and recent[0][2]=="表现":
        return {"evidence":basis,"target":"对比","offer":"后两次结果连续下滑，要与上一次通过的版本对比吗？",
                "task":"对照第一版和最近版。请先指出一个改变的细节，再用同一个成功标准验证。"}
    if not repeated or recent[-1][2]=="表现":
        return None
    missing = next((k for k,v in seen.items() if v=="未知"),None)
    if not missing:
        return None
    return {"evidence":basis,"target":missing,
            "offer":f"最近几次集中在{axis}，还没有{missing}的记录。要用当前问题试一次{missing}吗？",
            "task":f"用一分钟回答。围绕「{request}」，请先给出一套{missing}方案，再指出一个能检验它的结果。"}


def dispatch(proposal,reply):
    return proposal["task"] if proposal and reply=="好，就按你说的做。" else None


def control():
    cases = read("baseline/focus.json")["cases"]
    for r in read("stress.json"):
        cases[r["label"]] = {"input":project([["u",r["goal"]],*r["turns"]]),"request":r["request"]}
    outputs = {}
    for m in ("brief","session"):
        decisions = {}
        for k,v in cases.items():
            choice = propose(v["input"][m],v["request"])
            decisions[k] = {"proposed":choice,"yes":dispatch(choice,"好，就按你说的做。"),
                            "no":dispatch(choice,"先不要，今天到此为止。")}
        outputs[m] = decisions
    return outputs


def evaluate(pools,documents,quick):
    # Only this reporting function reads target labels.
    gold = {k:set(ids) for k,_,ids,_,_ in read("links.gold.json")}
    stats = {}
    for m,choices in pools.items():
        stats[m] = {"hits":sum(bool(set(v)&gold[k]) for k,v in choices.items()),
                    "miss":[k for k,v in choices.items() if gold[k] and not set(v)&gold[k]],
                    "noise":sum(bool(v) and not gold[k] for k,v in choices.items())}
    for m in ("search","article","compare"):
        stats[m] = {"hits":sum(bool(set(row[m][0])&gold[k]) for k,row in documents.items()),
                    "candidates":sum(len(row[m][0]) for row in documents.values()),
                    "irrelevant":sum(len(set(v[m][0])-gold[k]) for k,v in documents.items()),
                    "chars":sum(len(v[m][1]) for v in documents.values())}
    fg = {k:targets for k,_,_,targets,_ in read("focus.gold.json")}
    for m,outputs in quick.items():
        picked = {k:v["proposed"]["target"] if v["proposed"] else "保持" for k,v in outputs.items()}
        stats[m] = {"target_match":[k for k,targets in fg.items() if picked[k] in targets],
                    "fp":[k for k,targets in fg.items() if not targets and picked[k]!="保持"],
                    "miss":[k for k,targets in fg.items() if targets and picked[k] not in targets],
                    "started":sum(bool(outputs[k]["yes"]) for k in fg),
                    "ignored_no":sum(bool(outputs[k]["no"]) for k in fg),
                    "stress_wrong":[r["label"] for r in read("stress.json") if picked[r["label"]]!=r["expected"]]}
    return stats


def working(tmp):
    root,p,_ = project_at(tmp/"working")
    a,b = "我的目标是核对蓝色相册。","我的目标是校对绿色目录。"
    ingest(root,p,[("a","",[(1,"user",a)]),("b","",[(2,"user",b)])])
    before = (root/"working.db").exists()
    with closing(SQLiteWorkingStore.open(root,is_user_turn=lambda mid: mid=="a-0")) as store:
        thread = store.open_thread("synthetic",scope=p,project=p,goal_text=a,goal_message_id="a-0")
        store.start_session("alpha",app="codex",project=p,thread_id=thread,started_at=stamp(1))
    focus = call(root,p,"focus","alpha",request="从哪里开始？",answer="先看材料。")
    forgetting.forget_source(root,p,"a")
    try:
        call(root,p,"source",source_id="a")
        denied = False
    except PermissionError:
        denied = True
    with closing(SQLiteWorkingStore.open(root)) as store:
        still_present = (store.get_thread(thread) or {}).get("goal_text")==a
    return {"created_by_ingest":before,"manual_goal":a,"main_focus":focus["state"]["goal"]["text"],
            "source_blocked_after_forget":denied,"working_literal_after_forget":still_present}


def attached(tmp):
    with closing(sqlite3.connect(tmp/"first.db")) as db:
        db.execute("ATTACH DATABASE ? AS second",(str(tmp/"second.db"),))
        for schema in ("main","second"):
            assert db.execute("PRAGMA "+schema+".journal_mode=DELETE").fetchone()[0]=="delete"
            db.execute("CREATE TABLE "+schema+".t(rev INTEGER)")
            db.execute("INSERT INTO "+schema+".t VALUES(1)")
        db.commit()
        def revisions():
            return list(db.execute("SELECT a.rev,b.rev FROM main.t a,second.t b").fetchone())
        db.execute("UPDATE main.t SET rev=2")
        db.rollback()
        after = revisions()
        with db:
            db.execute("UPDATE main.t SET rev=2")
            db.execute("UPDATE second.t SET rev=2")
        return {"rollback":after,"commit":revisions()}


def replay(tmp):
    result = {}
    for q in read("threads.json")[:2]:
        k = q["id"]
        saved = read("first/native-"+k+".json")["answer"]
        previous = read("baseline/focus.json")["cases"][k]["native"]
        root,p,_ = project_at(tmp/k)
        turns = q["turns"] + [["u",q["request"]],["a",q["answer"]]]
        ingest(root,p,[("main","",[(i,"user" if w=="u" else "assistant",t)
                                    for i,(w,t) in enumerate(turns)])])
        with policy.settings(root) as db:
            db.execute("INSERT OR REPLACE INTO preferences VALUES(?, 'model','openai')",(p,))
        class Port:
            def __init__(self,*a):
                pass
            def complete(self,request):
                import json
                actual = json.loads(request.messages[0]["content"])
                old = previous["body"]
                assert request.system==previous["system"] and request.schema==previous["schema"]
                assert actual["answer"]==old["answer"] and actual["request"]==old["request"]
                basis, = actual["evidence"]
                ref, = old["evidence"]
                assert {**basis,"id":ref["id"]}==ref and saved["evidence_id"]==ref["id"]
                return SimpleNamespace(parsed={**saved,"evidence_id":basis["id"]})
        with patch("northstar_agent_memory.focus.PlanPort",Port):
            out = call(root,p,"focus",request=q["request"],answer=q["answer"])["suggestion"]
        result[k] = {key:value for key,value in out.items() if key!="id"} if out else None
    return result


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--save",type=Path)
    args = parser.parse_args()
    pools,docs,quick = expansion(),render(),control()
    with temporary() as tmp:
        results = dict(stats=evaluate(pools,docs,quick),working=working(tmp),attached=attached(tmp),
                       model_replay=replay(tmp),retrieval=pools,surfaces=docs,steps=quick)
    if args.save:
        write(args.save,results)
    else:
        assert read("supplement.json")==results
    for k in ("stats","working","attached","model_replay"):
        print(k,results[k])
