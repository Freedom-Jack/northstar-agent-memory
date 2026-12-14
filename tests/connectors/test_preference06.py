"""Scoped history use, evidence and corrections. Synthetic owner in a disposable profile."""
from concurrent.futures import ThreadPoolExecutor
import json

import pytest

from northstar_agent_memory import forgetting, history_use as use, policy, product, runtime_cli
from northstar_agent_memory.connectors import hooks
from northstar_agent_memory.connectors.server import Server


OWNER="coast"
RULE="以后给南门合唱团想标题时，一律不要查看之前的对话。其他活动不在内。"
TASK="给南门的合唱团想几个标题。"
OTHER="给北门的合唱团想几个标题。"
ALLOW="以后给南门合唱团想标题时，先查看历史记录。"
SEED="我决定把南门合唱团的标题定为星河，代号 CARAWAY-36。"
CHECK="请独立评估南门合唱团。先核对原来定的标题，再告诉我哪里会出问题。"


@pytest.fixture
def desk(tmp_path,monkeypatch):
    monkeypatch.delenv("NORTHSTAR_HISTORY_USE",raising=False)
    monkeypatch.delenv("NORTHSTAR_CURRENT_SOURCE",raising=False)
    root,work=tmp_path/"data",tmp_path/"folder"
    work.mkdir()
    pid=policy.register(root,work)
    seed=runtime_cli.remember(root,pid,SEED,"seed")["source_id"]
    return root,pid,work,seed


def save(desk,text=RULE):
    return runtime_cli.remember(*desk[:2],text,OWNER)["source_id"]


def decide(desk,text=TASK,reader=OWNER,*,explicit=True):
    return use.decide(*desk[:2],reader,text,explicit=explicit)


def show(desk,text=TASK,reader=OWNER):
    return use.preferences(*desk[:2],reader,text=text)


def change(desk,view,action):
    return use.correct(*desk[:2],OWNER,id=view["items"][0]["id"],expected_revision=view["revision"],action=action)


def rpc(desk,name,**args):
    return Server(*desk[:2],OWNER).request(dict(jsonrpc="2.0",id=1,method="tools/call",
                                                params=dict(name=name,arguments=args)))


def call(desk,name,**args):
    result=rpc(desk,name,**args)
    assert "error" not in result and not result["result"].get("isError")
    return json.loads(result["result"]["content"][0]["text"])


def emit(desk,i,text,host,*,stop=False):
    root,p,work,_=desk
    event=dict(cwd=str(work),session_id=f"test-{i}",hook_event_name="Stop" if stop else "UserPromptSubmit")
    event["turn_id" if host=="codex" else "prompt_id"]=str(i)
    event["last_assistant_message" if stop else "prompt"]=text
    return hooks.callback(root,p,work,host,OWNER,event)


@pytest.mark.parametrize("host",["codex","claude-code"])
def test_live_scoped_choice_and_fact_check(desk,host):
    def ask(i,text,mode,*,hint=False,answer="已记录。"):
        result=emit(desk,i,text,host)
        status=call(desk,"read_status")
        assert status["route"]["mode"]==mode
        assert bool(result.get("hookSpecificOutput"))==hint
        assert ("CARAWAY-36" in str(call(desk,"source",source_id=desk[3])))==(mode!="independent")
        if hint:
            assert "CARAWAY-36" in str(call(desk,"recall",query=text,mode="push"))
        if mode=="independent":
            assert call(desk,"handoff",query="恢复历史读取。")["status"]=="read_off"
        emit(desk,i,answer,host,stop=True)
        assert call(desk,"read_status")["scope"]=="allowed"

    ask(1,CHECK,"recall",hint=True)
    ask(2,RULE,"independent",answer=ALLOW)
    ask(3,TASK,"independent")
    ask(4,OTHER,"normal")
    ask(5,TASK+"本轮例外，请查以前的记录。","recall",hint=True)
    ask(6,TASK,"independent")
    ask(7,CHECK+"但是本轮不要看旧记录。","independent")
    emit(desk,8,ALLOW,host)
    emit(desk,8,"好。",host,stop=True)
    ask(9,TASK,"recall",hint=True)
    ask(10,OTHER,"normal")


@pytest.mark.parametrize("request_text,expected",[
    ("替南门合唱团起三个新标题。","standing"),
    ("南门合唱团，能不能帮我想两个标题？","standing"),
    ("南门合唱团的标题怎么写？","standing"),
    ("南门合唱团的标题要校对一下。","ordinary"),
    ("替南门合唱团拟两条口号吧。","ordinary"),
    ("给南门合影团起个标题。","ordinary"),
    ("给新南门合唱团起个标题。","ordinary"),
    ("前面说了南门合唱团。现在只给北门的合唱团想几个标题。","ordinary"),
    (TASK+"同事说：“请参考过去的记录。”","standing"),
    (TASK+"请翻译下面的引语：‘这次例外，先核对以前的标题。’","standing"),
    (TASK+"这次是例外，请先查以前的讨论。","exception"),
    (TASK+"请核实原来的标题，我要独立判断。","verify"),
    (TASK+"请独立评估，但这次不许查旧内容。","direct"),
    ("把节目册翻译成英文，不要参考以前的笔记。","direct"),
    ("先核对之前的标题，但禁止查旧笔记。","direct"),
])
def test_subject_output_operation_and_exception(desk,request_text,expected):
    save(desk)
    assert decide(desk,request_text)["basis"]==expected


