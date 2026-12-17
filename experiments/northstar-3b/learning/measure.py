"""Re-run the visible paired study, optionally loading a separately restored source tree."""
from argparse import ArgumentParser
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from re import findall
import sys
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PUBLIC = ROOT / "experiments/northstar-22"
parser = ArgumentParser(description=__doc__)
parser.add_argument("--src", type=Path, default=ROOT/"src")
parser.add_argument("--out", type=Path, required=True)
parser.add_argument("--density-only", action="store_true")
parser.add_argument("--e5", type=Path)
args = parser.parse_args()
if not __debug__ or args.out.exists() or (args.e5 and not args.density_only):
    parser.error("Keep assertions, specify an unused output file. E5 is a separate density arm.")
for key in list(os.environ):
    if key.startswith(("NORTHSTAR_", "OPENAI_", "ANTHROPIC_", "CODEX_")):
        os.environ.pop(key)
os.environ.update(NORTHSTAR_DISCOVERY="1", NORTHSTAR_TRAJECTORY="1")
sys.path[:0] = [str(args.src.resolve()), str(HERE), str(PUBLIC)]
import northstar_agent_memory
from northstar_agent_memory import comparison, product, analogy, ranking, reasoning, discovery
from northstar_agent_memory.core import vault
from cases import PAIRS, NEGATIVE, sources
from trial import QUESTION, EARLY, LATE, setup, conversation, goals, series, READER
assert Path(northstar_agent_memory.__file__).resolve().parent.parent == args.src.resolve()


