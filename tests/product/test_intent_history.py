"""End-to-end controls for automatic and corrected membership across conversations."""
from time import sleep

import pytest

from northstar_agent_memory import operations, policy, product, workspace
from northstar_agent_memory.connectors.server import Server
from northstar_agent_memory.core.ids import utc_now
from northstar_agent_memory.forgetting import forget_source
from northstar_agent_memory.runtime_cli import remember

ASK="现在做出来的东西，是否符合我最初的构想？"
GOAL="我希望观众能在散场时自己找到指定的接驳车。"
CHANGE="我把目标改了，这一期只做接驳车站点登记，独自找车推迟到下季。"
WRONG="实测散场时观众报名舞蹈活动，三人未能完成登记。"


@pytest.fixture
def desk(tmp_path,monkeypatch):
    monkeypatch.delenv("NORTHSTAR_WORKSPACE",raising=False)
    root=tmp_path/"data"
    return root,policy.register(root,tmp_path)


def add(desk,title,text):
    receipt=remember(*desk,text,"author",title=title)
    assert receipt["maintenance"]["status"]=="ok"
    return receipt["source_id"]


def ask(desk,tool="workspace",who="guest",**args):
    return product.tool_call(*desk,tool,args,session=who)


def detail(desk,**args):
    return ask(desk,query=ASK,_review=True,**args)["detail"]


def edit(desk,member,action):
    return workspace.edit(*desk,"guest","workspace_member",{**member,"action":action})


def find_item(data,sid):
    return next(r for r in data["rows"]+data.get("candidates",[]) if r["source_id"]==sid)


@pytest.mark.parametrize("title",["傍晚记事","收工杂谈"])
def test_goal_and_revision_share_membership_across_tools(desk,title):
    first=add(desk,"傍晚记事",GOAL)
    later=add(desk,title,CHANGE)
    unrelated=add(desk,title,WRONG)
    def verify(revised):
        view=detail(desk)
        assert (view["assessment"]=="revision")==revised
        for tool in ("recall","handoff"):
            packet=ask(desk,tool,query=ASK)
            assert unrelated not in str(packet) and "candidates" not in packet["workspace"]["detail"]
            assert (CHANGE in str(packet))==revised
        for args in ({},{"query":ASK},{"work_id":view["id"]}):
            state=ask(desk,"handoff",**args)["state"]
            assert (GOAL in str(state))!=revised
            assert (CHANGE in str(state.get("goal_revision",[])))==revised
        resume=ask(desk,"recall",mode="resume",query="继续上次")
        assert (GOAL in str(resume["items"]))!=revised
        return find_item(view,later)
    r=verify(True)
    assert r["membership"]=="auto"
    before=utc_now()
    sleep(.006)
    assert edit(desk,r["member"],"exclude")=={"status":"ok"}
    item=verify(False)
    assert item["membership"]=="excluded"
    historical=detail(desk,as_of=before)
    assert historical["assessment"]=="revision" and not find_item(historical,later).get("member")
    assert edit(desk,item["member"],"reset")=={"status":"ok"}
    verify(True)
    policy.select_sources(*desk,[first],reader="guest")
    assert later not in str(detail(desk))
    with pytest.raises(ValueError):
        edit(desk,r["member"],"exclude")
    policy.select_sources(*desk,None,reader="guest")
    verify(True)
    forget_source(*desk,later)
    operations.rebuild(desk[0])
    assert CHANGE not in str(ask(desk,"handoff")) and later not in str(detail(desk))


