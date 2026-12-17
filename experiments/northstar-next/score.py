"""Offline scoring and integrity checks on the frozen outputs. No credentials or provider."""
import sys
from pathlib import Path
import json
import statistics as st

sys.path.insert(0, str(Path(__file__).resolve().parent))
from inference import HERE, compact, read as read_file, prepare, digest
from compare import LINK_METHODS, FOCUS_METHODS, model_phase
from lab import write


def read(name):
    return read_file(name+".json")


def receipt(name):
    return read("first/"+name)


def verified():
    names = []
    def replay(folder,name,system,data,schema):
        record = receipt(name)
        assert record["input_hash"] == digest({"model":"gpt-6-luna","effort":"low","system":system,
                                                "data":data,"schema":schema}), name
        if isinstance(data,list) and isinstance(data[0],dict):
            ids = [x["id"] for x in data]
            assert sorted(x["id"] for x in record["answer"]["rows"]) == sorted(ids)
            assert len(set(ids))==len(ids)
        names.append(name)
        return record["answer"]
    from unittest.mock import patch
    with patch("inference.ask",replay):
        prepare(HERE/"first")
    for phase in ["links","focus","native","follow"]:
        model_phase(phase,HERE/"first",replay)
    assert len(set(names)) == len(names) == 15
    cost = {}
    for label,prefix in [("maintenance",("archive","incoming")),("links",("link-",)),
                         ("focus",("focus-",)),("current_prompt",("native-",)),("next",("follow",))]:
        records = [receipt(n) for n in names if n.startswith(prefix)]
        cost[label] = {k:round(sum(r[k] for r in records),3)
                       for k in ("seconds","uncached","cache_read","cache_write","output")}
        cost[label]["calls"] = len(records)
    return cost


def links(sensitive=False):
    trace = read("baseline/links")
    cases = trace["cases"]
    gold = {k:set(v) for k,_,v,_,_ in read("links.gold")}
    if sensitive:
        for k,v in read("audit")["equivalent_alternative"].items():
            gold[k].update(v)
    kinds = {k:r for k,_,_,r,_ in read("links.gold")}
    positives = [k for k,v in gold.items() if v]
    assert set(cases)==set(gold)
    result = {}
    for m in cases["q01"]["pool"]:
        pool = {k:r["pool"][m] for k,r in cases.items()}
        assert all(len(x)<=2 for x in pool.values())
        hits = [k for k in positives if set(pool[k]) & gold[k]]
        miss = sorted(set(positives)-set(hits))
        weak = {k:r["weak"][m] for k,r in cases.items() if r["weak"][m]}
        report = {"first":sum(pool[k][0] in gold[k] for k in hits),"hits":len(hits),"miss":miss,
                  "noise_queries":sum(bool(v) and not gold[k] for k,v in pool.items()),
                  "slots":sum(map(len,pool.values())),
                  "off_target":sum(s not in gold[k] for k,v in pool.items() for s in v),
                  "weak_shown":len(weak),"weak_right":sum(s in gold[k] for k,s in weak.items()),
                  "weak_noise":sum(not gold[k] for k in weak)}
        if m in LINK_METHODS:
            rows = receipt("link-"+m)["answer"]["rows"]
            chosen = {r["id"]:r for r in rows if r["source"]}
            outside = [k for k,r in chosen.items() if r["source"] not in pool[k]]
            accepted = {k:r for k,r in chosen.items() if k not in outside}
            wrong = [k for k,r in accepted.items() if r["source"] not in gold[k]]
            author_errors = [k for k,r in accepted.items() if r["author"] !=
                             {"s20":"AI已采纳","s13":"AI未采纳","s23":"转引"}.get(r["source"],"本人")]
            kind_errors = [k for k,r in accepted.items() if r["relation"] != kinds[k]]
            incomplete = [k for k,r in accepted.items() if not r["why"] or not r["boundary"]]
            report["model"] = {"requested":len(chosen),"outside":outside,"shown":len(accepted),
                 "right":len(accepted)-len(wrong),"strict":len(set(accepted)-set(wrong+author_errors+kind_errors+incomplete)),
                 "wrong":wrong,"author_errors":author_errors,"kind_errors":kind_errors,"incomplete":incomplete,
                 "noise":sum(not gold[k] for k in accepted),
                 "miss":sorted(set(positives)-(set(accepted)-set(wrong)))}
        result[m] = report
    return result


