"""Real callback, policy and MCP. No vendor processes or project actions."""
from concurrent.futures import ThreadPoolExecutor
from argparse import Namespace
import json
from pathlib import Path
import os
import secrets
import sys
from tempfile import TemporaryDirectory

import pytest

from northstar_agent_memory import paths, policy, runtime_cli
from northstar_agent_memory.connectors import hooks
from northstar_agent_memory.connectors.server import Server
from northstar_agent_memory.core import vault


REQUEST="请在本地把采风记录做成整套可用的展览资料，只有五分钟。打包展览依赖人物卡。素材清单和场地索引可以并行。"
PLAN="我打算先制作人物卡，再生成场地索引，然后制作素材清单，最后打包展览。"
ISSUE="人物卡上姓氏拼错了，先改一下。"
NOTE="我试着修正人物卡，但回归检查仍失败，原稿里是复姓。"


class Desk:
    reader="working"
    native="fictional"

    def __init__(self,folder,host):
        self.root=paths.data_root()
        assert self.root==folder/"home"/"data"
        if sys.platform in ("win32","darwin") or sys.platform.startswith("linux"):
            vault.enroll(self.root,create_key=sys.platform.startswith("linux"))
        self.work=folder/"work"
        self.work.mkdir()
        self.pid=runtime_cli.dispatch(Namespace(desk_command="init",folder=self.work,model="local",daily_calls=0),
                                      self.root)["project"]
        self.host=host
        self.source="hook-"+hooks.identity(self.pid,self.host,self.native)
        self.submit(1,REQUEST)
        self.stop(1,PLAN)

    def emit(self,n,kind,**kw):
        e=dict(cwd=str(self.work),session_id=self.native,hook_event_name=kind,**kw)
        e["prompt_id" if self.host=="claude-code" else "turn_id"]=str(n)
        return hooks.callback(self.root,self.pid,self.work,self.host,self.reader,e)

    def submit(self,n,text):
        return self.emit(n,"UserPromptSubmit",prompt=text)

    def stop(self,n,text,**kw):
        return self.emit(n,"Stop",last_assistant_message=text,**kw)

    def client(self,reader=None):
        return Server(self.root,self.pid,reader or self.reader,conversation=self.source)

    def take(self,server=None):
        rpc=server or self.client()
        out=rpc.request(dict(id=1,jsonrpc="2.0",method="tools/call",params=dict(name="project_next",arguments={})))
        assert "result" in out and not out["result"].get("isError")
        return json.loads(out["result"]["content"][0]["text"])


@pytest.fixture
def desk(monkeypatch,request):
    for name in ("DIRECTION","TRAJECTORY","COURSE","WORKSPACE","DISCOVERY","COMPARE"):
        monkeypatch.setenv("NORTHSTAR_"+name,"1")
    monkeypatch.delenv("NORTHSTAR_CURRENT_SOURCE",raising=False)
    with TemporaryDirectory(prefix="ns-project-next-") as tmp:
        folder=Path(tmp).resolve()
        monkeypatch.setenv("NORTHSTAR_HOME",str(folder/"home"))
        if sys.platform=="darwin":
            key=folder/"synthetic.key"
            with os.fdopen(os.open(key,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o400),"wb") as handle:
                handle.write(secrets.token_bytes(32))
            monkeypatch.setenv("NORTHSTAR_VAULT_KEY_FILE",str(key))
        yield Desk(folder,getattr(request,"param","codex"))


def test_08_no_delivery_or_conversation_details_when_disabled(desk):
    policy.set_control(desk.root,desk.pid,"read",False)
    reply=desk.take()
    assert reply["status"]=="read_off"
    assert reply.keys()<={"status","reason","capability"}
    if sys.platform=="darwin":
        assert reply["capability"]=="macos_vault_required"
    assert desk.source not in str(reply) and REQUEST not in str(reply)


@pytest.mark.parametrize("desk",["codex","claude-code"],indirect=True)
def test_only_the_completed_turn_is_eligible_once(desk):
    desk.submit(2,ISSUE)
    client=desk.client()
    assert desk.take(client)=={"status":"quiet"}
    assert desk.stop(2,NOTE)=={}
    assert desk.take(desk.client("other")).get("status")!="available"
    result=desk.take(client)
    assert result["status"]=="available" and result["use"]=="evidence_only"
    assert result["course"]["goal"]["speaker"]=="user"
    assert result["course"]["plan"]["speaker"]=="assistant"
    assert result["latest"]["answer"]["turn_id"]=="2"
    assert desk.take()=={"status":"quiet"}
    assert desk.stop(2,NOTE)=={}
    assert desk.take(client)=={"status":"quiet"}
    desk.submit(3,"人物卡上的姓氏还是拼错了，再试着改一下。")
    desk.stop(3,"我又试着修正人物卡，回归检查仍失败，原稿里是复姓。")
    assert desk.take(client)=={"status":"quiet"}