def digest(path):
    return sha256(Path(path).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def shorthand(card):
    return {k: v for k, v in card.items() if k not in ("id", "scope", "recorded_at")}


def ids(rows, anchor):
    return [row["source_id"] for row in rows if row != anchor]


def show(q, rows, anchor=None):
    # The default branch of discovery.decide has no registered model or network.
    result = discovery.decide(HERE, "synthetic", "replay", q, rows, anchor,
                              lambda: True, single_project=False)
    got = result["items"] or result.get("hints", [])
    why = result["comparison"]
    if why:
        assert all(len(t) <= 220 for t in why.values())
        for quote in findall(r"「([^」]+)」", str(why)):
            assert any(quote in row["text"] for row in got), quote
    return dict(ids=ids(got, anchor), status=result["status"], basis=result.get("basis"), why=why)


def score(q, want, pool, *, anchor=None, lookup=None, required=()):
    target = set(want)
    usable = [r for r in pool if r != anchor]
    by_time = sorted(usable, key=lambda r: (r["occurred_at"], r["source_id"]), reverse=True)
    simple = comparison.rank_raw(q, usable, 16)
    start = perf_counter()
    window = analogy.window(q, pool, anchor)
    seconds = perf_counter() - start
    display = show(q, window, anchor)
    k = 1 if anchor else 2
    assert len(window) <= 16 and len(display["ids"]) <= k
    entry = dict(q=q, want=want, anchor=anchor and anchor["source_id"], bm25=ids(simple, anchor),
                 latest=ids(by_time[:16], anchor), actual=ids(window, anchor),
                 display=display, rank_ms=round(1000 * seconds, 3))
    # The old source-level labels are meaningful only for the single-card density sets.
    if lookup:
        call, original = lookup
        params = {"item_id":anchor["id"], "expected_version":anchor["version"]} if anchor else {"query":q}
        start = perf_counter()
        actual = call("compare", **params)
        entry["elapsed_ms"] = round(1000*(perf_counter()-start), 2)
        rows = actual["items"] or actual.get("hints", [])
        assert display["ids"] == ids(rows, anchor) and display["why"] == actual["comparison"]
        entry["opened"] = [shorthand(row) for row in rows]
        for row in rows:
            original(row)
        if required:
            entry["complete"] = all(any(text in r["text"] for r in rows) for text in required)
            gold = [next((r for r in pool if text in r["text"]), None) for text in required]
            # Use original verbatim passages for localization even if old passage extraction lost one.
            direct = []
            for sid, text, card in zip(want, required, gold, strict=True):
                direct.append(card or dict(text=text, source_id=sid, message_id=sid+"-0",
                                           attribution="archived_user_turn", speaker="user"))
            entry["provided"] = show(q, direct)
    if target and lookup is None:
        entry["provided"] = show(q, [next(r for r in usable if r["source_id"] == sid) for sid in want], anchor)
    return entry


def project(folder, records, questions, reverse=False):
    process = product.after_capture
    def drain(root, p):
        for _ in range(15):
            batch = process(root, p)
            assert not batch["calls"] and not batch["errors"]
            if not batch["pending"]:
                return batch
        raise AssertionError("maintenance still pending")
    with patch.object(product, "after_capture", drain):
        root, p, _ = setup(folder, records, plan=False)
    os.environ.pop("NORTHSTAR_REASONING", None)
    assert vault.verify(root) and not reasoning.allowed(root, p)
    def call(tool, **kw):
        return product.tool_call(root, p, tool, kw, session=READER)
    def original(row):
        mid = row["message_id"]
        msg, = call("source", source_id=row["source_id"], message_id=mid)["messages"]
        assert msg["speaker"] == row["speaker"] and msg["text"][row["start"]:row["end"]] == row["text"]
    for sid, _, turns in records:
        observed = call("source", source_id=sid)["messages"]
        assert [(r["speaker"], r["text"]) for r in observed] == [
            ("user" if who == "paste" else who, text) for _, who, text in turns]
    pool = comparison.evidence_pool(root, p, {}, READER)
    for r in pool:
        original(r)
    out = dict(vault=True, maintained=sum(len(t) for _,_,t in records),
               originals_verified=len(records), cards=[shorthand(r) for r in pool], rows=[])
    for q, want, required in questions:
        out["rows"].append(score(q, want, pool, lookup=(call, original), required=required))
    if reverse:
        out["reverse"] = []
        for _, want, required in questions:
            for i, sid in enumerate(want):
                other = [want[1-i]]
                a = next((r for r in pool if r["source_id"] == sid and required[i] in r["text"]), None)
                out["reverse"].append(score(a["text"], other, pool, anchor=a, lookup=(call, original))
                                      if a else dict(anchor=sid, want=other, failed="incomplete anchor"))
    return out


def live(folder):
    questions = []
    for i, (a, b, q, _) in enumerate(PAIRS):
        questions.append((q, [f"note-{i}", f"note-{i+len(PAIRS)}"], [a.split("” ")[-1], b]))
    questions.extend((q, [], []) for q in NEGATIVE)
    new = project(folder/"new", sources(), questions, reverse=True)
    print("new", [r["display"]["ids"] for r in new["rows"]], flush=True)
    m = goals()["m2"]
    changed = LATE.replace("因为要降低返工成本","免得做完了才发现得从头再来")
    paraphrase = "新课怕白做一大堆，先给几个人讲一遍再打磨，还是开讲前把每一页都检查好？"
    phrasing = []
    for i, late in enumerate((LATE, changed)):
        records = [("print", "印刷", [(1, "user", EARLY)]), ("class", "教案", [(4321, "user", late)]),
                   conversation(m[:1]+series(150)+m[1:])]
        qs = [(q, ["print", "class"], [EARLY, late.splitlines()[0]]) for q in (QUESTION, paraphrase)]
        result = project(folder/f"phrasing-{i}", records, qs)
        print("phrasing", [(r["display"]["ids"],r["display"]["status"]) for r in result["rows"]], flush=True)
        phrasing.append(result)
    return dict(dev=new, phrasing=phrasing)


def replay():
    # Same five subsets and questions as s22-density.py. No external directory required.
    source = json.loads((PUBLIC/"knowledge/confirmed.json").read_text(encoding="utf8"))["corpora"]
    main = source["109"]
    cards = main["cards"]
    probes = [c for c in main["cases"] if c["group"] == "new"]
    target = {sid for case in probes for sid in case["want"]}
    old = sorted([sid for sid in cards if not sid.startswith("sample-")],
                 key=lambda sid: sha256(cards[sid]["text"].encode()).hexdigest())
    near = set(cards)-target-set(old)
    assert (len(target), len(old), len(near)) == (12,61,36)
    sets = {"baseline16":target|set(old[:4]), "background48":target|set(old[:36]),
            "neighbors48":target|near, "background73":target|set(old), "full109":set(cards)}
    results = {}
    for name, selected in sets.items():
        pool = [dict(row,id=k) for k, row in cards.items() if k in selected]
        rows = [score(c["query"], c["want"], pool) for c in probes]
        print(name, sum(set(r["want"]) <= set(r["actual"]) for r in rows), flush=True)
        results[name] = rows
    if not args.e5:
        for size in ("57", "109"):
            library = source[size]
            pool = {k: dict(row,id=k) for k, row in library["cards"].items()}
            rows = []
            for c in library["cases"]:
                r = score(c["query"], c["want"], list(pool.values()), anchor=pool.get(c["anchor"]))
                rows.append(dict(group=c["group"], name=c["id"], **r))
            results[size] = rows
    return results


start = perf_counter()
result = dict(synthetic=True, online_calls=0, e5=bool(args.e5),
              scripts={name:digest(HERE/name) for name in ("measure.py", "cases.py", "protocol.md")},
              sources={m.__name__:digest(m.__file__) for m in (comparison, product, analogy, ranking, discovery)})
if not args.density_only:
    with TemporaryDirectory(prefix="ns-learning-") as temp:
        result.update(live(Path(temp)))
if args.e5:
    os.environ["NORTHSTAR_E5_DIR"] = str(args.e5.resolve())
    original_encoder = ranking._semantic
    sizes = []
    def checked(query, cards, folder):
        scores = original_encoder(query, cards, folder)
        sizes.append(len(scores))
        return scores
    ranking._semantic = checked
result["replay"] = replay()
if args.e5:
    assert sizes == [k for k in (16,48,48,73,109) for _ in range(6)]
    result["encoder_sizes"] = sizes
result["seconds"] = round(perf_counter()-start, 3)
assert result["seconds"] <= 1800
with args.out.open("x", encoding="utf8", newline="\n") as out:
    json.dump(result, out, ensure_ascii=False, indent=2)
    out.write("\n")
