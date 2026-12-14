"""Work-level authorization, evidence, attribution and changing prior decisions."""
from time import sleep

import pytest

from northstar_agent_memory import operations, policy, product, workspace
from northstar_agent_memory.connectors.server import Server
from northstar_agent_memory.core.ids import utc_now
from northstar_agent_memory.forgetting import forget_source
from northstar_agent_memory.runtime_cli import remember


FIT = "现在做出来的东西，是否符合我最初的构想？"
START = "我希望五位游客都能独自走完灯塔步道。"
POSITIVE = "我在现场看到五位游客都独自走完了灯塔步道。"
COUNTER = "实测五位游客尝试走完灯塔步道，四人折返了。"
OTHER = "我实测五位游客报名时两人放弃登录。"
ONE = "我决定让初学者在比赛前先用节拍器，因为还在练习。"
TWO = "我决定录制时移除所有提示，因为要检查独立表现。"


@pytest.fixture
def desk(tmp_path,monkeypatch):
    monkeypatch.setenv("NORTHSTAR_WORKSPACE","1")
    root = tmp_path/"data"
    return root,policy.register(root,tmp_path)


def add(desk,text,title="灯塔步道"):
    result = remember(*desk,text,"writer",title=title)
    assert result["maintenance"]["status"]=="ok"
    return result["source_id"]


def read(desk,tool="workspace",session="new",**args):
    return product.tool_call(*desk,tool,args,session=session)


def pair(desk):
    a = add(desk,ONE,"初次排练")
    b = add(desk,TWO,"录制检查")
    works = {r["title"]:r["id"] for r in read(desk)["works"]}
    return a,b,dict(left=works["初次排练"],right=works["录制检查"])


def change_link(desk,link,confirmed=True):
    return workspace.edit(*desk,"new","workspace_link",{**link,"confirmed":confirmed})


def test_unrelated_action_must_not_disprove_the_goal(desk):
    add(desk,START)
    add(desk,OTHER)
    detail = read(desk,query=FIT)["detail"]
    assert detail["assessment"]=="missing"
    # Same-heading material is still inspectable, but it must no longer
    # be sent as one of the goal's observations.
    assert OTHER not in str(detail["rows"])
    manual = read(desk,query=FIT,_review=True)["detail"]
    assert any(r["text"]==OTHER and r["evidence_pending"] for r in manual["candidates"])
    assert OTHER not in str(read(desk,"handoff",query=FIT))
    add(desk,POSITIVE)
    assert read(desk,query=FIT)["detail"]["assessment"]=="support"
    add(desk,COUNTER)
    assert read(desk,query=FIT)["detail"]["assessment"]=="mixed"


def test_nonmatching_titles_and_off_task_noise(desk):
    add(desk,START,"参观前的小会")
    result = add(desk,COUNTER,"五月走访")
    add(desk,"实测灯塔招贴的问卷有三位游客折返补填。","客户问卷")
    answer = read(desk,"recall",query=FIT)
    assert COUNTER in str(answer["items"])
    assert "客户问卷" not in str(answer["items"])
    assert any(r.get("related_title")=="五月走访" for r in answer["items"] if r["source_id"]==result)
    assert "客户问卷" not in str(read(desk,"handoff",query=FIT))
    policy.select_sources(*desk,[result],reader="guest")
    assert START not in str(read(desk,session="guest",query=FIT))
    assert START in str(read(desk,query=FIT))


def test_correction_response_and_retraction_are_re_read_from_the_journal(desk):
    first = add(desk,START)
    second = add(desk,COUNTER)
    before = utc_now()
    sleep(.005)
    detail = read(desk,query=FIT)["detail"]
    r, = [r for r in detail["rows"] if r["source_id"]==second]
    assert r["role"]=="counter" and r["editable"]
    read(desk,"correct",item_id=r["id"],action="replace",text=POSITIVE,expected_version=1)
    packet = read(desk,"recall",query=FIT)
    assert packet["workspace"]["detail"]["assessment"]=="support" and COUNTER not in str(packet)
    assert read(desk,"source",source_id=second)["messages"][0]["text"]==COUNTER
    prior = read(desk,query=FIT,as_of=before)
    assert COUNTER in str(prior) and POSITIVE not in str(prior) and not prior["can_update"]
    read(desk,"correct",item_id=r["id"],action="retract",expected_version=2)
    assert read(desk,query=FIT)["detail"]["assessment"]=="missing"
    read(desk,"correct",item_id=r["id"],action="undo",expected_version=3)
    assert POSITIVE in str(read(desk,query=FIT))
    forget_source(*desk,second)
    operations.rebuild(desk[0])
    assert second not in str(read(desk,query=FIT)) and first in str(read(desk,query=FIT))


