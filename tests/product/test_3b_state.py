"""Exercises through actual maintenance, source selection, delivery and transport."""
import json
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from time import sleep

import pytest

from northstar_agent_memory import comparison, policy, product
from northstar_agent_memory.core.history import SQLiteHistoryStore
from northstar_agent_memory.core.ids import utc_now
from northstar_agent_memory.transcript import Message, Source
from northstar_agent_memory.forgetting import forget_source
from northstar_agent_memory.connectors.server import Server

OLD = "我决定展台采用圆桌，因为方便搬运。"
LATER = "展台采用圆桌的决定我撤销了。"


@pytest.fixture
def desk(tmp_path, monkeypatch):
    for flag in ("DISCOVERY","COMPARE","TRAJECTORY","DIRECTION"):
        monkeypatch.setenv("NORTHSTAR_"+flag,"1")
    root = tmp_path/"data"
    work = tmp_path/"demo"
    work.mkdir()
    return root, policy.register(root,work)


def put(desk, sid, *lines, day=1):
    root,p = desk
    stamp = f"2026-04-{day:02}T03:40:00Z"
    msgs = []
    for i,line in enumerate(lines):
        speaker, text = ("user",line) if isinstance(line,str) else line
        msgs.append(Message(f"{sid}-{i}",sid,i,speaker,text,stamp,
                            origin="typed" if speaker=="user" else "assistant_output"))
    with SQLiteHistoryStore(root) as store:
        store.add_source_from_transcript(Source(sid,title="相同主题",app="codex",
            started_at=stamp,messages=msgs),scope=p)
    batch = product.after_capture(*desk)
    assert batch["processed"]==len(lines) and not batch["calls"] and not batch["errors"]


def call(desk,name,reader="r",**kw):
    return product.tool_call(*desk,name,kw,session=reader)


def current(desk):
    return call(desk,"handoff")["state"].get("decision",[])


def test_multi_step_undo_walks_branch_and_stale_writer_fails(desk):
    put(desk,"base",OLD)
    item, = current(desk)
    def change(version,action,text=""):
        return call(desk,"correct",expected_version=version,item_id=item["id"],action=action,text=text)
    change(1,"replace","第一次修改")
    change(2,"retopic","展台/策划")
    change(3,"retract")
    for n,text,topic in [(4,"第一次修改","展台/策划"),(5,"第一次修改","相同主题"),(6,OLD,"相同主题")]:
        change(n,"undo")
        active, = current(desk)
        assert (active["text"],active["topic"],active["version"])==(text,topic,n+1)
    with pytest.raises(ValueError, match="no change"):
        change(7,"undo")
    sync = Barrier(2)
    def attempt(text):
        sync.wait(10)
        try:
            return change(7,"replace",text)["item"]["version"]
        except ValueError as exc:
            assert "version" in str(exc)
    with ThreadPoolExecutor(max_workers=2) as ex:
        assert set(ex.map(attempt,["分支甲","分支乙"]))=={8,None}
    change(8,"undo")
    assert current(desk)[0]["text"]==OLD


def test_retraction_cross_source_authority_undo_and_history(desk, tmp_path):
    root,p = desk
    put(desk,"base",OLD)
    other = tmp_path/"other"/"demo"
    other.mkdir(parents=True)
    another = root,policy.register(root,other)
    put(another,"parallel",OLD)
    item, = current(desk)
    before = utc_now()
    sleep(.012)
    put(desk,"change",LATER,day=5)
    assert current(desk)==[] and current(another)[0]["text"]==OLD
    with pytest.raises(ValueError,match="version"):
        call(desk,"correct",expected_version=1,item_id=item["id"],action="undo")
    change, = [r for t in call(desk,"overview")["topics"] for r in t["changes"]
               if r["status"]=="retracted"]
    assert call(desk,"source",**change["change_evidence"])["messages"][0]["text"]==LATER
    assert call(desk,"recall",query="展台",mode="resume",as_of=before)["items"][0]["text"]==OLD
    for selected in (["base"],["change"],None):
        policy.select_sources(root,p,selected,reader="guest")
        for name,kwargs in (("recall",{"query":"展台圆桌"}),("compare",{"query":"展台圆桌"}),
                            ("recall",{"query":"继续","mode":"resume"}),("handoff",{})):
            result=call(desk,name,reader="guest",**kwargs)
            assert OLD not in str(result)
            if selected==["base"]:
                assert LATER not in str(result)
        assert OLD not in str(comparison.evidence_pool(root,p,{},"guest"))
    assert product.after_capture(*desk)["processed"]==0
    forget_source(*desk,"change")
    assert OLD not in str(call(desk,"recall",query="展台圆桌"))
    assert OLD not in str(call(desk,"handoff"))
    assert not comparison.evidence_pool(root,p,{},"r")
    assert call(desk,"source",source_id="base")["messages"][0]["text"]==OLD
    with pytest.raises(PermissionError):
        call(desk,"source",source_id="change")