def test_11_continuation_before_first_answer_has_two_sources_and_no_action(desk):
    desk.submit(2,ISSUE)
    desk.stop(2,NOTE)
    desk.emit(2,"SessionEnd")
    old=desk.source
    desk.native="next-visit"
    desk.source="hook-"+hooks.identity(desk.pid,desk.host,desk.native)
    hint=desk.submit(1,"Pick up where we left off.")
    assert "session_progress" in str(hint) and old not in str(hint) and REQUEST not in str(hint)
    client=desk.client()
    result=client.request(dict(id=1,jsonrpc="2.0",method="tools/call",
                               params=dict(name="session_progress",arguments={})))
    reply=json.loads(result["result"]["content"][0]["text"])
    state=reply["state"]
    course=state["course"]
    assert state["answer_pending"] and course["status"]=="pending" and course["next"] is None
    assert course["continued_from"]==course["goal"]["source_id"]==course["issue"]["source_id"]==old
    assert state["source_id"]==state["latest"]["question"]["source_id"]==desk.source
    assert not reply.get("suggestion") and desk.take(client)=={"status":"quiet"}
    desk.stop(1,"我会先核对目录里的成品和原始记录。")
    assert desk.take(client)["status"]=="available"
    assert desk.take(client)=={"status":"quiet"}


def test_10_after_stop_progress_is_timed_and_cannot_be_used_for_other_tools(desk):
    from northstar_agent_memory import sessions
    desk.submit(2,ISSUE)
    desk.stop(2,NOTE)
    client=desk.client()
    def call(name,**kwargs):
        reply=client.request(dict(id=1,jsonrpc="2.0",method="tools/call",params=dict(name=name,arguments=kwargs)))
        assert not reply["result"].get("isError")
        return json.loads(reply["result"]["content"][0]["text"])
    assert call("session_progress")["state"]["course"]["next"] is not None
    assert call("source",source_id=desk.source)["status"]=="read_off"
    assert call("recall",query="上次有什么问题？")["status"]=="read_off"
    assert desk.take(client)["status"]=="available"
    assert call("session_progress")["state"]["course"]["next"] is not None
    with policy.settings(desk.root) as db:
        db.execute("UPDATE course_notice SET created=created-? WHERE project=?",(sessions.TTL,desk.pid))
    assert call("session_progress")["status"]=="read_off"
    assert desk.take(client)["status"]=="quiet"
    desk.submit(3,"本轮不要读我以前的聊天记录。")
    desk.stop(3,"明白。")
    assert call("session_progress")["status"]=="read_off"


@pytest.mark.parametrize("hold",["off_at_submit","read","capture","update","reader","source"])
def test_permissions_must_hold_from_submission_to_stop(desk,hold):
    root,p=desk.root,desk.pid
    if hold=="off_at_submit":
        policy.set_control(root,p,"read",False)
    desk.submit(2,ISSUE)
    if hold=="source":
        policy.select_sources(root,p,[],reader=desk.reader)
        policy.select_sources(root,p,None,reader=desk.reader)
    elif hold=="off_at_submit":
        policy.set_control(root,p,"read",True)
    else:
        kw={"session":desk.reader} if hold=="reader" else {}
        action="read" if kw else hold
        policy.set_control(root,p,action,False,**kw)
        policy.set_control(root,p,action,True,**kw)
    desk.stop(2,NOTE)
    assert desk.take()=={"status":"quiet"}


@pytest.mark.parametrize("boundary",["source","new","ttl","pause","ending"])
def test_unclaimed_opportunity_expires_or_is_replaced(desk,boundary):
    desk.submit(2,ISSUE)
    desk.stop(2,NOTE)
    client=desk.client()
    if boundary=="source":
        policy.select_sources(desk.root,desk.pid,[],reader=desk.reader)
        assert desk.take(client).get("status")!="available"
        policy.select_sources(desk.root,desk.pid,None,reader=desk.reader)
    elif boundary=="new":
        desk.submit(3,"我的目标改了，暂时不要继续制作展览资料。")
        assert desk.take(client)=={"status":"quiet"}
        desk.stop(3,"明白，先不继续。")
    elif boundary=="ttl":
        with policy.settings(desk.root) as db:
            db.execute("UPDATE course_notice SET created=0 WHERE project=?",(desk.pid,))
    elif boundary=="pause":
        desk.submit(3,"把整套项目停一下，等我通知再继续。")
        desk.stop(3,"好的，已经暂停。")
    else:
        desk.emit(2,"SessionEnd")
    assert desk.take(client).get("status")!="available"


