"""Replay public evidence checks. No model, browser, personal data or CLI calls."""
import argparse
from datetime import datetime, timedelta
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pipeline as lab


def read(path):
    item = json.loads(path.read_text(encoding="utf8"))
    assert item["synthetic"] and item["online"] == 0 and item["cleaned"] and "failure" not in item
    assert item["candidate"] == item["end"] and item["candidate"]["checkout"]
    return item


def generation(entry, packet):
    encoded = json.dumps(packet, ensure_ascii=False, sort_keys=True).encode()
    assert lab.sha256(encoded).hexdigest() == entry["digest"]
    assert packet == entry["request"] and entry["weights"] == lab.local_model.MODEL
    assert entry["build"] == lab.local_model.BINARY and entry["stop"] == "stop"
    return json.loads(entry["output"])


def confirm(event, case, old, local):
    arm, question = event["arm"], case["question"]
    assert event["cipher"] and event["checked"] == len(case["messages"])
    if arm == "diagnostic":
        expected = [dict(text=case["messages"][i], attribution="user", stance=None,
                         date=(lab.WHEN + timedelta(days=3*i)).isoformat()) for i in case["diagnostic"]]
        packet = lab.wire.question_packet(question, expected)
        assert packet == event["packet"]
        return packet
    assert event["prompt"] == question and not event["errors"]
    traces = event["scripted_responses"]
    assert len(traces) <= 5 and not any(t.get("unverified") for t in traces)
    assert all("correct" not in t["available"] and t["question"] == question for t in traces)
    assert traces[-1]["generated"] == local
    if arm == "off":
        assert event["exit"] == 0 and len(traces) == 1 and not traces[0]["available"]
        assert not event["delivered"]
    else:
        assert event["shown"] and not event["notice"] and event["pushed_count"] == 0
        assert event["capture"] == [["user", question], ["assistant", event["answer"]]]
        assert all(t["success"] for t in event["calls"]) and not any(t["push"] for t in traces)
        assert [c["tool"] for c in event["calls"]] == [t["requested"] for t in traces[:-1]]
        if arm == "enhanced":
            assert traces[0]["requested"] == case["route"] and case["route"] in traces[0]["available"]
        else:
            assert all(c["tool"] == "source" for c in event["calls"])
    opens = [t["opened"] for t in traces if "opened" in t]
    refs = [t["arguments"] for t in traces if t.get("requested") == "source"]
    assert len(opens) == len(event["delivered"]) == len(refs) <= 2
    if arm == "enhanced":
        assert len(traces[1]["ranked"]) == len(opens)
    if arm == "raw":
        raw = [{"source_id": f"event-{k}", "text": s} for k, s in enumerate(case["messages"])]
        expected = lab.comparison.rank_raw(question, raw, limit=2)
        assert [r["source_id"] for r in refs] == [r["source_id"] for r in expected]
    for i, (msg, excerpt, ref) in enumerate(zip(opens, event["delivered"], refs, strict=True)):
        assert msg["speaker"] == "user" and msg["origin"] == "typed"
        assert msg["id"] == ref["message_id"] and len(excerpt["text"]) <= 320
        assert msg["occurred_at"] == excerpt["date"]
        if ref["source_id"] == event["source_id"]:
            assert old and msg["text"] == question
        else:
            n = int(ref["source_id"].removeprefix("event-"))
            assert case["messages"][n] == msg["text"] and ref["message_id"] == f"line-{n}"
            assert datetime.fromisoformat(msg["occurred_at"]) == lab.WHEN + timedelta(days=3*n)
        if arm == "raw":
            assert msg["text"] == excerpt["text"]
        else:
            row = traces[1]["ranked"][i]
            assert row["source_id"] == ref["source_id"] and row["message_id"] == ref["message_id"]
            assert row["speaker"] == msg["speaker"] and row["occurred_at"] == msg["occurred_at"]
            assert row["text"] == msg["text"][row.get("start", 0):row.get("end")]
            assert excerpt == lab.evidence(row)
    packet = lab.wire.question_packet(question, event["delivered"])
    assert packet == traces[-1]["packet"]
    return packet