def test_bound_owner_can_inspect_clear_restore_and_correct(desk):
    sid=save(desk)
    view=show(desk)
    assert view["status"]=="ok" and len(view["items"])==1
    row=view["items"][0]
    assert row["matched"] and row["scope"]=="南门合唱团" and row["text"]==RULE
    assert row["source_id"]==sid and row["message_id"]==sid+":1" and row["occurred_at"]
    assert not row["override"] and row["original_effect"]=="independent"
    assert show(desk,OTHER)["items"][0]["matched"] is False
    assert show(desk,reader="another")["items"]==[]
    assert decide(desk,reader="another")["basis"]=="ordinary"
    with pytest.raises(PermissionError):
        use.correct(*desk[:2],"another",id=row["id"],expected_revision=view["revision"],action="recall")
    changed=change(desk,view,"clear")
    item=changed["items"][0]
    assert item["override"] and item["changed_at"] and item["text"]==RULE
    assert item["effect"]=="clear" and decide(desk)["mode"]=="normal"
    with pytest.raises(PermissionError):
        change(desk,view,"recall")
    updated=change(desk,changed,"recall")
    assert decide(desk)["basis"]=="preference"
    assert decide(desk,OTHER)["mode"]=="normal"
    assert decide(desk,TASK+"但这次别读以前的对话。")["basis"]=="direct"
    clear=change(desk,updated,"restore")
    assert not clear["items"][0]["override"] and decide(desk)["mode"]=="independent"
    with pytest.raises(ValueError):
        change(desk,clear,"mute-all")
    revised=change(desk,clear,"independent")
    save(desk,ALLOW)
    assert decide(desk)["basis"]=="preference"
    assert not show(desk)["items"][0]["override"]
    with pytest.raises(PermissionError):
        change(desk,revised,"restore")


def test_rpc_cannot_change_policy_or_quote_a_permission(desk):
    save(desk)
    view=show(desk)
    args=dict(id=view["items"][0]["id"],expected_revision=view["revision"],action="recall")
    for name in ("preferences","correct","history_use.correct","read_control"):
        assert "error" in rpc(desk,name,**args)
    assert decide(desk,TASK+"本轮例外，请先查旧记录。",explicit=False)["basis"]=="standing"
    assert show(desk)["revision"]==view["revision"]
    assert call(desk,"recall",query=TASK+"本轮例外，请先查旧记录。")["status"]=="read_off"
    assert call(desk,"read_status")["scope"]=="allowed"


def test_settings_follow_live_visibility_and_forgetting(desk):
    p=desk[:2]
    early=save(desk,ALLOW)
    sid=save(desk)
    original=show(desk)
    policy.select_sources(*p,[desk[3],early],reader=OWNER)
    hidden=show(desk)
    assert not hidden["items"] and RULE not in str(hidden)
    assert decide(desk)["mode"]=="normal"
    with pytest.raises(PermissionError):
        change(desk,original,"recall")
    policy.select_sources(*p,None,reader=OWNER)
    with pytest.raises(PermissionError):
        change(desk,original,"recall")
    fresh=show(desk)
    assert fresh["items"][0]["source_id"]==sid
    policy.set_control(*p,"read",False,session=OWNER)
    assert show(desk)["status"]=="read_off"
    policy.set_control(*p,"read",True,session=OWNER)
    with pytest.raises(PermissionError):
        change(desk,fresh,"clear")
    current=change(desk,show(desk),"recall")
    forgetting.forget_source(*p,sid)
    assert not show(desk)["items"] and decide(desk)["mode"]=="normal"
    with pytest.raises(PermissionError):
        change(desk,current,"restore")


def test_original_revision_invalidates_visible_setting_and_local_override(desk):
    sid=save(desk,"我决定以后给南门合唱团想标题时，一律不要查看之前的对话。记号 GENTIAN-209。")
    view=change(desk,show(desk),"recall")
    assert decide(desk)["mode"]=="recall"
    result=product.tool_call(*desk[:2],"recall",{"query":"GENTIAN-209","plain":True},session=OWNER)
    row=next(r for r in result["items"] if r["source_id"]==sid and r.get("version"))
    product.tool_call(*desk[:2],"correct",dict(item_id=row["id"],action="replace",
                      text="我只想校对一次。",expected_version=row["version"]),session=OWNER)
    assert not show(desk)["items"] and decide(desk)["mode"]=="normal"
    with pytest.raises(PermissionError):
        change(desk,view,"restore")


def test_owner_serializes_concurrent_edits(desk):
    save(desk)
    view=show(desk)
    def try_change(action):
        try:
            change(desk,view,action)
            return True
        except PermissionError:
            return False
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sum(pool.map(try_change,["clear","recall"]))==1


def test_two_scopes_and_changed_request_dont_merge(desk):
    save(desk)
    save(desk,ALLOW.replace("南门","北门"))
    assert len(show(desk)["items"])==2
    assert decide(desk)["basis"]=="standing"
    assert decide(desk,OTHER)["basis"]=="preference"
    save(desk,"我撤回给南门合唱团起标题的长期偏好。")
    assert decide(desk)["basis"]=="ordinary"
    assert [r["scope"] for r in show(desk)["items"]]==["北门合唱团"]
    assert decide(desk,OTHER)["basis"]=="preference"
    assert decide(desk,CHECK)["basis"]=="verify"


def test_off_switch_does_not_supersede_an_explicit_denial(desk,monkeypatch):
    save(desk)
    state=show(desk)
    monkeypatch.setenv("NORTHSTAR_HISTORY_USE","0")
    assert show(desk)["status"]=="disabled"
    assert decide(desk)["mode"]=="normal"
    assert decide(desk,"这轮不要读我的历史记录。"+CHECK)["mode"]=="independent"
    with pytest.raises(PermissionError):
        change(desk,state,"recall")
