"""Single project, no cached documents. Measure changes through real product entry points."""
import argparse
from collections import defaultdict
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from corpus import sources, cases, lab
from benchmark import memory, stable
from northstar_agent_memory import analogy, comparison, ranking
from northstar_agent_memory.forgetting import forget_source


def run(tmp, model):
    root, p, _ = lab.project_at(tmp)
    times = defaultdict(list)
    out = {"memory_bytes": {"before": memory()}, "ms": times, "snapshots": {}, "provider_calls": 0}
    lab.timed(times, "ingest", lab.ingest, root, p, sources(57))
    probe = cases(57)[0]
    sid = probe["want"][0]

    def snapshot(name):
        pool = lab.timed(times, name + ".pool", comparison.evidence_pool, root, p, {}, "owner")
        rows = lab.timed(times, name + ".window", analogy.window, probe["query"], pool)
        result = lab.timed(times, name + ".compare", lab.call, root, p, "compare", query=probe["query"])
        target = [r for r in pool if r["source_id"] == sid]
        out["snapshots"][name] = dict(current=[stable(r) for r in target],
            window=[r["source_id"] for r in rows], status=result["status"],
            opened=[stable(r) for r in result["items"] or result.get("hints", [])])
        out["memory_bytes"][name] = memory()
        return target

    old, = snapshot("original")
    if model:
        assert ranking._encoder.cache_info().currsize == 1
    lab.timed(times, "replace", lab.call, root, p, "correct", item_id=old["id"], expected_version=1,
              action="replace", text="我决定这个月先收集档案，整理工作推迟到下个月。")
    edited, = snapshot("edited")
    assert edited["version"] == 2 and edited["basis"] == "revision" and old["text"] not in str(edited)
    lab.timed(times, "retract", lab.call, root, p, "correct", item_id=old["id"], expected_version=2,
              action="retract")
    assert not snapshot("retracted")
    lab.timed(times, "undo", lab.call, root, p, "correct", item_id=old["id"], expected_version=3,
              action="undo")
    restored, = snapshot("restored")
    assert restored["text"] == edited["text"] and restored["version"] == 4
    lab.timed(times, "forget", forget_source, root, p, sid)
    assert not snapshot("forgotten")
    for name, snap in out["snapshots"].items():
        if name != "original":
            assert old["text"] not in str(snap)
        if name in ("retracted", "forgotten"):
            assert sid not in snap["window"] and all(r["source_id"] != sid for r in snap["opened"])
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--e5", type=Path)
    args = ap.parse_args()
    if not __debug__ or args.out.exists():
        ap.error("keep assertions and use a new output")
    for k in list(os.environ):
        if k.startswith("NORTHSTAR_"):
            del os.environ[k]
    os.environ.update(NORTHSTAR_COMPARE="1", NORTHSTAR_DISCOVERY="1")
    if args.e5:
        os.environ["NORTHSTAR_E5_DIR"] = str(args.e5.resolve())
    with lab.temporary() as tmp:
        report = run(tmp, bool(args.e5))
    print(report["ms"])
    lab.write(args.out, report)