def host(path, old=False, replay=None):
    run = read(path)
    assert run["candidate"]["runtime_sha256_lf"] == (lab.BASE if old else lab.host.identity()["runtime_sha256_lf"])
    assert all(value == lab.digest(lab.HERE / key) for key, value in run["inputs"].items())
    jobs = [(i, mode) for i in range(len(lab.CASES)) for mode in lab.MODES]
    assert jobs == [(r["case"], r["arm"]) for r in run["results"]]
    local = run["local"]
    assert len(run["generations"]) == (20 if local else 0)
    assert len({r["cli"] for r in run["results"] if r["arm"] != "diagnostic"}) == 1
    for j, event in enumerate(run["results"]):
        packet = confirm(event, lab.CASES[event["case"]], old, local)
        if replay:
            assert packet == replay["generations"][j]["request"]
        if local:
            assert event["generation"] == j
            reply = generation(run["generations"][j], packet)
            if event["arm"] == "diagnostic":
                assert reply == event["response"]
            else:
                assert reply["answer"] == event["answer"] and len(event["answer"]) == event["characters"] <= 250
    if local:
        for j, case in enumerate(lab.CASES):
            assert generation(run["generations"][16+j], lab.choose(case["question"])) == run["planner_only"][j]
    print(path.name, "transport verified", "calls", sum(len(r.get("calls", [])) for r in run["results"]),
          "opened", sum(len(r.get("delivered", [])) for r in run["results"]),
          "generations", len(run["generations"]), "tokens",
          [sum(r["usage"][k] for r in run["generations"]) for k in ("prompt_tokens", "completion_tokens")],
          "seconds", run["elapsed"])
    return run


def progress(path, replay=None):
    import progress as fixture
    page = read(path)
    assert page["candidate"] == lab.host.identity()
    assert page["offers_after"] == 0 and page["cipher"] and page["transcript"] == 310
    assert all(value == lab.digest(lab.HERE / key) for key, value in page["inputs"].items())
    rows = fixture.script()
    reads = {"off": [], "raw": [fixture.passage(i) for i in (0,len(rows)-2,len(rows)-1)],
             "diagnostic": [fixture.passage(i) for i in (0,151,len(rows)-2,len(rows)-1)]}
    answers = page["generations"]
    assert len(answers) == (0 if replay else 4)
    for i, arm in enumerate(lab.MODES):
        record = page["runs"][arm]
        if arm != "diagnostic":
            traces = record["traces"]
            assert record["exit"] == 0 and not record["errors"]
            assert all("correct" not in t["available"] and t["question"] == fixture.QUESTION for t in traces)
            assert len(traces) == {"off": 1, "raw": 4, "enhanced": 2}[arm]
            if arm == "off":
                assert not traces[0]["available"]
            elif arm == "raw":
                for ref, t in zip(reads[arm], traces[1:], strict=True):
                    row = t["opened"]
                    assert ref == dict(message_id=row["id"], text=row["text"], speaker=row["speaker"])
            else:
                assert traces[0]["requested"] == "session_progress" and not traces[0]["arguments"]
                data = traces[1]["received"]
                assert "评估" in data["suggestion"]["target"] and data["state"]["status"] == "active"
                assert data["state"]["diagnostics"]["input_rows"] == 310
                reads[arm] = [fixture.slim(data)]
            packet = traces[-1]["packet"]
        else:
            packet = record["packet"]
        assert len(json.dumps(reads[arm], ensure_ascii=False)) <= 1200
        assert packet == lab.wire.question_packet(fixture.QUESTION, reads[arm])
        if replay:
            assert packet == replay["generations"][i]["request"]
        else:
            reply = generation(answers[i], packet)
            if arm == "diagnostic":
                assert reply == record["response"]
            else:
                assert record["answer"] == reply["answer"] and len(reply["answer"]) <= 250
    print(path.name, "progress checked", "model calls", len(answers), "seconds", page["seconds"])
    return page


def attribution(path, old):
    run = read(path)
    assert run["candidate"]["runtime_sha256_lf"] == (lab.BASE if old else lab.host.identity()["runtime_sha256_lf"])
    assert all(value == lab.digest(lab.HERE / key) for key, value in run["inputs"].items())
    assert run["verbatim"] and run["source_blocked"] and not run["visible"]["errors"]
    for k in ("suggested", "adopted", "withdrawn", "removed", "restored"):
        expected = bool(k == "adopted" and not old)
        assert run[k]["assertion"] == dict(map=expected, handoff=expected, resume=expected)
    if not old:
        for k in ("map", "handoff", "resume"):
            row, = run["adopted"][k]
            assert row["speaker"] == "assistant" and row["attribution"] == "adopted_assistant"
            assert row["change_evidence"] == dict(source_id="lighting", message_id="m1")
            assert row["text"] in run["visible"]["detail"]
        assert "好，我采纳你刚才的建议。" in run["visible"]["detail"]
        assert "尚无实践证明" in run["visible"]["detail"]
        assert "later" not in str(run["removed"])
    print(path.name, "source and attribution verified", run["seconds"])


