"""Summarize paired record-level outcomes without crediting an explanation solely for being shown."""
from collections import defaultdict, Counter
import json
from pathlib import Path
import sys


def measure(rows, method):
    counts = Counter(n=len(rows))
    for r in rows:
        want = set(r["want"])
        n = len(want) or 2
        if r.get("failed"):
            counts["unavailable"] += 1
            continue
        if method == "product":
            visible = r["display"]["ids"]
            touches = r["actual"]
            if r["display"]["why"]:
                counts["matched_explanation" if want and set(visible) == want else "mismatched_explanation"] += 1
            if (given := r.get("provided")) and given["why"]:
                counts["given_shown"] += 1
        else:
            visible = r[method][:n]
            touches = r[method]
        if want and want <= set(touches):
            counts["window"] += 1
        if visible:
            counts["hit" if visible[0] in want else "wrong"] += 1
        else:
            counts["quiet"] += 1
        if want and set(visible) == want:
            counts["both"] += 1
            if r.get("complete") and method == "product":
                counts["complete"] += 1
    return dict(counts)


def groups(data):
    if "dev" in data:
        yield "dev", data["dev"]["rows"][:6]
        yield "negative", data["dev"]["rows"][6:]
        yield "reverse", data["dev"]["reverse"]
        yield "phrasing", [r for project in data["phrasing"] for r in project["rows"]]
    for name, rows in data["replay"].items():
        if name not in ("57", "109"):
            yield name, rows
        else:
            grouped = defaultdict(list)
            for r in rows:
                grouped[r["group"]].append(r)
            for group, subset in grouped.items():
                yield name + "-" + group, subset


if __name__ == "__main__":
    for file in sys.argv[1:]:
        data = json.loads(Path(file).read_text(encoding="utf8"))
        print(file, data["seconds"])
        for name, rows in groups(data):
            for method in ("product","bm25","latest"):
                print(name, method, measure(rows, method))
