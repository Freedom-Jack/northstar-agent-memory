"""One set of effective choices through the reader, agents, exports and maintenance."""
import json
from time import sleep

import pytest

from northstar_agent_memory import comparison, operations, policy, product
from northstar_agent_memory.connectors.exports import import_chat
from northstar_agent_memory.core.ids import utc_now
from northstar_agent_memory.forgetting import forget_source
from northstar_agent_memory.runtime_cli import remember


FIRST = "我决定给修伞摊的伞挂手写纸签，因为便宜，丢了也好补。"
OBS = "昨天雨一大，三把伞上的号码都洇掉了。"
NEXT = "修伞摊以后改挂刻号铝牌，手写纸签就不用了。"
ASK = "我之前决定怎么给修伞摊的伞做标记？现在怎么做？"


@pytest.fixture
def desk(tmp_path,monkeypatch):
    root = tmp_path/"data"
    monkeypatch.setenv("NORTHSTAR_COMPARE","1")
    monkeypatch.setenv("NORTHSTAR_DISCOVERY","1")
    return root, policy.register(root,tmp_path)


def call(desk,name,reader="fresh",**args):
    return product.tool_call(*desk,name,args,session=reader)


def surfaces(desk,query=ASK,reader="fresh"):
    entries = {"handoff":call(desk,"handoff",reader)}
    for mode in ("pull","resume","push"):
        entries[mode] = call(desk,"recall",reader,query=query,mode=mode)
    entries["compare"] = call(desk,"compare",reader,query=query)
    entries["context"] = call(desk,"recall",reader,query="项目上下文包 "+query)
    entries["evidence"] = comparison.evidence_pool(*desk,{},reader)
    return entries


def pair(desk):
    prior = remember(*desk,FIRST,"first")["source_id"]
    before = utc_now()
    sleep(.012)
    new = remember(*desk,OBS+NEXT,"second")["source_id"]
    return prior,new,before


def test_all_surfaces_corrections_reindex_and_explicit_history(desk):
    prior,new,before = pair(desk)
    delivered = surfaces(desk)
    assert FIRST not in str(delivered)
    current, = delivered["handoff"]["state"]["decision"]
    assert current["validity"]=="current" and current["use"]=="evidence_only"
    assert current["text"]==NEXT and current["context_evidence"]["text"]==OBS
    for mode in ("pull","push","resume"):
        rows = delivered[mode]["items"]
        assert rows[0]["text"]==NEXT
        assert sum("刻号铝牌" in row["text"] for row in rows)==1
    compare = delivered["compare"]
    assert compare["status"]=="source_only" and not compare["comparison"]
    assert compare["hints"][0]["predecessor_evidence"]==current["predecessor_evidence"]
    previous = call(desk,"recall",query=ASK,mode="resume",as_of=before)
    assert previous["items"][0]["text"]==FIRST
    assert previous["items"][0]["validity"]==previous["validity"]=="historical"
    assert previous["items"][0]["as_of"]==previous["as_of"]==before
    assert "current" not in str(call(desk,"handoff",as_of=before))
    history = [r for topic in call(desk,"overview")["topics"] for r in topic["changes"]]
    assert history and all(r["status"]!="active" and r["validity"]=="historical" for r in history)
    ref, = current["predecessor_evidence"]
    for source,text in [(ref,FIRST),(current,OBS+NEXT)]:
        raw = call(desk,"source",source_id=source["source_id"],message_id=source["message_id"])
        assert raw["messages"][0]["text"]==text and raw["validity"]=="original"
    copper = "我决定给修伞摊的伞改挂铜牌。"
    call(desk,"correct",item_id=current["id"],expected_version=1,action="replace",text=copper)
    assert "notebook.db" in operations.rebuild(desk[0])["verified"]
    assert product.after_capture(*desk)["processed"]==0
    after = surfaces(desk,reader="reopened")
    assert copper in str(after["handoff"]) and FIRST not in str(after) and NEXT not in str(after)
    assert "context_evidence" not in after["handoff"]["state"]["decision"][0]
    call(desk,"correct",item_id=current["id"],expected_version=2,action="undo")
    assert NEXT in str(call(desk,"handoff")) and FIRST not in str(surfaces(desk))
    call(desk,"correct",item_id=current["id"],expected_version=3,action="retract")
    assert NEXT not in str(surfaces(desk)) and FIRST not in str(call(desk,"handoff"))
    assert call(desk,"source",source_id=new)["messages"][0]["text"]==OBS+NEXT


def test_restricted_reader_cannot_widen_to_retirement_or_predecessor(desk,tmp_path):
    prior,new,_ = pair(desk)
    root,pid = desk
    peer = tmp_path/"parallel"
    peer.mkdir()
    other = (root,policy.register(root,peer))
    policy.grant(*other,pid)
    policy.select_sources(*other,[new],reader="guest")
    packet = call(other,"recall","guest",query=ASK,scopes=[pid])
    assert NEXT in str(packet) and prior not in str(packet) and FIRST not in str(packet)
    policy.select_sources(*desk,[prior],reader="guest")
    assert not call(other,"recall","guest",query=ASK,scopes=[pid])["items"]
    assert not call(desk,"handoff","guest")["state"]
    assert not call(desk,"overview","guest")["topics"]
    assert new not in str(surfaces(desk,reader="guest"))
    assert FIRST not in str(surfaces(desk,reader="guest"))
    with pytest.raises(PermissionError):
        call(desk,"source","guest",source_id=new)
    assert NEXT in str(call(desk,"handoff"))
    policy.grant(*other,pid,False)
    with pytest.raises(PermissionError):
        call(other,"recall",query=ASK,scopes=[pid])
    policy.select_sources(*desk,None,reader="guest")
    assert NEXT in str(call(desk,"handoff","guest"))


