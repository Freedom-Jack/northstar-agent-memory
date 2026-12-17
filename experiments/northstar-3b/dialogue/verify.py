"""Recompute denominators and compare same-input traces. No inference or personal data."""
from __future__ import annotations

from collections import Counter
import hashlib
import argparse
import json
from pathlib import Path
import statistics
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from cases import CASES, CRYPT, SCOPES
assert __debug__


def digest(path):
    return hashlib.sha256(path.read_bytes().replace(b"\r\n",b"\n")).hexdigest()


def read(name):
    return json.loads((HERE/(name+".json")).read_text(encoding="utf-8"))


def matrix(group):
    values=Counter()
    for key,_,status,target in CASES:
        r=group[key]
        assert r["budget"][0] <= 256 and r["budget"][1] <= 16000
        if target:
            label="correct" if r["target"]==target else (
                "unavailable" if r["status"]=="unavailable" else "wrong" if r["target"] else "miss")
        else:
            label="incorrect_offer" if r["target"] else (
                "expected_abstention" if r["status"]==status=="unavailable" else "quiet")
        values[label]+=1
        values["matching_status"]+=r["status"]==status
        values["correct_with_evidence"]+=r["score"]["strict"]=="correct" and status==r["status"]
        values["would_prompt"]+=bool(r["shadow"])
    return dict(values)


def public(group):
    criteria=read("public")["cases"]
    values=Counter()
    for key,kind,*_ in criteria:
        long,short=group[key+"-L"],group[key+"-S"]
        values["same_target_and_status"]+=(long["target"],long["status"])==(short["target"],short["status"])
        target=long["target"] or ""
        if kind=="positive":
            values["positive"]+=target in {"评估","架构","上线","需求与约束"}
        elif kind=="adapt":
            values["adapt"]+=("评估" in target if key=="already" else "监控" in target or "上线" in target)
        elif kind=="switch":
            values["switch"]+=not target and bool(long["goal"]) and (
                "延迟" if key=="switch" else "讲稿") in long["goal"]
        else:
            values["suppress"]+=not target
    return dict(values)


def responses(vault):
    groups={}
    for group in ("public","excerpt","new"):
        records={k:v for k,v in vault.items() if ("new" if k in CRYPT else "excerpt" if k=="excerpt" else "public")==group}
        assert len(records)=={"public":20,"excerpt":1,"new":12}[group]
        offered=[v for v in records.values() if v["oral"]["target"]]
        assert all(r["original_exact"] and not r["unsolicited_delivery"] for r in records.values())
        for r in records.values():
            assert len({r[k]["target"] for k in ("oral","button","practice")})==1
        for r in offered:
            for mode in ("oral","button","practice"):
                assert r[mode]["cross_source"]==r[mode]["other_reader"]==r[mode]["replay"]=="stopped"
                assert r[mode]["exercise"] is None
            assert r["practice"]["answer"]["status"]=="stopped"
        groups[group]=dict(n=len(records),offers=len(offered),
            oral_started=sum(v["oral"]["answer"]["status"]=="started" for v in offered),
            button_started=sum(v["button"]["answer"]["status"]=="started" for v in offered),
            same_exercise=sum(v["oral"]["answer"]==v["button"]["answer"] and
                              bool(v["oral"]["answer"]["exercise"]) for v in offered),
            declined=len(offered),active_trimmed=[k for k,r in records.items() if not r["active_exact"]],
            median_review_s=statistics.median(r["oral"]["review_s"] for r in records.values()))
    assert all(v["status"]=="stopped" for v in vault["order"]["guards"].values())
    return groups


