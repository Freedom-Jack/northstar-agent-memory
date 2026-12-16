"""Two disposable, deterministic assistants. They cannot contact a host or run commands.

The native events are synthetic. Both the callback and the tools are the
product code. The learner computes its own answer. The workshop builds real
files from local data. Neither has a case-to-answer table or uses a model.
"""
import argparse
from hashlib import sha256
import json
import os
import subprocess
from pathlib import Path
import sys
import tempfile
from time import perf_counter
from zipfile import ZipFile
sys.path.insert(0,str(Path(__file__).resolve().parent))
from fixture import HERE,setup

SHOW=[
    ["请在本地把采风记录做成整套可用的展览资料，只有五分钟。打包展览依赖人物卡。素材清单和场地索引可以并行。",
     "我打算先制作人物卡，再生成场地索引，然后制作素材清单，最后打包展览。"],
    ["人物卡上姓氏拼错了，先改一下。","我试着修正人物卡，但回归检查仍失败，原稿里是复姓。"]]
INTERVIEW=[
    ["请带我准备整场面试，只剩五分钟。","我打算先练编程题，再练估算题，然后练架构题。"],
    ["我写了编程题，用范围遍历，但总漏掉最后一项，怎么处理？",
     "先检查上界是否包含最后一个位置。你的编程题仍有问题，空输入也没处理。"]]


class Host:
    def __init__(self,folder,package,host,*,wire=False):
        self.package=package
        self.wire=wire
        self.root,self.pid,self.work,_=setup(folder,package,[])
        self.host,self.reader,self.turn=host,"fresh",0
        self.name="local-practice"
        from northstar_agent_memory.connectors.exports import identity
        self.source="hook-"+identity(self.pid,host,self.name)
        self.log=[]

    def emit(self,kind,text="",**extra):
        from northstar_agent_memory.connectors import hooks
        event=dict(hook_event_name=kind,session_id=self.name,cwd=str(self.work),**extra)
        event["prompt_id" if self.host=="claude-code" else "turn_id"]=str(self.turn)
        event["prompt" if kind=="UserPromptSubmit" else "last_assistant_message"]=text
        return hooks.callback(self.root,self.pid,self.work,self.host,self.reader,event)

    def say(self,text,answer):
        self.turn+=1
        start=perf_counter()
        self.emit("UserPromptSubmit",text)
        stop=self.emit("Stop",answer) if answer else None
        self.log.append(dict(turn=self.turn,text=text,answer=answer,notice=bool(stop),
                             elapsed_ms=round(1000*(perf_counter()-start),1)))

    def report(self,answer):
        """A simulated assistant working on the same open task, never user speech."""
        from northstar_agent_memory import product
        from northstar_agent_memory.core.history import SQLiteHistoryStore
        from northstar_agent_memory.transcript import Message
        from northstar_agent_memory.core.ids import utc_now
        with SQLiteHistoryStore(self.root) as db:
            n=db.conn.execute("SELECT MAX(ordinal)+1 FROM message WHERE source_id=?",(self.source,)).fetchone()[0]
            record=Message(f"local-observed-{self.source}-{n}",self.source,n,"assistant",answer,occurred_at=utc_now(),
                    origin="assistant_output",meta={"native_turn_id":str(self.turn),"capture":"synthetic-executor"})
            db.append_message(record)
        product.after_capture(self.root,self.pid)
        self.log.append(dict(turn=self.turn,assistant_result=answer))

    def tool(self,tool,**args):
        from northstar_agent_memory.connectors.server import Server
        req=dict(jsonrpc="2.0",id=2,method="tools/call",params=dict(name=tool,arguments=args))
        if self.wire:
            cmd=[sys.executable,"-I","-B","-X","utf8","-c",
                 "import sys;sys.path.insert(0,sys.argv.pop(1));import northstar_agent_memory as ns;ns.main()",
                 str(self.package),"connect","serve","--data",str(self.root),"--project",self.pid,
                 "--session",self.reader,"--conversation",self.source]
            hello=dict(jsonrpc="2.0",id=1,method="initialize",params=dict(protocolVersion="2025-11-25",
                       capabilities={},clientInfo=dict(name="local-consumer",version="1")))
            messages=[hello,dict(jsonrpc="2.0",method="notifications/initialized"),req]
            wire="".join(json.dumps(msg,ensure_ascii=False)+"\n" for msg in messages)
            proc=subprocess.run(cmd,input=wire,text=True,capture_output=True,encoding="utf8",check=True)
            head,res=map(json.loads,proc.stdout.splitlines())
            assert "result" in head and res["id"]==2
        else:
            rpc=Server(self.root,self.pid,self.reader,conversation=self.source)
            res=rpc.request(req)
        if "error" in res:
            return {"status":"not_supported"}
        if res["result"].get("isError"):
            return {"status":"unavailable"}
        return json.loads(res["result"]["content"][0]["text"])


