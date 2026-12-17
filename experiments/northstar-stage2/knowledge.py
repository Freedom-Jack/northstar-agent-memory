"""Offline development-only replay. Supply a new JSON path. Does not write to phase one."""
import argparse
from collections import defaultdict
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "northstar-next"))
import lab
import links
from inference import read, compact
from northstar_agent_memory import comparison as c

METHODS = ("raw", "note", "history", "both", "fusion")
times = defaultdict(list)
receipts = {}
results = {name: {} for name in METHODS}
labels = {}
raw = read("archive.json")
new = read("incoming.json")
questions = runpy.run_path(str(HERE / "review/northstar-review-probe.py"))["pairs"]
titles = {r[0]: r[1] for r in raw + new}


def timed(name, func, *args, **kwargs):
    return lab.timed(times, name, func, *args, **kwargs)


def filtered(cards, query, anchor):
    return [row for row in cards if c._fingerprint(row["text"]) != c._fingerprint(query)
            and (not anchor or row["message_id"] != anchor["message_id"])]


def run_case(root, project, name, args):
    cards = c._snapshot(root, project, args, "owner")
    assert not {"s13", "s23"} & {card["source_id"] for card in cards}
    anchor = next((r for r in cards if r["id"] == args.get("item_id")), None)
    query = anchor["text"] if anchor else args["query"]
    rows = filtered(cards, query, anchor)
    by_source = {r["source_id"]: r for r in rows}
    assert len(by_source) == len(rows), (name, len(by_source), len(rows))
    # Preserve the strong baseline's original tokenization, topic and ID tie-break.
    docs = {key: {"topic": titles[key], "text": r["text"]} for key, r in by_source.items()}
    checks = {}
    for method in METHODS:
        if method == "raw":
            pick = timed(method + ".combined", links.retrieve, ("", "", query), docs)
            found = [by_source[sid] for sid in pick]
        else:
            index = timed(method + ".prepare", c.prepare, rows, expand=method != "note")
            found = timed(method + ".query", c.rank_candidates, query, index,
                          expand=method in {"both", "fusion"}, fusion=method == "fusion")
        assert len(found) <= 2
        assert all(len(compact(card)) <= 450 for card in found), (name, [len(compact(card)) for card in found])
        choice = timed(method + ".select", c.choose, query, found, anchor)
        assert all(row in found or row == anchor for row in choice["items"])
        ids = [row["source_id"] for row in choice["items"] if row != anchor]
        results[method][name] = {"candidates": [row["source_id"] for row in found], "shown": ids}
        for row in choice["items"]:
            sid = row["source_id"]
            if sid not in checks:
                source = lab.call(root, project, "source", source_id=sid, message_id=row["message_id"])
                msg, = source["messages"]
                assert row["basis"] == "message" and msg["text"][row["start"]:row["end"]] == row["text"]
                assert (row["message_id"], row["occurred_at"], row["speaker"]) == (msg["id"], msg["occurred_at"], msg["speaker"])
                assert row["attribution"] == {"s20":"adopted_assistant","s22":"archived_user_turn"}.get(sid, "user_stated")
                checks[sid] = row["id"]
        if choice["items"]:
            results[method][name]["inference"] = choice["comparison"]
        if method == "fusion":
            actual = timed("api.compare", lab.call, root, project, "compare", **args)
            assert actual == choice
            receipts[name] = {"query": query, "eligible": len(rows), "source_checks": sorted(checks),
                              "api_chars": len(compact(actual)), **actual}


def anchor_args(cards, source):
    row, = [r for r in cards if r["source_id"] == source]
    return {"item_id": row["id"], "expected_version": row["version"]}


