import base64
import os
import stat
import subprocess

import pytest

from northstar_agent_memory import cli, legacy_storage, policy, product, runtime_cli
from northstar_agent_memory.capture import hook, ingest, spool
from northstar_agent_memory.connectors import codex_run
from northstar_agent_memory.core import db, vault
from northstar_agent_memory.core.history import SQLiteHistoryStore
from northstar_agent_memory.eval import runner
from northstar_agent_memory.models import harness
from northstar_agent_memory.work_artifacts import snapshot_chunk


@pytest.mark.parametrize("capture",[True,False])
def test_excluded_current_turn_does_not_enter_hidden_focus(tmp_path,monkeypatch,capture):
    workspace=tmp_path/"project"
    workspace.mkdir()
    root=tmp_path/"data"
    project=policy.register(root,workspace)
    policy.select_sources(root,project,[])
    policy.set_control(root,project,"capture",capture)
    entered=[]
    original=product.tool_call
    def dispatch(*args,**kwargs):
        entered.append(args[2])
        return original(*args,**kwargs)
    monkeypatch.setattr(product,"tool_call",dispatch)
    monkeypatch.setattr(codex_run.shutil,"which",lambda _: "fixture-codex.exe")
    monkeypatch.setattr("northstar_agent_memory.models.harness_codex.require_codex_subscription",lambda *_: [])
    reply='{"type":"item.completed","item":{"type":"agent_message","text":"Synthetic response"}}'
    monkeypatch.setattr(codex_run.subprocess,"run",lambda *a,**kw: subprocess.CompletedProcess([],0,reply,""))
    result=codex_run.run_turn(root,project,workspace,"reader","A synthetic new request")
    assert result["answer"]=="Synthetic response" and "focus" not in entered and not result["suggestion"]


def test_restart_requires_scoped_user_consent_and_rechecks_visibility(tmp_path):
    workspace = tmp_path/"fiction"
    workspace.mkdir()
    root = tmp_path/"data"
    project = policy.register(root,workspace)
    saved = runtime_cli.remember(root,project,"My goal is to document the fictional red orchid.","reader")
    notice = product.tool_call(root,project,"focus",{"request":"Continue the task.","answer":"What was our original goal?"},
                               session="reader")["suggestion"]["id"]
    with pytest.raises(PermissionError):
        codex_run._approved_handoff(root,project,"reader",notice)
    product.accept_focus(root,project,"reader",notice)
    assert saved["source_id"] in {row["source_id"] for row in codex_run._approved_handoff(root,project,"reader",notice)["evidence"]}
    with pytest.raises(PermissionError):
        codex_run._approved_handoff(root,project,"other-reader",notice)
    policy.select_sources(root,project,[])
    assert not codex_run._approved_handoff(root,project,"reader",notice)["evidence"]
    product.set_control(root,project,"read",False,session="reader")
    with pytest.raises(PermissionError):
        codex_run._approved_handoff(root,project,"reader",notice)


@pytest.mark.skipif(os.name != "nt",reason="requires Windows current-user DPAPI")
def test_real_vault_blocks_legacy_plaintext_and_serves_encrypted_snapshots(tmp_path,monkeypatch,capsys):
    if any(p.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT for p in [tmp_path,*tmp_path.parents]):
        pytest.skip("Windows enrollment requires an actual local directory")
    monkeypatch.setenv("NORTHSTAR_HOME",str(tmp_path))
    monkeypatch.delenv("NORTHSTAR_EVAL_HOME",raising=False)
    root = tmp_path/"data"
    workspace = tmp_path/"project"
    workspace.mkdir()
    policy.register(root,workspace)
    vault.enroll(root)
    phrase = "FICTIONAL-private-D13F4AE1"
    event = {"session_id":"test","cwd":str(workspace),"prompt":phrase}
    assert not hook.capture("UserPromptSubmit",event,{},root=root,config={"capture":{"personal_paths":[str(workspace)]}})
    spool.log("failure",phrase,root=root)
    state = ingest.State(root)
    state.sessions = {"test":{"text":phrase}}
    for call in (lambda:spool.append(spool.make_record("UserPromptSubmit","test",event),root=root),lambda:state.save(0),
                 lambda:ingest.run(root),lambda:spool.write_encryption_stamp(root)):
        with pytest.raises(ValueError,match="legacy JSONL"):
            call()
    assert not spool.capture_dir(root).exists()
    assert cli.run(["eval","normal-use","--projects-dir",str(workspace)]) == 1
    assert "NORTHSTAR_EVAL_HOME" in capsys.readouterr().err
    with pytest.raises(ValueError,match="NORTHSTAR_EVAL_HOME"):
        runner.write_json(tmp_path/"outside.json",{"example":phrase})
    eval_dir = tmp_path/"eval-private"
    eval_dir.mkdir()
    monkeypatch.setenv("NORTHSTAR_EVAL_HOME",str(eval_dir))
    with pytest.raises(ValueError,match="inside NORTHSTAR_EVAL_HOME"):
        legacy_storage.eval_destination(tmp_path/"outside.json")
    def unavailable(_):
        raise db.EncryptionRequired("volume unavailable")
    monkeypatch.setattr(db,"windows_protection_method",unavailable)
    with pytest.raises(db.EncryptionRequired):
        runner.write_json(eval_dir/"result.json",{"example":phrase})
    assert not list(eval_dir.iterdir())
    with harness.working_folder(root) as first, harness.working_folder(root) as second:
        assert first != second and not list(first.iterdir()) and not first.is_relative_to(root)
    assert not first.exists() and not second.exists()
    raw = phrase.encode()*3200
    with SQLiteHistoryStore(root) as history:
        sha = history.put_blob(raw)
    out = bytearray()
    off = 0
    while off is not None:
        chunk = snapshot_chunk(root,sha,len(raw),off)
        out.extend(base64.b64decode(chunk["data"]))
        off = chunk["next"]
    assert out == raw
    assert all(phrase.encode() not in f.read_bytes() for f in root.rglob("*") if f.is_file())
