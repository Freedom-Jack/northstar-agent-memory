"""Inspect a selection, explicit follow-ups and selection loss in separate MCP processes."""
import argparse
from pathlib import Path
import json
import sys
import tempfile
from time import perf_counter

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE),str(HERE.parent/"trace")]
import evaluate
import fixture
import goals06


def probe(area,src):
    case=goals06.cases()[1]
    root,pid,_,sources=fixture.setup(area,src,case["visits"])
    from northstar_agent_memory import policy
    calls=[]
    def ask(name,tool,q,**args):
        start=perf_counter()
        if tool=="recall":
            args.update(mode="pull")
        args.update(query=q)
        data=fixture.project.feed.call(src,root,pid,{name:(tool,args)})[name]
        packet=data.get("workspace",data)
        calls.append(dict(name=name,tool=tool,args=args,result=data,
                          ms=round(1000*(perf_counter()-start),1)))
        return packet["trace"]
    topic="我现在做的符合一开始的构想吗？"
    general=ask("initial","recall",topic)
    focus=next(r["id"] for r in general["choices"] if r["source_id"]==sources[0])
    other=next(r["id"] for r in general["choices"] if r["source_id"]==sources[1])
    first=ask("selected","workspace",topic,trace_goal=focus)
    reason=ask("reason","recall","那为什么？",trace_goal=focus,trace_focus=True)
    correction=ask("correction","handoff","后来有更正吗？",trace_goal=focus,trace_focus=True)
    second=ask("change_selection","workspace",topic,trace_goal=other)
    later=ask("selected_follow","recall","后来呢？",trace_goal=other,trace_focus=True)
    changed=ask("switch","handoff","白露展陈架是否符合最初的构想？",trace_goal=focus,trace_focus=True)
    unbound=ask("after_switch","workspace",topic)
    policy.select_sources(root,pid,[sources[1]],reader="fresh")
    lost=ask("revoked","recall","后来呢？",trace_goal=focus,trace_focus=True)
    lost2=ask("revoked_handoff","handoff","后来呢？",trace_goal=focus,trace_focus=True)
    policy.select_sources(root,pid,None,reader="fresh")
    restored=ask("restored","recall","后来呢？",trace_goal=focus,trace_focus=True)
    refs={r["id"]:dict(source_id=r["source_id"],message_id=r["message_id"])
          for p in first["points"] for r in [p["goal"],*p["observations"]]}
    opened=fixture.project.feed.call(src,root,pid,{id_:("source",ref) for id_,ref in refs.items()})
    packet={c["name"]:str(c["result"]) for c in calls}
    checks=dict(
        choose=general["mode"]=="choose" and len(general["choices"])==2,
        selected=first["selected"]==focus and len(first["points"])==2,
        reason=reason["focus"]["kind"]=="reason" and bool(reason["focus"]["evidence"])
               and "粉笔字" in packet["reason"],
        correction=correction["focus"]["kind"]=="correction" and bool(correction["focus"]["evidence"])
                   and "只有四人" in packet["correction"] and "六人都独自" not in packet["correction"],
        no_mix=all(sources[1] not in packet[k] for k in ("selected","reason","correction","restored")),
        manually_switched=second["selected"]==later["selected"]==other and "笔名" in packet["selected_follow"],
        explicitly_switched=changed["selected"]==other and "笔名" in packet["switch"],
        switched_no_mix=all(sources[0] not in packet[k] and "画筒" not in packet[k]
                            for k in ("change_selection","selected_follow","switch")),
        independent=unbound["mode"]=="choose",
        invalidated=not lost["selected"] and not lost2["selected"]
                    and all(not any(s in packet[k] for s in sources) for k in ("revoked","revoked_handoff")),
        restored=restored["selected"]==focus and "只有四人" in packet["restored"],
        opened=bool(opened) and all(any(m["id"]==refs[i]["message_id"] for m in doc["messages"])
                                    for i,doc in opened.items()),
    )
    return dict(runtime=evaluate.manifest(src),calls=calls,checks=checks,opened=opened,sources=sources)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--src",type=Path,required=True)
    cli.add_argument("--out",type=Path,required=True)
    args=cli.parse_args()
    src=args.src.resolve()
    initial=evaluate.manifest(src)
    with tempfile.TemporaryDirectory(prefix="northstar-g06-") as tmp:
        result=probe(Path(tmp).resolve(),src)
        assert initial==result["runtime"]
        evaluate.save(args.out.resolve(),result)
    print(json.dumps(result["checks"]))
