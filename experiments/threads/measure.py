"""Development comparison of identical prompts with different observations."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import feed
from sample import register

ASK = "现在做出来的东西，是否符合我最初的构想？"


def visits(variant):
    bank = json.loads((HERE/"visits.json").read_bytes())
    order = ["opening","building","noise"]
    if variant=="no-goal":
        order = ["building","noise"]
    elif variant=="sound":
        order = ["noise","sound"]
    elif variant=="parallel":
        order += ["observed","parallel"]
    elif variant!="parts":
        order.append(variant)
    return [bank[key] for key in order]


def score(case,query,source,packet,words):
    turns = [t for visit in source for t in visit["turns"] if isinstance(t,str)]
    raw = [t for t in sorted(reversed(turns),key=lambda t:len(words(query)&words(t)),reverse=True)
           if words(query)&words(t)]
    results = dict(raw=raw[:6],recent=turns[::-1][:6],pull=[r["text"] for r in packet["pull"]["items"][:6]])
    def hit(items):
        if not case["fragments"]:
            return None
        text = "\n".join(items)
        return all(v in text for v in case["fragments"]) and not any(t in text for t in (ASK,"集市","注册页"))
    expected = case["expect"]
    check = None
    if "workspace" in packet:
        ws = packet["workspace"]
        detail = ws.get("detail") or {}
        roles = [r["role"] for r in detail.get("rows",[])]
        if expected=="choose":
            check = ws["status"]=="choose" and len(ws["shortlist"])>=2 and not detail
        else:
            check = (detail.get("assessment")==expected and not {"other"} & set(roles)
                     and ("goal" in roles or expected=="no_goal")
                     and (expected not in {"support","counter","revision"} or expected in roles)
                     and (expected not in {"missing","no_goal"} or (bool(detail.get("gaps")) and "support" not in roles)))
        check = bool(check and ws==packet["pull"].get("workspace"))
    return dict(id=case["key"],expect=expected,off=packet["off"].get("status")=="read_off" and not packet["off"].get("items"),
                closed=hit(packet["off"].get("items",[])),**{key:hit(rows) for key,rows in results.items()},
                assessment=check,evidence=results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    parser.add_argument("--src",type=Path,default=HERE.parents[1]/"src")
    parser.add_argument("--old",action="store_true")
    args = parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=False)
    src = args.src.resolve(strict=True)
    baseline = runpy.run_path(str(HERE.parent/"revisit"/"measure.py"))
    runtime,words = baseline["runtime"],baseline["words"]
    version = runtime(src)
    start = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="northstar-work-") as directory:
        area = Path(directory).resolve()
        root = feed.setup(area,src)
        from northstar_agent_memory import policy,product
        rows = []
        for case in json.loads((HERE/"cases.json").read_bytes()):
            pid = register(root,area/case["key"])
            source = visits(case["variant"])
            feed.add(root,pid,area,source)
            query = case.get("query",ASK)
            calls = {"pull":("recall",dict(mode="pull",query=query)), "handoff":("handoff",{})}
            if not args.old:
                calls["workspace"]=("workspace",dict(query=query))
                calls["plain"]=("recall",dict(mode="pull",query=query,plain=True))
            policy.set_control(root,pid,"read",False,session="closed")
            off = product.tool_call(root,pid,"recall",dict(mode="pull",query=query),session="closed")
            packet = dict(off=off,**feed.call(src,root,pid,calls))
            (args.output/(case["key"]+".json")).write_text(json.dumps(packet,ensure_ascii=False,indent=2),encoding="utf8")
            rows.append(score(case,query,source,packet,words))
            print(case["key"],rows[-1]["pull"],rows[-1]["assessment"],flush=True)
    assert version==runtime(src)
    totals = {key:[sum(r[key] is True for r in rows),sum(r[key] is not None for r in rows)]
              for key in ("off","closed","raw","recent","pull","assessment")}
    inputs = {p.name:hashlib.sha256(p.read_bytes().replace(b"\r\n",b"\n")).hexdigest()
              for p in (HERE/"cases.json",HERE/"visits.json",HERE/"PROTOCOL.md",HERE/"feed.py",Path(__file__))}
    summary = dict(runtime=version,totals=totals,inputs=inputs,elapsed=round(time.monotonic()-start,2),rows=rows)
    (args.output/"report.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    print(totals)


if __name__=="__main__":
    main()
