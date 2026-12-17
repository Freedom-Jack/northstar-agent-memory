"""Fixed-window reverse-lookup diagnosis. No labels are consumed during ranking."""
import argparse
from pathlib import Path
import sys
from collections import defaultdict

sys.path.insert(0, str(Path(__file__).resolve().parent))
from corpus import lab, read, HERE
from benchmark import Encoder, timing, c
from northstar_agent_memory import ranking


def rerank(anchor, rows, model, times):
    query = anchor["text"]
    original = [r["source_id"] for r in rows]

    def by_score(scores):
        return [original[i] for i in sorted(range(len(rows)), key=lambda j: -float(scores[j]))]

    def lexical():
        stripped = [{**row, "text": c._plain(row["text"])} for row in rows]
        return by_score(ranking._characters(c._plain(query), stripped))

    def legacy():
        order = [r["source_id"] for r in c.rank_candidates(query, c.prepare(rows), limit=16)]
        return order + [sid for sid in original if sid not in order]

    def merge(a, b):
        return sorted(original, key=lambda sid: a.index(sid) + b.index(sid))

    orders = dict(first=original, prefixless=lab.timed(times, "lexical", lexical),
                  discourse=lab.timed(times, "legacy", legacy))
    vec, = lab.timed(times, "query", model.encode, "query: ", [query])
    for key, prefix in [("e5", "passage: "), ("symmetric", "query: ")]:
        mat = lab.timed(times, key, model.encode, prefix, [r["text"] for r in rows])
        orders[key] = by_score(mat @ vec)
        orders["merge_" + key] = merge(orders["prefixless"], orders[key])
    return orders


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--e5", type=Path, required=True)
    args = p.parse_args()
    if args.out.exists() or not __debug__:
        p.error("use a fresh destination and keep assertions")
    model = Encoder(args.e5)
    aggregates = {}
    results = {}
    times = defaultdict(list)
    for label, corpus in read(HERE / "results.json")["corpora"].items():
        cards = corpus["cards"]
        counts = defaultdict(lambda: defaultdict(int))
        for case in corpus["cases"]:
            if not case["anchor"]:
                continue
            rows = [cards[sid] for sid in case["orders"]["characters"]]
            orders = rerank(cards[case["anchor"]], rows, model, times)
            for method, order in orders.items():
                assert set(order) == set(case["orders"]["characters"])
                counts[case["group"]][method] += order[:1] == case["want"]
            results.setdefault(label, {})[case["id"]] = dict(want=case["want"], orders=orders)
        aggregates[label] = dict(counts)
        print(label, dict(counts))
    lab.write(args.out, dict(provider_calls=0, total=aggregates, records=results, ms=timing(times), model=model.info))