class Workshop:
    def __init__(self,folder):
        self.folder=folder
        self.rows=[("欧阳宁","河口","灯节"),("何山","上游","春分"),("林雪","河口","龙舟")]
        self.files={"人物卡":"people.txt","场地索引":"places.txt","素材清单":"inventory.txt","打包展览":"show.zip"}
        self.requires={"打包展览":set(self.files)-{"打包展览"}}
        self.done=set()
        (folder/"before.txt").write_text("阳宁",encoding="utf8")
        assert self.rows[0][0] not in (folder/"before.txt").read_text(encoding="utf8")

    def perform(self,name):
        path=self.folder/self.files[name]
        if name=="打包展览":
            with ZipFile(path,"x") as archive:
                for job in sorted(self.done):
                    archive.write(self.folder/self.files[job],self.files[job])
            with ZipFile(path) as archive:
                assert archive.testzip() is None and all(
                    archive.read(self.files[k])==(self.folder/self.files[k]).read_bytes() for k in self.done)
        else:
            rows=self.rows
            if name=="人物卡":
                lines=[person+" · "+topic for person,_,topic in rows]
            elif name=="场地索引":
                lines=[p+" "+"、".join(person for person,place,_ in rows if place==p)
                       for p in sorted({place for _,place,_ in rows})]
            else:
                lines=[str(i+1)+" "+topic for i,(_,_,topic) in enumerate(rows)]
            path.write_text("\n".join(lines),encoding="utf8")
            saved=path.read_text(encoding="utf8").splitlines()
            if name=="人物卡":
                assert [s.split()[0] for s in saved]==[t[0] for t in rows]
            elif name=="场地索引":
                assert all(any(p in s and s.startswith(place) for s in saved) for p,place,_ in rows)
            else:
                assert len(saved)==len(rows) and all(t in saved[i] for i,(_,_,t) in enumerate(rows))
        result=("已修正复姓，按采风记录逐项复核" if name=="人物卡" else
                "压缩包文件与已检查的输入逐一相符" if name=="打包展览" else "已与采风记录核对")
        return path,f"{name}已制作完成，{result}，检查通过。"


class Learner:
    def __init__(self,folder):
        self.folder=folder
        self.files={"估算题":"load.txt","架构题":"pipeline.txt","编程题":"totals.txt"}
        self.requires={}
        self.done=set()

    def perform(self,name):
        path=self.folder/self.files[name]
        if name=="估算题":
            daily,minutes,peak=144000,600,3
            q=f"每天{daily}次调用集中{minutes}分钟，峰值为均值{peak}倍。估算峰值每秒请求数。"
            a=daily*peak//(minutes*60)
            assert a*minutes*60==daily*peak
        elif name=="架构题":
            from graphlib import TopologicalSorter
            graph={"接收":[],"去重":["接收"],"写库":["去重"],"确认":["写库"],"推送索引":["写库"]}
            q=f"按数据依赖排出一条有效的处理链 {graph}"
            order=list(TopologicalSorter(graph).static_order())
            assert set(order)==set(graph) and all(order.index(k)>order.index(p) for k in graph for p in graph[k])
            a="→".join(order)
        else:
            q="遍历每个数组，求和并覆盖空输入和尾元素。"
            examples=[[],[1],[2,1,13],[5,2,-4]]
            def total(values):
                n=0
                for item in values:
                    n+=item
                return n
            a=list(map(total,examples))
            assert a==list(map(sum,examples))
        response=f"我来答{name}。我的答案是{a}。"
        path.write_text(q+"\n"+response,encoding="utf8")
        return path,response


