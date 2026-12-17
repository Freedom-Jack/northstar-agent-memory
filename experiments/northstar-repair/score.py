"""Recompute the transparent parts of scoring. Semantic review is separate in the research note."""
import argparse
from pathlib import Path
from statistics import median
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from measure import HERE, SAVED, read, dump, digest
from evaluate import stable


def summarize():
    first,final=[read(HERE/f"delivery{suffix}.json") for suffix in ("","-final")]
    before=read(HERE/"audit/s2-knowledge.json")["results"]
    cross=["k"+str(i) for i in range(1,7)]
    literal=["k7","k8"]
    neg=["n"+str(i) for i in range(1,7)]
    contrasts=["contrast-a","contrast-b"]
    out={}
    for group,keys in (("cross",cross),("literal",literal),("negative",neg),("near",contrasts)):
        table={}
        if group!="near":
            for variant in ("bm25","candidates","shown","pull"):
                table[variant]={"returned":[k for k in keys if before[k][variant]],
                                "any":[k for k in keys if set(before[k]["want"])&set(before[k][variant])],
                                "both":[k for k in keys if before[k]["want"] and set(before[k]["want"])==set(before[k][variant])]}
        for variant in (("ideal","narrow","full") if group=="cross" else ("full",)):
            cases=final[variant]
            table[variant]={"any":[k for k in keys if cases[k]["hit_one"]],
                            "both":[k for k in keys if cases[k]["hit_all"]],
                            "display":[k for k in keys if cases[k]["shown"]],
                            "correct_behavior_by_source":[k for k in keys if cases[k]["correct_sources"]]}
            for k in keys:
                assert cases[k]["comparison"]==first[variant][k]["comparison"]
        out[group]=table
    for group,keys in (("cross_anchor",cross),("literal_anchor",literal)):
        cases=[k+arm for k in keys for arm in "ab"]
        first_k,final_k=first["full"],final["full"]
        out[group]=dict(legacy=[k for k in cases if set(before[k]["want"])<=set(before[k]["shown"])],
                        excess_rank=[k for k in cases if len(first_k[k]["raw_rank"])!=1],
                        initial_shown=[k for k in cases if first_k[k]["shown"]],
                        initial_correct=[k for k in cases if first_k[k]["correct_sources"]],
                        hint_returned=[k for k in cases if final_k[k]["hints"]],
                        hint_correct=[k for k in cases if final_k[k]["correct_hint"]])
        assert not any(final_k[k]["shown"] or final_k[k]["comparison"] for k in cases)
    out["unclassified"]={k:v["correct_sources"] for k,v in final["prefix"].items()}
    for suite in ("goal","practice"):
        assert stable(final[suite])==stable(first[suite])
        checked=read(HERE/("progress-final.json" if suite=="goal" else "practice-final.json"))["results"]
        for k,v in final[suite].items():
            proposal=checked[k]["checked"]["suggestion"]
            assert bool(proposal)==bool(v["suggestion"])
            if proposal:
                assert proposal["exercise"]==v["accepted"]["exercise"] and not v["refused"]["exercise"]
        out[suite]={"started":[k for k,v in final[suite].items() if v["suggestion"]],
                    "shadow":[k for k,v in final[suite].items() if v["shadow"]]}
    unique=set()
    out["calls"]={}
    for suite in final:
        items={v["hash"] for v in final[suite].values()}
        assert not items&unique
        unique.update(items)
        responses=[]
        for h in items:
            req=read(SAVED/(h+".input"))
            res=read(SAVED/(h+".json"))
            assert h==digest(req)==res["input_hash"] and req["model"]==res["model"]
            responses.append(res)
        sec=[v["seconds"] for v in responses]
        out["calls"][suite]={"count":len(responses),"seconds":round(sum(sec),3),
                             "median_seconds":round(median(sec),4),
                             **{k:sum(v["usage"][k] for v in responses) for k in responses[0]["usage"]}}
    attempts=[read(p)["hash"] for p in SAVED.glob("*.attempt")]
    assert set(attempts)==unique and len(attempts)==len(unique)
    assert not list(SAVED.glob("*.failed"))
    natural=read(HERE/"natural.json")
    real_ui=read(HERE/"live-reader.json")
    native=read(HERE/"native.json")
    assert natural["pushed_count"]==0 and all(before[k]["want"] for k in cross)
    assert all(read(HERE/"audit/s2-knowledge.json")["records"][sid]["text"] in natural["answer"]
               and sid in natural["answer"] and sid not in natural["prompt"] for sid in before["k1"]["want"])
    out["total_calls"]=len(attempts)+1+native["attempts"]+sum(
        v["calls"] for v in natural["inner_usage"]+real_ui["usage"])
    assert out["total_calls"]<=80
    return out


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path)
    a=parser.parse_args()
    if not __debug__:
        raise RuntimeError("assertions required")
    data=summarize()
    if a.out:
        dump(a.out,data)
    else:
        assert data==read(HERE/"scores.json")
    for k,v in data.items():
        print(k,v)