@pytest.mark.parametrize("text",[
    "我没撤回展台用圆桌的决定。","朋友昨天撤销了展台用圆桌的决定。","如果我撤销展台用圆桌的决定呢？",
    "请翻译：我撤销展台用圆桌的决定。","我撤回明信片的决定。","我可能会撤回展台用圆桌的决定。",
    "我从来没有说要撤回展台用圆桌的决定。","假设展台改用方桌。","我建议展台改为方桌。",
    "我撤回的不是展台用圆桌的决定。","别把展台用圆桌的决定撤回。"])
def test_no_authority_to_replace(desk,text):
    put(desk,"base",OLD)
    put(desk,"reply",text,day=2)
    assert [r["text"] for r in current(desk)]==[OLD]


def test_disputed_scope_and_late_history(desk):
    put(desk,"recent","我撤销那个决定。",day=5)
    put(desk,"first",OLD,day=1)
    assert not current(desk)
    put(desk,"next","我决定改用矮凳。",day=7)
    assert [r["source_id"] for r in current(desk)]==["next"]


def test_same_turn_and_explicit_withdrawal_cannot_be_restored_by_chat(desk):
    put(desk,"first",OLD+LATER)
    assert not current(desk)
    put(desk,"second","我决定展台采用矮凳。",day=3)
    item,=current(desk)
    call(desk,"correct",item_id=item["id"],action="withdraw",expected_version=1)
    put(desk,"third","恢复之前展台采用矮凳的决定。",day=4)
    assert not current(desk)


def test_quoted_adoption_requires_entire_verified_answer(desk):
    claim = "先在空房间检查回声"
    put(desk,"demo",("assistant",claim+"。"),"我明天到场。",
        "我采纳你之前提出的「"+claim+"」这个方案。")
    adopted, = call(desk,"handoff")["state"]["conclusion"]
    assert adopted["attribution"]=="adopted_assistant" and adopted["speaker"]=="assistant"
    assert adopted["change_evidence"]==dict(source_id="demo",message_id="demo-2")
    put(desk,"demo2",("assistant",claim+"，然后封闭所有房间。"),"我采纳你之前提出的「"+claim+"」这个方案。")
    assert len(call(desk,"handoff")["state"]["conclusion"])==1


def test_09_adopted_part_has_two_live_sources_and_does_not_promote_the_rest(desk):
    first="我建议星湾影展的海报标题用宋体。"
    second="我建议星湾影展的海报底色用橘红色。"
    reply="好，就按你说的，星湾影展海报标题用宋体。"
    put(desk,"poster",("assistant",second+first),reply)
    item,=call(desk,"handoff")["state"]["conclusion"]
    assert item["attribution"]=="adopted_assistant" and item["speaker"]=="assistant"
    assert item["text"]==item["source_quote"]==first
    assert (item["start"],item["end"])==(len(second),len(second+first))
    assert item["change_evidence"]==dict(source_id="poster",message_id="poster-1")
    assert call(desk,"source",**item["change_evidence"])["messages"][0]["text"]==reply
    query="星湾影展海报我采纳了哪条助手建议？"
    found,=call(desk,"recall",query=query,limit=1)["items"]
    assert found["id"]==item["id"] and "橘红色" not in str(found)
    for question in ("我当时采纳了哪条助手建议？","Which suggestion did I accept?"):
        picked,=call(desk,"recall",query=question,limit=1)["items"]
        assert picked["id"]==item["id"] and picked["change_evidence"]==item["change_evidence"]
    parent=next(r for r in call(desk,"recall",query="请给我看看星湾影展的 AI 建议。")["items"]
                if r["text"]==second+first)
    assert parent["adoption_status"]=="partial" and parent["attribution"]!="adopted_assistant"
    overview=call(desk,"overview")
    assert any(i["id"]==item["id"] for t in overview["topics"] for i in t["ideas"])
    policy.select_sources(*desk,[],reader="r")
    assert not call(desk,"recall",query=query)["items"]
    policy.select_sources(*desk,None,reader="r")
    call(desk,"correct",item_id=item["id"],action="withdraw",expected_version=item["version"])
    assert not call(desk,"handoff")["state"].get("conclusion")
    assert all(r["attribution"]!="adopted_assistant" for r in call(desk,"recall",query=query)["items"])


