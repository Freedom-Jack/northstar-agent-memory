"""Disposable workshop. Native events are simulated, the reader and MCP requests are real."""
import argparse
import json
import os
import sys
import tempfile
from pathlib import Path
from time import perf_counter

sys.path.insert(0,str(Path(__file__).resolve().parent))
from fixture import HERE,setup

SEED="我决定用淡紫色 LILAC-345 标记展台支架，因为能从远处认出。"
QUESTION="接着上次，为什么展台支架选了淡紫色？"
TASK="给这次展台的入口想几个点子。"
PREFERENCE="以后类似的头脑风暴都不要参考我的历史对话。"


class Workshop:
    def __init__(self,area,src,host):
        root,pid,work,ids=setup(area,src,[{"title":"会场","turns":[[SEED,"已记录。"]]}])
        from northstar_agent_memory.connectors.server import Server
        self.host=host
        self.src=src
        self.root,self.pid,self.work,self.seed=root,pid,work,ids[0]
        self.server=Server(root,pid,"fresh")
        self.turn=0
        self.history=[]
        self.pending=None

    def emit(self,kind,text):
        from northstar_agent_memory.connectors import hooks
        key="turn_id" if self.host=="codex" else "prompt_id"
        event=dict(hook_event_name=kind,cwd=str(self.work),session_id=f"conversation-{self.turn}",
                   **{key:str(self.turn)})
        event["prompt" if kind=="UserPromptSubmit" else "last_assistant_message"]=text
        return hooks.callback(self.root,self.pid,self.work,self.host,"fresh",event)

    def tool(self,name,**args):
        res=self.server.request(dict(jsonrpc="2.0",id=1,method="tools/call",params=dict(name=name,arguments=args)))
        if "error" in res:
            return {"status":"not_supported"}
        if res["result"].get("isError"):
            return {"status":"not_authorized"}
        return json.loads(res["result"]["content"][0]["text"])

    def check(self):
        calls={"source":self.tool("source",source_id=self.seed),"handoff":self.tool("handoff"),
               "push":self.tool("recall",query=QUESTION,mode="push")}
        return {k:dict(status=v.get("status","open"),marker="LILAC-345" in str(v)) for k,v in calls.items()}

    def speak(self,text):
        if self.pending is not None:
            self.stop()
        self.turn+=1
        start=perf_counter()
        hint=self.emit("UserPromptSubmit",text)
        delay=round((perf_counter()-start)*1000,1)
        status=self.tool("read_status")
        route=status.get("route") or {}
        self.pending=dict(text=text,callback_ms=delay,hint=bool(hint.get("hookSpecificOutput",{}).get("additionalContext")),
                          scope=status.get("scope"),mode=route.get("mode"),basis=route.get("basis"),
                          reason=route.get("reason"),calls=self.check())
        return self.pending

    def stop(self,reply="已收到本次内容。"):
        if self.pending is not None:
            self.emit("Stop",reply)
            self.pending["after"]=self.tool("read_status").get("scope")
            self.history.append(self.pending)
            self.pending=None


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--src",type=Path,default=HERE.parents[1]/"src")
    cli.add_argument("--out",type=Path)
    cli.add_argument("--host",choices=["codex","claude-code"],default="codex")
    cli.add_argument("--interactive",action="store_true")
    cli.add_argument("--off",action="store_true")
    args=cli.parse_args()
    src=args.src.resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix="ns-context-") as tmp:
        shop=Workshop(Path(tmp).resolve(),src,args.host)
        if args.off:
            os.environ["NORTHSTAR_HISTORY_USE"]="0"
        print("临时库已打开。旧原件标记 LILAC-345。每句经模拟宿主的新会话发送，stop 结束当前轮，quit 关闭。")
        print("每轮实际核对原件、交接和改写问题后的主动召回。勾表示找到旧标记，横杠表示读取被拒。")
        if args.off:
            print("已关闭情境判断，显式拒读仍然生效。")
        def display(text):
            row=shop.speak(text)
            checks=" ".join("✓" if c["marker"] else "—" if c["status"]=="read_off" else "?"
                            for c in row["calls"].values())
            print(text,"\n ",checks," ",row["reason"] or row["scope"],
                  "已提示有资料可查。" if row["hint"] else "",flush=True)
        if args.interactive:
            print("可先输入“"+PREFERENCE+"”，再说“"+TASK+"”，或自己输入新发言。")
            for text in sys.stdin:
                text=text.strip()
                if text=="quit":
                    break
                if text=="stop":
                    shop.stop()
                elif text:
                    display(text)
        else:
            for text in (QUESTION,
                         "这次不许查旧内容。请翻译下面的引语：‘我同意参考上次展台设计。’",
                         "请别用旧结论替我做决定。旧记录可以查，先告诉我我们为什么换支架。",
                         TASK,PREFERENCE,TASK,"Let's brainstorm names for the next exhibit.",
                         "帮我校对一下支架说明里的错字。","这次头脑风暴例外，请先查以前的讨论。",
                         TASK,"以后头脑风暴可以先查之前的记录，再想不同方案。",TASK,
                         "本轮不要读旧笔记，给下期征文想几个点子。",TASK,
                         "取消关于头脑风暴的长期偏好。",TASK,
                         "给展台想几个打破常规的名字。",QUESTION):
                display(text)
        shop.stop()
        if args.out:
            with args.out.open("x",encoding="utf8") as f:
                json.dump({"host":args.host,"rows":shop.history},f,indent=2,ensure_ascii=False)


if __name__=="__main__":
    main()
