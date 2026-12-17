"""Independent 2026-12-12 diagnostic. Run with -I -B from the project root.
Predeclared synthetic cases, local-only product gates. No model call or personal imports.
Writes new JSON into the supplied non-existing output path. Retains raw ungraded results.
"""
from pathlib import Path
import argparse,sys,os,json,hashlib,time
ap=argparse.ArgumentParser()
ap.add_argument("suite",choices=["knowledge","focus"])
ap.add_argument("out",type=Path)
opts=ap.parse_args()
if not __debug__ or opts.out.exists(): raise RuntimeError("Enable assertions and use a fresh output path")
src=Path(__file__).with_name("s2-audit-cases.json")
assert hashlib.sha256(src.read_bytes().replace(b"\r\n",b"\n")).hexdigest()=="f0c96fbb1e6188e6164a2fb9375c0e5d076f459e12bf288b45bb011603d625eb" or hashlib.sha256(src.read_bytes()).hexdigest()=="f0c96fbb1e6188e6164a2fb9375c0e5d076f459e12bf288b45bb011603d625eb"
spec=json.loads(src.read_text("utf-8"))
root=Path.cwd()
old=root/"experiments"/"northstar-next"
sys.path.insert(0,str(old))
os.environ.update(NORTHSTAR_COMPARE="1",NORTHSTAR_DIRECTION="1",NORTHSTAR_HIDDEN_RUN="0")
for key in ("OPENAI_API_KEY","ANTHROPIC_API_KEY","CODEX_API_KEY","NORTHSTAR_CURRENT_SOURCE"):
    os.environ.pop(key,None)
import lab,links
from northstar_agent_memory import comparison as c,sessions
def knowledge(tmp):
    vault,p,_=lab.project_at(tmp/"kg")
    group=[]
    for arm in (0,1):
        for i,case in enumerate(spec["pairs"]):
            # neutral source IDs with nonadjacent positions
            sid=f"rec{((i+arm*8)*11+5)%29:02d}"
            label,body=case[2+arm*2:4+arm*2]
            group.append((sid,label,[(len(group)*7,"user",body)]))
    lab.ingest(vault,p,group)
    def call(tool,**args): return lab.call(vault,p,tool,**args)
    cards=c._snapshot(vault,p,{},"owner")
    byid={row["source_id"]:row for row in cards}
    assert len(cards)==len(byid)==len(group),[len(cards),list(byid)]
    original={sid:{"topic":label,"text":turns[0][2]} for sid,label,turns in group}
    assert all(x["text"]==original[x["source_id"]]["text"] for x in cards)
    prepared={}
    def check(ask,anchor=None):
        if anchor:
            args=dict(item_id=anchor["id"],expected_version=anchor["version"])
            ask=anchor["text"]
        else: args=dict(query=ask)
        rows=[x for x in cards if c._fingerprint(x["text"])!=c._fingerprint(ask)
              and (not anchor or x["message_id"]!=anchor["message_id"])]
        found=c.rank_candidates(ask,c.prepare(rows,expand=True),expand=True,fusion=True)
        brute=links.retrieve(["question","",ask],{x["source_id"]:original[x["source_id"]] for x in rows})
        start=time.monotonic()
        response=call("compare",**args)
        elapsed=round((time.monotonic()-start)*1000)
        assert response==c.choose(ask,found,anchor)
        for item in response["items"]:
            assert item["text"]==original[item["source_id"]]["text"]
        shown=[x["source_id"] for x in response["items"] if x!=anchor]
        result={"bm25":brute,"candidates":[x["source_id"] for x in found],"shown":shown,
                "ms":elapsed,"product":response}
        if not anchor:
            result["pull"]=[r["source_id"] for r in call("recall",query=ask,limit=2,mode="pull")["items"]]
        return result
    for i,row in enumerate(spec["pairs"]):
        k=row[0]
        prepared[k]=check(row[6])
        print(k,prepared[k]["shown"],flush=True)
        for side in [0,1]:
            prepared[k+("a","b")[side]]=check("",byid[group[i+side*8][0]])
    for k,q in spec["neg"]: prepared[k]=check(q)
    # Attach labels only after all rankings and API calls are complete.
    for i,row in enumerate(spec["pairs"]):
        k=row[0];a,b=group[i][0],group[i+8][0]
        for topic,expected in [(k,[a,b]),(k+"a",[b]),(k+"b",[a])]:prepared[topic]["want"]=expected
    for k,q in spec["neg"]:prepared[k]["want"]=[]
    return {"records":original,"results":prepared}
def focus(tmp):
    data={}
    for case in spec["conv"]:
        k=case["id"]
        db,p,_=lab.project_at(tmp/k)
        turns=case["turns"]
        def make(name,ll,offset=0):
            return (name,"",[(offset+n,"user" if r=="u" else "assistant",t) for n,(r,t) in enumerate(ll)])
        # A separate authorized thread with a conflicting goal. Calls name the selected source.
        other="我的目标是安排周末的徒步路线。"
        lab.ingest(db,p,[make("main",turns),make("other",[["u",other]],80)])
        sel=(db,p,"r","main")
        orig=lab.call(db,p,"source","r",source_id="main")["messages"]
        assert [[m["speaker"][0],m["text"]] for m in orig]==turns
        passive=sessions.review(*sel,requested=False)
        explicit=sessions.review(*sel)
        step=explicit.get("suggestion")
        out={"explicit":explicit,"passive":passive}
        if step:
            sid=step["id"]
            out["accepted"]=sessions.respond(*sel,sid,"行，开始吧。")
            out["replay"]=sessions.respond(*sel,sid,"好")
            otherstep=sessions.review(*sel).get("suggestion")
            if otherstep:
                out["declined"]=sessions.respond(*sel,otherstep["id"],"先不要，今天到此为止。")
                out["after_no"]=sessions.respond(*sel,otherstep["id"],"好")
        data[k]=out
        state=explicit.get("state",{})
        print(k,state.get("status"),state.get("current_stage"),(step or {}).get("target","-"),flush=True)
    return data
with lab.temporary() as tmp:
    data=knowledge(tmp) if opts.suite=="knowledge" else focus(tmp)
with opts.out.open("x",encoding="utf-8") as f:
    json.dump(data,f,ensure_ascii=False,indent=2)
    f.write("\n")
