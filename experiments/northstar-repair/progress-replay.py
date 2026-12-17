"""Offline ablation on recorded synthetic responses. Never invokes a model or opens a vault."""
import argparse
import hashlib
import json
from pathlib import Path

from northstar_agent_memory import direction, progress


HERE = Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def request_digest(request):
    raw = json.dumps(request, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode()).hexdigest()


def messages(data):
    # The independent product replay checks the real IDs and turn bindings.
    result = []
    for i, role, text in data:
        assert i == len(result)+1 and role in ("u", "a")
        identifier = f"line-{i}"
        reply = role == "a" and result and result[-1]["speaker"] == "user"
        result.append(dict(id=identifier, source_id="synthetic", version=1, text=text,
                           turn_id=result[-1]["id"] if reply else identifier,
                           speaker="user" if role == "u" else "assistant",
                           origin="typed" if role == "u" else "assistant_output"))
    return result


def result(call, rows, *args, shadow_test=True):
    requested = call(rows, *args, requested=True)
    state = requested["state"]
    goal = state["goal"] or {}
    offer = requested["suggestion"]
    timing = None
    if shadow_test:
        shadow = call(rows, *args, requested=False)
        assert state["status"] == shadow["state"]["status"]
        assert not shadow["suggestion"] or shadow["suggestion"] == offer
        timing = bool(shadow["suggestion"])
    return dict(goal=goal.get("text"), clarification=[x["text"] for x in goal.get("clarifications", [])],
                status=state["status"], limits=[[v["kind"], v["id"], v.get("ended_by", {}).get("id")]
                                                for v in state["constraints"]],
                current=state["current_topic"], stage=state["current_stage"], basis=state["coverage_basis"],
                coverage={k: v["stage"] for k,v in state["coverage"].items()},
                shadow=timing, suggestion={k: offer[k] for k in
                    ("target", "reason", "action", "exercise")} if offer else None)


def replay(key, suite):
    ref = read(HERE/"runs"/suite/(key+".json"))["hash"]
    req = read(HERE/"receipts"/(ref+".input"))
    receipt = read(HERE/"receipts"/(ref+".json"))
    assert request_digest(req) == ref == receipt["input_hash"]
    assert req["purpose"] == "northstar.review.progress"
    rows = messages(req["data"])
    packet = progress.packet if suite == "goal" else progress.practice_packet
    assert packet(rows) == {k: req[k] for k in ("system", "data", "schema")}
    if suite == "practice":
        original = read(HERE/"runs"/"goal"/(key+".json"))["hash"]
        first = read(HERE/"receipts"/(original+".input"))
        assert {**req, "system": first["system"]} == first
    parsed = receipt["answer"]
    return dict(hash=ref, lines=len(rows), original=result(direction.report, rows),
                offline=result(progress.local, rows),
                raw={k: parsed[k] for k in ("decision", "target", "action", "exercise")},
                checked=result(progress.resolve, rows, parsed, shadow_test=suite == "goal"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--out", type=Path)
    output.add_argument("--check", type=Path)
    parser.add_argument("--practice", action="store_true")
    parser.add_argument("--ids", nargs="+")
    args = parser.parse_args()
    source = Path(progress.__file__).read_text(encoding="utf-8")
    suite = "practice" if args.practice else "goal"
    keys = args.ids or sorted(path.stem for path in (HERE/"runs"/suite).glob("*.json"))
    assert keys and all(k.isalnum() for k in keys)
    results = {key: replay(key, suite) for key in keys}
    report = dict(progress_sha256_lf=hashlib.sha256(source.encode()).hexdigest(), results=results)
    if args.out:
        with args.out.open("x", encoding="utf-8", newline="\n") as out:
            json.dump(report, out, ensure_ascii=False, indent=2)
            out.write("\n")
    if args.check:
        assert report == read(args.check)
    for key, row in results.items():
        checked = row["checked"]
        print(key, row["raw"]["decision"], row["raw"]["target"], "->", checked["status"],
              checked["stage"], "shadow" if checked["shadow"] else "-",
              (checked["suggestion"] or {}).get("target", "-"))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    main()
