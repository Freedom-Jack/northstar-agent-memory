"""Verify archived evidence and recompute the candidate's local retrieval and delivery.

Run with no arguments from a restored checkout. A fresh measurement can also be
compared by passing --fresh and/or --fresh-e5. Times may vary.
"""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(HERE), str(ROOT/"src")]
for key in list(os.environ):
    if key.startswith(("NORTHSTAR_","OPENAI_","ANTHROPIC_","CODEX_")):
        os.environ.pop(key)
os.environ["NORTHSTAR_DISCOVERY"] = "1"
from cases import PAIRS, sources
from count import groups, measure
from northstar_agent_memory import analogy, comparison, discovery, fragments, product, ranking


def digest(path):
    return sha256(Path(path).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def read(path):
    return json.loads((HERE/path).read_text(encoding="utf8"))


def stable(obj):
    if isinstance(obj, list):
        return [stable(v) for v in obj]
    if isinstance(obj, dict):
        return {k:stable(v) for k,v in obj.items() if k not in ("seconds", "elapsed_ms", "rank_ms")}
    return obj


def replay(rows, pool):
    for row in rows:
        assert "failed" not in row
        q = row["q"]
        anchor = None
        if row["anchor"]:
            anchor, = [c for c in pool if c["source_id"] == row["anchor"] and c["text"] == q]
        selected = analogy.window(q, pool, anchor)
        assert [c["source_id"] for c in selected] == row["actual"]
        shown = discovery.decide(HERE, "synthetic", "replay", q, selected, anchor,
                                 lambda: True, single_project=False)
        cards = shown["items"] or shown.get("hints", [])
        expected = row["display"]
        assert [c["source_id"] for c in cards if c != anchor] == expected["ids"]
        assert shown.get("basis") == expected["basis"] and shown["status"] == expected["status"]
        assert shown["comparison"] == expected["why"]
        if row.get("opened") is not None:
            assert cards == row["opened"]
        if shown["comparison"]:
            for text in shown["comparison"].values():
                for quote in re.findall("「([^」]+)」", text):
                    assert any(quote in c["text"] for c in cards)


def verify():
    frozen = read("before.json")
    v = read("confirmed.json")
    for data in [v, frozen, read("first.json"), read("e5-before.json"), read("e5-confirmed.json")]:
        assert data["synthetic"] and data["online_calls"] == 0
        assert data["scripts"] == {k:digest(HERE/k) for k in data["scripts"]}
        if data["e5"]:
            assert data["encoder_sizes"] == [k for k in (16,48,48,73,109) for _ in range(6)]
        else:
            assert data["dev"]["vault"] and all(p["vault"] for p in data["phrasing"])
            assert [r["q"] for r in data["dev"]["rows"][:6]] == [p[2] for p in PAIRS]
            assert len(data["dev"]["reverse"]) == 12
        for size, rows in data["replay"].items():
            assert [(r["q"], r["want"]) for r in rows] == [
                (r["q"], r["want"]) for r in frozen["replay"][size]]
    for mod in (comparison, product, analogy, ranking, discovery):
        assert v["sources"][mod.__name__] == digest(mod.__file__), mod.__name__
    raw = {f"{sid}-{i}":(role,text) for sid, _, turns in sources()
           for i, (_,role,text) in enumerate(turns)}
    assert v["dev"]["originals_verified"] == len(sources())
    cards = v["dev"]["cards"]
    for card in cards:
        role, text = raw[card["message_id"]]
        assert card["speaker"] == role and card["text"] == text[card["start"]:card["end"]]
        assert card["source_id"] not in ("note-25","note-26","note-28")
    adopted, = [r for r in cards if r["evidence_type"] == "adopted"]
    assert adopted["speaker"] == "assistant" and adopted["source_id"] == "note-24"
    assert adopted["change_evidence"] == {"source_id":"note-24","message_id":"note-24-1"}
    assert not any(c.get("practice") for c in cards if c["source_id"] == "note-27")
    replay(v["dev"]["rows"] + v["dev"]["reverse"], cards)
    for trial in v["phrasing"]:
        replay(trial["rows"], trial["cards"])
    archive = read("../../northstar-22/knowledge/confirmed.json")["corpora"]
    for size in ("57","109"):
        replay(v["replay"][size],list(archive[size]["cards"].values()))
    for name,data in groups(v):
        if name in ("dev","negative","reverse","phrasing","57-anchor","109-new"):
            print(name, measure(data,"product"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fresh", type=Path)
    parser.add_argument("--fresh-e5", type=Path)
    args = parser.parse_args()
    if not __debug__:
        parser.error("enable assertions")
    verify()
    for fresh, recorded in ((args.fresh, "confirmed.json"), (args.fresh_e5, "e5-confirmed.json")):
        if fresh:
            assert stable(read(fresh.resolve())) == stable(read(recorded)), fresh
    print("Local archived windows and delivered text verified. No semantic grade inferred.")
