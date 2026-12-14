"""Single-conversation product behavior and consent, with synthetic messages only."""
from types import SimpleNamespace
import json

import pytest

from northstar_agent_memory import policy, product, session_check, sessions
from northstar_agent_memory.core.history import SQLiteHistoryStore
from northstar_agent_memory.forgetting import forget_source
from northstar_agent_memory.transcript import Message, Source

OPEN = "我的目标是让第一次来参观的人在两分钟内独自找到矿石标本。同一组十个人逐版测试。"
LAST = "矿石标本的字可以改大一点吗？"
ANS = "把文字放大后要看展牌下边缘是否截断。"


def thread(last=LAST,extra=()):
    turns=[OPEN,"A 版实测，十人里有三人在两分钟内自己找到矿石标本。",
           "B 版还是这十人，两分钟内有九人独立找到标本。",
           "C 版按相同办法实测，成功 7/10。","D 版相同条件实测，4/10 人找到了。", *extra,last]
    return [dict(id=f"m{i}-{speaker}",source_id="exhibit",speaker=speaker,text=text,turn_id=f"t{i}",
                 origin="typed" if speaker=="user" else "assistant_output",version=1)
            for i,t in enumerate(turns) for speaker,text in (("user",t),("assistant",ANS if i==len(turns)-1 else "记录了。"))]


@pytest.mark.parametrize("question",["换个话题，能帮我写一封请假信吗？","插个问题，酵母粉和泡打粉有什么不同？",
    "我想先把报销单填完，抬头怎么写？","我这次不要你整理交接材料了，可以直接把字体加大吗？",
    "能不能只说一下字体大小？","请不要换会话。字号还能调大吗？","换一个任务，帮我写个出差总结好吗？",
    "另一件事，能再改一下这封邮件吗？","Can we switch topics?"])
def test_latest_question_can_veto_earlier_regression(question):
    rows=thread(question)
    result=session_check.inspect(rows,[],rows[-1]["id"])
    assert not result["suggestion"] and result["state"]["timing"]=="suppressed"


def test_edited_question_unanswered_and_later_reply_not_assigned_to_an_earlier_turn():
    rows=thread()
    rows[-2].update(version=2,recorded_at="2026-11-01T00:00:00Z")
    rows[-1].update(recorded_at="2026-10-31T00:00:00Z")
    report=session_check.inspect(rows,[],rows[-1]["id"])
    assert report["state"]["answer_pending"] and not report["suggestion"]
    assert not session_check.inspect(thread(),[],"hidden-last-turn")["suggestion"]


def test_revised_answer_is_not_an_order_to_replan_the_rehearsal():
    rows=thread()
    bodies=["我想准备整场技术面试，想练架构、评估和故障处理。","请开始。",
            "我来回答评估。我会直接看新版延迟。","你的评估缺少对照组，无法排除流量影响。",
            "我修正评估方案，加入同时段的旧版作对照，分别算错误率和延迟。","可以再实测。"]
    for r,text in zip(rows,bodies):
        r["text"]=text
    state=session_check.inspect(rows[:6],[] ,rows[5]["id"])["state"]
    assert state["plan"]==["架构","评估","故障处理"]
    assert state["coverage"]["评估"]["level"]=="revised"


@pytest.fixture
def library(tmp_path,monkeypatch):
    root=tmp_path/"data"
    pid=policy.register(root,tmp_path)
    monkeypatch.setenv("NORTHSTAR_DIRECTION","1")
    monkeypatch.setenv("NORTHSTAR_TRAJECTORY","1")
    monkeypatch.setenv("NORTHSTAR_CURRENT_SOURCE","exhibit")
    monkeypatch.delenv("NORTHSTAR_PROGRESS",raising=False)
    # Exercise the envelope boundaries independently of OS key enrollment.
    monkeypatch.setattr(sessions,"vault",SimpleNamespace(enrolled=lambda r:True,protect=lambda r,x:x[::-1],
                                                        unprotect=lambda r,x:x[::-1],VaultError=ValueError))
    with SQLiteHistoryStore(root) as db:
        messages=[Message(row["id"],"exhibit",i,row["speaker"],row["text"],
                          f"2026-04-01T10:{i:02}:00Z",origin=row["origin"]) for i,row in enumerate(thread())]
        db.add_source_from_transcript(Source("exhibit",app="codex",title="展牌",messages=messages),scope=pid)
        db.add_source_from_transcript(Source("other",app="codex",messages=[
            Message("unrelated","other",0,"user","我决定用一条浅红色的胶带，因为容易找。",origin="typed")]),scope=pid)
    product.after_capture(root,pid)
    return root,pid,"reader","exhibit"