def test_confirm_undo_relink_corrections_selection_and_time(desk):
    a,b,args=pair(desk)
    pending = read(desk,**args)
    assert [d["title"] for d in pending["pair"]]==["初次排练","录制检查"]
    assert not pending["link"]["confirmed"]
    assert read(desk,query="月球岩石如何分类？")["pair"]==[]
    assert not read(desk,"relations")["relations"]
    change_link(desk,pending["link"])
    when = utc_now()
    sleep(.008)
    confirmed = read(desk,**args)
    assert confirmed["link"]["confirmed"]
    assert read(desk,session="other",**args)["link"]["confirmed"]
    old = read(desk,**args,query="为什么提示的程度不一样？")
    assert all(d["anchor_id"] in d["focus"]["ids"] for d in old["pair"])
    assert not read(desk,**args,query="测到了什么实际结果？")["pair"][0]["focus"]["ids"]
    change_link(desk,confirmed["link"],False)
    assert not read(desk,**args)["link"]["confirmed"]
    assert read(desk,**args,as_of=when)["link"]["confirmed"]
    with pytest.raises(PermissionError):
        change_link(desk,{**confirmed["link"],"as_of":when})
    change_link(desk,confirmed["link"])
    policy.select_sources(*desk,[a],reader="new")
    assert b not in str(read(desk)) and TWO not in str(read(desk))
    with pytest.raises(ValueError):
        change_link(desk,confirmed["link"])
    with pytest.raises(ValueError):
        read(desk,**args)
    policy.select_sources(*desk,None,reader="new")
    assert read(desk,**args)["link"]["confirmed"]
    read(desk,"correct",item_id=confirmed["link"]["left_id"],expected_version=1,action="replace",text="我决定只在最后提醒一次。")
    restored = read(desk,**args)
    assert ONE not in str(restored) and not restored["link"]["confirmed"]
    with pytest.raises(ValueError):
        change_link(desk,confirmed["link"])
    change_link(desk,restored["link"])
    forget_source(*desk,b)
    operations.rebuild(desk[0])
    assert not read(desk,"relations")["relations"] and not read(desk)["works"][0]["confirmed"]
    assert b not in str(read(desk))


def test_new_tasks_privacy_authority_and_legacy_switch(desk,tmp_path,monkeypatch):
    a,b,args = pair(desk)
    other = tmp_path/"separate"
    other.mkdir()
    external = policy.register(desk[0],other)
    policy.grant(*desk,external)
    with pytest.raises(PermissionError):
        read(desk,scopes=[external])
    for query in ("我之前的安排先放一边，这次从零重新想，灯箱用什么材料？","之前我们用的是竹片。这次重新考虑，别拿我的历史做参考。"):
        for name in ("workspace","recall","handoff"):
            assert read(desk,name,query=query,**args)=={"status":"read_off","items":[]}
    assert len(read(desk,**args)["pair"])==2
    link = read(desk,**args)["link"]
    policy.set_control(*desk,"read",False,session="new")
    assert change_link(desk,link)["status"]=="read_off"
    policy.set_control(*desk,"read",True,session="new")
    policy.set_control(*desk,"update",False)
    assert not read(desk)["can_update"]
    with pytest.raises(PermissionError):
        change_link(desk,link)
    policy.set_control(*desk,"update",True)
    assert not read(desk,**args)["link"]["confirmed"]
    tools = Server(*desk,"new").tools
    assert "workspace" in tools and not {"workspace_link","workspace_note"} & tools.keys()
    monkeypatch.setenv("NORTHSTAR_WORKSPACE","0")
    assert "workspace" not in Server(*desk,"new").tools
    assert "workspace" not in read(desk,"recall",query=FIT)
    assert "workspace_enabled" not in read(desk,"overview")
    assert read(desk,"overview")["topics"]


def test_inflight_revocation_redelivery_and_desk_note(desk,monkeypatch):
    record = workspace.edit(*desk,"new","workspace_note",{"title":"语言角","text":"我的目标是让新人说一段法语。"})
    wid = record["work_id"]
    assert read(desk,work_id=wid)["detail"]["rows"][0]["role"]=="goal"
    assert read(desk,query=FIT)["selected"]==wid
    original = workspace._read
    def revoke(*args):
        groups = original(*args)
        policy.select_sources(*desk,[],reader="new")
        policy.select_sources(*desk,None,reader="new")
        return groups
    monkeypatch.setattr(workspace,"_read",revoke)
    assert read(desk,query=FIT)=={"items":[],"status":"selection_changed"}


