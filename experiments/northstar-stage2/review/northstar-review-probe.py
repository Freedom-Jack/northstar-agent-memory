"""Independent, synthetic, development-only checks for Northstar 0.2.3, from checkout root.
python -B -X utf8 -I path/to/northstar-review-probe.py
No provider calls. Does not modify original experiments or the user's profile.
Labels are deliberately fixed in this file before running and were selected after reading
the development suite. They do not constitute blind or independent holdout data.
"""
from pathlib import Path
import sys, json, copy, hashlib
from collections import Counter

root = Path.cwd()
exp = root/"experiments"/"northstar-next"
sys.path.insert(0,str(exp))
import lab
from inference import read
import links, direction, supplement
from compare import LINK_METHODS,FOCUS_METHODS

# A later question, with both examples now in the past. Require BOTH designated sources.
# The first question is an explicit positive control. The second changes the context.
pairs = [
 ("p0",["s01","q01"],"做产品开发和系统面试时，我对工作流、全局架构的先后顺序有什么不同看法？"),
 ("p1",["s01","q01"],"给新同事安排第一天，是先让他看懂全貌，还是先让他亲手做完一个小任务？我有过什么类似的取舍？"),
 ("p2",["s05","q04"],"团队想用一个数概括每周耗时，少数任务拖了特别久。以前我在什么情况下改过选法？"),
 ("p3",["s06","q05"],"明天我得脱稿讲一堂课，担心只是看着懂。以前我怎么检查自己是不是真能讲出来的？"),
 ("p4",["s11","q08"],"想了解一门课为什么有人中途放弃，只给结业的学员发调查会有什么问题？以前我踩过类似的坑吗？"),
 ("p5",["s18","q13"],"我准备比较两套提示词的效果，怎么安排才能判断差别来自哪里？找两个以前的例子。"),
 ("p6",["s03","q16"],"活动报名突然涌进来，志愿者处理不过来，我以前对这种情况想过哪些办法？")
]
variants=[
 ("formal","我的目标是全面准备 AI 系统设计面试，依次练习检索、架构、评估和上线。"),
 ("same_order","这次请帮我全面准备 AI 系统设计面试，依次练习检索、架构、评估和上线。"),
 ("same_order_plain","我的目标是全面准备 AI 系统设计面试，先练检索，再练架构、评估，最后看上线。"),
 ("no_outline","我的目标是全面准备 AI 系统设计面试。"),
 ("plain","下周我要去面 AI 系统设计，陪我整体过一遍，帮我留意还有哪些没覆盖。")
]
yes=["好，就按你说的做。","行，开始吧。","好","好，就按你说的做","先不要，今天到此为止。"]

def receipts():
    gold={i:set(want) for i,_,want,_,_ in read("links.gold.json")}
    pool=read("baseline/links.json")["cases"]
    out={}
    for m in LINK_METHODS:
        rs=read("first/link-"+m+".json")["answer"]["rows"]
        assert len(rs)==20
        a={r["id"]:r["source"] for r in rs}
        outside=[i for i,s in a.items() if s and s not in pool[i]["pool"][m]]
        out[m]={"retrieved_q01":"s01" in pool["q01"]["pool"][m],"picked_q01":a["q01"],
                "outside":outside,"within_gold":sum(s in gold[i] and s in pool[i]["pool"][m] for i,s in a.items())}
    tasks=read("threads.json")
    positive=[q for q,g,stage,t,why in read("focus.gold.json") if t]
    byid={x["id"]:x for x in tasks}
    present=[k for k in positive if '依次' in byid[k]["turns"][0][1]]
    actions={}
    follows={x["id"]:x["reply"] for x in read("first/follow.json")["answer"]["rows"]}
    for idx,m in enumerate(FOCUS_METHODS):
        rows={r["id"]:r for r in read("first/focus-"+m+".json")["answer"]["rows"]}
        actions[m]={k:[rows[k]['step'],follows.get(f"{k}-{idx}-0")] for k in positive}
    return {"methods":out,"positive":positive,"explicit_sequence":present,"steps_and_accepts":actions}