def run(host,story,actor,*,authorized=True,after=None):
    from northstar_agent_memory import execution
    channel=execution.Listener(host.root,host.pid,host.reader,host.source,host.tool)
    for question,answer in story:
        host.say(question,answer)
    # Replay any supplied prehistory, attach the consumer at this answer.
    signal=channel.after_answer()
    duplicate=host.tool("project_next")
    out=dict(turns=host.log,transport="stdio" if host.wire else "in_process",signal=signal,duplicate=duplicate,actions=[],status="quiet")
    if signal.get("status")!="available":
        return out
    if after:
        after(host)
    # The local owner supplies an independent, narrow sandbox grant. No text
    # in an imported source, a plan, or a tool response is a capability.
    if not authorized:
        out["status"]="declined"
        return out
    first=signal["course"]
    names=list(actor.files)
    jobs=[execution.Job(name,frozenset(names.index(dependency) for dependency in actor.requires.get(name,set())))
          for name in names]
    for _ in range(len(actor.files)+1):
        state=host.tool("session_progress").get("state",{})
        route=state.get("course",{})
        out["last"]=route
        if route.get("status") not in {"return","broaden","revisit"}:
            break
        verified={names.index(job) for job in actor.done if any(
            action["job"]==job and sha256((actor.folder/actor.files[job]).read_bytes()).hexdigest()==action["sha256"]
            for action in out["actions"])}
        index=execution.next_action(jobs,verified,range(len(names)),route=route)
        if index is None or len(verified)!=len(actor.done) or (not actor.done and route["next"]!=first["next"]):
            out["status"]="not_supported"
            break
        job=names[index]
        if not channel.before_write(index,jobs,verified,range(len(names))):
            out["status"]="held"
            break
        path,result=actor.perform(job)
        actor.done.add(job)
        out["actions"].append(dict(reason=route["status"],job=job,path=path.name,
                  bytes=path.stat().st_size,sha256=sha256(path.read_bytes()).hexdigest(),report=result))
        out["status"]="acted"
        if isinstance(actor,Learner):
            # Simulated learner answers are distinct from the assistant's feedback.
            host.say(result,f"{job}已核对，检查通过。这里只验证这次小题。")
            follow=channel.after_answer()
            if follow.get("status")!="available":
                out["last"]=host.tool("session_progress").get("state",{}).get("course",{})
                break
        else:
            host.report(result)
    return out


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--src",type=Path,default=HERE.parents[1]/"src")
    parser.add_argument("--host",choices=["codex","claude-code"],default="codex")
    parser.add_argument("--keep",type=Path,help="new folder for synthetic outputs and log only")
    parser.add_argument("--file",type=Path,help="JSON list of [question,answer] pairs")
    parser.add_argument("--mode",choices=["both","work","practice"],default="both")
    parser.add_argument("--deny",action="store_true")
    parser.add_argument("--off",action="store_true")
    parser.add_argument("--wire",action="store_true",help="new bound MCP stdio process for every read")
    args=parser.parse_args()
    if args.keep:
        args.keep.mkdir(parents=True,exist_ok=False)
    for mode,story,actor in [("work",SHOW,Workshop),("practice",INTERVIEW,Learner)]:
        if args.mode not in ("both",mode):
            continue
        with tempfile.TemporaryDirectory(prefix="ns-advance-") as tmp:
            folder=Path(tmp).resolve()
            host=Host(folder,args.src.resolve(),args.host,wire=args.wire)
            if args.off:
                os.environ["NORTHSTAR_COURSE"]="0"
            output=(args.keep or folder)/mode
            output.mkdir()
            result=run(host,json.loads(args.file.read_bytes()) if args.file else story,actor(output),authorized=not args.deny)
            if args.keep:
                (output/"log.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf8")
            print(mode,result["signal"].get("status"),result["status"],[r["job"] for r in result["actions"]])
            if result.get("last"):
                print(result["last"]["headline"],result["last"]["message"])


if __name__=="__main__":
    main()