@pytest.mark.parametrize("remove",["earlier","later"])
def test_forget_then_maintenance_and_rebuild(desk,remove):
    prior,new,_ = pair(desk)
    target = new if remove=="later" else prior
    forget_source(*desk,target)
    product.after_capture(*desk)
    operations.rebuild(desk[0])
    current = surfaces(desk)
    assert FIRST not in str(current) and target not in str(current)
    if remove=="later":
        assert NEXT not in str(current) and not current["handoff"]["state"]
    else:
        assert NEXT in str(current["handoff"])
    with pytest.raises(PermissionError):
        call(desk,"source",source_id=target)


def test_unadopted_and_reported_speech_is_not_a_choice(desk,tmp_path):
    suggestion = "我建议仓库门牌改用红色。"
    quote = "值班员说我决定仓库门牌改用红色。"
    path = tmp_path/"chosen.json"
    path.write_text(json.dumps(dict(uuid="chosen",name="门牌",chat_messages=[
        dict(sender=who,text=text,uuid=str(i),created_at=f"2026-04-10T00:0{i}:00Z")
        for i,(who,text) in enumerate([("human","我决定仓库门牌用蓝色，因为醒目。"),
                                       ("assistant",suggestion),("human",quote)])])),encoding="utf8")
    imported = import_chat(*desk,"claude-chat",path,conversation_id="chosen")
    assert imported["maintenance"]["processed"]==3
    for _ in range(2):
        out = surfaces(desk,"仓库门牌现在怎么选？")
        assert "蓝色" in str(out["handoff"]) and "红色" not in str(out)
        assert "红色" not in str(call(desk,"recall",query="仓库门牌工作交接材料"))
        assistant = call(desk,"recall",query="助手建议过哪种仓库门牌？",include_assistant=True)
        assert any(r["attribution"]=="not_adopted" and r["text"]==suggestion and
                   r["validity"]=="unconfirmed" for r in assistant["items"])
        operations.rebuild(desk[0])


def test_opt_out_is_request_scoped_and_historical_read_is_read_only(desk):
    pair(desk)
    for q in ("不用记忆，"+ASK,"别参考以前。"+ASK,"这次从零重新想别沿用旧安排。"+ASK,
              "Start from scratch without using previous chats."):
        for name in ("compare","recall","handoff"):
            assert call(desk,name,query=q)=={"items":[],"status":"read_off"}
    assert NEXT in str(call(desk,"recall",query=ASK))
    policy.set_control(*desk,"read",False,session="fresh")
    for name in ("source","handoff","compare","overview","recall"):
        assert call(desk,name,query=ASK)["status"]=="read_off"
    assert NEXT in str(call(desk,"handoff","other"))
    policy.set_control(*desk,"read",True,session="fresh")
    row, = call(desk,"handoff")["state"]["decision"]
    with pytest.raises(ValueError):
        call(desk,"correct",item_id=row["id"],action="retract",as_of=utc_now())


def test_partial_replacement_orders_each_condition_both_ways(desk):
    weekday = "天文台开放夜，我决定平日留出两张机动票，因为志愿者常带新人来。"
    weekend = "天文台开放夜，我决定周末留出两张机动票，因为现场经常有人临时缺席。"
    later = "天文台周末那两张机动票不留了，排队的人直接进，平日照旧。"
    remember(*desk,weekday+weekend,"opening")
    remember(*desk,"实测周末连续三晚有人排队，场内却一直空着两把椅子。"+later,"change")
    for condition,expected in (("平日",weekday),("周末",later)):
        query = f"天文台开放夜{condition}机动票现在怎么办？为什么变了？"
        for mode in ("pull","push","resume"):
            packet = call(desk,"recall",query=query,mode=mode)
            assert packet["items"][0]["text"]==expected, (condition,mode,packet)
            assert weekend not in str(packet)
        result = call(desk,"compare",query=query)
        assert weekend not in str(result)
        if condition=="平日":
            assert result.get("basis")!="decision_history"


def test_pause_does_not_make_an_outdated_decision_current(desk):
    prior = remember(*desk,FIRST,"first")["source_id"]
    policy.set_control(*desk,"update",False)
    assert FIRST in str(call(desk,"handoff"))
    assert remember(*desk,NEXT,"second")["maintenance"]=={"status":"paused"}
    for name in ("handoff","recall","overview","compare"):
        result = call(desk,name,query=ASK)
        assert result["status"]=="maintenance_pending" and FIRST not in str(result)
    assert not comparison.evidence_pool(*desk,{},"fresh")
    assert call(desk,"handoff",as_of="2099-01-01")["status"]=="maintenance_pending"
    assert call(desk,"source",source_id=prior)["messages"][0]["text"]==FIRST
    policy.set_control(*desk,"update",True)
    product.after_capture(*desk)
    assert NEXT in str(call(desk,"handoff"))
    assert FIRST not in str(surfaces(desk))


def test_explicit_reinstatement_is_not_reported_as_a_second_withdrawal(desk):
    first = "I decided to glaze the bowl."
    for n,text in enumerate((first,"I withdraw my decision to glaze the bowl.",
                             "I reinstate my decision to glaze the bowl.")):
        remember(*desk,text,str(n))
    state = call(desk,"handoff")["state"]
    assert [r["text"] for r in state["decision"]]==[first]
    assert state["decision_change"][0]["validity"]=="reinstatement"
    assert state["decision_change"][0]["use"]=="evidence_only"