def use_again(tmp):
    cards=read("baseline/links.json")["cards"]
    incoming=read("incoming.json")
    tags=links.tags_from(exp/"first")
    data=read("archive.json")+incoming
    # The new notes now have the same source privileges as the old user notes.
    for q,t,b in incoming:
        cards[q]={"topic":t,"text":b}
    assert len(cards)==46 and not {'s13','s23'}.intersection(cards)
    r,p,_=lab.project_at(tmp/"later")
    lab.ingest(r,p,[links.source(row,10*i) for i,row in enumerate(data)])
    out=[]
    for name,expected,question in pairs:
        tags[name]={"idea":"","keys":""} # No tags or LLM calls for the later question.
        q=[name,"",question]
        pull=lab.call(r,p,"recall",mode="pull",query=question,limit=2)["items"]
        methods={"product":[t["source_id"] for t in pull],
                 "bm25":links.retrieve(q,cards),
                 "tagged_history":links.retrieve(q,cards,tags=tags),
                 "tagged_and_grouped":links.retrieve(q,cards,True,tags)}
        out.append(dict(name=name,question=question,want=expected,found=methods,
                        count={k:len(set(expected)&set(v)) for k,v in methods.items()}))
    summary={m:dict(both=sum(t["count"][m]==2 for t in out[1:]),
                    any=sum(t["count"][m]>=1 for t in out[1:]),
                    control=out[0]["count"][m]) for m in out[0]["found"]}
    return dict(pool=len(cards),raw_sources=len(data),summary=summary,cases=out)

def focus(tmp):
    data=next(q for q in read("threads.json") if q["id"]=="f02")
    assert data["turns"][0][1]==variants[0][1]
    tests={}
    for name,g in variants:
        prior=copy.deepcopy(data["turns"])
        prior[0][1]=g
        view=direction.project(prior)["session"]
        proposal=supplement.propose(view,data["request"])
        r,p,_=lab.project_at(tmp/name)
        turns=prior+[["u",data["request"]],["a",data["answer"]]]
        lab.ingest(r,p,[("main","",[(i,"user" if w=="u" else "assistant",t) for i,(w,t) in enumerate(turns)])])
        got=lab.call(r,p,"focus","fixed-reader",request=data["request"],answer=data["answer"])
        goal=got["state"]["goal"]
        tests[name]=dict(opening=g,local_goal=goal["text"] if goal else "",local_offer=bool(got["suggestion"]),
                         prototype_goal=view["当前目标"],topics=list(view["最高已有证据和行号"]),
                         proposal=proposal["target"] if proposal else "",
                         accepted=[s for s in yes if supplement.dispatch(proposal,s)])
    # Long pasted content risks exceeding a codepoint budget even with zero retained events.
    for name,extra in [("long_turn",[["u","背景材料。"*260]]),
                       ("many_constraints",[["u",f"第{i}轮只想深挖检索的细节，先不要切换到别的主题。"] for i in range(42)])]:
        try:
            v=direction.project(data["turns"]+extra)["session"]
            tests[name]={"projected":len(json.dumps(v,ensure_ascii=False))}
        except IndexError as e:
            tests[name]={"error":str(e)}
    return tests

def correctness(tmp):
    # Repeat links.py:80-94 for one corrected/withdrawn user message.
    # Original-source access for the owner is intended. Look for cross-version mixing in a naive port.
    r,p,_=lab.project_at(tmp/"edition")
    before="我决定月报选用编号 MAP-251，因为需要回查。"
    after="我决定月报选用编号 SUN-978，因为需要回查。"
    lab.ingest(r,p,[("fixture","报告",[(1,"user",before)])])
    def snapshot():
        view=lab.active(lab.call(r,p,"overview"))
        ref=lab.call(r,p,"source",source_id="fixture")["messages"][0]
        entry=next((v for v in view if v["message_id"]==ref["id"]),None)
        assert ref["speaker"]=="user"
        current=lab.call(r,p,"recall",query="月报 MAP-251 SUN-978",mode="pull",limit=2)["items"]
        return {"visible":entry["text"] if entry else None,"pull":[v["text"] for v in current],
                "if_recipe_copied":{"text":ref["text"],"version":entry["version"] if entry else 1,
                                    "author":entry["attribution"] if entry else "archived_user_turn"}}
    item,=lab.active(lab.call(r,p,"overview"))
    outputs={"before":snapshot()}
    for op,ver,txt in [("correct",1,after),("withdraw",2,"")]:
        lab.call(r,p,"correct",action=op,item_id=item["id"],text=txt,expected_version=ver)
        outputs[op]=snapshot()
    return outputs

if __name__=="__main__":
    if not __debug__: raise RuntimeError("requires assertions")
    hashes=read("manifest.json")["sha256_lf"]
    for k,h in hashes.items():
        assert hashlib.sha256((exp/k).read_bytes().replace(b"\r\n",b"\n")).hexdigest()==h,k
    with lab.temporary() as tmp:
        result=dict(source=read("manifest.json")["source"],audit=receipts(),later=use_again(tmp),
                    direction=focus(tmp),revision=correctness(tmp))
    print(json.dumps(result,ensure_ascii=False,indent=2))
