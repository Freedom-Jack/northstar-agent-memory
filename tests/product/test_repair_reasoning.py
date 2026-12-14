"""Consent, authorization and interleavings. No vendor programs, profile or real plan."""
from types import SimpleNamespace
from unittest.mock import Mock
import pytest

from northstar_agent_memory import analogy, comparison, policy, product, reasoning, sessions
from northstar_agent_memory.core.history import SQLiteHistoryStore
from northstar_agent_memory.models.harness_codex import CodexExec
from northstar_agent_memory.models.port import ModelError, Usage
from northstar_agent_memory.transcript import Message, Source

GOAL="我的目标是讲明白候鸟迁徙的原因和路线。"
TASK="两只候鸟在秋季从不同纬度起飞。请分别说出可能的终点，以及判断所需的额外观测。"
PROPOSAL=dict(events=[dict(n=1,kind="goal",topic="",quote=GOAL)],plan=["原因","路线"],current="原因",
              decision="ask",target="路线",action="先试着解释路线吗？",exercise=TASK)


@pytest.fixture
def case(tmp_path,monkeypatch):
    root=tmp_path/"data"
    p=policy.register(root,tmp_path)
    for flag in ("NORTHSTAR_REASONING","NORTHSTAR_COMPARE","NORTHSTAR_DIRECTION"):
        monkeypatch.setenv(flag,"1")
    with SQLiteHistoryStore(root) as db:
        for i,body in enumerate((GOAL,"我决定每周记录候鸟的位置，因为想了解它们的迁徙路线。",
                                 "我认为要到不同的湿地观察，因为一处的天气会变化。")):
            sid=f"s{i}"
            at=f"2026-07-1{i}T00:00:00Z"
            msg=Message(f"m{i}",sid,0,"user",body,at,origin="typed")
            db.add_source_from_transcript(Source(sid,started_at=at,messages=[msg]),scope=p)
    product.after_capture(root,p)
    return root,p


@pytest.fixture
def opted(case,monkeypatch):
    # Unit-level substitution confined to the envelope. evaluate.py and trial.py
    # separately exercise the actual vault including DPAPI across reader actions.
    seal=SimpleNamespace(enrolled=lambda root: True,protect=lambda root,b:b[::-1],
                         unprotect=lambda root,b:b[::-1],VaultError=ValueError)
    monkeypatch.setattr(reasoning,"vault",seal)
    monkeypatch.setattr(sessions,"vault",seal)
    reasoning.configure(*case,"openai")
    return case


def ask(case,**kwargs):
    return sessions.review(*case,"r","s0",**kwargs)["suggestion"]


def reply(case,offer,text="好"):
    return sessions.respond(*case,"r","s0",offer["id"],text)["status"]


def compare(case,**kwargs):
    return product.tool_call(*case,"compare",dict(query="候鸟的路线要观察多久？",**kwargs),session="r")


def test_off_by_default_and_unenrolled(case,monkeypatch):
    monkeypatch.setattr(CodexExec,"complete",Mock(side_effect=AssertionError))
    with pytest.raises(PermissionError):
        reasoning.configure(*case,"openai")
    assert ask(case) is None
    result=compare(case)
    assert result["status"]=="source_only" and result["hints"] and not result["comparison"]


def test_budget_and_model_absence_never_trigger_second_call(opted,monkeypatch):
    mock=Mock(side_effect=ModelError("unavailable"))
    monkeypatch.setattr(CodexExec,"complete",mock)
    with policy.settings(opted[0]) as db:
        db.execute("INSERT INTO preferences VALUES(?,'daily_calls','1')",(opted[1],))
    assert compare(opted)["status"]=="source_only"
    assert ask(opted) is None
    assert mock.call_count==1


def test_no_implicit_transfer_of_other_scope_history_or_native_turn(opted,tmp_path,monkeypatch):
    other=tmp_path/"other"
    other.mkdir()
    p=policy.register(opted[0],other)
    policy.grant(*opted,p)
    monkeypatch.setattr(CodexExec,"complete",Mock(side_effect=AssertionError))
    assert compare(opted,scopes=[opted[1],p])["status"]=="source_only"
    assert compare(opted,as_of="2099-01-01T00:00:00Z")["status"]=="source_only"
    assert ask(opted,requested=False) is ask(opted,deduplicate=True) is None
    policy.select_sources(*opted,["s1"],reader="r")
    with pytest.raises(PermissionError):
        ask(opted)
    assert not compare(opted)["items"]


