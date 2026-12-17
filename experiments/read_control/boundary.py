"""Real subprocess adapters with synthetic events, no host processes, no inference."""
import argparse
import base64
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0,str(Path(__file__).resolve().parent))
import fixture
from fixture import HERE

MARK="ORCHID-728"


def replay(src,area,out):
    root,pid,work,sources=fixture.setup(area,src)
    from northstar_agent_memory.connectors import hooks,install
    from northstar_agent_memory.core.history import SQLiteHistoryStore
    from northstar_agent_memory import policy
    def adapter(args,payload):
        cmd=[sys.executable,"-B","-I","-X","utf8","-c",
             "import sys;sys.path.insert(0,sys.argv.pop(1));import northstar_agent_memory as ns;ns.main()",
             str(src),*args]
        proc=subprocess.run(cmd,input=json.dumps(payload,ensure_ascii=False),encoding="utf8",
                            capture_output=True,timeout=90)
        if proc.returncode:
            raise RuntimeError(proc.stderr)
        return json.loads(proc.stdout)
    scoped=["--project",pid,"--session","fresh"]
    def owner(cmd,*arguments):
        return adapter(["desk",cmd,*scoped,*arguments],{})
    def client(calls):
        return fixture.project.feed.call(src,root,pid,calls)
    for host in ("claude-code","codex"):
        spec=install.binding(root,pid,work,host,"fresh")
        thread="new-"+host
        sid="hook-"+hooks.identity(pid,host,thread)
        os.environ["NORTHSTAR_CURRENT_SOURCE"]=sid
        key="turn_id" if host=="codex" else "prompt_id"
        events=[]
        def native(n,kind,text=""):
            command=spec["hooks"][kind][0]["hooks"][0]["command"]
            # Use the exact opaque binding emitted by the installer. Select this
            # checkout explicitly, retaining the adapter's real stdin protocol.
            arg=command.split("--binding ",1)[1].strip().strip("'\"")
            event=dict(cwd=str(work),session_id=thread,hook_event_name=kind,**{key:str(n)})
            event["prompt" if kind=="UserPromptSubmit" else "last_assistant_message"]=text
            result=adapter(["connect","hook","--binding",arg],event)
            events.append(dict(kind=kind,number=n,response=result))
            return result
        def submit(n,q):
            return native(n,"UserPromptSubmit",q)
        submit(1,"我的目标是让访客独自找到蜡染工坊的印章。")
        native(1,"Stop","我会记下目标。")
        meta=client({"original":("source",dict(source_id=sources[0]))})["original"]
        original={"source_id":sources[0],"message_id":meta["messages"][0]["id"]}
        snapshot=dict(source_id=sources[0],message_id=meta["work"][0]["id"],snapshot_offset=0)
        query="接着上次，蜡染工坊的印章为什么选榆木？"
        calls={"original":("source",original),"snapshot":("source",snapshot),
               "version":("source",dict(**original,as_of="2999-01-01")),
               "overview":("overview",{}),"handoff":("handoff",{}),
               "workspace":("workspace",{}),"progress":("session_progress",{}),
               "compare":("compare",dict(query=query)),"relations":("relations",{}),
               "candidates":("candidates",{}),"focus":("focus",dict(request=query,answer="好。")),
               **{m:("recall",dict(mode=m,query=query)) for m in ("pull","resume","push")}}
        def inspect(group):
            packet=client(group)
            report={}
            for k,v in packet.items():
                text=json.dumps(v,ensure_ascii=False)
                if k=="snapshot" and v.get("work"):
                    data=v["work"][0]["snapshot"]["chunk"]["data"]
                    text+=base64.b64decode(data).decode("utf8")
                report[k]=dict(status=v.get("status","ok"),material=MARK in text,bytes=len(text.encode()))
            return report
        before=inspect(calls)
        result=submit(2,"今天先别读以前存的内容。这两张新草图哪个耐用？")
        denied=inspect(calls)
        deny_status=client({"gate":("read_status",{})})["gate"]
        terminal="StopFailure" if host=="claude-code" else "Interrupt"
        failed=native(2,terminal,"SERVICE-ERROR-277")
        submit(3,"请查一下之前印章的原话。")
        resumed=inspect(calls)
        native(3,"Stop","再核实。")
        submit(4,"整个会话都别参考以前。")
        native(4,terminal,"SERVICE-ERROR-277")
        small={"original":calls["original"]}
        remains=inspect(small)
        with SQLiteHistoryStore(root) as db:
            bodies=[r[0] for r in db.conn.execute("SELECT text FROM message WHERE source_id=?",(sid,))]
        submit(5,"恢复记忆读取。")
        signal=inspect(small)
        native(5,"Stop","恢复记忆读取。")
        gated=owner("read-status")
        target=next(t for t in gated["targets"] if t["id"]==sid)
        owner("read-control","resume","--target",sid,"--revision",gated["revision"],"--checkpoint",target["checkpoint"])
        restored=inspect(small)
        native(5,"SessionEnd")
        policy.set_control(root,pid,"capture",False)
        submit(6,"别参考以前。")
        no_capture=inspect(small)
        native(6,terminal,"SERVICE-ERROR-277")
        policy.set_control(root,pid,"capture",True)
        checks=dict(initial=all(before[k]["material"] for k in ("original","snapshot","version","handoff","overview","workspace")),
                    blocked=all(x["status"]=="read_off" for x in denied.values()),
                    lifetime=deny_status["scope"]=="turn",silent=not result and not failed,
                    terminal=resumed["original"]["material"] and resumed["snapshot"]["material"],
                    error_omitted=not any("SERVICE-ERROR-277" in b for b in bodies),
                    capture_independent=any("两张新草图" in b for b in bodies),
                    still_closed=remains["original"]["status"]==signal["original"]["status"]=="read_off",
                    owner=restored["original"]["material"],capture_off=no_capture["original"]["status"]=="read_off")
        report=dict(checks=checks,host=host,events=events,before=before,denied=denied,deny_status=deny_status,
                    resumed=resumed,remains=remains,signal=signal,restored=restored,no_capture=no_capture)
        (out/(host+".json")).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")
        print(host,checks,flush=True)
        assert all(checks.values())


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("out",type=Path)
    args=cli.parse_args()
    args.out.mkdir(parents=True,exist_ok=False)
    with tempfile.TemporaryDirectory(prefix="ns-boundary-") as tmp:
        replay(HERE.parents[1]/"src",Path(tmp).resolve(),args.out)