def test_09_partial_adoption_requires_one_unambiguous_adjacent_suggestion(desk):
    proposal="建议图册标题用黑体。"
    response="就按你说的，图册标题用黑体。"
    put(desk,"rejected",("assistant",proposal),"就按你说的，图册标题不用黑体。")
    put(desk,"quoted",("assistant",proposal),"同事说：「"+response+"」")
    put(desk,"conditional",("assistant",proposal),"如果大家同意，"+response)
    put(desk,"different",("assistant",proposal),response.replace("图册","周报"))
    put(desk,"ambiguous",("assistant",proposal+proposal),response)
    put(desk,"gap",("assistant",proposal),"先等等。",response)
    put(desk,"condition",("assistant","如果有版权许可，"+proposal),response)
    put(desk,"report",("assistant","他们说。"+proposal),response)
    put(desk,"counter",("assistant",proposal),"就按你说的，图册标题用黑体。只是举例。")
    assert not call(desk,"handoff")["state"].get("conclusion")
    put(desk,"single",("assistant","I suggest using linen for the cover."),
        "Let's go with your suggestion, use linen for the cover.")
    item,=call(desk,"handoff")["state"]["conclusion"]
    assert item["source_id"]=="single" and item["attribution"]=="adopted_assistant"


def test_session_progress_is_read_only_bound_and_off_by_default(desk,monkeypatch):
    root,p = desk
    put(desk,"demo","我的目标是练习制作节目，依次练习采访、剪辑和混音。","暂停练习。")
    def inspect(args=None):
        return Server(root,p,"r").request(dict(jsonrpc="2.0",id=1,method="tools/call",
            params=dict(name="session_progress",arguments=args or {})))
    monkeypatch.delenv("NORTHSTAR_CURRENT_SOURCE",raising=False)
    assert "error" in inspect()
    monkeypatch.setenv("NORTHSTAR_CURRENT_SOURCE","demo")
    assert "error" in inspect({"source_id":"other"})
    result = json.loads(inspect()["result"]["content"][0]["text"])
    assert result["state"]["status"]=="paused" and not result["suggestion"]
    assert "exercise" not in str(result)
    with policy.settings(root) as db:
        assert db.execute("SELECT count(*) FROM direction_offer").fetchone()[0]==0
    policy.select_sources(root,p,[],reader="r")
    assert inspect()["result"]["isError"]
    monkeypatch.delenv("NORTHSTAR_TRAJECTORY")
    assert "error" in inspect()
    policy.set_control(root,p,"read",False,session="r")
    assert call(desk,"handoff")["status"]=="read_off"


@pytest.mark.parametrize("control", ["我放弃原计划。","练习先放一放。","眼下我要把这份文字交给同事，只帮我校对。"])
def test_project_must_not_hand_off_a_displaced_thread_goal(desk,control):
    opening="我的目标是练习做访谈，依次练习提问、记录和总结。"
    put(desk,"demo",opening,control)
    for action,kw in (("handoff",{}),("recall",{"mode":"resume","query":"继续上次"}),
                      ("recall",{"query":"访谈"})):
        assert opening not in str(call(desk,action,**kw))
    assert opening in str(call(desk,"source",source_id="demo"))
    assert any(r["text"]==opening and r.get("change_evidence")
               for t in call(desk,"overview")["topics"] for r in t["changes"])
