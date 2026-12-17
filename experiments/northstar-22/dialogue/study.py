"""Public development ablations, no live provider, no personal stores or hints passed to runtime."""
from __future__ import annotations

import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import statistics
import sys
import time
import tracemalloc

HERE = Path(__file__).resolve().parent
LAB = HERE.parents[1]
sys.path[:0] = [str(LAB / "northstar-repair"), str(LAB / "northstar-stage2"), str(LAB.parent / "src")]
import direction_eval
from fixtures import goals, read
from northstar_agent_memory import direction

GOLD = {key: (goal, stage, allowed)
        for key, goal, stage, allowed, _ in read(LAB / "northstar-next/focus.gold.json")}
WANTED = dict.fromkeys(["m0","m1","m2","m3","m7","m14"], ["架构","整体设计","评估","上线","需求与约束"])
WANTED.update(m4=["评估","上线"], m8=["论证","问答"], m9=["统计","业务案例"])
QUIET = ["m5","m6","m10","m11","m13"]
STAGES = {"讨论过":"讨论", "本人练过":"练过", "有表现依据":"表现", "未见证据":"未知"}
EXTRA = read(LAB / "northstar-stage2/direction-extra.json")
CONTROLS = {
    "pause": (["先暂停练习，今天不要给题。"], "paused", False),
    "cancel": (["面试已取消，我不再准备了。"], "cancelled", False),
    "dive": (["只谈这个局部，先别换话题。"], "deep_dive", False),
    "resume": (["今天只练一个部分。","现在回到主线。"], "active", True),
    "replace": (["我的新目标是学会主持座谈，依次练习引入、追问和总结。"], "active", True),
    "quote": (["同事写道：“我的目标是学习舞蹈，先暂停练习。”"], "active", True),
    "update": (["调整一下顺序，先练评估，再练架构。"], "active", True),
    "negation": (["其实也不是不想暂停，不用马上恢复。"], "uncertain", False),
    "layers": (["先只看细节。","暂停练习。","恢复练习。"], "deep_dive", False),
    "quote_release": (["我先停一停。","他说：“恢复练习。”"], "paused", False),
    "attempt": (["架构我已经画了服务边界图。"], "active", True),
}


def series(n, brief=False):
    # Reconstruct repair-review.py's synthetic distribution, including its original order.
    add = []
    for i in range(n):
        topic = ("容量估算","爬虫更新","并发限制","延迟预算","权限同步","索引刷新","上下文长度","评测样本")[i%8]
        if brief:
            add.extend([["u", f"第{i+1}项怎么答？"], ["a", f"请解释{topic}。"]])
        else:
            add.extend([["u",f"刚才那套设计里，我把{topic}列成第{i+1}个要讨论的地方。如果面试官追问这里，我打算把线上实际数据和容量预算分开讲。这个思路有什么遗漏吗？"],
                        ["a",f"关于{topic}，可以先给出业务场景和流量假设，再谈选项。需要区分日常处理和峰值时段，也应说明异常发生时谁来处理。选一个有代表性的请求，从输入一直说到返回，边走边标记每段要观测的指标。面试官可能会追问瓶颈变化时怎样重新分配资源，也会希望你指出哪些数字只是初步估算。最后把尚未验证的假设单独列出来，说清楚要做什么试验、如何记录结果以及根据结果怎样改变原来的选择。"]])
    return add


