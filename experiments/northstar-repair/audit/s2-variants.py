"""Post-hoc attribution checks. Same synthetic materials, no online calls.
Run under -I -B from repository root with the other audit files in this folder.
These are diagnostics, not additional independent samples.
"""
from pathlib import Path
import os,sys,json,hashlib
base=Path(__file__).resolve().parent
def load(n): return json.loads((base/n).read_text(encoding="utf-8"))
spec=load("s2-audit-cases.json")
prior=load("s2-knowledge.json")
old=Path.cwd()/"experiments"/"northstar-next"
sys.path.insert(0,str(old))
os.environ.update(NORTHSTAR_COMPARE="1",NORTHSTAR_DIRECTION="1",NORTHSTAR_HIDDEN_RUN="0")
import lab,links
from northstar_agent_memory import sessions,comparison as c
def seed(tmp):
    first=json.loads((old/"archive.json").read_text("utf-8"))[0][2]
    last=json.loads((old/"incoming.json").read_text("utf-8"))[0][2]
    q="给新同事第一天先讲全貌，还是先做小任务？"
    v=spec["pairs"][0]
    out={}
    # Same goal, no forced subject titles, change only the form of the two retained statements.
    for i, (a,b) in enumerate([(first,last),(first[3:],last[3:]),("我觉得"+first[3:],"我觉得"+last[3:]),(v[3],v[5])]):
        db,p,_=lab.project_at(tmp/("v"+str(i)))
        lab.ingest(db,p,[("a","",[(1,"user",a)]),("b","",[(30,"user",b)])])
        def call(name,**opts):return lab.call(db,p,name,**opts)
        shots=[]
        for text in (q,v[6]):
            resp=call("compare",query=text)
            shots.append({"query":text,"status":resp["status"],"detail":resp["comparison"],"shown":[x["source_id"] for x in resp["items"]]})
        cards=c._snapshot(db,p,{},"owner")
        ranks=[x["source_id"] for x in call("recall",mode="pull",query="工作流 全局架构 交付障碍 面试官 组件关系 开工")["items"]]
        out[str(i)]={"raw":[a,b],"source_count":sum(bool(call("source",source_id=sid)["messages"]) for sid in ["a","b"]),
                     "eligible":[x["source_id"] for x in cards],"direct_search":ranks,"checks":shots}
        if i==0:
            row=next(t for t in cards if t["source_id"]=="a")
            new="我决定旅行时用紫色行李牌，因为机场取件更容易辨认。"
            def stage():
                ref=call("source",source_id="a")["messages"][0]
                current=call("compare",query=q)
                search=call("recall",mode="pull",query="工作流 交付障碍 行李牌 机场")
                return {"current_texts":[x["text"] for x in c._snapshot(db,p,{},"owner") if x["source_id"]=="a"],
                        "owner_original":ref["text"],"displayed":[x["text"] for x in current["items"]],
                        "pull":[x["text"] for x in search["items"] if x["source_id"]=="a"]}
            out["versions"]={"v1":stage()}
            for op,rev,text in [("correct",1,new),("withdraw",2,"")]:
                call("correct",action=op,item_id=row["id"],expected_version=rev,text=text)
                out["versions"][op]=stage()
    return out
def turns(tmp):
    data={}
    m=next(x for x in spec["conv"] if x["id"]=="m2")
    for i,prefix in enumerate(["我得","我要","帮我","我想","我需要"]):
        hist=[[u,t] for u,t in m["turns"]]
        hist[0][1]=prefix+hist[0][1][2:]
        root,p,_=lab.project_at(tmp/f"lang{i}")
        lab.ingest(root,p,[("m","",[(j,"user" if a=="u" else "assistant",b) for j,(a,b) in enumerate(hist)])])
        reply=sessions.review(root,p,"r","m")
        data[prefix]={"opening":hist[0][1],"goal":(reply["state"]["goal"] or {}).get("text"),
                      "target":(reply["suggestion"] or {}).get("target")}
    return data
def rankonly():
    cards=[dict(v,source_id=k,id=k) for k,v in prior["records"].items()]
    scores={}
    for k,_,_,_,_,_,q,_ in spec["pairs"]:
        found=c.rank_candidates(q,c.prepare(cards))
        assert [r["source_id"] for r in found]==prior["results"][k]["candidates"]
        docs={card["source_id"]:dict(topic="",text=card["text"]) for card in cards}
        docs2=dict(prior["records"])
        raw=c.rank_candidates(q,c.prepare(cards,expand=False),expand=False,fusion=False)
        scores[k]=dict(text_bm25=links.retrieve(["","",q],docs),plain_rank=[x["source_id"] for x in raw],
                       title_bm25=links.retrieve(["","",q],docs2),expanded=[x["source_id"] for x in found])
    return scores

def diagnostic_perfect_candidates():
    # Counterfactual supplied targets, not an evaluation of retrieval.
    results={}
    for k,_,_,_,_,_,query,_ in spec["pairs"]:
        pair=[dict(prior["records"][sid],message_id=sid,occurred_at=str(i),recorded_at=str(i))
              for i,sid in enumerate(prior["results"][k]["want"])]
        results[k]={"supplied_two":c.choose(query,pair)["status"],
            "supported_pair":c._supported(pair[0]["text"],pair[1]["text"]),
            "query_matches":[c._supported(query,r["text"]) for r in pair]}
    return results

with lab.temporary() as tmp:
    out=dict(same_material=seed(tmp),phrasing=turns(tmp),matched_baselines=rankonly(),ideal_input=diagnostic_perfect_candidates())
print(json.dumps(out,ensure_ascii=False,indent=2))
