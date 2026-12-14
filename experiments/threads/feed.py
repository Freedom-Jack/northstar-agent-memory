"""Natural, unlabelled input through the selected export and work-event interfaces."""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"revisit"))
import sample


def setup(area,src):
    import os
    root = sample.setup(area,src)
    os.environ.update(NORTHSTAR_WORKSPACE="1")
    return root


def add(root,pid,area,visits):
    from northstar_agent_memory import product
    from northstar_agent_memory.connectors.exports import import_chat
    from northstar_agent_memory.core.history import SQLiteHistoryStore
    from northstar_agent_memory.core.ports import WorkEvent
    receipts = []
    for i,visit in enumerate(visits):
        prefix = pid.split(":")[-1]+"-"+str(i)
        story = dict(slug=prefix,title=visit["title"],visits=[visit["turns"]]*2)
        host,cid,doc = sample.export_visit(story,i%2)
        text = json.dumps(doc,ensure_ascii=False).replace("2026-05-0"+str(i%2+1)+"T06:",
                     visit.get("date",f"2026-05-{i+1:02}")+"T06:")
        path = area/(cid+".json")
        path.write_text(text,encoding="utf8")
        received = import_chat(root,pid,host,path,conversation_id=cid,session="visit-"+str(i))
        if artifact:=visit.get("artifact"):
            with SQLiteHistoryStore(root) as history:
                digest = history.put_blob(artifact["content"].encode("utf8"),"text/plain")
                history.append_work_event(WorkEvent("file:"+prefix,received["source_id"],"file_version",
                    artifact["name"],"strong",digest,occurred_at=visit.get("date",f"2026-05-{i+1:02}")+"T07:00:00Z"))
            work = product.after_capture(root,pid)
            assert work["status"]=="ok" and not work.get("calls") and not work.get("pending")
        status = received["maintenance"]
        if status["status"]!="ok" or status.get("calls") or status.get("pending") or status.get("errors"):
            raise RuntimeError("Local maintenance did not complete")
        receipts.append(received)
    return receipts


def call(src,root,pid,calls):
    """Real stdio process and MCP handshake. The caller owns the test data and flags."""
    import subprocess
    cmd = [sys.executable,"-I","-B","-X","utf8","-c",
           "import sys;sys.path.insert(0,sys.argv.pop(1));import northstar_agent_memory as ns;ns.main()",
           str(src),"connect","serve","--data",str(root),"--project",pid,"--session","fresh"]
    messages = [dict(id=1,method="initialize",params=dict(protocolVersion="2025-11-25",capabilities={},
                          clientInfo=dict(name="local-review",version="1"))),
                dict(method="notifications/initialized")]
    for n,(name,args) in enumerate(calls.values(),2):
        messages.append(dict(id=n,method="tools/call",params=dict(name=name,arguments=args)))
    wire = "".join(json.dumps(dict(jsonrpc="2.0",**msg),ensure_ascii=False)+"\n" for msg in messages)
    proc = subprocess.run(cmd,input=wire,text=True,capture_output=True,encoding="utf8",check=True,timeout=180)
    replies = [json.loads(line) for line in proc.stdout.splitlines()]
    assert [r["id"] for r in replies]==list(range(1,len(calls)+2))
    out = {}
    for key,res in zip(calls,replies[1:],strict=True):
        assert "error" not in res and not res["result"].get("isError"),res
        out[key] = json.loads(res["result"]["content"][0]["text"])
    return out
