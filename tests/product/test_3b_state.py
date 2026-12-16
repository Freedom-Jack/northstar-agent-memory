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


def test_10_numbered_proposals_need_one_explicit_in_range_choice(desk):
    first="I suggest using linen for the cover."
    second="I suggest using walnut for the stand."
    proposal="1. "+first+"\n2. "+second
    answer="I accept only your second suggestion, not the rest."
    put(desk,"singular",("assistant",proposal),"I accept your suggestion.")
    put(desk,"hypothetical",("assistant",proposal),"If possible, "+answer)
    put(desk,"broken",("assistant",proposal.replace("2.","3.")),answer)
    put(desk,"uncertain",("assistant",proposal+"\nIf the room is dry."),answer)
    put(desk,"out",("assistant",proposal),"I accept the third suggestion.")
    put(desk,"separated",("assistant",proposal),"Please wait.",answer)
    assert not call(desk,"handoff")["state"].get("conclusion")
    put(desk,"chosen",("assistant",proposal),answer)
    item,=call(desk,"handoff")["state"]["conclusion"]
    assert item["source_id"]=="chosen" and item["text"]==second
    assert item["change_evidence"]==dict(source_id="chosen",message_id="chosen-1")
    assert proposal[item["start"]:item["end"]]==second


def test_10_then_and_now_keeps_separate_verified_roles_in_one_pull(desk):
    # Three visits. A different event shares both a place and a material.
    proposal="我建议雾岬义卖的号码牌用纸签。"
    explanation="现场缺一张时可以手写补做。"
    other="我建议雾岬义卖的窗帘用白色。"
    confirmation="好，就按你说的，雾岬义卖号码牌用纸签。"
    observed="雾岬义卖遇雨，两张纸签上的字模糊了。"
    now="我决定把雾岬义卖的号码牌改为刻字木片。"
    put(desk,"first","我的目标是让雾岬义卖的志愿者快速交班。",("assistant",proposal+explanation+other),confirmation)
    put(desk,"second","我决定雾岬展览的号码牌用布带。","雾岬展览的纸签没有问题。",day=2)
    put(desk,"last",observed,"我撤回雾岬义卖号码牌用纸签的决定。",now,day=3)
    query="雾岬义卖的号码牌当时为什么这样选，现场出了什么问题，现在用什么？"
    def recall():
        rpc=Server(*desk,"r").request(dict(jsonrpc="2.0",id=1,method="tools/call",
                                params=dict(name="recall",arguments=dict(query=query,mode="pull"))))
        return json.loads(rpc["result"]["content"][0]["text"])["items"]
    items=recall()[:6]
    by_text={row["text"]:row for row in items}
    assert {proposal,explanation,confirmation,observed,now}<=by_text.keys(),list(by_text)
    assert not any(r["source_id"]=="second" for r in items)
    assert other not in str(items)
    old=by_text[proposal]
    assert old["validity"]=="historical" and old["use"]=="evidence_only"
    assert old["change_evidence"]["message_id"]=="first-2"
    assert old["disposition"]["message_id"]=="last-1"
    context=by_text[explanation]
    assert context["speaker"]=="assistant" and context["attribution"]=="assistant_context"
    assert context["use"]=="evidence_only" and context["validity"]!="current"
    assert by_text[now]["validity"]=="current"
    past=call(desk,"recall",query="雾岬义卖的号码牌当初为何这样选？",limit=6)["items"]
    assert {proposal,explanation,confirmation,"我撤回雾岬义卖号码牌用纸签的决定。"}<={r["text"] for r in past}
    assert next(r for r in past if r["text"]==proposal)["validity"]=="historical"
    assert other not in str(past)
    from northstar_agent_memory import prior_choice
    history=product._records(desk[0],[desk[1]],{},desk[1],"r",history=True)
    bare=[row for row in items if row["speaker"]=="user"]
    missing=[{**r,"predecessor_evidence":[]} for r in bare]
    assert prior_choice.recover(query,history,missing,6)==missing
    for adjacent in ("我建议另一个摊位用塑料袋。","据说这样可以省钱。","如果下雨，现场可以补做。","花市的灯已经收好。"):
        parent=dict(old,id="whole",kind="assistant",attribution="not_adopted",version=1,
                    text=proposal+adjacent,source_quote=proposal+adjacent,start=0,
                    end=len(proposal+adjacent),status="active")
        assert prior_choice._context(query,old,[parent]) is None
    assert proposal not in str(call(desk,"handoff")["state"].get("conclusion"))
    assert explanation not in str(call(desk,"recall",query="雾岬义卖现在用什么？"))
    policy.select_sources(*desk,["last","second"],reader="r")
    restricted=recall()
    assert not any(r["source_id"]=="first" for r in restricted)
    assert explanation not in str(restricted) and confirmation not in str(restricted)
    assert now in str(restricted)


