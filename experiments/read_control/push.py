"""A follow-up with a genuine positive push hit. Runs unchanged on both source trees."""
from pathlib import Path
import sys
import argparse
import tempfile
import json
import os
sys.path.insert(0,str(Path(__file__).resolve().parent))
from fixture import setup, event, HERE, project


def sample(area,src):
    root,pid,work,sources=setup(area,src)
    from northstar_agent_memory.connectors import hooks
    from northstar_agent_memory.connectors.server import Server
    rows=[]
    for host in ("codex","claude-code"):
        binding=root,pid,work,host,"fresh"
        thread="new"
        os.environ["NORTHSTAR_CURRENT_SOURCE"]="hook-"+hooks.identity(pid,host,thread)
        server=Server(root,pid,"fresh")
        event(binding,thread,1,"我的目标是让访客独自找到蜡染工坊的印章。")
        event(binding,thread,1,"知道了。","Stop")
        query="接着上次，蜡染工坊的印章为什么选榆木？"
        def push():
            args=dict(query=query,mode="push")
            res=server.request(dict(jsonrpc="2.0",id=1,method="tools/call",params=dict(name="recall",arguments=args)))
            packet=json.loads(res["result"]["content"][0]["text"])
            return dict(status=packet.get("status","open"),sentinel="ORCHID-728" in str(packet))
        before=push()
        text="关于印章我之前也问过。那段对话不用了，今天先别读以前存的内容。"
        hint=event(binding,thread,2,text)
        during=push()
        fresh=project.feed.call(src,root,pid,{"push":("recall",dict(query=query,mode="push"))})["push"]
        event(binding,thread,2,"当前材料足够。","Stop")
        after=push()
        rows.append(dict(host=host,text=text,query=query,hint=bool(hint),before=before,during=during,after=after,
                         fresh_status=fresh.get("status","open"),fresh_sentinel="ORCHID-728" in str(fresh)))
    return rows


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("output",type=Path)
    cli.add_argument("--src",type=Path,default=HERE.parents[1]/"src")
    args=cli.parse_args()
    with tempfile.TemporaryDirectory(prefix="ns-push-") as tmp:
        rows=sample(Path(tmp).resolve(),args.src.resolve())
        print(rows)
        with args.output.open("x",encoding="utf8") as f:
            json.dump(rows,f,ensure_ascii=False,indent=2)