def experiment(tmp):
    root, project, _ = lab.project_at(tmp / "old")
    timed("ingest.archive", lab.ingest, root, project, [links.source(row, i*10) for i, row in enumerate(raw)])
    assert len(c._snapshot(root, project, {}, "owner")) == len(raw) - 2
    for row in new:
        dest = tmp / row[0]
        shutil.copytree(root, dest)
        timed("ingest.one", lab.ingest, dest, project, [links.source(row, 500)])
        run_case(dest, project, row[0], anchor_args(c._snapshot(dest, project, {}, "owner"), row[0]))
    timed("ingest.all_new", lab.ingest, root, project,
          [links.source(row, 500 + i * 10) for i, row in enumerate(new)])
    cards = c._snapshot(root, project, {}, "owner")
    assert len(cards) == len(raw + new) - 2
    for name, pair, query in questions:
        run_case(root, project, name, {"query":query})
        if name != "p0":
            for a, b in [pair, pair[::-1]]:
                run_case(root, project, name + "-from-" + a, anchor_args(cards, a))
    # Labels are not supplied to any of the ranking or selection calls.
    labels.update({k: want for k, _, want, _, _ in read("links.gold.json")})
    for name, pair, query in questions:
        labels[name] = pair
        if name != "p0":
            for a, b in [pair, pair[::-1]]:
                labels[name + "-from-" + a] = [b]


def score(run):
    old = [name for name in run if name.startswith("q")]
    pos = [name for name in old if labels[name]]
    neg = [name for name in old if not labels[name]]
    later = [name for name in run if name.startswith("p") and name != "p0" and "-" not in name]
    assert (len(pos), len(neg), len(later)) == (14, 6, 6)
    def hits(name, field="candidates", limit=2):
        return len(set(run[name][field][:limit]) & set(labels[name]))
    def count(group, field="candidates"):
        return sum(len(run[name][field]) for name in group)
    def anchors(prefix):
        group = [name for name in run if "-from-" + prefix in name]
        assert len(group) == 6
        return {"hits": sum(hits(n) for n in group), "shown": sum(hits(n,"shown") for n in group)}
    return {
        "incoming": {"first":sum(hits(n, limit=1) for n in pos), "hit":sum(bool(hits(n)) for n in pos),
            "nonempty_negative":sum(bool(run[n]["candidates"]) for n in neg),
            "candidates":count(old), "off_target":count(old)-sum(hits(n) for n in pos),
            "shown":count(old, "shown"), "on_target":sum(hits(n,"shown") for n in pos),
            "negative_shown":count(neg,"shown"),
            "retrieved_not_shown":[n for n in pos if hits(n) and not hits(n,"shown")],
            "miss":[n for n in pos if not hits(n)], "wrong":[n for n in old if run[n]["shown"] and not hits(n,"shown")]},
        "control": {"hit":hits("p0"), "shown":hits("p0","shown")},
        "third": {"any":sum(bool(hits(n)) for n in later), "both":sum(hits(n)==2 for n in later),
            "candidates":count(later), "off_target":count(later)-sum(hits(n) for n in later),
            "any_display":sum(bool(run[n]["shown"]) for n in later), "both_display":sum(hits(n,"shown")==2 for n in later),
            "wrong":[n for n in later if run[n]["shown"] and hits(n,"shown") < 2]},
        "A_to_B":anchors("s"), "B_to_A":anchors("q")}


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("requires assertions")
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    if args.out.exists():
        raise FileExistsError("choose a fresh output path")
    os.environ.update(NORTHSTAR_COMPARE="1")
    with lab.temporary() as tmp:
        experiment(tmp)
    summary = {m:score(results[m]) for m in METHODS}
    report = {"model":None, "provider_calls":0, "python":sys.version,
              "comparison_sha256_lf":hashlib.sha256(Path(c.__file__).read_bytes().replace(b"\r\n",b"\n")).hexdigest(),
              "summary":summary, "ms":[[k,len(v),round(median(v),3),round(sum(v),3)] for k,v in sorted(times.items())],
              "fixtures": labels, "methods":results, "api":receipts}
    lab.write(args.out, report)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