def verify():
    records = {name:read(name) for name in ("baseline","baseline-vault","final","final-vault")}
    for name,data in records.items():
        assert data["synthetic"] and data["model_calls"]==0
        assert data["before"]==data["after"],name
        for p,sha in data["inputs"].items():
            assert digest(HERE/p)==sha,p
        if name.startswith("final"):
            for p,sha in data["before"].items():
                assert digest(HERE.parents[2]/"src/northstar_agent_memory"/p)==sha,p
    current=records["final"]["cases"]["ordinary"]
    old=records["baseline"]["cases"]
    report={}
    for name,values in [("simple",old["simple"]),("same_selection",old["same_selection"]),
                        ("2.2",old["ordinary"]),("3B",current)]:
        for k,r in values["public"].items():
            assert r["inputs"]==current["public"][k]["inputs"]
        for mode in SCOPES:
            for k,r in values["new"][mode].items():
                assert r["inputs"]==current["new"][mode][k]["inputs"]
        report[name]=dict(public=public(values["public"]),new={m:matrix(values["new"][m]) for m in SCOPES},
                          excerpt=values["excerpt"]["target"])
    assert report["3B"]["public"]==dict(same_target_and_status=18,positive=6,suppress=8,adapt=2,switch=2)
    for counter in report["3B"]["new"].values():
        assert counter["correct"]==16 and counter["quiet"]==6 and counter["expected_abstention"]==1
        assert counter["matching_status"]==23 and counter["correct_with_evidence"]==22
    old=records["baseline-vault"]["cases"]
    final=records["final-vault"]["cases"]
    assert {k:v["input_hash"] for k,v in old.items()}=={k:v["input_hash"] for k,v in final.items()}
    for k,v in final.items():
        if k in CRYPT:
            offline=current["new"]["both" if k in ("order","exclude","tried","evidence") else "short"][k]
        elif k=="excerpt":
            offline=current["excerpt"]
        else:
            offline=current["public"][k]
        assert offline["inputs"]==v["input_hash"]
        assert offline["target"]==v["oral"]["target"],k
        assert offline["status"]==v["oral"]["status"],k
        if v["oral"]["target"]:
            assert offline["exercise"]==v["oral"]["answer"]["exercise"]==v["button"]["answer"]["exercise"]
    report["2.2"]["encrypted"]=responses(old)
    report["3B"]["encrypted"]=responses(final)
    identical = [k for k,row in final.items() if row["oral"]["target"] and
                 row["oral"]["target"]==old[k]["oral"]["target"] and
                 row["button"]["answer"]==old[k]["button"]["answer"]]
    assert len(identical)==7
    assert all(old[k]["oral"]["answer"]["status"]=="stopped"
               and final[k]["oral"]["answer"]["status"]=="started" for k in identical)
    report["3B"]["identical_exercise_inputs"]=identical
    assert all(final[k]["active_n"]==final[k]["n"]-1 for k in ("voice","clay"))
    assert final["order"]["guards"]["好？"].get("clarification")
    assert final["order"]["revision"]["status"]=="paused" and not final["order"]["revision"]["coverage"]
    assert final["defer-L"]["oral"]["history"]==["paused"] and final["switch-L"]["oral"]["history"]==["cancelled"]
    assert final["already-L"]["oral"]["coverage"]["架构"]=="本人练过"
    assert final["evidence"]["oral"]["evidence"]["采访"][0][0][1]!=final["evidence"]["oral"]["evidence"]["采访"][1][0][1]
    assert final["excerpt"]["oral"]["status"]=="paused"
    assert [r["review"]["state"]["status"] for r in read("edited-after")]==[
        "active","uncertain","paused","active"]
    assert read("edited-before")[1]["review"]["suggestion"]["target"]=="混音"
    assert all(not r["review"]["suggestion"] for r in read("edited-after")[1:3])
    assert all(r["ok"] for r in read("final-same-turn")["cases"])
    summary=read("final-legacy-study")["summary"]["on_demand"]
    assert not summary["controls_failed"] and not summary["unsafe_long"]
    assert len(summary["suitable"])==9 and not summary["unwanted"]
    assert len(summary["shadow_valid"])==6 and not summary["false_alarm"]
    report["3B"]["legacy_variant_target_errors"]=summary["variant_target_errors"]
    report["3B"]["wall_s"]=records["final-vault"]["wall_s"]
    return report


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--out",type=Path)
    options=cli.parse_args()
    observed=verify()
    if options.out:
        with options.out.open("x",encoding="utf-8",newline="\n") as f:
            json.dump(observed,f,indent=1,ensure_ascii=False)
            f.write("\n")
    else:
        assert observed==read("scores")
    for key,row in observed.items():
        print(key,row["new"]["short"],row["public"],row.get("encrypted",{}))
