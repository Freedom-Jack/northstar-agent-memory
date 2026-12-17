"""Apply the same offline presentation policy to each recorded equal-budget window."""
import argparse
from collections import Counter, defaultdict
import hashlib
import inspect
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from corpus import HERE, read, lab
from northstar_agent_memory import discovery, ranking


def digest(module):
    return hashlib.sha256(inspect.getsource(module).encode("utf8")).hexdigest()


def evaluate(archive, baseline, followup):
    by_size = {}
    for size, corpus in archive["corpora"].items():
        cards = corpus["cards"]
        old = baseline["corpora"][size]
        grouped = defaultdict(lambda: defaultdict(Counter))
        cases = []
        for row, before in zip(corpus["cases"], old["cases"], strict=True):
            assert before["id"] == row["id"] and before["query"] == row["query"]
            for method, order in before["orders"].items():
                assert order == row["orders"][method]
            if row["anchor"]:
                assert set(row["orders"]["serving"]) == set(row["orders"]["characters"])
                assert row["orders"]["serving"] == followup[size][row["id"]]["orders"]["merge_e5"]
            else:
                assert row["orders"]["serving"] == row["orders"]["fill_e5"]
            question, want = row["query"], set(row["want"])
            anchor = cards.get(row["anchor"])
            outputs = {}
            for method in ("product", "characters", "e5", "fill_e5", "serving"):
                window = [cards[sid] for sid in row["orders"][method]]
                assert len(window) <= 16
                shown = discovery.align(question, window, anchor)
                choices = shown["items"] if shown else ranking.leads(question, window, anchor)
                ids = [r["source_id"] for r in choices if r != anchor]
                assert len(ids) <= (1 if anchor else 2)
                if shown:
                    for text in shown["comparison"].values():
                        for quote in re.findall("「([^」]+)」", text):
                            assert any(quote in r["text"] for r in choices), (row["id"], quote)
                    assert len(choices) == 2 and len({r["message_id"] for r in choices}) == 2
                outputs[method] = dict(shown=bool(shown), ids=ids,
                                       comparison=shown["comparison"] if shown else None)
                result = grouped[row["group"]][method]
                result.update(n=1, shown=int(bool(shown)),
                              shown_matched=int(bool(shown) and set(ids) == want),
                              shown_mismatch=int(bool(shown) and set(ids) != want),
                              abstain=int(not shown), any_lead=int(not shown and bool(ids)),
                              all_leads_matched=int(bool(want) and not shown and set(ids) == want))
            cases.append(dict(id=row["id"], group=row["group"], want=row["want"], outputs=outputs))
        by_size[size] = dict(groups=grouped, cases=cases)
        print(size, {g: dict(r["serving"]) for g, r in grouped.items()})
    return dict(method="deterministic offline presentation, recorded source windows", provider_calls=0,
                modules={m.__name__: digest(m) for m in (discovery, ranking)}, corpora=by_size)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path)
    p.add_argument("--check", type=Path)
    args = p.parse_args()
    if not __debug__ or bool(args.out) == bool(args.check):
        p.error("select either --out or --check and keep assertions")
    data = evaluate(read(HERE / "results-final.json"), read(HERE / "baseline.json"),
                    read(HERE / "followup.json")["records"])
    if args.out:
        lab.write(args.out, data)
    else:
        assert data == read(args.check)
