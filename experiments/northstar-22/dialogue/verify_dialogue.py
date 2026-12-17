"""Recompute summary counts and check that the exercised plan was actually delivered after consent."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from study import GOLD, scenarios, direction_eval, main_score, read
from northstar_agent_memory import trajectory, compression, sessions, direction, reader_ui


def resolve(document,method,key):
    row = document["reports"][method][key]
    if "same_as" in row:
        mode,other = row["same_as"]
        row = document["reports"][mode][other]
    assert "same_as" not in row
    return row


def verify(study,delivery,baseline):
    examples = scenarios()
    inputs = hashlib.sha256(json.dumps(examples,ensure_ascii=False).encode()).hexdigest()
    assert not delivery["network_calls"] and delivery["synthetic"]
    for module in (direction,trajectory,compression,sessions):
        path = Path(module.__file__)
        digest = direction_eval.digest(path)
        if module != sessions:
            assert digest == study["source"][path.name]
        if module != direction:
            assert digest == delivery["sources"][path.name] and delivery["same_source_at_end"][path.name]
    for document in (baseline,study):
        assert document["inputs_hash"]==inputs and not document["calls"]
        for mode in document["reports"]:
            assert set(document["reports"][mode])==set(examples)
            details = {k:resolve(document,mode,k) for k in examples}
            assert main_score(details)==document["summary"][mode]
    for mode in ("on_demand","practice"):
        summary = study["summary"][mode]
        assert len(summary["suitable"])==9 and len(summary["shadow_valid"])==6
        for field in ("goal_errors","unwanted","false_goal","false_alarm","f_goal_errors","f_stage_errors",
                      "controls_failed","negatives_offered"):
            assert not summary[field], (mode,field)
        assert summary["listen_only"]
    expected = set(GOLD) | {f"m{i}" for i in range(15)} | {"chars","rows","both"}
    assert set(delivery["cases"])==expected
    starts = 0
    for key,case in delivery["cases"].items():
        assert case["original_exact"] and case["current_exact"] and not case["auto_delivered"]
        assert case["maintenance"][-1][1]==0
        if not case["exact"]:
            assert case["retired"] and all(item["status"]=="superseded" for item in case["retired"])
        if key in GOLD:
            ref = resolve(study,"on_demand",key)
            assert case["shadow"]==ref["shadow"]
            assert case["shadow_step"]==(ref["step"].get("exercise") if ref["shadow"] else None)
            continue
        for key_mode,product_mode in (("on_demand","review"),("practice","practice")):
            ref = resolve(study,key_mode,key)
            replay = case[product_mode]
            for field in ("goal","status","stage","coverage","topic","shadow","rows","chars"):
                assert ref[field]==replay[field],(key,field,ref[field],replay[field])
            assert replay["step"]=={k:v for k,v in ref["step"].items() if k!="exercise"}
            if ref["step"]:
                assert replay["answer"]==ref["step"]["exercise"] and case["declined"]
                assert not any(replay[flag] for flag in ("cross_reader","cross_source","replayed"))
                starts += 1
    assert set(delivery["cases"]["m2"]["guards"].values())=={"stopped"}
    print(len(examples),"synthetic inputs,",len(expected),"encrypted sessions,",starts,"starts after consent")


def verify_feedback(result):
    assert result["synthetic"] and result["encrypted"] and result["case"] == "f16"
    assert result["transport"] == "loopback HTTP" and result["model_calls"] == 0
    assert result["feedback_excluded_from_map"] and result["superseded_offer_stopped"]
    for path in (HERE / "feedback.py", Path(reader_ui.__file__), Path(sessions.__file__)):
        assert direction_eval.digest(path) == result["sources"][path.name], path.name
    accepted = result["accepted"]
    corrections = {"user_correction", "after_regrant"}
    assert set(accepted) == corrections | {"best_activity", "latest_activity", "best_feedback",
                                          "latest_feedback", "substring", "independent_feedback"}
    for label, span in accepted.items():
        assert span["exact"] and span["speaker"] == ("user" if label.endswith("activity") else "assistant")
        assert span["version"] == (2 if label in corrections else 1)
        if label in corrections:
            assert span["attribution"] == "user_corrected"
    denied = result["denied"]
    assert set(denied) == {"missing_bearer", "history", "wrong_conversation", "forged_source",
                           "mixed_item", "mixed_turn", "mixed_message", "mixed_role", "mixed_origin",
                           "bad_version", "bool_version", "negative", "bool_start", "bool_end", "empty",
                           "oversize", "decimal", "old_edition", "source_revoked", "reader_muted",
                           "direction_disabled", "retracted"}
    assert denied["missing_bearer"] == 403 and set(denied.values()) <= {400, 403}
    print(len(accepted), "exact HTTP spans,", len(denied), "denials")


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    parser = argparse.ArgumentParser()
    for key,name in (("study","study-confirmed.json"),("delivery","delivery-confirmed.json"),("baseline","baseline.json")):
        parser.add_argument("--"+key,type=Path,default=HERE/name)
    parser.add_argument("--feedback", type=Path, default=HERE/"feedback-confirmed.json")
    options = parser.parse_args()
    verify(read(options.study),read(options.delivery),read(options.baseline))
    verify_feedback(read(options.feedback))
