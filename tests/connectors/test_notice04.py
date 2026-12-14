"""One-shot legacy handoff and managed turns. No vendor call is made."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import io
import json
from pathlib import Path
import subprocess
from types import SimpleNamespace

import pytest

from northstar_agent_memory import policy, product, runtime_cli, sessions
from northstar_agent_memory.connectors import cli, codex_run
from northstar_agent_memory.models import harness_codex


@pytest.fixture
def desk(tmp_path, monkeypatch):
    root, work = tmp_path/"data", tmp_path/"synthetic"
    work.mkdir()
    monkeypatch.delenv("NORTHSTAR_DIRECTION", raising=False)
    project = policy.register(root,work)
    runtime_cli.remember(root,project,"My goal is to document the fictional loom LOOM-805.","run")
    return root,project,work


def propose(root,project,reader="run"):
    result = product.tool_call(root,project,"focus",{
        "request":"Continue with the pilot.", "answer":"What was our original goal?"
    },session=reader)
    return (result.get("suggestion") or {}).get("id")


@pytest.fixture
def fake_host(monkeypatch):
    calls = []
    def execute(command, *, input, env, cwd, **kwargs):
        calls.append((command,input,env,Path(cwd),list(Path(cwd).iterdir())))
        reply = {"type":"item.completed","item":{"type":"agent_message","text":"VIOLET-209"}}
        return subprocess.CompletedProcess(command,0,json.dumps(reply),"")
    monkeypatch.setattr(codex_run,"shutil",SimpleNamespace(which=lambda _:"synthetic-codex"))
    monkeypatch.setattr(codex_run,"subprocess",SimpleNamespace(run=execute,TimeoutExpired=subprocess.TimeoutExpired))
    monkeypatch.setattr(harness_codex,"require_codex_subscription",lambda *_: [])
    return calls


@pytest.mark.parametrize("change",["mute","filter","revision","expiry","legacy"])
def test_old_agreement_is_not_permission_to_restart(desk,fake_host,change,monkeypatch):
    root,project,work = desk
    key = propose(root,project)
    product.accept_focus(root,project,"run",key)
    if change == "mute":
        policy.mute_host_turn(root,project,"run","team","one")
        policy.finish_host_turn(root,project,"run","team","one")
        # The same evidence can receive a genuinely new suggestion.
        assert (again := propose(root,project)) and key != again
    elif change == "filter":
        policy.select_sources(root,project,[],reader="run")
        policy.select_sources(root,project,None,reader="run")
    elif change == "revision":
        row = product.tool_call(root,project,"recall",{"query":"LOOM-805"},session="run")["items"][0]
        product.tool_call(root,project,"correct",dict(item_id=row["id"],action="replace",
            text="My goal is to catalogue the new LOOM-907.",expected_version=row["version"]),session="run")
    elif change == "expiry":
        with policy.settings(root) as db:
            db.execute("UPDATE notice SET created=created-? WHERE id=?",(sessions.TTL+1,key))
    else:
        with policy.settings(root) as db:
            db.execute("UPDATE notice SET id='03-legacy' WHERE id=?",(key,))
        key = "03-legacy"
    def forbidden(*args,**kwargs):
        pytest.fail("a stale approval reached the host or captured the replayed request")
    monkeypatch.setattr(harness_codex,"require_codex_subscription",forbidden)
    monkeypatch.setattr(codex_run,"_append",forbidden)
    with pytest.raises(PermissionError):
        codex_run.run_turn(root,project,work,"run","Read the approved handoff.",accepted_notice=key)
    assert not fake_host


def test_single_restart_with_concurrent_approval_and_no_replay(desk,fake_host):
    root,project,work = desk
    key = propose(root,project)
    assert not propose(root,project)
    def approve(_):
        try:
            return product.accept_focus(root,project,"run",key)["scope"] == project
        except PermissionError:
            return False
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sum(pool.map(approve,range(2))) == 1
    accepted = codex_run.run_turn(root,project,work,"run","Read the approved handoff.",accepted_notice=key)
    assert accepted["handoff_items"] > 0
    assert "LOOM-805" in str(json.loads(fake_host[0][1])["user_approved_handoff_evidence"])
    with pytest.raises(PermissionError):
        codex_run.run_turn(root,project,work,"run","Read the approved handoff.",accepted_notice=key)
    assert len(fake_host)==1


@pytest.mark.parametrize("mode",["natural","flag","control","no-capture"])
def test_managed_no_read_uses_only_the_current_request(desk,fake_host,mode,monkeypatch):
    root,project,work = desk
    (work/"previous.txt").write_text("LOOM-805")
    monkeypatch.setenv("NORTHSTAR_CURRENT_SOURCE","LOOM-805")
    monkeypatch.setenv("NORTHSTAR_MCP_TOKEN","synthetic-token")
    monkeypatch.setenv("CREDENTIALS_DIRECTORY",str(root))
    if mode=="control":
        policy.set_control(root,project,"read",False,session="run")
    if mode=="no-capture":
        policy.set_control(root,project,"capture",False)
    prompt = ("不用记忆。" if mode=="natural" else "") + "请只抄写这句话里的 VIOLET-209。"
    delivered=[]
    result = codex_run.run_turn(root,project,work,"run",prompt,on_answer=delivered.append,
                                without_memory=mode in ("flag","no-capture"),next_step=True)
    assert delivered==["VIOLET-209"] and result["answer"]==delivered[0]
    assert not result["suggestion"] and not result["handoff_items"] and not result["pushed_count"]
    assert bool(result["source_id"]) == (mode!="no-capture")
    [(command,body,env,cwd,files)] = fake_host
    assert body==prompt and not files and cwd!=work and not cwd.exists()
    assert not any("mcp_servers" in arg for arg in command)
    assert all(arg in command for arg in ("--ignore-user-config","shell_tool","plugins","multi_agent",'web_search="disabled"'))
    assert "CREDENTIALS_DIRECTORY" not in env
    assert {k for k in env if k.startswith("NORTHSTAR_")} == {"NORTHSTAR_HIDDEN_RUN"}
    assert policy.enabled(root,project,"read","run") == (mode!="control")


def test_run_flag_reaches_managed_host_without_memory(desk,fake_host,monkeypatch,capsys):
    root,project,work = desk
    parser = argparse.ArgumentParser()
    cli.add_parser(parser.add_subparsers(required=True))
    args = parser.parse_args(["connect","run","--workspace",str(work),"--project",project,
                              "--session","run","--data",str(root),"--without-memory"])
    prompt = b"Spell VIOLET-209."
    monkeypatch.setattr(cli.sys,"stdin",SimpleNamespace(buffer=io.BytesIO(prompt)))
    assert args.func(args) == 0
    assert capsys.readouterr().out.strip()=="VIOLET-209"
    [(command,body,*_)] = fake_host
    assert body==prompt.decode() and not any("mcp_servers" in arg for arg in command)
