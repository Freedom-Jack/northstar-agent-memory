"""Concurrent reader bindings over the real local stdio protocol. All content is synthetic."""

import json
import os
import sqlite3
import stat
import subprocess
import sys
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

import pytest

from northstar_agent_memory import cli, policy, product
from northstar_agent_memory.connectors import codex_run
from northstar_agent_memory.core import vault
from northstar_agent_memory.core.history import SQLiteHistoryStore
from northstar_agent_memory.runtime_cli import decide
from northstar_agent_memory.transcript import Message, Source


@pytest.fixture
def profile(tmp_path,monkeypatch):
    monkeypatch.setenv("NORTHSTAR_HOME",str(tmp_path))
    root=tmp_path/"data"
    project=policy.register(root,tmp_path)
    other_path=tmp_path/"field"
    other_path.mkdir()
    other=policy.register(root,other_path)
    return root,project,other


def add(root,project,sid,user,assistant=None):
    rows=[Message(sid+"-user",sid,0,"user",user,origin="typed")]
    if assistant:
        rows.append(Message(sid+"-assistant",sid,1,"assistant",assistant,origin="assistant_output"))
    with SQLiteHistoryStore(root) as history:
        history.add_source_from_transcript(Source(sid,title="Cartography",messages=rows),scope=project)
    product.notify_capture(root,project)


@contextmanager
def client(root,project,reader):
    process=subprocess.Popen([sys.executable,"-I","-m","northstar_agent_memory.connectors","serve","--data",str(root),
                              "--project",project,"--session",reader],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL,text=True,encoding="utf-8")
    def request(tool,**args):
        msg={"jsonrpc":"2.0","method":"tools/call","id":1,"params":{"name":tool,"arguments":args}}
        process.stdin.write(json.dumps(msg)+"\n")
        process.stdin.flush()
        return json.loads(process.stdout.readline())
    try:
        yield request
    finally:
        process.stdin.close()
        process.wait(timeout=10)
        process.stdout.close()


def value(response):
    result=response["result"]
    assert not result.get("isError"),result
    return json.loads(result["content"][0]["text"])


def test_dated_map_and_relation_tools_share_the_cutoff_and_present_permissions(profile,monkeypatch):
    from northstar_agent_memory.maintenance import store

    root,project,_=profile
    add(root,project,"public","I decided to compare two lake sites.")
    add(root,project,"selected","My goal is to compare rainfall in both lakes.")
    policy.select_sources(root,project,["public"],reader="work")
    today=datetime.now(timezone.utc).date()
    pending_date=(today+timedelta(days=1)).isoformat()
    confirmed_date=(today+timedelta(days=2)).isoformat()
    with client(root,project,"owner") as owner, client(root,project,"work") as work:
        candidate,=value(owner("candidates"))["relations"]
        monkeypatch.setattr(store,"utc_now",lambda: confirmed_date+"T12:00:00.000Z")
        decide(root,project,"owner",candidate["id"],True)
        assert value(owner("candidates",as_of=pending_date))["relations"]==[candidate]
        assert value(owner("relations",as_of=pending_date))["relations"]==[]
        assert value(owner("overview",as_of=pending_date))["relations"]==[]
        confirmed,=value(owner("relations",as_of=confirmed_date))["relations"]
        assert (confirmed["id"],confirmed["status"])==(candidate["id"],"confirmed")
        assert value(owner("overview",as_of=confirmed_date))["relations"]==[confirmed]
        assert value(owner("candidates",as_of=confirmed_date))["relations"]==[]
        for date in (pending_date,confirmed_date):
            for tool in ("candidates","relations","overview"):
                assert value(work(tool,as_of=date))["relations"]==[]


