"""Scope, attribution and continuations on synthetic utterances."""
import pytest

from northstar_agent_memory import trace,workspace


def row(i,text,sid="one",**changes):
    return dict(dict(id=f"i{i}",message_id=f"m{i}",source_id=sid,text=text,version=1,
                     status="active",speaker="user",kind="source_passage",source_title="无题",
                     attribution="user_stated"),**changes)


def named(sid="one",name="雨水侧台",purpose="我想让第一次上台的演员不用看提词器，也能独自找到开场站位。"):
    return [row(sid+"1",purpose,sid),
            row(sid+"2","你想给这项工作取什么名字？",sid,speaker="assistant",attribution="not_adopted"),
            row(sid+"3",name+"。",sid)]


@pytest.mark.parametrize("query",["为什么这样做？","那后来呢？","有更正吗？","还有哪些没测？","那第二项呢？",
                                  "What changed?","Why?", "Which results?" ])
def test_elliptical_questions(query):
    assert workspace.followup(query)


@pytest.mark.parametrize("query",["另一件事怎么了？","菊花计划为什么改了？","说说雨水侧台的实测。",
                                  "What happened with the theatre?", "", "？？？"])
def test_subject_change_or_empty(query):
    assert not workspace.followup(query)


def test_dialogue_name_and_same_prefix_do_not_mix():
    docs=named()+[
        row(4,"雨水主台，我想让观众找到节目单。","b"),
        row(5,"雨水主台实测七人找到了节目单。","b"),
        row(6,"雨水侧台实测五个人独立找到开场站位。","c")]
    result=trace.assemble("雨水侧台符合最初的构想吗？",docs,{},dict())
    assert result["focus"]["title"]=="雨水侧台"
    assert len(result["points"])==1
    assert "不用看提词器，也能独自找到开场站位" in result["points"][0]["goal"]["text"]
    assert "五个人" in str(result["points"][0]["observations"])
    assert "节目单" not in str(result)
    assert "取什么名字" not in str(result)


@pytest.mark.parametrize("change",["pasted","assistant","third-party","other-source","declined","stale","interposed"])
def test_an_untrusted_or_detached_answer_does_not_name_a_goal(change):
    docs=named()
    if change=="pasted": docs[-1]["origin"]="pasted"
    if change=="assistant": docs[-1].update(speaker="assistant",attribution="not_adopted")
    if change=="third-party": docs[-1]["text"]="同桌说叫雨水侧台。"
    if change=="other-source": docs[-1]["source_id"]="two"
    if change=="declined": docs[-1]["text"]="先别叫雨水侧台。"
    if change=="stale": docs[-1]["status"]="superseded"
    if change=="interposed": docs.insert(2,row(5,"先去吃饭。"))
    assert not trace.assemble("雨水侧台符合构想吗？",docs,{},dict())["selected"]


def test_identical_name_requires_a_choice_before_result():
    docs=named()+named("other",purpose="我想让新人自己找到更衣室。")
    docs.append(row(9,"雨水侧台实测五个人独立找到开场站位。","third"))
    got=trace.assemble("雨水侧台是否符合目标？",docs,{},dict())
    assert got["mode"]=="choose" and len(got["choices"])==2
    assert not got["points"] and "五个人" not in str(got)


def test_only_a_similar_named_subject_survives_authorization():
    rows=[row(4,"雨水主台，我希望观众找到节目单。","second"),
          row(5,"雨水主台实测六人找对了节目单。","second")]
    got=trace.assemble("雨水侧台是否符合目标？",rows,{},dict())
    assert got["mode"]=="unknown" and "节目单" not in str(got)


def test_distinct_requirement_across_authorized_spans_and_repeated_event():
    start="搬运时要让接班人独立找对需要装车的盒子。"
    docs=[row(0,start,kind="goal"),
          row(1,"避免同一盒子重复装车。",kind="constraint",message_id="m0",start=len(start)),
          row(2,"这件工作叫什么名字？",speaker="assistant",attribution="not_adopted"),
          row(3,"小雪装运表。"),
          row(4,"小雪装运表，实测六个人都独自找对盒子。","two",kind="result"),
          row(5,"小雪装运表回看录像更正六人中只有四人独立，又发现一盒被装了两次。","three")]
    result=trace.assemble("小雪装运表是否符合当初的设想？",docs,{},dict())
    first,second=result["points"]
    assert "四人" in str(first["observations"])
    assert len(first["observations"])==1
    assert "两次" in str(second["observations"])
    assert "六个人都" not in str(result)


def test_name_cannot_be_exported_to_a_new_edition_or_a_revoked_focal_row():
    docs=named()
    before=trace.assemble("雨水侧台是否符合构想？",docs,{},dict())
    changed=docs[1:]+[row(12,"我想让观众自己找到座位。","new")]
    after=trace.assemble("为什么？",changed,{},dict(trace_goal=before["selected"]))
    assert after["mode"]=="unknown" and not after["points"] and not after["choices"]
    assert "找到座位" not in str(after)
