"""One-factor local ablation over already verified real tool receipts. No CLI or network provider."""
import argparse
import json
from pathlib import Path
import sys
from time import monotonic

sys.path.insert(0, str(Path(__file__).resolve().parent))
import verify
from verify import lab


def packet(event, case):
    original = verify.confirm(event, case, False, True)
    traces = event["scripted_responses"]
    rows = traces[1]["ranked"]
    comparison = traces[1].get("inference")
    expanded = []
    for index, (item, ref) in enumerate(zip(event["delivered"], rows, strict=True)):
        fields = {k:ref[k] for k in ("kind", "status", "attribution") if k in ref}
        row = {**item, **fields}
        if not index and comparison:
            row["comparison"] = {k:comparison[k] for k in ("status", "boundary") if k in comparison}
        assert len(json.dumps(row, ensure_ascii=False)) <= 320
        assert item["text"] == row["text"] and item["attribution"] == row["attribution"]
        expanded.append(row)
    updated = lab.wire.question_packet(case["question"], expanded)
    assert updated["messages"][0] == original["messages"][0]
    assert expanded or updated == original
    return updated


def study(run):
    for event in run["results"]:
        if event["arm"] == "enhanced":
            yield packet(event, lab.CASES[event["case"]])


def verify_run(path):
    run = verify.read(path)
    assert run["candidate"] == lab.host.identity()
    assert all(value == lab.digest(lab.HERE / key) for key, value in run["inputs"].items())
    standard = verify.read(lab.HERE / "candidate.json")
    assert len(run["generations"]) == len(lab.CASES) == len(run["answers"])
    for req, entry, answer in zip(study(standard), run["generations"], run["answers"], strict=True):
        assert verify.generation(entry, req) == answer and len(answer["answer"]) <= 250
    print("Structure only", run["seconds"], "seconds", len(run["answers"]), "generations")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--models", type=Path)
    args = parser.parse_args()
    if not __debug__:
        parser.error("assertions required")
    if not args.out and not args.models:
        verify_run(lab.HERE / "structure.json")
    else:
        if not args.out or not args.models or args.out.exists():
            parser.error("new output and pinned local files required")
        lab.initialize()
        standard = verify.host(lab.HERE / "candidate.json")
        packets = list(study(standard))
        start = monotonic()
        report = dict(candidate=lab.host.identity(), synthetic=True, online=0, generations=[], answers=[],
                      inputs={n:lab.digest(lab.HERE/n) for n in ("structure.py", "structure-protocol.md", "candidate.json")})
        try:
            with lab.local_model.run(args.models, report["generations"].append, 4) as infer:
                for req in packets:
                    result = infer(req)
                    report["answers"].append(result)
                    print(result, flush=True)
            report["cleaned"] = True
        finally:
            report.update(end=lab.host.identity(), seconds=round(monotonic()-start, 3))
            with args.out.open("x", encoding="utf8", newline="\n") as f:
                json.dump(report, f, ensure_ascii=False, indent=2)
                f.write("\n")
        verify_run(args.out)
