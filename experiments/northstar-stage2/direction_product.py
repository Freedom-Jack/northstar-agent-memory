"""Explicit local review and one-shot response through the product's real stores and gates."""
import argparse
import json
import os
from pathlib import Path
import statistics
import sys
import time

HERE = Path(__file__).resolve().parent
OLD = HERE.parent / "northstar-next"
sys.path.insert(0, str(OLD))
from lab import call, ingest, project_at, temporary, write
from northstar_agent_memory import sessions


def replay(folder, case, times):
    root, project, _ = project_at(folder)
    prior = case["turns"] + [["u", case["request"]], ["a", case["answer"]]]
    def source(name, start, turns):
        return name, "", [(start+n, "user" if role == "u" else "assistant", text)
                          for n,(role,text) in enumerate(turns)]
    data = [source("main", 0, prior)]
    if case["other"]:
        data.append(source("other", 70, case["other"]))
    ingest(root, project, data)
    reader = "same-reader"
    common = root, project, reader
    selected = *common, "main"
    observed = call(root,project,"source",reader,source_id="main")["messages"]
    assert [[row["speaker"][0],row["text"]] for row in observed] == prior
    assert not sessions.review(*selected, requested=False)["suggestion"]
    before = time.perf_counter()
    output = sessions.review(*selected)
    times.append((time.perf_counter()-before)*1000)
    state, step = output["state"], output["suggestion"]
    goal = state["goal"] or {}
    result = {"goal":goal.get("text",""), "status":state["status"], "stage":state["current_stage"],
              "target":step["target"] if step else "", "reason":step["reason"] if step else ""}
    if case["other"]:
        parallel = sessions.review(*common,"other")
        result["parallel_goal"] = (parallel["state"]["goal"] or {}).get("text","")
        result["separated"] = result["parallel_goal"] == case["other"][0][1] and "other" not in json.dumps(output)
        if step:
            other = sessions.respond(*common,"other",step["id"],"好")
            result["cross_attempt_stopped"] = other["status"] == "stopped" and not other["exercise"]
    if step:
        assert "exercise" not in step and step["source_id"] == "main"
        accepted = sessions.respond(*selected, step["id"], "行，开始吧。")
        result["exercise"] = accepted["exercise"]
        result["consumed"] = sessions.respond(*selected,step["id"],"好")["status"] == "stopped"
        new = sessions.review(*selected)["suggestion"]
        declined = sessions.respond(*selected,new["id"],"算了，先不要。")
        result["declined"] = declined["status"] == "stopped" and not declined["exercise"]
        result["refusal_final"] = sessions.respond(*selected,new["id"],"好")["status"] == "stopped"
    return result


def evaluate(cases):
    gold = {k:(goal,stage,targets) for k,goal,stage,targets,_ in json.loads((OLD/"focus.gold.json").read_text(encoding="utf-8"))}
    stages = {"本人练过":"练过", "有表现依据":"表现", "讨论过":"讨论", "未见证据":"未知"}
    positive = [k for k,v in gold.items() if v[2]]
    offered = [k for k,v in cases.items() if v["target"]]
    return dict(
        count=len(cases),
        wrong_goal=[k for k,v in cases.items() if v["goal"] != gold[k][0]],
        wrong_stage=[k for k,v in cases.items() if stages[v["stage"]] != gold[k][1]],
        explicit_offers=offered,
        explicit_miss=[k for k in positive if not any(t in cases[k]["target"] for t in gold[k][2])],
        did_not_start=[k for k in offered if not cases[k]["exercise"]],
        failed_stop=[k for k in offered if not all(cases[k][flag] for flag in ("consumed","declined","refusal_final"))],
        crossed=[k for k,v in cases.items() if not v.get("separated",True) or not v.get("cross_attempt_stopped",True)],
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions must be enabled")
    parser = argparse.ArgumentParser()
    parser.add_argument("--save", type=Path)
    parser.add_argument("--check", type=Path)
    args = parser.parse_args()
    os.environ["NORTHSTAR_DIRECTION"] = "1"
    times = []
    with temporary() as tmp:
        cases = {row["id"]:replay(tmp/row["id"],row,times)
                 for row in json.loads((OLD/"threads.json").read_text(encoding="utf-8"))}
    result = {"median_review_ms":round(statistics.median(times), 2), "summary":evaluate(cases), "cases":cases}
    if args.save:
        write(args.save,result)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    if args.check:
        old = json.loads(args.check.read_text(encoding="utf-8"))
        for item in (old,result):
            del item["median_review_ms"]
        assert old == result, "product direction replay changed"
