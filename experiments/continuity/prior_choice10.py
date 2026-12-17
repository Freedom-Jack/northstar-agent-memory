"""Local evidence experiment only. Never change a current decision or an access rule."""
import json
import re
import sys

from chronology10 import HERE, SRC, QUESTION, VISITS, REQUIRED, main, score


def supplement(root,project,reader,query):
    from northstar_agent_memory import policy, product
    def read(name,**kwargs):
        return product.tool_call(root,project,name,kwargs,session=reader)
    if not (product._PAST.search(query) and product._CURRENT_AND_PAST.search(query)):
        return []
    prior=policy.delivery_token(root,project,reader)
    items=read("recall",query=query,mode="pull").get("items",[])[:6]
    if not items:
        return []
    refs={(i["source_id"],i["message_id"]) for i in items if i["speaker"]=="user"}
    def points_here(ref):
        return ref and (ref["source_id"],ref["message_id"]) in refs
    def checked(rows):
        return rows if prior==policy.delivery_token(root,project,reader) and policy.enabled(
            root,project,"read",reader) else []
    history=[r for t in read("overview").get("topics",[])
             for group in ("ideas","changes","contextual","questions","passages") for r in t[group]]
    pairs=[]
    for old in history:
        if (old.get("action")!="adopt" or old["attribution"]!="adopted_assistant"
                or not points_here(old.get("change_evidence"))):
            continue
        latest=max((r for r in history if r["id"]==old["id"]),key=lambda r:r["version"])
        if (latest["version"]==old["version"]+1 and latest["action"] in {"natural_withdraw","supersede"}
                and latest["status"] in {"retracted","superseded"}
                and points_here(latest.get("change_evidence"))):
            pairs.append((old,latest))
    if len(pairs)!=1:
        return checked(items)
    old,latest=pairs[0]
    messages=read("source",source_id=old["source_id"],message_id=old["message_id"]).get("messages",[])
    if (len(messages)!=1 or messages[0]["speaker"]!="assistant" or messages[0]["id"]!=old["message_id"]
            or messages[0]["text"][old["start"]:old["end"]]!=old["text"]):
        return checked(items)
    # No claim that a neighbouring sentence is a reason or was adopted.
    # Preserve its exact separate range for explicit historical review.
    tail=messages[0]["text"][old["end"]:]
    adjacent=re.match(r"[^。！？!?；;\n]{1,120}[。！？!?；;]",tail)
    context=adjacent[0] if adjacent else ""
    card={**old,"validity":"historical","use":"evidence_only","status":latest["status"],
          "disposition":latest["change_evidence"],"adjacent":dict(text=context,
              attribution="assistant_context",start=old["end"],end=old["end"]+len(context))}
    # Replace only an archive hit from a source with no structured anchor.
    if len(items)==6:
        anchored={i["source_id"] for i in items if i["status"]!="archive"}
        evict=next((i for i in reversed(items) if i["status"]=="archive" and i["source_id"] not in anchored
                    and i["source_id"]!=old["source_id"]),None)
        if not evict:
            return checked(items)
        items.remove(evict)
    return checked(items+[card])


def probe(area):
    sys.path.insert(0,str(HERE.parent/"threads"))
    import feed
    root=feed.setup(area,SRC)
    from northstar_agent_memory import policy
    from northstar_agent_memory.core import db,vault
    import os
    if root.resolve()!=area/"home"/"data" or not vault.enrolled(root):
        raise RuntimeError("fresh synthetic vault required")
    os.environ[db.TEST_MARKER]="1"
    if not db._is_test_run(root):
        raise RuntimeError("unrecognized synthetic root")
    pid=feed.sample.register(root,area/"work")
    sources=[r["source_id"] for r in feed.add(root,pid,area,VISITS)]
    def check():
        packet=supplement(root,pid,"fresh",QUESTION)
        with_context=[(sources.index(i["source_id"]),i["speaker"],
                      i["text"]+i.get("adjacent",{}).get("text","")) for i in packet]
        body=json.dumps(packet,ensure_ascii=False)
        return dict(**score(with_context),old=[r["status"] for r in packet if "adjacent" in r],
                    protected=sources[0] in body or REQUIRED["reason"][2] in body,
                    other_suggestion="浅蓝色" in body)
    initial=check()
    policy.select_sources(root,pid,sources[1:],reader="fresh")
    return dict(initial=initial,restricted=check())


if __name__=="__main__":
    main(probe)