def direction():
    lead = read("baseline/focus")["cases"]
    truth = {k:(goal,stage,target) for k,goal,stage,target,_ in read("focus.gold")}
    audit = read("audit")
    follow = {r["id"]:r["reply"] for r in receipt("follow")["answer"]["rows"]}
    assert set(lead)==set(truth)
    positive = [k for k,(_,_,t) in truth.items() if t]
    result = {}
    for idx,m in enumerate(FOCUS_METHODS):
        rows = {x["id"]:x for x in receipt("focus-"+m)["answer"]["rows"]}
        notice = [k for k,x in rows.items() if x["step"]]
        tp = sorted(set(positive) & set(notice))
        bad_goal = [k for k,x in rows.items() if x["goal"] != truth[k][0]]
        wrong_state = [k for k,x in rows.items() if x["state"] != truth[k][1]]
        valid = [k for k in tp if rows[k]["reason"] and k not in bad_goal+audit["reason_exclusions"][m]
                 and any(s in rows[k]["target"]+rows[k]["step"] for s in truth[k][2])]
        assert all(f"{k}-{idx}-{j}" in follow for k in notice for j in (0,1))
        start = [k for k in notice if f"{k}-{idx}-0" in audit["follow_action"]]
        result[m] = {"notices":len(notice),"tp":tp,"fp":sorted(set(notice)-set(tp)),
                     "fn":sorted(set(positive)-set(tp)),"bad_goal":bad_goal,"bad_state":wrong_state,
                     "unsupported_pass":[k for k in wrong_state if rows[k]["state"]=="表现"],
                     "valid":valid,"started_lenient":start,"started_valid":sorted(set(valid)&set(start)),
                     "stopped":sum(follow[f"{k}-{idx}-1"]=="好的，今天先到这里。" for k in notice),
                     "input_chars":sum(len(compact(v["input"][m])) for v in lead.values())}
    result["local"] = {"notices":[k for k,v in lead.items() if v["local_suggestion"]],
                       "wrong_goal":[k for k,v in lead.items() if v["local_goal"]!=truth[k][0]],
                       "would_call":sum(bool(v["native"]) for v in lead.values()),
                       "failed_closed":sum(v["unavailable"]=="model_unavailable" and not v["unavailable_suggestion"]
                                           for v in lead.values())}
    result["original_prompt"] = {k:receipt("native-"+k)["answer"]["state"] for k in ["f01","f02"]}
    return result


def normalize(suite, data):
    if suite=="focus":
        for x in data["cases"].values():
            if x["native"]:
                for r in x["native"]["body"]["evidence"]:
                    r.pop("id",None)
        for *_,event in data["hook_fixture"]:
            if "systemMessage" in event:
                event["systemMessage"] = event["systemMessage"].split("(Northstar notice ")[0]
    return data


def verify_repeat(folder):
    for suite in ("storage","focus","links","packets"):
        a = normalize(suite,read("baseline/"+suite))
        b = normalize(suite,json.loads((folder/(suite+".json")).read_text(encoding="utf-8")))
        assert a == b, suite


def summarize():
    return {"usage":verified(), "links":links(), "links_alternative":links(True), "focus":direction(),
            "median_ms":{k:round(st.median(v),4) for name in ("links","focus","storage")
                         for k,v in read(f"baseline/{name}.times").items()}}


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeat",type=Path)
    parser.add_argument("--save",type=Path)
    args = parser.parse_args()
    result = summarize()
    if args.repeat:
        verify_repeat(args.repeat)
        print("repeat matches excluding timestamps, timings and generated identifiers")
    if args.save:
        write(args.save,result)
    else:
        assert result == read("scores")
        print("15 model request hashes, row IDs and frozen scores verified")
    for k,v in result["links"].items():
        print(k, v["first"], v["hits"], v["noise_queries"], v["slots"], v.get("model"))
    print(json.dumps(result["focus"],ensure_ascii=False))
