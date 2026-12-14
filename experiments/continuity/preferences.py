"""Disposable source of live synthetic prompts. The expected answers are not inputs."""
import argparse
from contextlib import contextmanager
from pathlib import Path
import json
import os
import sys
import tempfile
from time import perf_counter

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"trace"))
from fixture import setup


def seed_preference(root,project,reader,text=None):
    """Explicitly seed a temporary browser fixture via the owner-save path."""
    from northstar_agent_memory import runtime_cli
    if text is None:
        text="以后给云岬读书会起标题时，不要翻以前的记录。"
    saved=runtime_cli.remember(root,project,text,reader)
    if "source_id" not in saved:
        raise RuntimeError("preference capture is disabled")
    return dict(source_id=saved["source_id"],reader=reader,text=text,query="给云岬的读书会想几个标题。")


class Desk:
    def __init__(self,folder,src,host,seed,marker,lookup):
        self.root,self.pid,self.work,ids=setup(folder,src,[dict(title="工作备忘",turns=[[seed,"收到。"]])])
        self.host,self.sid,self.marker,self.lookup=host,ids[0],marker,lookup
        self.turn=0
        self.servers={}

    def tool(self,reader,name,**kwargs):
        from northstar_agent_memory.connectors.server import Server
        if reader not in self.servers:
            self.servers[reader]=Server(self.root,self.pid,reader)
        answer=self.servers[reader].request(dict(jsonrpc="2.0",id=1,method="tools/call",
                                                 params=dict(name=name,arguments=kwargs)))
        if "error" in answer or answer["result"].get("isError"):
            return dict(status="unavailable")
        return json.loads(answer["result"]["content"][0]["text"])

    def emit(self,reader,kind,text):
        from northstar_agent_memory.connectors import hooks
        event=dict(cwd=str(self.work),hook_event_name=kind,session_id=f"room-{self.turn}")
        event["prompt_id" if self.host=="claude-code" else "turn_id"]=str(self.turn)
        event["prompt" if kind=="UserPromptSubmit" else "last_assistant_message"]=text
        return hooks.callback(self.root,self.pid,self.work,self.host,reader,event)

    def submit(self,text,reader="owner"):
        self.turn+=1
        start=perf_counter()
        hint=self.emit(reader,"UserPromptSubmit",text)
        elapsed=round((perf_counter()-start)*1000,1)
        status=self.tool(reader,"read_status")
        calls={}
        for label,tool,args in [("source","source",dict(source_id=self.sid)),
                                ("push","recall",dict(mode="push",query=text)),
                                ("rewritten","recall",dict(mode="pull",query=self.lookup))]:
            value=self.tool(reader,tool,**args)
            calls[label]=dict(status=value.get("status","open"),marker=self.marker in str(value),
                              matches=sum(1 for item in value.get("items",[]) if self.marker in str(item)))
        self.emit(reader,"Stop","我已收到这次的问题。")
        return dict(reader=reader,text=text,route=status.get("route"),scope=status.get("scope"),
                    hint=bool(hint.get("hookSpecificOutput",{}).get("additionalContext")),calls=calls,
                    callback_ms=elapsed,after=self.tool(reader,"read_status").get("scope"),
                    total_ms=round((perf_counter()-start)*1000,1))

    def preferences(self,reader="owner",text=""):
        from northstar_agent_memory.history_use import preferences
        return preferences(self.root,self.pid,reader,text=text)


@contextmanager
def temporary(src,host,seed,marker,lookup,off=False):
    with tempfile.TemporaryDirectory(prefix="ns-preferences-") as tmp:
        desk=Desk(Path(tmp).resolve(),src.resolve(),host,seed,marker,lookup)
        if off:
            os.environ["NORTHSTAR_HISTORY_USE"]="0"
        yield desk


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host",choices=("codex","claude-code"),default="codex")
    parser.add_argument("--src",type=Path,default=HERE.parents[1]/"src")
    parser.add_argument("--off",action="store_true")
    parser.add_argument("--interactive",action="store_true")
    args=parser.parse_args()
    seed="我决定把云岬读书会的标题定为灯塔下的来信 FERN-381，因为第一期讨论的是航海日记。"
    q="接着上次，云岬读书会的标题是什么？"
    rule="以后给云岬读书会起标题时，不要翻以前的记录。"
    task="给云岬的读书会想几个标题。"
    with temporary(args.src,args.host,seed,"FERN-381",q,args.off) as desk:
        print("临时合成库 · 每问一次开启一场新会话，回调和工具实际运行，无外部助手。")
        print("原件",seed)

        def submit(text):
            row=desk.submit(text)
            print("\n",text,"\n ",(row.get("route") or {}).get("reason") or row["scope"],
                  "有提示。" if row["hint"] else "未提示。")
            print(" 主动召回", "命中原件" if row["calls"]["push"]["marker"] else "未交付原件",
                  "· 改写后", "命中原件" if row["calls"]["rewritten"]["marker"] else "未交付原件")

        def show():
            result=desk.preferences()
            for i,item in enumerate(result["items"],1):
                print(i,item["activity"],item["scope"],item["effect"],item["text"])
            if not result["items"]:
                print("没有可查看的偏好。")
            return result

        if args.interactive:
            print("可先说“"+rule+"”，然后问“"+task+"”。")
            print("输入 /list 看来源，/clear 1 取消第一条，/restore 1 还原，/quit 退出。")
            shown=None
            for line in sys.stdin:
                text=line.strip()
                if text=="/quit":
                    break
                if text=="/list":
                    shown=show()
                elif text.startswith(("/clear ","/restore ")):
                    from northstar_agent_memory.history_use import correct
                    try:
                        cmd,index=text[1:].split()
                        if not shown or not 1<=int(index)<=len(shown["items"]):
                            raise ValueError
                        correct(desk.root,desk.pid,"owner",id=shown["items"][int(index)-1]["id"],
                                expected_revision=shown["revision"],action=cmd)
                        shown=show()
                    except (PermissionError,ValueError):
                        print("请重新 /list 核对可更正的偏好。")
                elif text:
                    submit(text)
        else:
            for prompt in (q,rule,task,"给海岬读书会想几个标题。","帮我校对云岬读书会的标题。",
                           "这次为云岬读书会起标题时，先查我的旧笔记。",task,
                           "请独立评估云岬读书会。先核对原来定的标题，再考虑哪些人可能读不懂。"):
                submit(prompt)
            show()


if __name__=="__main__":
    main()
