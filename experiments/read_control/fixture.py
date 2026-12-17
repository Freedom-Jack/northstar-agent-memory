"""Throwaway profile. Synthetic local inputs only, with no model inference."""
import sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"progress"))
import project

DATA = [
    {"title":"雨后的工坊", "turns":[["我决定把蜡染工坊的印章换成榆木，刻上 ORCHID-728，因为更耐磨。","收到。"]],
     "snapshot":{"name":"印章草图.txt","text":"ORCHID-728 · 榆木圆章，外圈双线。"}},
    {"title":"比对说明", "turns":[["我想知道参加蜡染工坊的人能否独立找到印章。","可以试走。"]]},
]


def setup(area, src):
    root=project.setup(area,src)
    work=area/"work"
    pid=project.feed.sample.register(root,work)
    sources=project.add(root,pid,area,DATA)
    return root,pid,work,sources


def event(binding,conversation,n,text="",kind="UserPromptSubmit"):
    from northstar_agent_memory.connectors import hooks
    key="turn_id" if binding[3]=="codex" else "prompt_id"
    e=dict(hook_event_name=kind,session_id=conversation,cwd=str(binding[2]),**{key:str(n)})
    e["prompt" if kind=="UserPromptSubmit" else "last_assistant_message"]=text
    return hooks.callback(*binding,e)
