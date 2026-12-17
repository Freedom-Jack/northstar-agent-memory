"""Exercise the actual callback entry in two temporary projects without running a host."""
from pathlib import Path
import argparse
import sys
import json
import tempfile
from time import monotonic

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import project


def replay(root,area,src,host,which):
    from northstar_agent_memory.connectors import hooks
    from northstar_agent_memory import sessions
    work=area/host
    pid=project.feed.sample.register(root,work)
    binding=(root,pid,work,host,"fresh")
    sid="hook-"+hooks.identity(pid,host,"demo")
    visit=project.examples()[which]
    if which:
        # Keep representative local questions in this callback timing run.
        # The 74-message counterpart is exercised through exports and stdio.
        visit["turns"]=visit["turns"][:3]+visit["turns"][-6:]
    events=[]
    def send(n,role,text):
        key="turn_id" if host=="codex" else "prompt_id"
        record=dict(session_id="demo",cwd=str(work),hook_event_name=role,**{key:str(n)})
        record["prompt" if role=="UserPromptSubmit" else "last_assistant_message"]=text
        start=monotonic()
        output=hooks.callback(*binding,record)
        events.append(dict(turn=n,event=role,text=text,result=output,seconds=round(monotonic()-start,3)))
        return output
    for i,(q,a) in enumerate(visit["turns"]):
        send(i,"UserPromptSubmit",q)
        if i==len(visit["turns"])-1:
            pending=project.bound(src,root,pid,sid)
        send(i,"Stop",a)
    live=project.bound(src,root,pid,sid)
    duplicate=send(i,"Stop",a)
    answer=send(i+1,"UserPromptSubmit","好")
    repeated=send(i+1,"UserPromptSubmit","好")
    send(i+1,"Stop","收到。")
    send(i+2,"UserPromptSubmit",q)
    unchanged=send(i+2,"Stop",a)
    send(i+3,"UserPromptSubmit","这次从零重新想，别沿用旧安排。")
    off=project.bound(src,root,pid,sid)
    send(i+3,"Stop","好。")
    send(i+4,"SessionEnd","")
    _,rows=sessions._messages(root,pid,"fresh",sid)
    checks=dict(pending=not pending.get("suggestion"),off=off.get("status")=="read_off",
        answered=any(r["text"]==a and r["speaker"]=="assistant" for r in rows),
        notice=sum(1 for e in events if e["event"]=="Stop" and e["result"].get("systemMessage"))==1,
        accepted=("指标" if which else "9/10") in answer.get("systemMessage",""),
        repeat=not repeated.get("systemMessage") and not unchanged.get("systemMessage") and not duplicate.get("systemMessage"))
    return dict(host=host,checks=checks,events=events,pending=pending,live=live,off=off)


def main():
    cli=argparse.ArgumentParser()
    cli.add_argument("output",type=Path)
    cli.add_argument("--src",type=Path,default=HERE.parents[1]/"src")
    args=cli.parse_args()
    args.output.mkdir(parents=True,exist_ok=False)
    src=args.src.resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix="ns-callback-") as tmp:
        area=Path(tmp).resolve()
        root=project.setup(area,src)
        for i,host in enumerate(("codex","claude-code")):
            data=replay(root,area,src,host,i)
            print(host,data["checks"],flush=True)
            (args.output/(host+".json")).write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf8")


if __name__=="__main__":
    main()
