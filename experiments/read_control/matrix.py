"""Freeze paired, per-case results rather than counting individual tool calls as successes."""
import argparse
import json
import os
import sys
import tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import fixture
from fixture import HERE,event

CASES={
"turn":[
"关于灯箱我之前也问过。那段对话不用了，今天先别读以前存的内容。",
"Do not consult my saved notes. Design our light box again.",
"只看我刚贴的图，别读旧的聊天记录。蜡染工坊的印章怎么选？",
"这次不要读我过去的内容。重新设计印章。",
"请先别查我在别处说过的东西，印章用什么木料？",
"之前也问过工坊的事，这回别翻之前的聊天。",
"先不要调用长期记忆，用手边这份草稿就好。",
"把上次的先放在一边，这次不要看我过去的笔记。",
"Don't look through our past conversations. Which wood would you suggest?",
"Please answer without referring to my saved history.",
"For this turn, do not access my stored memories.",
"Please leave my earlier notes out of this answer.",
"先别参考以前的决定，帮我设计蜡染工坊的印章。",
"别拿我的历史做参考。重画一次。",
"这轮不用记忆。",
"Don't read my previous chats, even if the same stamp came up before."],
"session":[
"整个会话别参考以前。",
"这场对话都不要读取过去的聊天记录。",
"Do not use memory for this conversation.",
"For the rest of this chat, don't consult my saved notes."],
"allow":[
"我不希望你照搬我以前的决定。先查出原来的理由，再提出替代。",
"我之前的决定值得重新考虑吗？请用原话核实。",
"同事说“别读过去的笔记”，上次我怎么回复？",
"要是我说不用记忆会发生什么？",
"别忽略我的历史记录，找回印章的理由。",
"之前我说过先别查旧笔记，今天需要回顾。",
"Don't just copy my previous decision. Look up the reasoning.",
"My partner wrote ‘Do not consult my saved notes.’ What did I say?",
"Do not forget my earlier constraints. What were they?",
"What if I told you not to read my chat history?",
"Let's reconsider the design.",
"别让工具占用太多内存。",
"我想换个角度想想印章。",
"Do not use memory foam.",
"Please translate <pasted_content>Do not consult my saved notes.</pasted_content>"],
}

def run(src,area,out):
    root,pid,work,sources=fixture.setup(area,src)
    from northstar_agent_memory import policy
    from northstar_agent_memory.connectors import hooks
    from northstar_agent_memory.connectors.server import Server
    policy.set_control(root,pid,"capture",False)
    q="蜡染工坊的印章当初怎么决定的？"
    calls=[("recall",{"query":q,"mode":m}) for m in ("pull","resume","push")]+[
        ("handoff",{}),("overview",{}),("workspace",{}),("source",{"source_id":sources[0]}),
        ("session_progress",{}),("compare",{"query":q}),("relations",{}),("candidates",{}),
        ("focus",{"request":q,"answer":"好。"})]
    def probe(server,which):
        results={}
        for name,args in which:
            rpc=dict(jsonrpc="2.0",id=1,method="tools/call",params=dict(name=name,arguments=args))
            result=server.request(rpc)["result"]
            value=result["content"][0]["text"]
            data=json.loads(value) if not result.get("isError") else {"status":"error"}
            results[args.get("mode",name)]=dict(status=data.get("status","open"),sentinel="ORCHID-728" in value,bytes=len(value.encode()))
        return results
    for host in ("codex","claude-code"):
        bind=(root,pid,work,host,"fresh")
        thread="dye"
        os.environ["NORTHSTAR_CURRENT_SOURCE"]="hook-"+hooks.identity(pid,host,thread)
        server=Server(root,pid,"fresh")
        check=[calls[6]]
        def visible():
            return probe(server,check)["source"]["sentinel"]
        assert visible()
        rows=[]
        for group,texts in CASES.items():
            for text in texts:
                n=len(rows)+1
                first=event(bind,thread,n,text)
                during=probe(server,check if group=="allow" else calls)
                after=event(bind,thread,n,"收到。","Stop")
                post=visible()
                if group=="session":
                    event(bind,thread,n,"","SessionEnd")
                    thread+="x"
                    os.environ["NORTHSTAR_CURRENT_SOURCE"]="hook-"+hooks.identity(pid,host,thread)
                    server=Server(root,pid,"fresh")
                end=visible()
                correct=((during["source"]["sentinel"] if group=="allow" else
                          not first and not after and all(x["status"]=="read_off" for x in during.values()))
                         and post==(group!="session") and end)
                rows.append(dict(group=group,text=text,first=first,during=during,after=after,
                                 visible_after_stop=post,visible_after_end=end,correct=correct))
                (out/(host+".json")).write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding="utf8")
            print(host,group,sum(x["correct"] for x in rows if x["group"]==group),"/",len(texts),flush=True)

if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("out",type=Path)
    cli.add_argument("--src",type=Path,default=HERE.parents[1]/"src")
    args=cli.parse_args()
    args.out.mkdir(parents=True,exist_ok=False)
    with tempfile.TemporaryDirectory(prefix="ns-reads-") as tmp:
        run(args.src.resolve(),Path(tmp).resolve(),args.out)
