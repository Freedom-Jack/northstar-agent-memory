"""After a local yes, verify every handoff span through a fresh stdio server.

No assistant login or restart. The current demo has only version-one spans.
For later edited editions use the bound progress read, not archived source text.
"""
import argparse
import base64
from hashlib import sha256
import json
from pathlib import Path
import sys
import tempfile

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import project


def check(src,area):
    root=project.setup(area,src)
    pid=project.feed.sample.register(root,area/"work")
    visits=project.examples()
    ids=project.add(root,pid,area,visits)
    from northstar_agent_memory import sessions,policy
    selected=ids[0]
    reader=(root,pid,"reader",selected)
    step=sessions.review(*reader)["suggestion"]
    assert "exercise" not in step and "handoff" not in step.keys()
    # Product and MCP paths remain distinct. Only the local reader accepts.
    before=project.bound(src,root,pid,selected)
    assert "exercise" not in str(before) and step["id"] not in str(before)
    grant=(*reader,step["id"],"好")
    ready=sessions.respond(*grant)
    packet=ready["handoff"]
    assert sessions.respond(*grant)["status"]=="stopped"
    refs=packet["refs"]
    calls={str(i):("source",dict(source_id=r["source_id"],message_id=r["message_id"]))
           for i,r in enumerate(refs)}
    work=before["state"]["work"][0]
    calls["snapshot"]=("source",dict(source_id=selected,message_id=work["message_id"],snapshot_offset=0))
    policy.select_sources(root,pid,[selected],reader="fresh")
    # Launch ordinary MCP without NORTHSTAR_CURRENT_SOURCE. The only keys
    # supplied by the new conversation are the references in the material.
    got=project.feed.call(src,root,pid,calls)
    for i,r in enumerate(refs):
        entry,=got[str(i)]["messages"]
        assert r["version"]==1 and entry["speaker"]==r["speaker"] and entry["id"]==r["message_id"]
        assert entry["text"][r["start"]:r["end"]]==r["text"]
    payload=got["snapshot"]["work"][0]["snapshot"]
    blob=base64.b64decode(payload["chunk"]["data"])
    assert sha256(blob).hexdigest()==work["snapshot"]["sha256"]==payload["sha256"]
    assert blob.decode()==visits[0]["snapshot"]["text"]
    assert ids[1] not in str(got) and "架构" not in packet["text"]
    # Use the same wire requests again with a different, narrowly selected
    # reader scope. Observe denial, never copy a citation to recover access.
    policy.select_sources(root,pid,[ids[1]],reader="fresh")
    from northstar_agent_memory.connectors.server import Server
    server=Server(root,pid,"fresh")
    denied=[]
    for name,args in calls.values():
        reply=server.request(dict(jsonrpc="2.0",id=1,method="tools/call",params=dict(name=name,arguments=args)))
        denied.append(reply["result"].get("isError") and "借书" not in str(reply))
    assert all(denied)
    return dict(checked=len(refs),denied=len(denied),snapshot_sha256=payload["sha256"],
                repeat="stopped",handoff=packet["text"],raw_text=blob.decode(),query=before["state"]["latest"]["question"]["text"])


def main():
    cli=argparse.ArgumentParser()
    cli.add_argument("output",type=Path)
    cli.add_argument("--src",type=Path,default=HERE.parents[1]/"src")
    args=cli.parse_args()
    with tempfile.TemporaryDirectory(prefix="ns-carry-") as tmp:
        result=check(args.src.resolve(strict=True),Path(tmp).resolve())
    with args.output.open("x",encoding="utf8")as f:
        json.dump(result,f,ensure_ascii=False,indent=2)
    print(result["checked"],"spans verified, denied after narrowing",result["denied"])


if __name__=="__main__":
    main()
