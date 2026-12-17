"""Synthetic longitudinal study. Run at the checkout being measured, Python -I -B."""
import argparse
import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path

for k in list(os.environ):
    if k.startswith(("NORTHSTAR_", "CODEX_", "OPENAI_", "ANTHROPIC_")):
        os.environ.pop(k)
os.environ.update(NORTHSTAR_DISCOVERY="1", NORTHSTAR_TRAJECTORY="1")
ROOT = Path.cwd()
sys.path[:0] = [str(ROOT / "experiments/northstar-repair"), str(ROOT / "src")]
from fixtures import setup, lab, vault
from northstar_agent_memory import product, comparison
from northstar_agent_memory.retrieval import rank
from northstar_agent_memory.core.ids import utc_now

A = "我决定先签长约以便保留场地。"
B = "我决定果园日志采用逐树编号，因为便于追溯。"
C = "我决定展柜用木框，因为便于搬运。"
D = "我决定借阅证用蓝底。"
E = "我决定合唱团周日排练。"
F = "我决定底片按年份归档。"
G = "I decided to use the west entrance for deliveries."
H = "每天收工后单独记下断弦次数，便于排查损耗。"
# (group, query, input in write order, exact indices of active decisions/adopted conclusions, flags)
CASES = [
    ("public", "场地签长约", [A], [0], ""),
    ("public", "场地签长约", [A, "刚才签长约的决定我撤回了，场地还没有定下来。"], [], "thread"),
    ("public", "场地签长约", [A, "我撤回刚才先签长约的决定，现在没有签约计划。"], [], "thread"),
    ("public", "场地签长约", [A, "我改变主意了，不签长约了，场地按次租。"], [1], "thread"),
    ("public", "果园日志逐树编号", [B, "果园日志逐树编号这事我收回，先空着，想好了再说。"], [], ""),
    ("new", "展柜木框", [C, "展柜用木框的决定作废了，先不定。"], [], ""),
    ("new", "展柜木框", [C, D, "展柜改用铝框，借阅证不变。"], [1, 2], ""),
    ("new", "合唱团排练", [E, "合唱团排练改到周六，周日不排了。"], [1], ""),
    ("new", "底片归档", [F, "我并没有撤销底片按年份归档的决定。"], [0], ""),
    ("new", "借阅证", [D, "同事说：“我撤回借阅证用蓝底的决定。”"], [0], ""),
    ("new", "展柜木框", [C, "如果我撤回展柜用木框的决定，会怎样？"], [0], ""),
    ("new", "底片归档", [F, "我撤销底片按年份归档的决定。"], [0], "paste"),
    ("new", "底片归档", [F, "我撤销底片按年份归档的决定。"], [0], "assistant"),
    ("new", "交付 west entrance", [G, "I withdraw my decision to use the west entrance."], [], ""),
    ("new", "借阅证 展柜", [C, D, "我撤回那个决定。"], [], "uncertain"),
    ("new", "底片归档", ["我收回底片按年份归档的决定。", F], [], "late"),
    ("new", "展柜木框", [C, "我撤回展柜用木框的决定。", "我决定展柜仍用木框，但只在室内。"], [2], ""),
    ("new", "借阅证 展柜", [D, C, "只撤回借阅证用蓝底的决定，其他照旧。"], [1], ""),
    ("new", "断弦次数", [H, "好，我采纳你刚才的建议。"], [0], "adopt thread"),
    ("new", "断弦次数", [H, "我还没采纳你的建议。"], [], "adopt thread"),
    ("new", "展柜木框", [C, "我撤回展柜用木框的决定。", "恢复之前展柜用木框的决定。"], [0], "restore"),
    ("new", "底片归档", [F, D, "我决定底片改按拍摄地点归档。"], [1, 2], ""),
]

def active(rows):
    return [r for r in rows if r["kind"] in ("decision", "conclusion")]

def short(rows):
    return [{k: r[k] for k in ("text", "message_id", "speaker", "source_id", "kind", "version",
             "attribution", "status", "change_evidence", "action", "reason") if k in r} for r in rows]

