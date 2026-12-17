"""Run an unchanged reader endpoint and a launch-bound stdio server on the same authorized turns."""
import sys
from pathlib import Path
import tempfile
import json
import argparse
import hashlib
import runpy
from time import monotonic
from threading import Thread
from urllib.request import Request, build_opener, ProxyHandler

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import project
from cases import build


def evidence(value,required):
    words=[]
    def collect(obj):
        if isinstance(obj,str):
            words.append(obj)
        elif isinstance(obj,dict):
            for k,v in obj.items():
                if k in ("text","quote"):
                    collect(v)
                elif isinstance(v,(dict,list)):
                    collect(v)
        elif isinstance(obj,list):
            for v in obj:
                collect(v)
    collect(value)
    return dict(found=[any(p in w for w in words) for p in required],
                chars=sum(map(len,words)),wire=len(json.dumps(value,ensure_ascii=False,separators=(",",":"))))


def observe(data):
    s=data["state"]
    trial=s.get("trials") or {}
    coverage=s.get("coverage",{}).get("评估",{})
    return dict(status=s.get("status"),trial=trial.get("status"),best=(trial.get("best") or {}).get("score"),
        latest=(trial.get("latest") or {}).get("score"),levels={k:v.get("level",v["stage"]) for k,v in s["coverage"].items()},
        evaluation=coverage.get("level"),conflict=any(q["kind"]=="conflict" for q in trial.get("quality",[])),
        target=(data.get("suggestion") or {}).get("target"),timing=s.get("timing"))


def run(area,src,out,cases):
    root=project.setup(area,src)
    pid=project.feed.sample.register(root,area/"work")
    from northstar_agent_memory import reader_ui,policy
    ids=project.add(root,pid,area,[c[1] for c in cases])
    server,url=reader_ui.make_server(root,pid,"reader")
    base,token=url.split("#")
    opener=build_opener(ProxyHandler({}))
    def post(name,args):
        req=Request(base+"api",data=json.dumps(dict(name=name,args=args)).encode(),headers={
            "Authorization":"Bearer "+token,"Content-Type":"application/json"})
        with opener.open(req,timeout=120) as reply:
            return json.load(reply)
    result={}
    with server:
        th=Thread(target=server.serve_forever,daemon=True)
        th.start()
        try:
            for (key,visit,expected,required),sid in zip(cases,ids,strict=True):
                all_text=[t for turn in visit["turns"] for t in turn if t]
                raw=dict(last=all_text[-2:],ends=all_text[:2]+all_text[-2:],all=all_text,
                         unique=list(dict.fromkeys(all_text)))
                reader=post("direction",dict(source_id=sid))
                if reader.get("suggestion"):
                    for k in ("id","expires"):
                        reader["suggestion"].pop(k,None)
                tool=project.bound(src,root,pid,sid)
                policy.set_control(root,pid,"read",False,session="fresh")
                try:
                    off=project.bound(src,root,pid,sid)
                finally:
                    policy.set_control(root,pid,"read",True,session="fresh")
                assert off=={"status":"read_off","items":[]}
                metrics={k:evidence(v,required) for k,v in dict(**raw,off=off,tool=tool).items()}
                trial=observe(tool)
                result[key]=dict(expected=expected,required=required,metrics=metrics,seen=trial,
                                 same=trial==observe(reader),rows=len(all_text))
                (out/(key+".json")).write_text(json.dumps(dict(reader=reader,tool=tool,off=off,
                                words=all_text),ensure_ascii=False,indent=2),encoding="utf8")
                print(key,trial["trial"],trial['evaluation'],trial['target'],metrics["tool"]["found"],flush=True)
        finally:
            server.shutdown()
            th.join()
    return result


def main():
    cli=argparse.ArgumentParser()
    cli.add_argument("out",type=Path)
    cli.add_argument("--src",type=Path,default=HERE.parents[1]/"src")
    cli.add_argument("--case",nargs="+")
    args=cli.parse_args()
    args.out.mkdir(parents=True,exist_ok=False)
    src=args.src.resolve(strict=True)
    cases=[c for c in build() if not args.case or c[0] in args.case]
    version=runpy.run_path(str(HERE.parent/"revisit"/"measure.py"))["runtime"]
    start=monotonic()
    before=version(src)
    with tempfile.TemporaryDirectory(prefix="ns-compare-") as tmp:
        rows=run(Path(tmp).resolve(),src,args.out,cases)
    assert version(src)==before
    inputs={n:hashlib.sha256((HERE/n).read_bytes().replace(b"\r\n",b"\n")).hexdigest()
            for n in ("project.py","cases.py","demo.json","measure.py","PROTOCOL.md")}
    report=dict(runtime=before,inputs=inputs,rows=rows,elapsed=round(monotonic()-start,3))
    (args.out/"report.json").write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding="utf8")


if __name__=="__main__":
    main()
