"""Preregister and run an offline evidence-ID retrieval comparison on the fixed public test split."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import statistics
import sys
import tempfile
import time
from zipfile import ZipFile


WHEEL = "f402a1d7384019d1bb88e334e622284cc5be94bbf62ca38c385ede4f447589fd"
CORPUS = "d6f21ea9d60a0d56f34a05b609c79c88a451d2ae03597821ea3d5a9678c3a442"
SPLIT = "8fd4b297557ce5951b5ddba931fa2dc4ba59e2afd0851eb9832d4b1d608426dd"
ARMS = ("product", "bm25_8k", "bm25_equal_turns")
BUDGET = 8000


def digest(data):
    return hashlib.sha256(data).hexdigest()


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write_new(path, obj):
    with path.open("x", encoding="utf-8") as out:
        json.dump(obj, out, indent=2)
        out.write("\n")


def restrict(module_root):
    sys.path.insert(0, str(module_root))
    import northstar_agent_memory
    if Path(northstar_agent_memory.__file__).resolve().parent != Path(module_root) / "northstar_agent_memory":
        raise RuntimeError("the loaded package is not the verified extracted wheel")

    def offline(event, args):
        if event in {"socket.connect", "socket.getaddrinfo"}:
            raise RuntimeError("network access is disabled for this offline measurement")
        if event == "subprocess.Popen":
            executable = Path(args[0]).stem.lower()
            if executable != "git":
                raise RuntimeError(f"unexpected child process during retrieval: {executable}")
    sys.addaudithook(offline)


def release_only(path):
    for name, module in tuple(sys.modules.items()):
        if name == "northstar_agent_memory" or name.startswith("northstar_agent_memory."):
            if not Path(module.__file__).resolve().is_relative_to(path):
                raise RuntimeError(f"nonrelease module: {name}")


def measure(pair):
    query, sources = pair
    from northstar_agent_memory import __file__ as package_file
    from northstar_agent_memory.eval import baselines as bm
    from northstar_agent_memory.eval.delivery import retrieve
    from northstar_agent_memory.eval.tokens import estimate_tokens, fit_to_budget
    if any(s.meta or any(m.meta for m in s.messages) for s in sources):
        raise RuntimeError("metadata crossed the candidate boundary")
    # No item ID, abstention flag, reference answer, evidence annotations or question type reaches a candidate.
    start = time.perf_counter()
    packet = retrieve(sources, "study", query, mode="pull", read=True, budget=BUDGET)
    product_s = time.perf_counter() - start
    work = packet.stats["maintenance"]
    if any(r["calls"] or r["cost_usd"] or r["input_tokens"] or r["output_tokens"] for r in work):
        raise RuntimeError("maintenance reported nonzero model use")
    start = time.perf_counter()
    rounds = [r for s in sources for r in bm.rounds_of(s)]
    order = bm.bm25_rank([r.text for r in rounds], query)
    fitted = fit_to_budget(order, BUDGET, key=lambda k: rounds[k].render() + "\n\n")
    full_text, full_ids = bm._context_of([rounds[k] for k in sorted(fitted.blocks)], fitted)
    ranked_ids = [mid for k in order for mid in rounds[k].message_ids]
    ids = list(dict.fromkeys(packet.message_ids))
    equal = ranked_ids[:len(ids)]
    times = {"product_total_s": product_s, "preparation_s": packet.stats["maintenance_s"],
             "product_query_s": packet.stats["retrieval_s"], "bm25_total_s": time.perf_counter() - start}
    tokens = {"product": estimate_tokens(packet.text), "bm25_8k": estimate_tokens(full_text)}
    if max(tokens.values()) > BUDGET or len(set(equal)) != len(ids):
        raise RuntimeError("context budget or matched-turn invariant violated")
    release_only(Path(package_file).resolve().parent.parent)
    return dict(zip(ARMS, (ids, full_ids, equal))), times, tokens


def score(item, visible, result):
    selected, times, tokens = result
    gold = set(item.evidence_message_ids)
    relevant = visible & gold
    all_turns = sum(len(s.messages) for s in item.haystack)
    row = {"key": digest(item.id.encode()), "abstention": item.abstention, "type": item.question_type,
           "visible_turns": len(visible), "future_turns": all_turns - len(visible),
           "observable_gold": len(relevant), "future_gold": len(gold - visible),
           "times": times, "tokens": tokens, "arms": {}}
    for name, ids in selected.items():
        ids = set(ids)
        if ids - visible:
            raise RuntimeError("a delivered source falls outside the cutoff")
        row["arms"][name] = {"hits": len(ids & relevant), "delivered": len(ids),
                             "all": bool(relevant) and relevant <= ids}
    return row


def summarize(rows):
    eligible = [r for r in rows if not r["abstention"] and r["observable_gold"]]
    excluded = [r for r in rows if not r["abstention"] and not r["observable_gold"]]

    def by_arm(group):
        result = {}
        for name in ARMS:
            a = [r["arms"][name] for r in group]
            result[name] = {"hits": sum(v["hits"] for v in a), "all_evidence_items": sum(v["all"] for v in a),
                            "selected_turns": sum(v["delivered"] for v in a), "nonempty": sum(bool(v["delivered"]) for v in a)}
        return result

    return {"total": len(rows), "eligible_nonabstention": len(eligible),
            "nonabstention_future_only": sum(bool(r["future_gold"]) for r in excluded),
            "nonabstention_without_marks_anywhere": sum(not r["future_gold"] for r in excluded),
            "abstention_count": sum(r["abstention"] for r in rows),
            "abstention_with_observable_marks": sum(r["abstention"] and bool(r["observable_gold"]) for r in rows),
            "visible_turns_over_question_histories": sum(r["visible_turns"] for r in rows),
            "items_containing_future_turns": sum(bool(r["future_turns"]) for r in rows),
            "removed_future_turns": sum(r["future_turns"] for r in rows),
            "items_with_future_marks": sum(bool(r["future_gold"]) for r in rows),
            "removed_future_marks": sum(r["future_gold"] for r in rows),
            "visible_marked_turn_occurrences_on_eligible": sum(r["observable_gold"] for r in eligible),
            "eligible": by_arm(eligible), "abstention_packet_diagnostic": by_arm([r for r in rows if r["abstention"]]),
            "by_eligible_question_type": {
                t: {"items": len(g), "marks": sum(r["observable_gold"] for r in g), "arms": by_arm(g)}
                for t in sorted({r["type"] for r in eligible}) if (g := [r for r in eligible if r["type"] == t])},
            "release_token_estimate_all_items": {k: {"total": sum(r["tokens"][k] for r in rows),
                "max": max(r["tokens"][k] for r in rows)} for k in ("product", "bm25_8k")},
            "wall_seconds_under_concurrent_load": {k: {"median": round(statistics.median(r["times"][k] for r in rows), 4),
                "sum": round(sum(r["times"][k] for r in rows), 3)} for k in rows[0]["times"]}}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=("freeze", "measure"))
    p.add_argument("wheel", type=Path)
    p.add_argument("dataset", type=Path)
    p.add_argument("protocol", type=Path)
    p.add_argument("--local-rows", type=Path)
    p.add_argument("--aggregate", type=Path)
    p.add_argument("--jobs", type=int, default=3)
    args = p.parse_args()
    if sha(args.wheel) != WHEEL or sha(args.dataset) != CORPUS:
        raise ValueError("candidate wheel or dataset differs from prior commitments")
    manifest = {"wheel_sha256": WHEEL, "dataset_sha256": CORPUS, "dev_and_test_split_sha256": SPLIT,
                "driver_sha256": sha(Path(__file__)), "release": "LongMemEval S cleaned, fixed 202 test IDs",
                "type": "prospective source-ID retrieval only", "token_budget": BUDGET, "candidate_tuning_after_this_run": False,
                "arms": list(ARMS), "query": "explicit pull; local maintenance; no prompt, answer, external model or judge",
                "primary": "all observable marked turns and micro marked-turn hits for nonabstention cases with >=1 observable mark",
                "comparators": "BM25 on identical visible rounds; frozen 8000 estimated tokens and separately each product packet's unique turn count",
                "secondary": "all denominators, per-type outcomes, future exclusions, abstention packet lengths, release estimates, preparation and query times",
                "limits": "ID overlap does not test semantic sufficiency, answer accuracy, or proper refusal. No tuning to these aggregates; same frozen candidate may later be judged separately."}
    if args.stage == "freeze":
        write_new(args.protocol, {**manifest, "frozen_utc": datetime.now(timezone.utc).isoformat()})
        return
    before = json.loads(args.protocol.read_text(encoding="utf-8"))
    if any(before[k] != v for k, v in manifest.items()):
        raise RuntimeError("preregistration differs from actual run")
    if not args.local_rows or not args.aggregate or args.aggregate.exists() or not 1 <= args.jobs <= 8:
        raise ValueError("supply private resumable --local-rows and a new --aggregate output")
    start = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="ns-public-study-") as folder:
        root = Path(folder).resolve()
        package = root / "wheel"
        with ZipFile(args.wheel) as z:
            z.extractall(package)
            entries = [n for n in z.namelist() if n.startswith("northstar_agent_memory/") and not n.endswith("/")]
            if not all((package / n).read_bytes() == z.read(n) for n in entries):
                raise RuntimeError("wheel extraction differs")
        sys.path.insert(0, str(package))
        os.environ.update(NORTHSTAR_HOME=str(root / "synthetic-profile"), NORTHSTAR_TEST_MODE="1")
        os.environ.pop("NORTHSTAR_EVAL_HOME", None)
        from northstar_agent_memory import config
        from northstar_agent_memory.eval import longmemeval as lme
        from northstar_agent_memory.eval.delivery import observed
        cfg = config.load()["eval"]
        groups = lme.select(lme.to_items(lme.load(args.dataset)), cfg["longmemeval"], int(cfg["seed"]))
        split = {s: [i.id for i in items] for s, items in groups.items()}
        if digest(json.dumps(split, sort_keys=True).encode()) != SPLIT or len(groups["test"]) != 202 or cfg["token_budget"] != BUDGET:
            raise RuntimeError("actual split or context budget differs")
        release_only(package)
        keys = {digest(i.id.encode()) for i in groups["test"]}
        frozen = sha(args.protocol)
        args.local_rows.parent.mkdir(exist_ok=True, parents=True)
        rows = []
        if args.local_rows.exists():
            rows = [json.loads(line) for line in args.local_rows.read_text(encoding="utf-8").splitlines()]
        done = {r["key"] for r in rows}
        if len(rows) != len(done) or done - keys or any(r["protocol_sha256"] != frozen for r in rows):
            raise RuntimeError("private replay ledger is incompatible")
        todo = [i for i in groups["test"] if digest(i.id.encode()) not in done]
        prefixes = [observed(i.haystack, i.question_date) for i in todo]
        with ProcessPoolExecutor(args.jobs, initializer=restrict, initargs=(package,)) as pool:
            results = pool.map(measure, ((i.question, prefix) for i, prefix in zip(todo, prefixes)), buffersize=args.jobs * 2)
            with args.local_rows.open("a", encoding="utf-8") as out:
                for item, prefix, result in zip(todo, prefixes, results, strict=True):
                    visible = {m.id for s in prefix for m in s.messages}
                    row = {**score(item, visible, result), "protocol_sha256": frozen}
                    out.write(json.dumps(row, separators=(",", ":")) + "\n")
                    out.flush()
                    rows.append(row)
                    if len(rows) % 20 == 0:
                        print(f"{len(rows)}/202 complete", flush=True)
        if len(rows) != 202 or {r["key"] for r in rows} != keys:
            raise RuntimeError("incomplete cohort")
        aggregate = {"protocol_sha256": frozen, "wheel_sha256": WHEEL, "verified_package_files": len(entries),
                     "private_scoring_rows_sha256": sha(args.local_rows), "completed_utc": datetime.now(timezone.utc).isoformat(),
                     "parallel_workers": args.jobs, "prior_completed_rows": len(done), "elapsed_s_this_run": round(time.monotonic()-start, 3),
                     "reported_maintenance_model_calls": 0, "answerer_calls": 0, "judge_calls": 0, "metered_usd": 0,
                     "candidate_network_and_model_processes_blocked": True, **summarize(rows)}
        write_new(args.aggregate, aggregate)
        print("Completed offline cohort; wrote aggregate only.")


if __name__ == "__main__":
    main()