def test_no_automatic_project_when_goal_missing(desk):
    add(desk,"我决定沿用浅色纸，因为存货很多。","版面")
    add(desk,"招贴改用另一种纸，因为要防水。","招贴")
    data = read(desk,query=FIT)
    assert data["status"]=="no_match" and not data["selected"] and data.get("gaps")


@pytest.mark.parametrize("utterance,expected",[
    ("五位新手都没完成栈道徒步。","counter"),
    ("五位新手没有一人完成了栈道徒步。","counter"),
    ("实测五位新手在工作人员带领下走完栈道。","counter"),
    ("五位新手听完工作人员的讲解才走完栈道。","counter"),
    ("我听说五人都走完栈道了。","missing"),
    ("我看到新闻里写着五位新手都走完了栈道。","missing"),
    ("I heard all five visitors completed the trail.","missing"),
    ("None of the five visitors completed the trail.","counter"),
    ("Not a single visitor completed the trail.","counter"),
])
def test_unaided_criteria_do_not_elevate_hearsay_or_partial_failure(desk,utterance,expected):
    goal = ("My goal is to let new visitors complete the trail without help." if utterance.isascii()
            else "我希望第一次来的人独自走完栈道。")
    add(desk,goal)
    add(desk,utterance)
    packet = read(desk,query=FIT)
    assert packet["detail"]["assessment"]==expected
    if expected=="missing":
        assert utterance not in str(packet)
        assert utterance in str(read(desk,query=FIT,include_others=True))


def test_revision_demotes_prior_goal_in_fresh_session_and_explicit_resume(desk):
    add(desk,START,"灯塔步道 · 试点")
    revision = "我把目标改了，这一期只做志愿者采图工具，独自走完步道推迟到下季。"
    add(desk,revision,"灯塔步道 · 调整范围")
    add(desk,"我决定把临时招贴送去印刷。","展会")
    data = read(desk,query=FIT)
    assert data["detail"]["assessment"]=="revision"
    for args in ({},{"query":FIT},{"work_id":data["selected"]}):
        handoff = read(desk,"handoff",**args)
        assert START not in str(handoff["state"])
        assert revision in str(handoff["state"]["goal_revision"])
        if args:
            assert "展会" not in str(handoff) and "印刷" not in str(handoff)
    continued = read(desk,"recall",mode="resume",query="继续上次")
    assert START not in str(continued["items"]) and revision in str(continued["items"])
    assert START in str(data["detail"]["rows"])


def test_no_unselected_project_overview_in_direct_pair_and_switch_task(desk):
    a,b,args = pair(desk)
    add(desk,"我决定启用松木框架，因为比较轻。","影棚")
    assert "影棚" not in str(read(desk,**args,query="对读这些工作"))
    assert "影棚" in str(read(desk,**args,browse=True))
    assert "松木" not in str(read(desk,work_id=args["left"]))
    assert not read(desk,query="早餐吃什么？")["pair"]


def test_exception_both_current_and_evidence_for_specific_day(desk):
    a = add(desk,"陶艺课晨班，我决定用棉布包泥，因为取用方便。","工作坊")
    b = add(desk,"周日晨班改用蜡纸包泥，其余日子照旧。","工作坊")
    packet = read(desk,"recall",query="陶艺课周日晨班现在怎么包泥？")
    assert packet["items"][0]["source_id"]==b
    common, = [r for r in packet["items"] if r["source_id"]==a]
    assert common["exception_evidence"][0]["source_id"]==b
    policy.select_sources(*desk,[a],reader="new")
    assert b not in str(read(desk)) and b not in str(read(desk,"handoff"))


def test_natural_observation_is_editable_and_distinguishes_missing_conditions(desk):
    add(desk,"我希望五位游客都能无网独自走完灯塔步道。")
    add(desk,"我看到五位游客都走完了灯塔步道。")
    result = read(desk,query=FIT)["detail"]
    support, = [r for r in result["rows"] if r["role"]=="support"]
    assert support["editable"] and support["kind"]=="result"
    assert "断网" in str(result["gaps"]) and "协助" in str(result["gaps"])
    read(desk,"correct",item_id=support["id"],expected_version=1,action="replace",text=COUNTER)
    assert read(desk,query=FIT)["detail"]["assessment"]=="counter"
