"""Compare work selections with the declared plan. No data outside synthetic projects."""
from pathlib import Path
import json,sys,os,tempfile,hashlib

here=Path(__file__).resolve().parent
repo=here.parents[1]
sys.path.insert(0,str(repo/"experiments"/"threads"))
import feed
src=(Path(sys.argv[1])/"src").resolve(strict=True)
out=Path(sys.argv[2])
out.mkdir(parents=True)
plan=json.loads((here/"fresh.json").read_bytes())
def save(k,obj):
    (out/(k+".json")).write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding="utf8")
def hashes():
    return {name:hashlib.sha256((src/"northstar_agent_memory"/name).read_bytes()).hexdigest()
            for name in ("intents.py","workspace.py","outcomes.py","product.py","membership.py")
            if (src/"northstar_agent_memory"/name).is_file()}
first=hashes()
save("before",first)
with tempfile.TemporaryDirectory(prefix="ns-fresh-") as location:
    area=Path(location).resolve()
    root=feed.setup(area,src)
    os.environ.pop("NORTHSTAR_WORKSPACE",None)
    q=plan["query"]
    summary=[]
    for test in plan["cases"]:
        p=feed.sample.register(root,area/test["id"])
        feed.add(root,p,area,test["visits"])
        response=feed.call(src,root,p,dict(overview=("workspace",{}),pull=("recall",dict(query=q,mode="pull")),handoff=("handoff",dict(query=q))))
        save(test["id"]+"-first",response)
        ws=response["pull"]["workspace"]
        found=ws["status"]=="choose" and ws["detail"] is None if len(test["expect"])>1 else ws["status"]=="ok" and ws["detail"] is not None
        print(test["id"],"select",found,ws["status"],flush=True)
        checks=[]
        calls={}
        for i,w in enumerate(test["expect"]):
            match=[v for v in response["overview"]["works"] if w["goal"] in v["goal"]]
            if len(match)==1:
                calls["selected"+str(i)]=("workspace",dict(work_id=match[0]["id"],query=q))
                calls["handoff"+str(i)]=("handoff",dict(work_id=match[0]["id"],query=q))
        selected=feed.call(src,root,p,calls) if calls else {}
        save(test["id"]+"-picked",selected)
        for i,w in enumerate(test["expect"]):
            info=selected.get("selected"+str(i)) or {}
            cont=selected.get("handoff"+str(i)) or {}
            d=info.get("detail") or {}
            records=[(r["role"],r["text"]) for r in d.get("rows",[])]
            direction=d.get("assessment")
            same=cont.get("workspace",{}).get("detail")==d
            seen=any(role==w["state"] and w["result"] in text for role,text in records)
            avoid=[line for line in w["avoid"] if line in str(info) or line in str(cont)]
            success=found and direction==w["state"] and seen and same and not avoid
            r=dict(goal=w["goal"],state=direction,seen=seen,same=same,avoid=avoid,success=success,records=records)
            checks.append(r)
            print(json.dumps(r,ensure_ascii=False),flush=True)
        summary.append(dict(case=test["id"],status=ws["status"],select=found,results=checks))
        save("summary",summary)
save("after",hashes())
print("Files unchanged during run",hashes()==first)
