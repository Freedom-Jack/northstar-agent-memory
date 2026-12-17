"""Interactive, disposable, local-only Windows trial. No personal installation or live provider."""
import argparse
from contextlib import contextmanager
from html import escape
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
from unittest.mock import patch
from urllib.parse import urlsplit
import webbrowser

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE/'knowledge'),str(HERE/'dialogue'),str(HERE.parents[1]/'src')]
from corpus import lab, sources
from fixtures import setup, conversation, goals
from study import series
from northstar_agent_memory import product, reader_ui
from northstar_agent_memory.core import vault

READER = "demonstration"
QUESTION = "新课要怎么降低返工成本，先发一版试讲还是先逐页审完？"
EARLY = "周报印完就没法改了，我决定先找人逐页校对再送印，因为要降低返工成本。"
LATE = "嗯，做手工课件时我先用草稿试讲再仔细排版，因为要降低返工成本。\n你觉得呢？"
SEARCH = "系统设计面试"


def initialize(folder, *, library=False):
    for k in list(os.environ):
        if k.startswith(("NORTHSTAR_","OPENAI_","ANTHROPIC_","CODEX_")):
            del os.environ[k]
    os.environ.update(NORTHSTAR_DISCOVERY="1",NORTHSTAR_TRAJECTORY="1")
    if library:
        materials = sources(57)
    else:
        opening = goals()['m2']
        materials = [('print','印刷',[(1,'user',EARLY)]),
                     ('class','教案',[(4321,'user',LATE)]),
                     conversation(opening[:1]+series(150)+opening[1:])]
    process = product.after_capture
    def drain(root,project):
        for _ in range(20):
            batch = process(root,project)
            assert not batch["errors"] and not batch["calls"]
            if not batch["pending"]:
                return batch
        raise RuntimeError("unprocessed material")
    with patch.object(product,'after_capture',drain):
        root,p,_ = setup(folder,materials,plan=False)
    os.environ.pop('NORTHSTAR_REASONING',None)
    assert vault.verify(root)
    return root,p


@contextmanager
def opened(folder):
    root, project = initialize(folder)
    server,url = reader_ui.make_server(root,project,READER)
    msg = ('<section class="interpretation"><strong>离线试用 · 合成资料</strong>'
           '<p>复制问题，点「先自己想想」或「对照经历」。打开依据，试试质疑、回查和更正。</p>'
           f'<p class="application">{escape(QUESTION)}</p>'
           f'<p>也可查找「{SEARCH}」，打开依据，点「这段对话还有哪些空白？」。'
           '这段会话有 309 条发言。接受建议后才会出现练习。</p></section>')
    cls = server.RequestHandlerClass
    original = cls.send
    def send(handler, code, body, kind):
        if kind.startswith('text/html'):
            body = body.replace(b'<form id="search">',msg.encode()+b'<form id="search">',1)
        original(handler,code,body,kind)
    cls.send = send
    thread = threading.Thread(target=server.serve_forever,daemon=True)
    with server:
        thread.start()
        try:
            yield url
        finally:
            server.shutdown()
            thread.join(5)


def post(url,name,**args):
    parts = urlsplit(url)
    assert parts.hostname=="127.0.0.1"
    client = HTTPConnection(parts.hostname,parts.port,timeout=120)
    try:
        client.request("POST","/api",json.dumps(dict(name=name,args=args)).encode(),
                       {"Authorization":"Bearer "+parts.fragment,"Content-Type":"application/json"})
        response=client.getresponse()
        data=json.loads(response.read())
        assert response.status==200,data
        return data
    finally:
        client.close()


def check(url):
    call = lambda name,**args: post(url,name,**args)
    m=call('overview')
    assert m['direction_enabled'] and m['discovery_enabled']
    pair=call('compare',query=QUESTION)
    assert pair['status']=='compared',pair
    a,b=sorted(pair['items'],key=lambda r:r['source_id'])
    assert a['text']==LATE.splitlines()[0] and b['text']==EARLY
    for r in [a,b]:
        doc=call('source',source_id=r['source_id'],message_id=r['message_id'])['messages'][0]
        assert doc['text'][r['start']:r['end']]==r['text'] and doc['speaker']==r['speaker']
    raw=next(r for r in call('recall',mode='pull',query='手工课件')['items'] if r.get('anchors'))
    anchor=raw['anchors'][0]
    reverse=call('compare',item_id=anchor['id'],expected_version=anchor['version'])
    assert {r['source_id'] for r in reverse['items']}=={'class','print'},reverse
    assert next(r for r in call('recall',mode='pull',query=SEARCH)['items'] if r['source_id']=='main')
    review=call('direction',source_id='main')
    assert review['state']['diagnostics']['input_rows']==309
    def reply(report,text):
        return call('respond',source_id='main',offer_id=report['suggestion']['id'],reply=text)
    assert reply(review,'先不要')['status']==reply(review,'好')['status']=='stopped'
    practice=call('direction',source_id='main',practice=True)
    started=reply(practice,'好')
    assert started['status']=='started' and started['exercise'] and reply(practice,'好')['status']=='stopped'
    print(json.dumps(dict(pair=pair['comparison'],reverse=reverse['status'],goal=review['state']['goal']['text'],
          next=started,rows=309,provider_calls=0),ensure_ascii=False),flush=True)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--check',action='store_true')
    ap.add_argument('--no-browser',action='store_true')
    a=ap.parse_args()
    if sys.platform!='win32' or not __debug__:
        ap.error("run this trial on Windows with assertions")
    with tempfile.TemporaryDirectory(prefix="ns22-trial-") as tmp, opened(Path(tmp)/'isolated') as url:
        if a.check:
            check(url)
        else:
            print("仅合成库。在这里按 Ctrl+C 结束并清理。请勿分享以下临时链接。",url,flush=True)
            if not a.no_browser:
                webbrowser.open(url)
            try:
                threading.Event().wait()
            except KeyboardInterrupt:
                pass


if __name__=='__main__':
    main()