@pytest.mark.parametrize("when",["before","after"])
def test_selection_aba_before_dispatch_and_after_model(opted,monkeypatch,when):
    def respond(port,request):
        assert request.purpose=="northstar.review.compare"
        assert port.config["harness"]["require_plan_login"]
        policy.select_sources(*opted,["s1"],reader="r")
        policy.select_sources(*opted,None,reader="r")
        if when=="before":
            port._run([], "")
            pytest.fail("reached dispatch")
        return SimpleNamespace(parsed={},usage=Usage())
    monkeypatch.setattr(CodexExec,"complete",respond)
    with pytest.raises(PermissionError):
        compare(opted)


def test_no_fabricated_or_ambiguous_link(opted):
    rows=comparison.evidence_pool(*opted,{},"r")
    body=dict(show=True,rank=[1,2],quotes=[r["text"] for r in rows[:2]],
              detail="两种不同观察",boundary="尚缺长期证据",application="可先比较两处记录")
    assert analogy.resolve(rows,None,body)["comparison"]["status"]=="hypothesis"
    for override in (dict(rank=[1,1]),dict(rank=[True,2]),dict(rank=[1,4]),
                     dict(quotes=["虚构的引文","另一条虚构的引文"]),dict(application="https://example.org/")):
        assert not analogy.resolve(rows,None,{**body,**override})["items"]
    hint=analogy.related_hint(rows,body)
    assert not hint["comparison"] and hint["hints"]==rows[:1]
    assert "hints" not in analogy.related_hint(rows,{**body,"rank":[3,3]})


@pytest.mark.parametrize("change",["revoke","edit","cancel","supersede","expire","ambiguous","switch","plan"])
def test_old_acceptance_never_runs(opted,monkeypatch,change):
    monkeypatch.setattr(reasoning,"interpret",Mock(return_value=PROPOSAL))
    first=ask(opted)
    assert "exercise" not in first and TASK not in first["id"]
    if change=="edit":
        item=next(c for c in comparison.evidence_pool(*opted,{},"r") if c["source_id"]=="s0")
        product.tool_call(*opted,"correct",{"item_id":item["id"],"expected_version":1,"action":"retract"})
    elif change=="cancel":
        sessions.cancel(*opted,"r","s0")
    elif change=="supersede":
        second=ask(opted,practice=True)
        assert reply(opted,second,"不")=="stopped"
    elif change=="expire":
        monkeypatch.setattr(sessions,"TTL",0)
    elif change=="ambiguous":
        assert reply(opted,first,"好，不过我改练别的。")=="stopped"
    elif change=="switch":
        monkeypatch.delenv("NORTHSTAR_REASONING")
    elif change=="plan":
        reasoning.configure(*opted,"off")
        reasoning.configure(*opted,"openai")
    else:
        policy.set_control(*opted,"read",False)
        policy.set_control(*opted,"read",True)
    assert reply(opted,first)=="stopped"


def test_late_answer_cannot_replace_a_newer_refusal(opted,monkeypatch):
    def concurrent(*args):
        monkeypatch.setattr(reasoning,"interpret",Mock(return_value=PROPOSAL))
        assert reply(opted,ask(opted),"暂时不要")=="stopped"
        return PROPOSAL
    monkeypatch.setattr(reasoning,"interpret",concurrent)
    with pytest.raises(PermissionError):
        ask(opted)


@pytest.mark.parametrize("stage",["protect","unprotect","cancel"])
def test_revocation_during_sealing_or_opening(opted,monkeypatch,stage):
    def intervene(root,b):
        if stage=="cancel":
            sessions.cancel(*opted,"r","s0")
        else:
            policy.set_control(*opted,"read",False)
        return b[::-1]
    monkeypatch.setattr(reasoning,"interpret",Mock(return_value=PROPOSAL))
    monkeypatch.setattr(sessions.vault,"unprotect" if stage=="unprotect" else "protect",intervene)
    if stage=="unprotect":
        assert reply(opted,ask(opted))=="stopped"
    else:
        with pytest.raises(PermissionError):
            ask(opted)
