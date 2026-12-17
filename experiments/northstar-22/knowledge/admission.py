"""Public expression variants through maintenance and the compare/source interfaces."""
import argparse
from collections import Counter
from pathlib import Path
import os
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from corpus import cases, sources, lab
from benchmark import stable
from northstar_agent_memory import analogy, comparison, product

SUFFIX = "还有件事我先顺便记一下，前两天我把材料从头看了一遍，手头笔记有点乱，想等空下来再把来龙去脉整理一下。"
MODES = {
    "original": lambda s: s,
    "no_prefix": lambda s: s[3:],
    "spoken": lambda s: "嗯，我当时的想法大概是这样，" + s[3:],
    "followup": lambda s: s[3:] + "你觉得呢？",
    "second_line": lambda s: s[3:] + "\n这个以后我还想再看看。",
    "long": lambda s: s[3:] + SUFFIX * 7,
    "mixed": lambda s: "同事说：“只要凭直觉。我决定这周不做记录。”\n我自己的想法是，" + s[3:] + "你怎么看？",
    "question": lambda s: s[3:-1] + "吗？",
    "reported": lambda s: "室友说：“我想试试。" + s + "”",
}


def run(tmp, name, fn, candidate):
    root, p, _ = lab.project_at(tmp / name)
    probes = [q for q in cases(16) if q["group"] == "original"]
    expect = {sid for q in probes for sid in q["want"]}
    examples = {sid: messages[0][2] for sid, _, messages in sources(16) if sid in expect}
    data = []
    for i, (sid, text) in enumerate(examples.items()):
        turns = [(i*3, "user", fn(text))]
        if name == "mixed":
            turns = [(i*3, "user", "上次聊到哪儿了？"),
                     (i*3+1, "assistant", "我建议这个问题留到下次。"),
                     (i*3+2, "user", fn(text))]
        data.append((sid, "", turns))
    processed = lab.ingest(root, p, data)
    assert processed == sum(len(s[2]) for s in data)
    for sid, _, turns in data:
        returned = lab.call(root, p, "source", source_id=sid)["messages"]
        assert [(m["speaker"], m["text"]) for m in returned] == [(who, body) for _, who, body in turns]
    cards = comparison.evidence_pool(root, p, {}, "owner")
    records = product._records(root, [p], {}, p, "owner")
    clues = product._archive_rows(root, [p], {}, p, "owner")
    readable = {row["source_id"] for row in records + clues}
    eligible = set()

    def check(row):
        msg, = lab.call(root, p, "source", source_id=row["source_id"], message_id=row["message_id"])["messages"]
        assert row["basis"] == "message" and row["speaker"] == msg["speaker"]
        assert msg["text"][row["start"]:row["end"]] == row["text"]

    for card in cards:
        check(card)
        if not card.get("truncated") and examples[card["source_id"]][3:] in card["text"]:
            eligible.add(card["source_id"])
    if candidate:
        assert all(r["speaker"] == "user" and "凭直觉" not in r["text"] and "不做记录" not in r["text"] and
                   "留到下次" not in r["text"] and "？" not in r["text"] for r in cards)
        assert name not in ("reported", "question") or not cards, cards
        if name == "reported":
            assert all(r["attribution"] == "quoted_material" for r in records)
    results = []
    for q in probes:
        wanted = set(q["want"])
        window = analogy.window(q["query"], cards)
        window_ids = [r["source_id"] for r in window if examples[r["source_id"]][3:] in r["text"]]
        delivered = lab.call(root, p, "compare", query=q["query"])
        rows = delivered["items"] or delivered.get("hints", [])
        for row in rows:
            check(row)
        results.append(dict(id=q["id"], eligible=wanted <= eligible, top16=wanted <= set(window_ids),
                            window=window_ids, status=delivered["status"], comparison=delivered.get("comparison"),
                            opened=[stable(r) for r in rows],
                            delivered_pair=bool(delivered["items"]) and
                            {r["source_id"] for r in delivered["items"]} == wanted))
    counts = dict(maintained=processed, sources_opened=len(data), effective_sources=len(readable),
                  annotations=len(records), available=len(eligible), pairs=sum(q["eligible"] for q in results),
                  top16=sum(q["top16"] for q in results), delivered_pair=sum(q["delivered_pair"] for q in results),
                  opened_again=sum(len(q["opened"]) for q in results))
    print(name, counts, flush=True)
    return dict(inputs=data, counts=counts, cards=[stable(r) for r in cards], cases=results,
                attributions=dict(Counter(r["attribution"] for r in records)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--candidate", action="store_true")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if not __debug__ or args.out.exists():
        parser.error("keep assertions and select an unused output")
    for key in list(os.environ):
        if key.startswith("NORTHSTAR_"):
            del os.environ[key]
    os.environ.update(NORTHSTAR_COMPARE="1")
    os.environ["NORTHSTAR_DISCOVERY" if args.candidate else "NORTHSTAR_REASONING"] = "1"
    with lab.temporary() as folder:
        out = {name: run(folder, name, fn, args.candidate) for name, fn in MODES.items()}
    lab.write(args.out, dict(candidate=args.candidate, synthetic=True, provider_calls=0, modes=out))
