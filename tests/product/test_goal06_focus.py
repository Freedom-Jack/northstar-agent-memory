"""Use the existing explicit read and permission boundaries for a selected follow-up."""
import pytest

from northstar_agent_memory import policy,product,workspace
from northstar_agent_memory.runtime_cli import remember


@pytest.fixture
def desk(tmp_path,monkeypatch):
    monkeypatch.setenv("NORTHSTAR_WORKSPACE","1")
    monkeypatch.setenv("NORTHSTAR_TRACE","1")
    root=tmp_path/"library"
    return root,policy.register(root,tmp_path)


def store(desk,text):
    return remember(*desk,text,"writer",title="晚记")["source_id"]


def read(desk,q,**args):
    return product.tool_call(*desk,"workspace",dict(query=q,**args),session="reader")


def test_short_question_scope_and_permission_recheck(desk):
    a=store(desk,"山雀领料单，我希望新手能够独自选对木材。")
    b=store(desk,"山雀领料单改用纸签，因为胶水容易沾手。")
    c=store(desk,"海雀打卡表，我希望学员能准时签到。")
    first=read(desk,"山雀领料单是否符合一开始的构想？")
    focus=first["trace"]["selected"]
    assert focus
    why=read(desk,"那为什么？",trace_goal=focus,trace_focus=True)
    assert why["trace"]["focus"]["kind"]=="reason" and why["trace"]["focus"]["evidence"]
    assert "胶水" in str(why) and c not in str(why)
    switched=read(desk,"海雀打卡表是否符合一开始的构想？",trace_goal=focus,trace_focus=True)
    assert c in str(switched) and a not in str(switched)
    policy.select_sources(*desk,[a,c],reader="reader")
    narrowed=read(desk,"再看看原话？",trace_goal=focus,trace_focus=True)
    assert b not in str(narrowed) and "胶水" not in str(narrowed)
    policy.select_sources(*desk,[c],reader="reader")
    removed=read(desk,"为什么？",trace_goal=focus,trace_focus=True)
    assert removed["status"]=="no_match" and not removed["trace"]["selected"]
    assert a not in str(removed) and c not in str(removed) and "海雀" not in str(removed)
    policy.select_sources(*desk,None,reader="reader")
    assert "胶水" in str(read(desk,"为什么？",trace_goal=focus,trace_focus=True))


def test_no_focus_implicit_reuse_or_invalid_type(desk):
    store(desk,"海星拾音，我希望学员能自己说清评审意见。")
    first=read(desk,"海星拾音是否符合一开始的构想？")
    assert first["trace"]["selected"]
    assert "trace" not in read(desk,"为什么？")
    with pytest.raises(ValueError):
        read(desk,"为什么？",trace_goal=[first["trace"]["selected"]])
    assert "trace" not in read(desk,"另外问一个门锁的问题。",trace_goal=first["trace"]["selected"],
                               trace_focus=True)
