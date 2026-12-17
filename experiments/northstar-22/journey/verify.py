"""Recheck delivery and authorization invariants from the synthetic journey, optionally with images."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parent))
import check


def check_generation_inputs(frozen, experiment):
    """Recreate all four requests. Check author, date and exact opened words, not model correctness."""
    dates = {row["source_id"]:row["time"] for row in frozen["synthetic_memories"]}
    recorded = iter(experiment["generations"])
    assert len(experiment["generations"])==4
    for pair,old in zip(frozen["paired"],experiment["paired"],strict=True):
        for mode in ("off","explicit"):
            entry = next(recorded)
            event = pair[mode]
            traces = event["scripted_responses"]
            evidence = []
            if mode=="explicit":
                for ref,source in zip(traces[1]["returned"],traces[2:],strict=True):
                    evidence.append(dict(text=source["opened"],attribution=ref["attribution"],
                                         stance=ref.get("stance"),date=dates[ref["source_id"]]))
            request = check.wire.question_packet(event["prompt"],evidence)
            digest = hashlib.sha256(json.dumps(request,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
            assert request==entry["request"] and digest==entry["digest"]
            assert entry["stop"]=="stop" and json.loads(entry["output"])["answer"]==old[mode]["answer"]
    print("Four input hashes match. No new inference.")


def verify(run, screens=None, *, current=True):
    if current:
        assert run["candidate"]==check.host.identity()
    assert run["candidate"]==run["end"] and run["live_calls"]==run["notices"]==0
    assert run["synthetic"] and run["cleaned"] and "failure" not in run and run["final_queue"]==[[0,0]]
    assert not run["legacy"]
    assert [t for _,role,t in run["captured"] if role=="user"]==check.MEMORIES
    source_text = {sid:text for sid,role,text in run["captured"] if role=="user"}
    for question,pair in zip(check.PROMPTS,run["paired"],strict=True):
        off,row = pair["off"],pair["explicit"]
        assert off["prompt"]==question==row["prompt"] and not off["captures"] and off["exit"]==0
        assert row["shown"] and not row["notice"]
        assert row["captures"]==[[row["source_id"],"user",question],[row["source_id"],"assistant",row["answer"]]]
        assert row["opened_both"] and row["displayed_comparison"]
        assert [c["tool"] for c in row["calls"] if c["success"]]==["compare","source","source"]
        traces = row["scripted_responses"]
        assert len(traces)==4 and all(e["received_prompt"]==question for e in traces)
        for ref,read in zip(traces[1]["returned"],traces[2:],strict=True):
            assert ref["attribution"]=="archived_user_turn" and ref["stance"]=="unconfirmed"
            assert read["opened"]==ref["text"]==source_text[ref["source_id"]][ref["start"]:ref["end"]]
        if "generations" not in run:
            assert row["both_verbatim"]
    assert not run["native"]["captures"] and run["native"]["exit"]==0
    hooks = run["native"]["hook_metadata"]["matching"]
    assert len(hooks)==4 and all(v["enabled"] and v["trustStatus"]=="untrusted" for v in hooks)
    assert [r[1] for r in run["direct_control"]["captures"]]==["user","assistant"]
    assert run["reader"]["negative"]["detail"] is None and not run["reader"]["persisted_links"]
    for key in ("plain","asked"):
        data = run["reader"][key]
        assert data["status"]=="compared" and len(data["rows"])==2 and all(v["matches_original"] for v in data["rows"])
    c = run["conversation"]
    assert c["exact"] and c["rows"]>256 and c["characters"]>16000 and c["queue"][-1][1]==0
    assert c["final_exchanges"][-2:]==[check.LAST,check.ANSWER]
    controls = run["controls"]
    for mode in ("practice","review"):
        result = controls[mode]
        assert result["goal"]==check.GOAL and result["coverage"]["SQL"]=="讨论过"
        assert result["suggestion"]["target"]!="SQL" and result["suggestion"]["target"] in result["coverage"]
    assert controls["accepted"]["exercise"] and controls["stopped"] and not controls["review_changed"]["suggestion"]
    assert all(not controls[key]["exercise"] for key in ("wrong_reader","revoked","changed","accepted_retry",
                                                         "expired","rejected","rejected_retry"))
    if "browser" in run:
        for width in ("360","1280"):
            case = run["browser"][width]
            assert not case["errors"] and case["dispute_left_quotes"] and case["skip"] and case["goal_remains"]
            assert len(case["opened"])==2 and case["source"]==check.LAST
            assert case["draft_stayed_local"]
            assert case["reply"]==("已跳过。" if width=="1280" else controls["accepted"]["exercise"])
            assert controls["accepted"]["exercise"] not in case["review"]
            for name,info in case["screens"].items():
                assert Path(name).name==name and info["fits"]
                if screens:
                    assert hashlib.sha256((screens/name).read_bytes()).hexdigest()==info["sha256"]
    else:
        assert screens is None


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("result",type=Path)
    parser.add_argument("--screens",type=Path)
    parser.add_argument("--archived",action="store_true")
    parser.add_argument("--compare-inputs",type=Path)
    args = parser.parse_args()
    if not __debug__:
        parser.error("requires assertions")
    result = json.loads(args.result.read_text(encoding="utf8"))
    verify(result,args.screens,current=not args.archived)
    if args.compare_inputs:
        check_generation_inputs(result,json.loads(args.compare_inputs.read_text(encoding="utf8")))
    print("Journey evidence verified",result["candidate"]["runtime_sha256_lf"])
