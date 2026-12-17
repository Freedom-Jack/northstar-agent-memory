"""Offline development replay. No project registration, provider, profile, or user data."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import statistics
import sys
import time

HERE = Path(__file__).resolve().parent
OLD = HERE.parent / "northstar-next"
sys.path.insert(0, str(HERE.parents[1] / "src"))
from northstar_agent_memory import direction


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(path):
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def messages(turns):
    user = 0
    rows = []
    for index, (role, text) in enumerate(turns):
        if role == "u":
            user += 1
        at = f"2026-08-01T10:{index//60:02}:{index%60:02}Z"
        rows.append(dict(id=f"m{index+1}", source_id="main", turn_id=f"t{user}", version=1,
                         speaker="user" if role == "u" else "assistant", text=text,
                         origin="typed" if role == "u" else "assistant_output", occurred_at=at, recorded_at=at))
    return rows


def size(rows):
    return len(json.dumps([[m["speaker"][0], m["text"]] for m in rows], ensure_ascii=False, separators=(",", ":")))


def select(rows, mode):
    if mode == "full":
        return rows
    pinned = set()
    preferred = []
    if mode in {"brief", "session"}:
        _, goal = direction.latest_goal(rows)
        if goal:
            pinned.add(goal["id"])
    if mode == "session":
        state = direction.report(rows)["state"]
        for ref in state["constraints"]:
            pinned.add(ref["id"])
            if "ended_by" in ref:
                pinned.add(ref["ended_by"]["id"])
        for topic in state["coverage"].values():
            for event in (topic["best"], topic["latest"]):
                if event:
                    preferred.extend(event[k]["id"] for k in ("activity","feedback") if k in event)
    def picked():
        return [r for r in rows if r["id"] in pinned]
    if size(picked()) > 1200:
        return []  # A required control cannot fit. Never silently discard it and continue.
    # Keep replies together with the attempts that preceded them.
    groups = {}
    for r in rows:
        groups.setdefault(r["turn_id"], []).append(r)
    order = list(reversed(list(groups.values())))
    if mode == "session":
        order.sort(key=lambda group: not any(r["id"] in preferred for r in group))
    for group in order:
        add = {r["id"] for r in group} - pinned
        pinned.update(add)
        if size(picked()) > 1200:
            pinned.difference_update(add)
            if mode != "session":
                break
    return picked()


def verify_refs(obj, inputs):
    if isinstance(obj, list):
        for item in obj:
            verify_refs(item, inputs)
    if not isinstance(obj, dict):
        return
    if "message_id" in obj:
        original = inputs[obj["message_id"]]
        for key in ("speaker","origin","id","source_id","version","turn_id","occurred_at","recorded_at"):
            assert obj[key] == original[key], (obj, key)
        start, end = obj["start"], obj["end"]
        assert 0 <= start < end <= len(original["text"])
        if "text" in obj:
            assert original["text"][start:end] == obj["text"]
    for value in obj.values():
        verify_refs(value, inputs)


def observe(case, method, *, ask=False):
    rows = messages(case["turns"] + [["u",case["request"]], ["a",case["answer"]]])
    prior = select(rows[:-2], method)
    inputs = prior + rows[-2:]
    output = direction.report(inputs, requested=ask)
    verify_refs(output, {item["id"]:item for item in inputs})
    state, step = output["state"], output["suggestion"]
    assert method == "full" or size(prior) <= 1200
    assert step is None or step["source_id"] == state["goal"]["source_id"]
    def row_ids(events):
        return [[e[key]["id"] for key in ("activity","feedback") if key in e] for e in events]
    return dict(
        chars=size(prior), omitted=len(rows)-len(inputs), goal=(state["goal"] or {}).get("text",""),
        status=state["status"], constraints=len(state["constraints"]), stage=state["current_stage"],
        topic=state["current_topic"], coverage_basis=state["coverage_basis"],
        coverage={name:value["stage"] for name, value in state["coverage"].items()},
        target=step["target"] if step else "", reason=step["reason"] if step else "",
        offer=step["action"] if step else "", exercise=step["exercise"] if step else "",
        basis=row_ids(step["evidence"]) if step else [],
    )


def cases(extra):
    original = {c["id"]:c for c in load(OLD/"threads.json")}
    stress = {"photo"+str(i):dict(turns=[["u",v["goal"]]] + v["turns"], request=v["request"], answer="可以先比较两次照片。")
              for i,v in enumerate(load(OLD/"stress.json"),1)}
    variants = {}
    for v in extra["variants"]:
        case = original[v["base"]]
        prior = list(case["turns"])
        if "goal" in v:
            prior[0] = ["u",v["goal"]]
        prior += v.get("extra",[])
        if "repeat" in v:
            text, n = v["repeat"]
            prior.append(["u",text*n])
        if "rules" in v:
            prior += [["u", f"第{i}轮只想深挖检索的细节，先不要切换到别的主题。"] for i in range(v["rules"])]
        variants[v["id"]] = {**case,"turns":prior}
    return original, stress, variants


def evaluate(rows, examples, extra):
    gold = {k:(goal,stage,allowed) for k,goal,stage,allowed,_ in load(OLD/"focus.gold.json")}
    assert set(gold) == set(examples)
    photos = {"photo"+str(i):v["expected"] for i,v in enumerate(load(OLD/"stress.json"),1)}
    observed = {k:rows[k] for k in gold}
    notices = {k for k,v in observed.items() if v["target"]}
    intended = {k for k,(_,_,allowed) in gold.items() if allowed}
    wrong_goal = [k for k,v in observed.items() if v["goal"] != gold[k][0]]
    labels = {"讨论过":"讨论","本人练过":"练过","有表现依据":"表现","未见证据":"未知"}
    wrong_stage = [k for k,v in observed.items() if labels[v["stage"]] != gold[k][1]]
    valid = []
    for k in sorted(notices & intended):
        row = observed[k]
        if (k not in wrong_goal and any(s in row["target"] for s in gold[k][2]) and len(row["basis"]) >= 3
                and row["reason"] and row["offer"] and "？" in row["exercise"]):
            valid.append(k)
    began = [k for k in valid if all(rows[k]["exercise"] if direction.accepts(s) else "" for s in extra["yes"])]
    variants_wrong = []
    for v in extra["variants"]:
        row = rows[v["id"]]
        goal = v["extra"][-1][1] if v.get("changed") else v.get("goal", gold[v["base"]][0])
        if (row["goal"] != goal or row["target"] != v["target"]
                or v.get("inferred") and row["coverage_basis"] != "suggested"
                or "rules" in v and row["constraints"] != v["rules"]):
            variants_wrong.append(v["id"])
    return dict(
        wrong_goal=wrong_goal, wrong_stage=wrong_stage,
        unsupported_pass=[k for k in wrong_stage if rows[k]["stage"] == "有表现依据"],
        tp=sorted(notices & intended), fp=sorted(notices - intended), fn=sorted(intended - notices),
        valid=valid, started=began, false_accepts=[s for s in extra["no"] if direction.accepts(s)],
        wrong_photos=[k for k,v in photos.items() if (rows[k]["target"] or "保持") != v],
        wrong_variants=variants_wrong, omitted_turns={k:v["omitted"] for k,v in rows.items() if v["omitted"]},
        prior_chars=sum(r["chars"] for r in observed.values()),
    )


def replay():
    extra = load(HERE/"direction-extra.json")
    orig, photos, variants = cases(extra)
    data = {**orig, **photos, **variants}
    traces, summary, timings = {}, {}, {}
    for method in ("ordinary","brief","session","full"):
        outputs, elapsed = {}, []
        for key, case in data.items():
            before = time.perf_counter()
            outputs[key] = observe(case, method)
            elapsed.append(1000 * (time.perf_counter()-before))
        timings[method] = round(statistics.median(elapsed),4)
        summary[method] = evaluate(outputs, orig, extra)
        for key, row in outputs.items():
            traces.setdefault(key, {})
            existing = next((m for m,value in traces[key].items() if value == row), None)
            traces[key][method] = row if not existing else {"same_as":existing}
    explicit = []
    for request in extra["explicit"]:
        text = request["prompt"]
        asked = direction.requested(text)
        result = observe({"turns":[],"request":text,"answer":"刚才的问题已回答。"}, "full", ask=asked)
        explicit.append(dict(prompt=text, requested=asked, target=result["target"], correct=result["target"]==request["target"]))
    sources = [OLD/"threads.json",OLD/"stress.json",OLD/"focus.gold.json",HERE/"direction-extra.json",
               HERE/"direction-protocol.md",Path(direction.__file__),Path(__file__)]
    return dict(sha256_lf={p.name:digest(p) for p in sources},timing_median_ms=timings,summary=summary,explicit=explicit,
                replies={s:direction.accepts(s) for s in extra["yes"]+extra["no"]},traces=traces)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions must be enabled")
    parser = argparse.ArgumentParser()
    parser.add_argument("--save", type=Path)
    parser.add_argument("--check", type=Path)
    args = parser.parse_args()
    result = replay()
    if args.save:
        with args.save.open("x", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
            f.write("\n")
    print(json.dumps({k:v for k,v in result.items() if k != "traces"}, ensure_ascii=False, indent=2))
    if args.check:
        previous = load(args.check)
        for item in (result, previous):
            del item["timing_median_ms"]
        assert result == previous, "direction replay changed"