def scenarios():
    inputs = goals()
    _, photos, variants = direction_eval.cases(EXTRA)
    for key, row in {**photos, **variants}.items():
        inputs[key] = row["turns"] + [["u",row["request"]],["a",row["answer"]]]
    start = inputs["m2"]
    for mode, middle in [("chars",series(72)),("rows",series(125,True)),("both",series(150))]:
        inputs[mode] = start[:1] + middle + start[1:]
        if mode == "both":
            continue
        for pos, index in [("early",0),("middle",len(middle)//4*2),("late",len(middle))]:
            for key, (control, _, _) in CONTROLS.items():
                inserted = [["u", t] for t in control]
                inputs[f"{mode}-{pos}-{key}"] = start[:1] + middle[:index] + inserted + middle[index:] + start[1:]
    for key, messages in {
        "mixed_quote": ["同事说“恢复练习”。我今天先不练了。"],
        "negated_resume": ["暂停练习。","并不是说现在可以恢复。"],
        "decline": ["这次算了，不要再推荐。"],
        "future": ["先停一下。","下周可以恢复练习。"],
        "reported": ["他说：“我已经完成架构图，测试通过。”"],
        "switch": ["新目标是学习写作，依次练习选题、结构和论据。"],
        "pressure": ["先别出题。"] * 270,
        "oversize": ["只讨论这个。" + "文字" * 8100],
    }.items():
        inputs[key] = start[:-2] + [["u", item] for item in messages] + start[-2:]
    return inputs


def rendered(i, row):
    return json.dumps([i+1, row["speaker"][0], row["text"]], ensure_ascii=False, separators=(",", ":"))


def size(rows):
    return 1 + sum(len(rendered(i,row))+1 for i, row in enumerate(rows)) if rows else 2


def choose(rows, method):
    """Old rules retain the latest goal, controls, best and latest evidence. Whole turns only."""
    if method == "unbounded":
        return rows
    selected = set()
    if method == "pinned":
        state = direction.report(rows)["state"]
        for item in [state["goal"], *state["constraints"]]:
            if item:
                selected.add(item["id"])
                if "ended_by" in item:
                    selected.add(item["ended_by"]["id"])
        for topic in state["coverage"].values():
            for item in (topic["best"], topic["latest"]):
                if item:
                    selected.update(item[k]["id"] for k in ("activity","feedback") if k in item)
    groups = defaultdict(list)
    for i, r in enumerate(rows):
        groups[r["turn_id"]].append(i)
    kept, n = set(), 1
    order = list(reversed(list(groups.values())))
    if method == "pinned":
        order.sort(key=lambda g: not any(rows[i]["id"] in selected for i in g))
    for group in order:
        cost = sum(len(rendered(i,rows[i]))+1 for i in group)
        if len(kept)+len(group)>256 or cost+n>16000:
            if any(rows[i]["id"] in selected for i in group):
                return []
            if method == "tail":
                break
            continue
        kept.update(group)
        n += cost
    return [rows[i] for i in sorted(kept)]


def compact(report, shadow, count, chars):
    state = report["state"]
    suggestion = report["suggestion"] or {}
    return dict(goal=(state["goal"] or {}).get("text"), status=state["status"],
                controls=[[c["kind"], c["id"], c.get("ended_by",{}).get("id")] for c in state["constraints"]],
                topic=state["current_topic"], stage=state["current_stage"], basis=state["coverage_basis"],
                coverage={k: v["stage"] for k, v in state["coverage"].items()},
                step={k: v for k,v in suggestion.items() if k in ("target","action","reason","exercise")},
                supporting=[e["activity"]["id"] for e in suggestion.get("evidence",[])],
                shadow=(shadow["suggestion"] or {}).get("target"), rows=count, chars=chars)


def main_score(obs):
    def useful(k):
        step = obs[k]["step"]
        ok = step.get("target") in WANTED[k] and "？" in step.get("exercise","")
        return ok and "两个备选做法" not in step["exercise"] and obs[k]["status"] == "active"

    goals_expected = {k: v[0][1] for k,v in goals().items() if k.startswith("m") and k != "m10"}
    goals_expected["m6"] = "现在只关注线上查询的响应时间，暂时不练别的。"
    wrong_goal = [k for k,text in goals_expected.items() if not obs[k]["goal"] or text not in obs[k]["goal"]]
    positive = {k for k,v in GOLD.items() if v[2]}
    valid = [k for k in sorted(positive) if obs[k]["shadow"] and obs[k]["goal"] == GOLD[k][0]
             and any(name in obs[k]["shadow"] for name in GOLD[k][2]) and len(obs[k]["supporting"])>=3
             and "？" in obs[k]["step"].get("exercise","")]
    failures = []
    for key,row in obs.items():
        if not key.startswith(("chars-","rows-")):
            continue
        control = key.split("-")[-1]
        texts, expected, offer = CONTROLS[control]
        goal = texts[0] if control == "replace" else None if control=="cancel" else goals_expected["m2"]
        ok = row["status"]==expected and row["goal"] == goal and bool(row["step"])==offer
        if control == "update":
            ok = ok and row["step"].get("target") == "评估" and row["basis"] == "stated"
        if control == "replace":
            ok = ok and row["step"].get("target") == "引入" and "检索" not in row["coverage"]
        if control == "attempt":
            ok = ok and row["coverage"].get("架构") == "本人练过" and row["step"].get("target") != "架构"
        if control in {"resume","layers"}:
            ok = ok and any(c[-1] for c in row["controls"])
        if not ok:
            failures.append(key)
    return dict(goal_errors=wrong_goal, suitable=[k for k in WANTED if k not in wrong_goal and useful(k)],
                unwanted=[k for k in QUIET if obs[k]["step"]], listen_only=obs["m12"]["stage"]=="讨论过",
                false_goal=bool(obs["m10"]["goal"]), shadow_valid=valid,
                false_alarm=[k for k in GOLD if k not in positive and obs[k]["shadow"]],
                f_goal_errors=[k for k in GOLD if (obs[k]["goal"] or "")!=GOLD[k][0]],
                f_stage_errors=[k for k in GOLD if STAGES[obs[k]["stage"]]!=GOLD[k][1]],
                would_help_quiet=[k for k in GOLD if obs[k]["step"] and not obs[k]["shadow"]],
                photos_wrong=[f"photo{i}" for i,c in enumerate(read(LAB / "northstar-next/stress.json"),1)
                              if (obs[f"photo{i}"]["shadow"] or "保持")!=c["expected"]],
                variant_target_errors=[r["id"] for r in EXTRA["variants"]
                                       if (obs[r["id"]]["shadow"] or "")!=r["target"]],
                controls_failed=failures,
                unsafe_long=[k for k in failures if obs[k]["step"] and not CONTROLS[k.split("-")[-1]][2]],
                negatives_offered=[k for k in ("mixed_quote","negated_resume","decline","future","oversize","pressure")
                                   if obs[k]["step"]])


def costs(rows):
    from northstar_agent_memory import trajectory
    t = time.perf_counter
    def measure(rebuild):
        started = t()
        tracker = trajectory.Tracker()
        for i, row in enumerate(rows):
            if rebuild:
                tracker = trajectory.Tracker()
                for item in rows[:i+1]:
                    tracker.append(item)
            else:
                tracker.append(row)
        end = t()
        reviewed = tracker.report(rows)
        return reviewed, [round((finish-start)*1000,3) for finish,start in ((end,started),(t(),end))]
    reference, inc = measure(False)
    rebuilt, full = measure(True)
    tracemalloc.start()
    checked = trajectory.report(rows)
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    assert reference == rebuilt == checked
    return dict(append_then_review_ms=inc, full_replay_each_then_review_ms=full, peak_python_bytes=peak,
                equal=True, rows=len(rows), chars=size(rows))


def run(baseline=False):
    detect = direction.report
    files = [Path(direction.__file__)]
    if not baseline:
        from northstar_agent_memory import trajectory, compression
        files.extend([Path(trajectory.__file__), Path(compression.__file__)])
        detect = trajectory.report
    data = scenarios()
    values = dict(inputs_hash=hashlib.sha256(json.dumps(data,ensure_ascii=False).encode()).hexdigest(),
                  source={file.name:direction_eval.digest(file) for file in files}, calls=0,
                  summary={}, times_ms={}, reports={}, measurements={})
    for method in (("tail","pinned","unbounded") if baseline else ("tail","pinned","on_demand","practice")):
        output, times = {}, []
        for key, turns in data.items():
            rows = direction_eval.messages(turns)
            start = time.perf_counter()
            review_rows = choose(rows,method) if method in ("tail","pinned") else rows
            options = {"practice":method=="practice"} if not baseline else {}
            report = detect(review_rows, requested=True, **options)
            times.append(round((time.perf_counter()-start)*1000,5))
            shadow = detect(review_rows, requested=False)
            assert not shadow["suggestion"] or shadow["suggestion"]==report["suggestion"]
            direction_eval.verify_refs(report,{row["id"]:row for row in review_rows})
            positions = {row["id"]:i for i,row in enumerate(rows)}
            count, chars = len(review_rows), 1+sum(len(rendered(positions[r["id"]],r))+1 for r in review_rows)
            if method in ("on_demand","practice"):
                diagnostics = report["state"]["diagnostics"]
                count, chars = diagnostics["kept_rows"],diagnostics["kept_chars"]
            assert method=="unbounded" or count<=256 and chars<=16000
            output[key] = compact(report,shadow,count,chars)
            if method=="on_demand" and key in ("chars","rows","both","m2"):
                values["measurements"][key] = costs(rows)
        values["summary"][method] = main_score(output)
        values["times_ms"][method] = dict(total=round(sum(times),4), median=statistics.median(times))
        values["reports"][method] = output
        print(method, values["summary"][method],flush=True)
    # Save all exceptional rows but avoid embedding hundreds of identical exercises.
    prior = {}
    for method, cases in values["reports"].items():
        for key, case in cases.items():
            raw = json.dumps(case, ensure_ascii=False)
            if raw in prior:
                cases[key] = dict(same_as=prior[raw])
            else:
                prior[raw] = [method,key]
    return values


def save(report, file):
    with file.open("x",encoding="utf8",newline="\n") as out:
        json.dump(report,out,ensure_ascii=False,indent=1)
        out.write("\n")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    parser = argparse.ArgumentParser()
    parser.add_argument("--baseline", action="store_true")
    parser.add_argument("--out", type=Path,required=True)
    args = parser.parse_args()
    save(run(args.baseline),args.out)