@pytest.mark.parametrize("change",["decline","unclear","elapsed","withdraw","narrow","muted","paused","close",
                                   "edit","task","lost","used","toggle","wrong"])
def test_offer_lifetime(library,monkeypatch,change):
    root,pid,reader,source=library
    step=sessions.review(*library)["suggestion"]
    assert step["kind"]=="handoff" and "exercise" not in step
    args=(*library,step["id"])
    if change in ("decline","unclear"):
        assert sessions.respond(*args,"先不要" if change=="decline" else "也许")["status"]=="stopped"
    elif change=="elapsed":
        monkeypatch.setattr(sessions.time,"time",lambda:step["expires"]+1)
    elif change=="withdraw":
        policy.set_control(root,pid,"read",False,session=reader)
        policy.set_control(root,pid,"read",True,session=reader)
    elif change=="narrow":
        policy.select_sources(root,pid,["other"],reader=reader)
        assert source not in str(sessions.sources(root,pid,reader))
        policy.select_sources(root,pid,None,reader=reader)
    elif change=="muted":
        policy.mute_host_turn(root,pid,reader,"thread","t")
        policy.finish_host_turn(root,pid,reader,"thread","t")
    elif change=="paused":
        policy.set_control(root,pid,"update",False)
    elif change=="close":
        sessions.cancel_offer(*args)
    elif change=="toggle":
        monkeypatch.setenv("NORTHSTAR_PROGRESS","0")
    elif change=="task":
        with SQLiteHistoryStore(root) as history:
            history.append_message(Message("new","exhibit",12,"user","插个问题，附近有邮局吗？",origin="typed"))
    elif change=="edit":
        row=next(r for r in product._records(root,[pid],{},pid,reader) if r["source_id"]=="other")
        product.tool_call(root,pid,"correct",dict(item_id=row["id"],action="replace",expected_version=1,
                          text="我决定用黄色标签。"),session=reader)
    elif change=="lost":
        forget_source(root,pid,source)
    else:
        if change=="wrong":
            assert sessions.respond(root,pid,"second",source,step["id"],"好")["status"]=="stopped"
        data=product.tool_call(root,pid,"session_progress",{},session=reader,thread_source=source)
        assert "浅红" not in str(data) and "exercise" not in json.dumps(data)
        packet=sessions.respond(*args,"好")["handoff"]
        assert all(x in packet["text"] for x in ("9/10","4/10",LAST,ANS,"不含作品记录"))
        assert all(r["source_id"]==source for r in packet["refs"])
    assert sessions.respond(*args,"好")["status"]=="stopped"


def test_interrupt_during_native_review_cannot_recreate_a_live_offer(library,monkeypatch):
    original=sessions._report
    def intervene(*args,**kwargs):
        result=original(*args,**kwargs)
        sessions.cancel(*library)
        return result
    monkeypatch.setattr(sessions,"_report",intervene)
    assert not sessions.native_check(*library,LAST)
    assert not sessions.native_reply(*library,"好")


def test_no_duplicate_native_notice_after_decline(library):
    first=sessions.native_check(*library,LAST)
    assert "9/10" in first["suggestion"]["reason"]
    assert not sessions.native_reply(*library,"先不要")
    assert not sessions.native_reply(*library,"好")
    assert not sessions.native_check(*library,LAST)