@pytest.mark.parametrize("protected",[False,pytest.param(True,marks=pytest.mark.skipif(os.name!="nt",reason="requires Windows DPAPI"))])
def test_two_concurrent_stdio_bindings_cannot_widen_their_own_selection(profile,protected):
    root,p,other=profile
    if protected:
        if any(x.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT for x in (root,*root.parents)):
            pytest.skip("the vault requires a native Windows profile directory")
        vault.enroll(root)
    add(root,p,"public","We decided to use the public survey grid.")
    assert cli.run(["desk","sources","--project",p,"--reader","work","--allow","public"])==0
    # The global maintenance queue keeps processing owner materials after a reader has been narrowed.
    add(root,p,"private","My goal is to map PHOEBE-573.\nWe decided to keep the owner-only survey.\nRecording blue inks.",
        "I suggest using QUARTZ-941 for the private specimen.")
    add(root,other,"cross","We decided that the other atlas uses SAGE-318.")
    policy.grant(root,p,other)
    with client(root,p,"owner-local") as owner, client(root,p,"work") as work:
        for tool,args in (("overview",{}),("handoff",{}),("focus",{"request":"Continue.","answer":"What was the original goal?"}),
                          ("recall",{"query":"PHOEBE-573"}),("recall",{"query":"Which assistant suggestion was not adopted?","include_assistant":True}),
                          ("recall",{"query":"recording blue inks","mode":"pull"})):
            owner_view=json.dumps(value(owner(tool,**args)))
            work_view=json.dumps(value(work(tool,**args)))
            assert any(v in owner_view for v in ("PHOEBE-573","QUARTZ-941","Recording blue inks.")),tool
            assert all(v not in work_view for v in ("PHOEBE-573","QUARTZ-941","Recording blue inks.")),tool
        assert value(owner("source",source_id="private"))["messages"][1]["speaker"]=="assistant"
        assert work("source",source_id="private")["result"]["isError"]
        assert value(work("source",source_id="public"))["source_id"]=="public"
        candidate=value(owner("candidates"))["relations"][0]["id"]
        assert value(work("candidates"))["relations"]==[]
        decide(root,p,"owner-local",candidate,True)
        assert value(owner("relations"))["relations"] and value(work("relations"))["relations"]==[]
        assert work("source",source_id="private",session="owner-local")["error"]["code"]==-32602
        assert work("recall",query="survey",reader="owner-local")["error"]["code"]==-32602
        assert "SAGE-318" in json.dumps(value(owner("source",source_id="cross",scopes=[other])))
        assert not value(work("recall",query="SAGE-318",scopes=[other]))["items"]
        assert work("source",source_id="cross",scopes=[other])["result"]["isError"]
        policy.select_sources(root,p,["public","cross"],reader="work")
        assert value(work("source",source_id="cross",scopes=[other]))["source_id"]=="cross"
        policy.select_sources(root,other,[],reader="work")
        assert work("source",source_id="cross",scopes=[other])["result"]["isError"]
        policy.select_sources(root,p,["public"])
        assert cli.run(["desk","sources","--project",p,"--reader","work","--all"])==0
        assert work("source",source_id="private")["result"]["isError"]
        assert owner("source",source_id="private")["result"]["isError"]
        policy.select_sources(root,p,None)
        assert value(work("source",source_id="private"))["source_id"]=="private"
    if protected:
        assert all(b"PHOEBE-573" not in f.read_bytes() for f in root.rglob("*") if f.is_file())


def test_policy_changes_during_translation_and_focus_fail_closed(profile,monkeypatch):
    from northstar_agent_memory import bilingual,focus
    root,p,_=profile
    add(root,p,"s","My goal is to protect the fictional MAPLE-921.")
    with policy.settings(root) as db:
        db.execute("INSERT INTO preferences VALUES(?, 'model', 'openai')",(p,))
    def translate(*args):
        policy.select_sources(root,p,[],reader="work")
        policy.select_sources(root,p,None,reader="work")
        return (), "ok"
    monkeypatch.setattr(bilingual,"concepts",translate)
    def assessment(*args):
        policy.select_sources(root,p,[],reader="work")
        return None
    monkeypatch.setattr(focus,"assess",assessment)
    result=product.tool_call(root,p,"recall",{"query":"这个目标是什么？"},session="work")
    assert result=={"items":[],"status":"selection_changed"}
    result=product.tool_call(root,p,"focus",{"request":"Continue.","answer":"A synthetic answer."},session="work")
    assert result=={"items":[],"status":"selection_changed"}


def test_managed_host_withholds_answer_when_reader_revoked_during_run(profile,monkeypatch):
    root,p,_=profile
    add(root,p,"s","We decided to keep a fictional specimen.")
    monkeypatch.setattr(codex_run.shutil,"which",lambda _: "fixture-codex.exe")
    monkeypatch.setattr("northstar_agent_memory.models.harness_codex.require_codex_subscription",lambda *_: [])
    def host(*args,**kwargs):
        policy.select_sources(root,p,[],reader="work")
        return subprocess.CompletedProcess([],0,'{"type":"item.completed","item":{"type":"agent_message","text":"Old exposed facts"}}',"")
    monkeypatch.setattr(codex_run.subprocess,"run",host)
    displayed=[]
    with pytest.raises(PermissionError,match="reader access changed"):
        codex_run.run_turn(root,p,root.parent,"work","What was our earlier decision?",on_answer=displayed.append)
    assert not displayed
    with SQLiteHistoryStore(root) as store:
        assert not store.conn.execute("SELECT 1 FROM message WHERE text='Old exposed facts'").fetchone()


def test_old_profile_without_reader_tables_preserves_its_global_selection(tmp_path):
    old=tmp_path/"legacy"
    old.mkdir()
    with sqlite3.connect(old/"profile.db") as db:
        db.executescript("""CREATE TABLE preferences(project TEXT,key TEXT,value TEXT,PRIMARY KEY(project,key));
            CREATE TABLE selected(project TEXT,source TEXT,PRIMARY KEY(project,source));
            INSERT INTO preferences VALUES('project:old','source_filter','1');
            INSERT INTO selected VALUES('project:old','existing');""")
    assert policy.allowed_sources(old,"project:old","new-binding")==["existing"]
