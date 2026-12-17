"""Compare predeclared fields, not predictions about human or assistant success."""
from pathlib import Path
import json
import argparse


def matches(key,row):
    expected=row["expected"]
    d=row["seen"]
    if expected=="quiet":
        return d["target"] is None and d["timing"]=="suppressed"
    if expected=="conflict":
        return d["conflict"]
    if expected=="different":
        return d["trial"]=="incomparable" and not d["best"]
    if expected in ("regression","improving"):
        return (d["trial"]==expected and d["best"]=={"dip":"9/10","rise":"9/10","repair":"10/10"}[key]
                and d["latest"]=={"dip":"4/10","rise":"9/10","repair":"10/10"}[key])
    if expected in ("incomparable","subjective","untested"):
        return d["trial"]==expected and not d["best"]
    return d["evaluation"]==expected and d["target"]==("评估" if expected=="demonstrated" else "故障处理")


def compare(baseline,*versions):
    reports=[json.loads(p.read_bytes()) for p in (baseline,*versions)]
    original=reports[0]
    result={}
    for i,report in enumerate(reports):
        assert report["inputs"]==original["inputs"]
        rows=report["rows"]
        assert rows.keys()==original["rows"].keys()
        for key,row in rows.items():
            old=original["rows"][key]
            assert all(row[a]==old[a] for a in ("expected","required","rows"))
            assert all(row["metrics"][m]==old["metrics"][m] for m in ("last","ends","all","unique","off"))
        for metric in (["off","last","ends","all","unique"] if i==0 else [])+["tool"]:
            numbers=[d["metrics"][metric] for d in rows.values()]
            totals=dict(n=len(rows),found=sum(all(d["found"]) for d in numbers),
                        quoted=sum(d["chars"] for d in numbers),serialized=sum(d["wire"] for d in numbers))
            if metric=="tool":
                totals.update(runtime=report["runtime"],same=sum(r["same"] for r in rows.values()),
                    quiet=[k for k,r in rows.items() if r["expected"]=="quiet" and r["seen"]["target"] is None],
                    failed=[k for k,r in rows.items() if not matches(k,r)])
                result[report["runtime"][:10]]=totals
            else:
                result[metric]=totals
    return result


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports",type=Path,nargs="+")
    print(json.dumps(compare(*parser.parse_args().reports),ensure_ascii=False,indent=2))