def test_pending_does_not_influence_state_and_approval_is_only_membership(desk):
    add(desk,"会后记","我想让头一次来的人能自己挑到下个月能播的品种。")
    unbound=add(desk,"小纸条","那次有五个人把月份看错了，还是得在一旁提醒。")
    wrong=add(desk,"晚班","实测三人放弃了报名。")
    data=detail(desk)
    assert data["assessment"]=="missing" and unbound not in str(data["rows"])
    assert unbound not in str(ask(desk,"handoff",query=ASK))
    mcptools=Server(*desk,"guest").tools
    assert "workspace_member" not in mcptools and "_review" not in mcptools["workspace"][1]
    mismatch=find_item(data,wrong)["member"]
    edit(desk,mismatch,"accept")
    assert detail(desk)["assessment"]=="missing"
    token=find_item(detail(desk),unbound)["member"]
    edit(desk,token,"accept")
    packet=ask(desk,"handoff",query=ASK)
    assert packet["workspace"]["detail"]["assessment"]=="counter"
    assert unbound not in str(packet["state"].get("decision",[]))
    assert not ask(desk,"relations")["relations"]
    with pytest.raises(ValueError):
        edit(desk,token,"exclude")
    fresh=find_item(detail(desk),unbound)["member"]
    policy.set_control(*desk,"update",False)
    assert "member" not in find_item(detail(desk),unbound)
    with pytest.raises(PermissionError):
        edit(desk,fresh,"reset")
    policy.set_control(*desk,"update",True)
    policy.set_control(*desk,"read",False,session="guest")
    assert edit(desk,fresh,"reset")["status"]=="read_off"
    policy.set_control(*desk,"read",True,session="guest")
    assert edit(desk,fresh,"reset")=={"status":"ok"}
    assert detail(desk)["assessment"]=="missing"


def test_two_projects_and_unnamed_goals_and_cross_source_exclusion(desk,tmp_path):
    a=add(desk,"Conversation","我希望初学者独自织完一条行李带。")
    b=add(desk,"Conversation","我的目标是让初学者独自完成新的包边图样。")
    c=add(desk,"Conversation","实测五位初学者都独自织完了一条行李带。")
    external=tmp_path/"elsewhere"
    external.mkdir()
    other=(desk[0],policy.register(desk[0],external))
    outside=add(other,"Conversation","实测五位初学者在冲洗底片时中途放弃了。")
    policy.grant(*desk,other[1])
    result=ask(desk,query=ASK)
    assert result["status"]=="choose" and len(result["shortlist"])==2 and outside not in str(result)
    selected=next(w["id"] for w in result["works"] if "行李带" in w["goal"])
    data=ask(desk,work_id=selected)
    assert data["detail"]["assessment"]=="support" and a in str(data) and b not in str(data)
    assert c not in str(ask(desk,work_id=selected,_exclude_source=c))
    assert not ask(desk,"recall",query="这次从零重新想，别沿用旧安排。"+ASK)["items"]
    with pytest.raises(PermissionError):
        ask(desk,query=ASK,scopes=[other[1]])


def test_reason_is_bound_to_untouched_turn_only(desk):
    add(desk,"初衷","我希望初访者无网时能独自走完步道。")
    reason="雨太大时语音听不清。"
    method="我决定给步道做照片索引。"
    sid=add(desk,"回程",reason+method)
    row=find_item(detail(desk),sid)
    assert row["lead_in"]==reason
    ask(desk,"correct",action="replace",item_id=row["id"],text="我决定给步道做文字索引。",expected_version=1)
    assert reason not in str(detail(desk))
    ask(desk,"correct",action="undo",item_id=row["id"],expected_version=2)
    assert find_item(detail(desk),sid)["lead_in"]==reason
    policy.select_sources(*desk,[],reader="guest")
    assert reason not in str(ask(desk,_review=True,query=ASK))


def test_adjacent_notes_never_seed_another_source_or_become_a_result():
    from northstar_agent_memory import intents,outcomes
    def group(sid,*texts):
        rows=[]
        for n,text in enumerate(texts):
            item=dict(id=f"{sid}.{n}",message_id=f"msg.{sid}.{n}",source_id=sid,
                      recorded_at=f"2026-02-0{sid}T10:00:00Z",speaker="user",
                      text=text,kind="source_passage",status="archive",attribution="archived_user_turn")
            rows.append(outcomes.classify(item))
        return dict(id=sid,title="周记",source=sid,rows=rows)
    noise="值日安排也要核对一下票据。"
    home=group("1","我希望观众能自己找到指定的接驳车。",noise)
    log=group("2",noise,"实测五位观众都自己找到了指定的接驳车。",noise)
    groups=intents.organize("local",{"1":home,"2":log},{})
    primary,=[g for g in groups.values() if g.get("goal")]
    assert [r["id"] for r in primary["rows"]]==["1.0","2.1"]
    assert noise in str(groups)
