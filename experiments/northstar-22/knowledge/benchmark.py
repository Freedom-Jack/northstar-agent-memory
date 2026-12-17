"""Measure candidate recall, not interpretation. Runs offline in synthetic projects."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from math import log
import os
from pathlib import Path
import re
from statistics import median
import sys
from time import perf_counter
import unicodedata

sys.path.insert(0, str(Path(__file__).resolve().parent))
from corpus import cases, sources, sizes, lab
from retrieval import Encoder
from northstar_agent_memory import comparison as c, analogy


def memory():
    """Working set and peak in bytes for this *whole process*, including the runtime."""
    if sys.platform != "win32":
        return None
    import ctypes as ct
    from ctypes.wintypes import DWORD, HANDLE
    class Counters(ct.Structure):
        _fields_ = [("cb", DWORD), ("faults", DWORD), ("peak", ct.c_size_t),
                    ("working", ct.c_size_t), ("other", ct.c_size_t * 6)]
    data = Counters()
    function = ct.windll.psapi.GetProcessMemoryInfo
    function.argtypes = [HANDLE, ct.POINTER(Counters), DWORD]
    assert function(HANDLE(-1), ct.byref(data), ct.sizeof(data))
    return dict(working=data.working, peak=data.peak)


def dedup(pool):
    seen = set()
    for row in sorted(pool, key=analogy._key):
        fingerprint = c._fingerprint(row["text"])
        if fingerprint and fingerprint not in seen:
            seen.add(fingerprint)
            yield row


def char_rank(cards):
    def terms(text):
        t = re.sub(r"[\W_]", "", unicodedata.normalize("NFKC", text).casefold())
        return Counter(t[i:i+sz] for sz in (1, 2) for i in range(len(t) - sz + 1))
    df = Counter()
    for row in cards:
        df.update(terms(row["text"]).keys())

    def vector(txt):
        vals = {w: log((len(cards)+1)/(1+df[w])) * (1+log(n)) for w, n in terms(txt).items()}
        norm = sum(v*v for v in vals.values()) ** .5 or 1
        return {k: v/norm for k, v in vals.items()}
    documents = [vector(r["text"]) for r in cards]

    def rank(txt):
        v = vector(txt)
        return [sum(t * vv.get(k, 0) for k, t in v.items()) for vv in documents]
    return rank


def summary(probes):
    report = {}
    for group in sorted({q["group"] for q in probes}):
        rows = [q for q in probes if q["group"] == group]
        tally = report[group] = {"n": len(rows)}
        for method in rows[0]["orders"]:
            orders = [(set(q["want"]), q["orders"][method]) for q in rows]
            tally[method] = dict(returned=sum(len(got) for _, got in orders),
                                 found=[sum(bool(need) and need <= set(got[:n])
                                            for need, got in orders) for n in (1, 2, 8, 16)],
                                 missing=[q["id"] for q in rows if set(q["want"])-set(q["orders"][method])])
    return report


def timing(stats):
    return {name: dict(n=len(values), median=round(median(values), 3), total=round(sum(values), 3))
            for name, values in stats.items()}


def stable(row):
    return {k: v for k, v in row.items() if k not in {"id", "scope", "recorded_at"}}


def run(d, size, model, *, candidate):
    times = defaultdict(list)
    root, p, _ = lab.project_at(d)
    inputs = sources(size)
    passes = [lab.timed(times, "ingest", lab.ingest, root, p, inputs[j:j+80])
              for j in range(0, len(inputs), 80)]
    pool = lab.timed(times, "pool", c.evidence_pool, root, p, {}, "owner")
    cards = list(dedup(pool))
    assert len(cards) == size, (size, len(cards), [x[0] for x in inputs if x[0] not in {r["source_id"] for r in pool}])
    by_id = {row["source_id"]: row for row in cards}
    assert len(by_id) == size
    assert not set(by_id).intersection({"s13", "s23"})
    for row in pool:
        msg, = lab.call(root, p, "source", source_id=row["source_id"], message_id=row["message_id"])["messages"]
        assert msg["speaker"] == row["speaker"] and msg["text"][row["start"]:row["end"]] == row["text"]
        assert row["attribution"] == {"s20": "adopted_assistant", "s22": "archived_user_turn"}.get(
            row["source_id"], "user_stated"), row
    sources_text = [x["text"] for x in cards]
    rank_char = lab.timed(times, "characters.fit", char_rank, cards)
    if model:
        mat = lab.timed(times, "e5.fit", model.encode, "passage: ", sources_text)
        symmetric = lab.timed(times, "symmetric.fit", model.encode, "query: ", sources_text)
    probes = cases(size)
    for case in probes:
        q = case["query"]
        anchor = by_id.get(case["anchor"])
        usable = [r for r in cards if r != anchor]

        def rank(scores):
            return c._distinct([(float(s), r) for s, r in zip(scores, cards) if r != anchor], 16)

        methods = {}
        bm = lab.timed(times, "bm25", c.rank_raw, q, usable, 16)
        methods["product"] = (bm + [row for row in usable if row not in bm])[:16]
        methods["bm25"] = bm
        methods["characters"] = lab.timed(times, "characters", lambda: rank(rank_char(q)))
        if model:
            vec, = lab.timed(times, "encode_question", model.encode, "query: ", [q])
            methods["e5"] = lab.timed(times, "e5.rank", lambda: rank(mat @ vec))
            methods["symmetric"] = lab.timed(times, "symmetric.rank", lambda: rank(symmetric @ vec))
            methods["fill_e5"] = (bm + [r for r in methods["e5"] if r not in bm])[:16]
        if candidate:
            methods["serving"] = lab.timed(times, "serving", analogy.window, q, pool, anchor)
        else:
            assert analogy.window(q, pool, anchor) == methods["product"]
        case.update(orders={k: [r["source_id"] for r in rows] for k, rows in methods.items()})
        assert all(len(order) == len(set(order)) <= 16 and case["anchor"] not in order
                   for order in case["orders"].values())
    total = summary(probes)
    print(size, {group: {k: v["found"][-1] for k,v in data.items() if k != "n"}
                 for group, data in total.items() if group not in ("negative", "new_negative", "near")}, flush=True)
    return dict(raw_inputs=len(inputs), turns=sum(len(x[2]) for x in inputs), maintained=passes,
                current_records=len(lab.product._records(root, [p], {}, p, "owner")),
                eligible=len(pool), opened=len(pool), cards={sid: stable(v) for sid, v in by_id.items()},
                cases=probes, summary=total, ms=timing(times), memory_bytes=memory())


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--candidate", action="store_true")
    parser.add_argument("--e5", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if not __debug__ or args.out.exists():
        parser.error("keep assertions and select an unused output")
    for key in list(os.environ):
        if key.startswith("NORTHSTAR_"):
            del os.environ[key]
    if args.candidate:
        os.environ.update(NORTHSTAR_COMPARE="1", NORTHSTAR_DISCOVERY="1")
        if args.e5:
            os.environ["NORTHSTAR_E5_DIR"] = str(args.e5.resolve())
    out = dict(python=sys.version, candidate=args.candidate, synthetic=True, generation_calls=0,
               provider_calls=0, before_model_bytes=memory(), found_at=[1, 2, 8, 16])
    encoder = Encoder(args.e5) if args.e5 else None
    out.update(after_model_bytes=memory(), model=encoder.info if encoder else None)
    with lab.temporary() as tmp:
        out["corpora"] = {str(n): run(tmp / str(n), n, encoder, candidate=args.candidate) for n in sizes}
    lab.write(args.out, out)