def test_11_current_reason_is_evidence_from_its_author_not_a_user_belief(desk):
    chosen="I suggest using canvas for the Kestrel field log."
    reason="This lets volunteers mend it on site."
    other="I suggest using blue for the tent."
    reply="I accept your suggestion: Use canvas for the Kestrel field log."
    put(desk,"trip",("assistant"," ".join((chosen,reason,other))),reply)
    put(desk,"camp","I decided to use canvas for the Kestrel camp shelter.",day=2)
    def ask(query):
        return call(desk,"recall",query=query,mode="pull",limit=6)["items"]
    question="Why did we choose canvas for the Kestrel field log?"
    items=ask(question)
    assert [r["text"] for r in items[:3]]==[chosen,reply,reason],[(r["text"],r["attribution"]) for r in items]
    assert items[0]["attribution"]=="adopted_assistant" and items[1]["speaker"]=="user"
    assert [r["choice_part"] for r in items[:3]]==["proposal","confirmation","context"]
    assert items[2]["attribution"]=="assistant_context" and items[2]["use"]=="evidence_only"
    assert items[2]["validity"]!="current" and other not in str(items)
    origin=ask("Who suggested canvas for the Kestrel field log and what did I accept?")
    assert [r["text"] for r in origin[:2]]==[chosen,reply]
    assert other not in str(origin) and reason not in str(origin)
    assert reason not in str(ask("What did I choose for the Kestrel field log?"))
    policy.select_sources(*desk,["camp"],reader="r")
    assert reason not in str(ask(question))


def test_11_no_assistant_rationale_for_a_different_item_at_the_same_place(desk):
    chosen="我建议霜林展览的席位牌用竹片。"
    reason="这样可以反复擦写。"
    reply="好，就按你说的，霜林展览席位牌用竹片。"
    put(desk,"nameplate",("assistant",chosen+reason),reply)
    put(desk,"sign","我决定霜林展览的指路牌用木板，因为它更显眼。",day=2)
    def ask(query):
        return call(desk,"recall",query=query,mode="pull",limit=6)["items"]
    assert reason not in str(ask("霜林展览的指路牌为什么选木板？"))
    rows=ask("霜林展览的席位牌为什么这么选？")
    assert [r["text"] for r in rows[:3]]==[chosen,reply,reason]
    # An explicit request for the unselected parts can return the full answer.
    assert not any(r["attribution"]=="assistant_context" for r in ask("霜林展览的席位牌有哪些建议没采纳？"))


def test_11_an_ordinal_reply_can_be_found_without_matching_any_subject_words(desk):
    one="Use lime for the river tent."
    two="Use linen for the river journal."
    reply="I'll go with the second option."
    put(desk,"outdoors",("assistant","(1) "+one+"\n(2) "+two),reply)
    items=call(desk,"recall",query="Which suggestion did I accept for the river journal?",limit=2)["items"]
    assert [r["text"] for r in items]==[two,reply],[(r["text"],r["attribution"]) for r in items]
    assert items[0]["change_evidence"]["message_id"]==items[1]["message_id"]
    assert one not in str(items)


def test_10_exact_object_beats_shared_place_for_a_single_attribute(desk):
    put(desk,"dock","我决定松屿码头的接待处采用蓝色。")
    put(desk,"stall","我决定松屿价目牌用仿宋字体。",day=2)
    rows=call(desk,"recall",query="松屿价目牌用了什么字体？")["items"]
    assert {r["source_id"] for r in rows}=={"stall"}
    together=call(desk,"recall",query="松屿码头与价目牌分别用了什么？")["items"]
    assert {r["source_id"] for r in together}=={"dock","stall"}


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
