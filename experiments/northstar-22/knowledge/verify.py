"""Verify the reported counts, locators, windows and runtime decisions without loading E5."""
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from corpus import HERE, read, sizes, cases, sources
from benchmark import summary
from display import evaluate, ranking


def verify():
    if not __debug__:
        raise RuntimeError("keep assertions enabled")
    os.environ.pop("NORTHSTAR_E5_DIR", None)
    old = read(HERE / "baseline.json")
    final = read(HERE / "results-final.json")
    rerank = read(HERE / "followup.json")
    for data in (old, final, rerank):
        assert data["provider_calls"] == 0
    for n in sizes:
        inputs = sources(n)
        corpus = final["corpora"][str(n)]
        assert corpus["raw_inputs"] == len(inputs)
        assert corpus["turns"] == sum(len(s[2]) for s in inputs) == sum(corpus["maintained"])
        assert corpus["eligible"] == corpus["opened"]
        cards = corpus["cards"]
        assert len(cards) == n
        for sid, _, messages in inputs:
            if sid not in cards:
                continue
            card = cards[sid]
            body = messages[0][2]
            assert card["text"] == body[card["start"]:card["end"]]
            assert card["speaker"] == messages[0][1]
        assert corpus["summary"] == summary(corpus["cases"])
        for q, result in zip(cases(n), corpus["cases"], strict=True):
            assert {k: result[k] for k in q} == q
            anchor = cards.get(q["anchor"])
            rows = ranking.window(q["query"], list(cards.values()), anchor)
            assert [r["source_id"] for r in rows] == result["orders"]["characters"]
        for group, scores in rerank["total"][str(n)].items():
            for method, score in scores.items():
                assert score == sum(rerank["records"][str(n)][q["id"]]["orders"][method][:1] == q["want"]
                                    for q in cases(n) if q["group"] == group)
    delivery = evaluate(final, old, rerank["records"])
    assert delivery == read(HERE / "display-final.json")
    for corpus in delivery["corpora"].values():
        groups = corpus["groups"]
        assert all(v["shown_matched"] == v["n"] == 2 for v in groups["literal"].values())
        assert all(not v["shown"] for group in ("negative", "near", "new_negative")
                   for v in groups.get(group, {}).values())
    forms = read(HERE / "admission-final.json")
    for name, data in forms["modes"].items():
        counts = data["counts"]
        expected = 0 if name in ("question", "reported") else 12
        assert counts["available"] == expected
        assert counts["pairs"] == counts["top16"] == expected//2
        assert counts["sources_opened"] == counts["effective_sources"] == 12
        assert counts["maintained"] == sum(len(turns) for _, _, turns in data["inputs"])
        originals = {sid: turns[-1][-1] for sid, _, turns in data["inputs"]}
        opened = [r for case in data["cases"] for r in case["opened"]]
        assert counts["opened_again"] == len(opened)
        for r in data["cards"] + opened:
            assert r["speaker"] == "user" and r["stance"] == "unconfirmed"
            assert originals[r["source_id"]][r["start"]:r["end"]] == r["text"]
            assert "不做记录" not in r["text"]
    for name in ("default", "e5"):
        report = read(HERE / f"update-{name}.json")["snapshots"]
        original, = report["original"]["current"]
        edited, = report["edited"]["current"]
        restored, = report["restored"]["current"]
        assert edited["version"] == 2 and restored["version"] == 4
        assert original["text"] != edited["text"] == restored["text"]
        for key in ("retracted", "forgotten"):
            assert not report[key]["current"] and original["source_id"] not in report[key]["window"]
    print("Verified four corpus sizes, nine expression variants, reranking, delivery and update controls.")


if __name__ == "__main__":
    verify()
