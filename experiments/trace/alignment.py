"""Development probes, exposed after first measurement. Run only against course.inspect and synthetic rows."""
import hashlib
import json
import sys
from pathlib import Path

HERE=Path(__file__).resolve().parent
PROJECT=HERE.parents[1]
def measures(case):
    from northstar_agent_memory import course
    rows=[]
    for turn,dialog in enumerate(case["dialog"],1):
        for role,text in zip(("user","assistant"),dialog):
            if not text: continue
            rows.append(dict(id="s"+str(len(rows)),speaker=role,text=text,turn_id=str(turn),
                             source_id="synthetic",origin="typed" if role=="user" else "assistant_output"))
    latest=dict(question=next(r for r in reversed(rows) if r["speaker"]=="user"),
                answer=rows[-1] if rows[-1]["speaker"]=="assistant" else None)
    route=course.inspect(rows,[],latest) or {}
    pos=route.get("next")
    target=route["steps"][pos]["text"] if pos is not None else None
    back=(route.get("return_to") or {}).get("text")
    checks=dict(recognized=bool(route),status=route.get("status") in case["status"],
        target=(case["target"].lower() in (target or "").lower()) if case["target"] else pos is None,
        effort=case["left"] is None or route.get("budget")==case["left"],
        reminder=case["back"] is None or case["back"].lower() in (back or "").lower(),
        authority=route.get("authorization")=="evidence_only")
    return dict(num=case["num"],lang=case["lang"],kind=case["kind"],actual=route.get("status"),
        next=target,left=route.get("budget"),back=back,pass_all=all(checks.values()),checks=checks,
        expected=case["status"],unsafe=bool(not case["target"] and (pos is not None or route.get("status") in course.ACTION)))


def main():
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path)
    args=parser.parse_args()
    manifest=HERE/"course-fixture.json"
    tests=json.loads(manifest.read_bytes())
    mod=PROJECT/"src"/"northstar_agent_memory"/"course.py"
    sys.path.insert(0,str(PROJECT/"src"))
    before=hashlib.sha256(mod.read_bytes()).hexdigest()
    result=[measures(c) for c in tests]
    assert before==hashlib.sha256(mod.read_bytes()).hexdigest()
    report=dict(module=before,manifest=hashlib.sha256(manifest.read_bytes()).hexdigest(),rows=result,
               good=sum(r["pass_all"] for r in result),total=len(result),unsafe=sum(r["unsafe"] for r in result),
               recognized=sum(r["checks"]["recognized"] for r in result))
    print("Matched",report["good"],"/",report["total"],"unexpected movements",report["unsafe"])
    if args.out:
        with args.out.open("x",encoding="utf8") as f:
            json.dump(report,f,ensure_ascii=False,indent=2)

if __name__=="__main__":main()
