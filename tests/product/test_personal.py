"""Behavioral regressions from AC04/05/08/10/13 and integrated desktop verification."""
from contextlib import closing
from pathlib import Path
import sqlite3
import pytest

from northstar_agent_memory import policy,product,operations
from northstar_agent_memory.capture import scope
from northstar_agent_memory.core import db
from northstar_agent_memory.core.history import SQLiteHistoryStore
from northstar_agent_memory.retrieval import dated_plan
from northstar_agent_memory.runtime_cli import remember


def test_erase_uses_only_the_registered_default_macos_profile(tmp_path, monkeypatch):
    from northstar_agent_memory import paths
    from types import SimpleNamespace
    home = tmp_path / "synthetic-user"
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    mac = SimpleNamespace(platform="darwin")
    monkeypatch.setattr(operations, "sys", mac)
    monkeypatch.setattr(paths, "sys", mac)
    monkeypatch.delenv("NORTHSTAR_HOME", raising=False)
    monkeypatch.setattr(db, "_volume_info", lambda p: {"FileVault": True, "Locked": False})
    profile = paths.data_root()
    assert profile == home / "Library" / "Application Support" / "Northstar"
    other = tmp_path / "other" / profile.name
    for folder in (profile, other):
        with policy.settings(folder) as conn:
            conn.execute("INSERT INTO project(id,path,name) VALUES(?,?,?)", ("demo", str(tmp_path), "demo"))
    with pytest.raises(ValueError, match="initialized Northstar"):
        operations.forget(other, "ERASE-NORTHSTAR")
    with pytest.raises(ValueError, match="confirmation"):
        operations.forget(profile, "different confirmation")
    assert operations.forget(profile, "ERASE-NORTHSTAR")["erased"] == str(profile.resolve())
    assert not profile.exists() and (other / "profile.db").is_file()


def test_same_name_chinese_worktree_and_machine(tmp_path,monkeypatch):
    one,two = tmp_path/"a"/"模型", tmp_path/"b"/"模型"
    for p in (one,two):
        (p/".git").mkdir(parents=True)
    a,b = scope.project_id(one),scope.project_id(two)
    assert a!=b and scope.project_id(one)==a
    tree=tmp_path/"tree"
    tree.mkdir()
    admin=one/".git"/"worktrees"/"branch"
    admin.mkdir(parents=True)
    (tree/".git").write_text("gitdir: "+admin.as_posix(),encoding="utf-8")
    (admin/"commondir").write_text("../..")
    (admin/"gitdir").write_text((tree/".git").as_posix(),encoding="utf-8")
    assert scope.project_id(tree)==a
    monkeypatch.setattr(scope,"machine_key",lambda:"another-machine")
    assert scope.project_id(one)!=a


def test_provenance_controls_and_past_plan(tmp_path):
    root=tmp_path/"data"
    a,b=tmp_path/"one",tmp_path/"two"
    a.mkdir(); b.mkdir()
    first,second=product.register(root,a),product.register(root,b)
    note=remember(root,second,"We decided to use the polar station.","test")
    args={"query":"polar station","scopes":[second],"mode":"pull"}
    with pytest.raises(PermissionError): product.tool_call(root,first,"recall",args)
    policy.grant(root,first,second)
    assert product.tool_call(root,first,"recall",args)["items"][0]["scope"]==second
    with pytest.raises(PermissionError): product.tool_call(root,first,"recall",{**args,"mode":"push"})
    policy.select_sources(root,second,[])
    assert product.tool_call(root,first,"recall",args)["items"]==[]
    with pytest.raises(PermissionError):
        product.tool_call(root,first,"source",{"source_id":note["source_id"],"scopes":[second]})
    policy.select_sources(root,second,None)
    policy.set_control(root,first,"read",False,session="chat")
    assert product.tool_call(root,first,"source",{"source_id":note["source_id"],"scopes":[second]},session="chat")["status"]=="read_off"
    row={"id":"plan","scope":first,"kind":"plan","text":"我计划于2025年2月3日做 SW-21","occurred_at":"2025-02-01"}
    assert dated_plan(row,"2025-02-04")["temporal_status"]=="past_plan_without_outcome"
    outcome={"id":"evidence","scope":first,"kind":"result","status":"active","text":"Measured SW-21 at noon","occurred_at":"2025-02-05"}
    assert dated_plan(row,"2025-02-06",[outcome])["later_results"]==["evidence"]


def test_snapshot_refuses_damage_without_replacing_live_data(tmp_path):
    work=tmp_path/"project"; work.mkdir()
    root=tmp_path/"data"
    p=policy.register(root,work)
    remember(root,p,"Our goal is a durable record.","s")
    folder=tmp_path/"backup"
    operations.backup(root,folder)
    (folder/"history.db").write_bytes(b"damaged")
    dest=tmp_path/"restore"
    with pytest.raises(ValueError,match="verification"):operations.restore(folder,dest)
    assert not dest.exists()
    assert product.tool_call(root,p,"handoff",{})["state"]["goal"]


