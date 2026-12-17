"""Inspect three dated synthetic visits through the ordinary local reader."""
import os
import sys
import json
from http.client import HTTPConnection
from threading import Thread
from urllib.parse import urlsplit

import chronology10 as story


def client_for(url):
    endpoint=urlsplit(url)
    def call(name,**args):
        client=HTTPConnection(endpoint.hostname,endpoint.port,timeout=15)
        try:
            headers={"Authorization":"Bearer "+endpoint.fragment,"Origin":"http://"+endpoint.netloc,
                     "Content-Type":"application/json"}
            client.request("POST","/api",json.dumps(dict(name=name,args=args)),headers)
            response=client.getresponse()
            assert response.status==200 and response.getheader("Cache-Control")=="no-store"
            return json.loads(response.read())
        finally:
            client.close()
    return call


def check(url):
    """Test the reader protocol. No browser or user observation is implied."""
    call=client_for(url)
    home=call("overview",landing=True)
    result=call("recall",query=story.QUESTION,mode="pull")
    items=result["items"][:6]
    verified=[k for k,(_,speaker,text) in story.REQUIRED.items()
              if any(r["speaker"]==speaker and text in r["text"] for r in items)]
    proposal,=[r for r in items if r["text"]==story.SUGGEST]
    index=call("overview")
    records=[r for t in index["topics"] for group in ("ideas","contextual","passages","questions","changes")
             for r in t[group] if r["id"]==proposal["id"]]
    assert any(all(r.get(k)==proposal.get(k) for k in
                   ("source_id","message_id","version","kind","status","validity","attribution","text")) for r in records)
    target={k:proposal[k] for k in ("id","version","source_id","message_id")}
    data=call("edition_source",**target,latest=max(r["version"] for r in records))
    assert data["confirmation"]["text"]==story.YES
    assert data["disposition"]["text"]==story.VISITS[-1]["turns"][1]
    assert data["disposition"]["status"]=="retracted"
    assert story.WHY in data["messages"][0]["text"]
    assert any(r["text"]==story.NOW and r["validity"]=="current" for r in items)
    assert set(verified)==set(story.REQUIRED)
    return dict(hits=verified,landing=bool(home.get("landing")),workspace_result=bool(result.get("workspace")),
                accepted=data["confirmation"]["occurred_at"][:10],withdrawn=data["disposition"]["occurred_at"][:10],
                current=True,verified_pair=True)


def inspect(area,verify=check):
    sys.path.insert(0,str(story.HERE.parent/"threads"))
    import feed
    root=feed.setup(area,story.SRC)
    from northstar_agent_memory import reader_ui
    from northstar_agent_memory.core import db,vault
    if root.resolve()!=area/"home"/"data" or not vault.enrolled(root):
        raise RuntimeError("fresh synthetic vault required")
    os.environ[db.TEST_MARKER]="1"
    if not db._is_test_run(root):
        raise RuntimeError("unrecognized synthetic root")
    project=feed.sample.register(root,area/"work")
    feed.add(root,project,area,story.VISITS)
    server,url=reader_ui.make_server(root,project,"fresh")
    with server:
        thread=Thread(target=server.serve_forever)
        thread.start()
        try:
            if "--check" in sys.argv:
                report=verify(url)
            else:
                report={}
                print(url,flush=True)
                for line in sys.stdin:
                    if line.strip()=="quit":
                        break
        finally:
            server.shutdown()
            thread.join()
    return {"visits":len(story.VISITS),"closed":True,**report}


if __name__=="__main__":
    story.main(inspect)