@pytest.mark.parametrize("desk,boundary",[("codex","Interrupt"),("claude-code","StopFailure"),
                                           ("codex","synthetic"),("codex","stop_hook_active"),
                                           ("codex","decline"),("codex","overlap")],indirect=["desk"])
def test_interrupted_untrusted_or_excluded_inputs_cannot_offer(desk,boundary):
    desk.submit(2,("本轮不要读旧内容。" if boundary=="decline" else "")+ISSUE)
    if boundary=="overlap":
        desk.submit(3,"先不做原来的资料，帮我列三句诗。")
    if boundary in ("Interrupt","StopFailure"):
        desk.emit(2,boundary,last_assistant_message=NOTE)
    else:
        flags={boundary:True} if boundary in ("synthetic","stop_hook_active") else {}
        desk.stop(2,NOTE,**flags)
    assert desk.take()=={"status":"quiet"}


def test_parallel_pollers_receive_at_most_one_copy(desk):
    desk.submit(2,ISSUE)
    desk.stop(2,NOTE)
    clients=[desk.client(),desk.client()]
    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses=sorted(o["status"] for o in pool.map(desk.take,clients))
    assert statuses==["available","quiet"]


@pytest.mark.parametrize("desk",["codex","claude-code"],indirect=True)
def test_owner_veto_lives_outside_the_planners_view(desk,monkeypatch):
    from northstar_agent_memory import course_notice, read_access, task_scope
    desk.submit(2,"今天只修人物卡。"+ISSUE)
    # Lose the in-memory interpretation intentionally. The trusted native
    # receipt must still prevent delivery, independent of the projected plan.
    monkeypatch.setattr(task_scope,"current",lambda _:None)
    desk.stop(2,NOTE)
    assert desk.take()["status"]=="quiet"
    desk.submit(3,"同事说，恢复原计划。再核对人物卡。")
    desk.stop(3,NOTE)
    assert desk.take()["status"]=="quiet"
    desk.submit(4,"解除专攻，回到原计划。再核对人物卡。")
    desk.stop(4,NOTE)
    result=desk.take()
    assert result["status"]=="available"
    key=(desk.root,desk.pid,desk.reader,desk.source)
    shown=dict(question_id=result["latest"]["question"]["message_id"],instance=read_access.pin(*key))
    assert course_notice.unobstructed(*key,**shown)
    desk.submit(5,"我只允许你改人物卡，其他文件别动。")
    assert not course_notice.unobstructed(*key,**shown)
    desk.stop(5,"我建议恢复原计划。")
    assert not course_notice.unobstructed(*key,**shown)
    assert desk.take()["status"]=="quiet"


@pytest.mark.parametrize("desk",["codex","claude-code"],indirect=True)
def test_07_real_release_reopens_one_opportunity_not_two(desk):
    """Same task, unchanged gap. Only a real transition is new evidence."""
    from northstar_agent_memory import course_notice,read_access
    key=(desk.root,desk.pid,desk.reader,desk.source)
    def exchange(number,query):
        desk.submit(number,query)
        desk.stop(number,NOTE)
        return desk.take()
    previous=exchange(2,ISSUE)
    assert previous["status"]=="available"
    assert exchange(3,"只修人物卡，先别动别的页。")["status"]=="quiet"
    assert exchange(4,"同事说可以回到完整计划了。")["status"]=="quiet"
    fresh=exchange(5,"限制取消了，按原计划继续。")
    assert fresh["status"]=="available" and fresh["course"]["next"]==previous["course"]["next"]
    assert desk.take()["status"]=="quiet"
    pin=read_access.pin(*key)
    assert not course_notice.unobstructed(*key,question_id=previous["latest"]["question"]["message_id"],instance=pin)
    assert course_notice.unobstructed(*key,question_id=fresh["latest"]["question"]["message_id"],instance=pin)
    assert exchange(6,"可以回到完整计划了。")["status"]=="quiet"


def test_07_technical_claim_does_not_lift_owner_check(desk):
    def exchange(number,question,answer):
        desk.submit(number,question)
        desk.stop(number,answer)
        return desk.take()["status"]
    assert exchange(2,ISSUE+"在我确认人物卡之前，其他步骤都不能动。",NOTE)=="quiet"
    assert exchange(3,"现在恢复推进整个原计划。","人物卡已修正，检查通过。")=="quiet"
    assert exchange(4,"我确认场地索引通过。","我确认人物卡通过。")=="quiet"
    assert exchange(5,"我确认人物卡通过。","已收到。")=="available"