def test_rebuild_recreates_deleted_derived_index(tmp_path):
    root=tmp_path/"data"; p=policy.register(root,tmp_path)
    remember(root,p,"I decided to retain the estuary map.","s")
    before=product.tool_call(root,p,"overview",{})
    with closing(sqlite3.connect(root/"notebook.db")) as conn:
        conn.execute("DROP INDEX passage_unit")
    operations.rebuild(root)
    with closing(sqlite3.connect(root/"notebook.db")) as conn:
        assert conn.execute("SELECT 1 FROM sqlite_master WHERE name='passage_unit'").fetchone()
    assert product.tool_call(root,p,"overview",{})==before


def test_retracted_quotation_is_not_drift(tmp_path):
    root=tmp_path/"data"; p=policy.register(root,tmp_path)
    remember(root,p,"Our goal is to choose a durable lamp.","s")
    remember(root,p,"We decided to use the candle lamp in the field.","s")
    item=product.tool_call(root,p,"recall",{"query":"candle lamp","mode":"pull"})["items"][0]
    product.tool_call(root,p,"correct",{"item_id":item["id"],"action":"retract"})
    reply="We rejected this statement as wrong: "+item["text"]
    assert product.tool_call(root,p,"focus",{"request":"Explain the decision","answer":reply})["suggestion"] is None


def test_scope_held_even_source_tool(tmp_path):
    root=tmp_path/"data"; p=policy.register(root,tmp_path)
    note=remember(root,p,"We decided to freeze a chart.","s")
    with closing(db.open_store("memory",root)) as conn:
        conn.execute("INSERT INTO scope(id,kind,held,held_seq,created_seq,seq_from) VALUES(?,'project',1,1,1,1)",(p,))
        conn.commit()
    assert product.tool_call(root,p,"source",{"source_id":note["source_id"]})["status"]=="read_off"
    assert not product.tool_call(root,p,"recall",{"query":"chart"})["items"]


def test_selective_forget_retry_and_reimport_guard(tmp_path):
    from northstar_agent_memory.forgetting import forget_source
    from northstar_agent_memory.transcript import Source
    root=tmp_path/"data"; p=policy.register(root,tmp_path)
    sid=remember(root,p,"We decided to test the marsh route.","s")["source_id"]
    for _ in range(2):
        assert forget_source(root,p,sid)["status"]=="forgotten"
    with SQLiteHistoryStore(root) as store, pytest.raises(sqlite3.IntegrityError):
        store.add_source(Source(sid),scope=p)
    with pytest.raises(PermissionError):product.tool_call(root,p,"source",{"source_id":sid})


def test_forgotten_id_in_later_administrative_message_stays_out_of_recall(tmp_path):
    from northstar_agent_memory.forgetting import forget_source
    root=tmp_path/"data"
    project=policy.register(root,tmp_path)
    forgotten=remember(root,project,"We decided to retain the lab notebook.","test")["source_id"]
    ticket=remember(root,project,f"Erase private notebook {forgotten} and its derivatives.","test")["source_id"]
    forget_source(root,project,forgotten)
    packet=product.tool_call(root,project,"recall",{"query":"private notebook"})
    assert forgotten not in str(packet)
    shown=product.tool_call(root,project,"source",{"source_id":ticket})
    assert shown["messages"][0]["redacted_references"]==1
    assert forgotten not in str(shown)


def test_concurrent_focus_permission_change_discards_model_response(tmp_path,monkeypatch):
    from northstar_agent_memory import focus
    root=tmp_path/"data"
    project=policy.register(root,tmp_path)
    remember(root,project,"Our goal is to catalog the estuary shells.","test")
    with policy.settings(root) as conn:
        conn.execute("INSERT OR REPLACE INTO preferences VALUES(?,'model','openai')",(project,))
    def revoke(*args):
        policy.set_control(root,project,"read",False,session="test")
        return {"unavailable":True}
    monkeypatch.setattr(focus,"assess",revoke)
    result=product.tool_call(root,project,"focus",{"request":"Develop the next entry","answer":"The entry is ready."},session="test")
    assert result=={"items":[],"status":"read_off"}


def test_explicit_draft_review_traces_claim_to_source_under_current_selection(tmp_path):
    from northstar_agent_memory.transcript import Source,Message
    root=tmp_path/"data"
    p=policy.register(root,tmp_path)
    facts=remember(root,p,"We measured the amber buoy at 42 metres. The experiment uses gauge LK-96.","test")["source_id"]
    other=remember(root,p,"We decided to catalog buoys by station.","test")["source_id"]
    with SQLiteHistoryStore(root) as store:
        store.add_source_from_transcript(Source("draft",messages=[
            Message("d1","draft",0,"assistant","Draft: The experiment uses gauge LK-96. The amber buoy measures 24 metres.",origin="assistant_output")]),scope=p)
        store.add_source_from_transcript(Source("followup",messages=[
            Message("f1","followup",0,"user","Actually, that draft misstates the recorded distance.")]),scope=p)
    product.after_capture(root,p)
    args={"query":"Which parts of the previous draft are inaccurate?"}
    answer=product.tool_call(root,p,"recall",args)
    assert answer["items"][0]["attribution"]=="not_adopted"
    assert facts in [row["source_id"] for row in answer["items"]]
    policy.select_sources(root,p,[other,"draft"])
    assert facts not in [row["source_id"] for row in product.tool_call(root,p,"recall",args)["items"]]