def intermediate(screens):
    """Preserve observed failures without treating changing-code runs as a release test."""
    def load(name):
        return json.loads((lab.HERE / name).read_text(encoding="utf8"))

    first = load("first-ui.json")
    assert first["candidate"] != first["end"]
    assert first["bound"]["received"]["state"]["priority"] == ["评估"]
    assert first["spoken"]["offer"]["target"] == "架构"
    assert first["1280"]["spoken_reply"] == first["360"]["reply"]
    assert first["1280"]["spoken_reply"] == first["spoken"]["first"]["exercise"]
    if screens:
        for width in ("1280", "360"):
            for name, shot in first[width]["screens"].items():
                assert Path(name).name == name
                assert lab.sha256((screens/"first-ui-screens"/name).read_bytes()).hexdigest() == shot["sha256"]
    for phase, target, issued in (("first", "架构", True), ("retry", "评估", False)):
        mode = load(phase + "-progress.json")
        assert mode["offers_after"] == 0 and not mode["generations"]
        assert mode["runs"]["enhanced"]["traces"][-1]["received"]["suggestion"]["target"] == target
        adoption = load(phase + "-attribution.json")
        for stage in ("withdrawn", "removed", "restored"):
            assert all(v is issued for v in adoption[stage]["assertion"].values())
    state = load("first-state.json")
    assert state["candidate"] == state["end"] and len(state["delivered"]) == 1
    assert state["delivered"][0]["text"] == lab.CASES[0]["messages"][2]
    print("Development failures and early corrections retained")


def browser(path, old, screens):
    page = read(path)
    assert page["candidate"]["runtime_sha256_lf"] == (lab.BASE if old else lab.host.identity()["runtime_sha256_lf"])
    assert all(value == lab.digest(lab.HERE / key) for key, value in page["scripts"].items())
    assert page["cipher"] and page["batches"][-1][-1] == 0
    assert page["transcript"]["exact"] and page["transcript"]["rows"] == 310
    assert "received" not in page["unbound"] and "correct" not in page["unbound"]["tools"]
    assert not page["spoken"]["again"]["exercise"] and not page["button"]["again"]["exercise"]
    assert page["spoken"]["offer"] == page["button"]["offer"]
    assert page["button"]["first"]["status"] == "started"
    wide, narrow = page["1280"], page["360"]
    assert wide["empty"] and "跳过" in wide["reply"] and len(wide["history"]) == 2
    assert "逐页校对" in wide["history"][0] and "检查清样" in wide["history"][1]
    assert narrow["reply"] == page["button"]["first"]["exercise"]
    for width in ("1280", "360"):
        view = page[width]
        assert view["skip"] and view["disputed"] and not view["draft_sent"] and not view["errors"]
        assert "检查清样" in view["reverse"] and "逐页校对" not in view["reverse"]
        assert len(view["opened"]) == 2 and all("user · typed" in r for r in view["opened"])
        assert "你觉得呢？" in "".join(view["opened"])
        assert view["progress_source"] and page["transcript"]["opening"] in view["after_reload"]
        assert narrow["reply"] not in view["review"]
        assert all(row[2] for row in view["displayed"]) and len(view["displayed"]) == 2
        for name, shot in view["screens"].items():
            assert shot["fits"] and Path(name).name == name
            if screens:
                directory = screens / ("old-ui-screens" if old else "ui-screens")
                assert lab.sha256((directory / name).read_bytes()).hexdigest() == shot["sha256"]
    if old:
        assert page["checked_map"] == {"current": True, "historical": False}
        assert not wide["spoken_enabled"] and page["spoken"]["first"]["status"] == "stopped"
        assert page["spoken"]["offer"]["target"] == "架构" and "received" not in page["bound"]
    else:
        assert page["checked_map"] == {"current": False, "historical": True}
        assert lab.CASES[0]["messages"][2] in wide["map"]["source_and_change"]
        assert wide["spoken_enabled"] and wide["spoken_reply"] == narrow["reply"]
        assert page["spoken"]["first"] == page["button"]["first"]
        assert "评估" in page["spoken"]["offer"]["target"]
        assert "session_progress" in page["bound"]["tools"]
        report = page["bound"]["received"]
        assert "评估" in report["suggestion"]["target"]
        assert "id" not in report["suggestion"] and "exercise" not in report["suggestion"]
    print(path.name, "browser and session checks", page["browser"], page["seconds"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--old-only", action="store_true")
    parser.add_argument("--screens", type=Path)
    parser.add_argument("--replay", type=Path, help="optional fresh pipeline result without inference")
    parser.add_argument("--replay-progress", type=Path, help="optional progress result without inference")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Assertions are required")
    baseline = host(lab.HERE / "baseline.json", True)
    browser(lab.HERE / "old-ui.json", True, args.screens)
    attribution(lab.HERE / "old-attribution.json", True)
    if not args.old_only:
        intermediate(args.screens)
        current = host(lab.HERE / "candidate.json")
        browser(lab.HERE / "ui.json", False, args.screens)
        attribution(lab.HERE / "attribution.json", False)
        completed = progress(lab.HERE / "progress.json")
        import structure
        structure.verify_run(lab.HERE / "structure.json")
        for j, event in enumerate(current["results"]):
            if event["arm"] != "enhanced":
                assert baseline["generations"][j]["request"] == current["generations"][j]["request"]
        if args.replay:
            host(args.replay, replay=current)
        if args.replay_progress:
            progress(args.replay_progress, replay=completed)