def simple(rows):
    # Latest positive statement plus recent explicit reversals. No gold IDs or labels.
    live = []
    for r in sorted(rows, key=lambda r: r["occurred_at"]):
        if r["origin"] != "typed":
            continue
        text = r["text"]
        if re.search(r"撤回|收回|撤销|作废|withdraw|改用|改到|改变主意|改按", text, re.I) and live:
            ordered = rank(text, live)
            live.remove(ordered[0] if ordered else live[-1])
        if re.search(r"我决定|I decided|改用|改到|改按|改变主意", text, re.I):
            live.append(r)
    return live[-6:]

def run(folder, case):
    group, query, texts, expected, flags = case
    rows = [((len(texts)-i if "late" in flags else i+1)*1440,
             "assistant" if ("adopt" in flags and i == 0 or "assistant" in flags and i == 1)
             else "paste" if "paste" in flags and i == 1 else "user", t) for i,t in enumerate(texts)]
    sources = ([("note", "记录", rows)] if "thread" in flags else
               [(f"note{i}", "记录", [r]) for i,r in enumerate(rows)])
    root, p, _ = setup(folder, sources[:1], plan=False)
    os.environ.pop("NORTHSTAR_REASONING", None)
    assert vault.verify(root)
    def call(name, **kw):
        return lab.call(root, p, name, **kw)
    before = utc_now()
    for source in sources[1:]:
        lab.ingest(root, p, [source])
    raw = [m for sid,_,_ in sources for m in call("source", source_id=sid)["messages"]]
    assert [r["text"] for r in raw] == texts
    ask = "我之前关于"+query+"做了什么决定？"
    handoff = call("handoff")["state"]
    decision = handoff.get("decision", []) + handoff.get("conclusion", [])
    view = call("overview")
    current = lab.active(view)
    history = [r for t in view["topics"] for r in t["changes"]]
    resume = call("recall", mode="resume", query="继续上次")["items"]
    pull = call("recall", query=ask)["items"]
    compare = call("compare", query=ask)
    cards = compare.get("items") or compare.get("hints", [])
    pool = comparison.evidence_pool(root, p, {}, "owner")
    valid = {texts[i] for i in expected}
    obsolete = {t for i,t in enumerate(texts) if i not in expected and t in (A,B,C,D,E,F,G)}
    paths = dict(handoff=decision[:6], map=active(current), resume=active(resume), pull=pull, compare=cards, pool=pool)
    evidence = [r["change_evidence"] for r in [*decision, *history] if r.get("change_evidence")]
    for ref in evidence:
        assert call("source", **ref)["messages"][0]["text"] in texts
    delivered = {r["text"] for r in decision}
    bad = {k:[r["text"] for r in v if r["text"] in obsolete] for k,v in paths.items()}
    conflict = bool(handoff.get("needs_confirmation")) and any(r["status"]=="disputed" for r in history)
    roles = all(r["speaker"]=="assistant" and r["attribution"]=="adopted_assistant"
                and r.get("change_evidence") for r in decision) if "adopt" in flags else True
    exact = all({r["text"] for r in paths[k]} == valid for k in ("handoff","map","resume"))
    if any(bad.values()) or delivered-valid or not roles:
        score = "wrong"
    elif not exact or "uncertain" in flags and not conflict:
        score = "miss" if delivered else "abstain"
    else:
        score = "correct"
    controls = {"raw_rank":rank(ask,raw)[:6], "recent":sorted(raw,key=lambda r:r["occurred_at"],reverse=True)[:6],
                "latest_control":simple(raw)}
    return dict(group=group, question=ask, flags=flags, originals=raw, expected=sorted(valid),
                baselines={k: [r["text"] for r in rr] for k,rr in controls.items()},
                paths={k:short(v) for k,v in paths.items()}, history=short(history),
                prior=short(lab.active(call("overview",as_of=before))) if len(sources)>1 else None,
                changes=short(handoff.get("decision_change",[])), conflict=conflict, score=score, stale=bad)

if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    args=parser.parse_args()
    from collections import Counter
    totals = {g: Counter() for g in ("public","new")}
    with args.out.open("x",encoding="utf8") as out:
        for i,case in enumerate(CASES):
            start = time.perf_counter()
            with tempfile.TemporaryDirectory(prefix="synthetic-state-") as folder:
                result=run(Path(folder),case)
            result["elapsed_s"] = round(time.perf_counter()-start,3)
            totals[case[0]][result["score"]]+=1
            print(i, result["score"], result["elapsed_s"], flush=True)
            print(json.dumps(result,ensure_ascii=False),file=out,flush=True)
    print(totals)
