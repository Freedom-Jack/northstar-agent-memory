"""Synthetic control pairs for attributed, scoped evidence review."""
from northstar_agent_memory.trace import assemble


ASK="我现在做的，符合一开始的构想吗？"


def utterance(i,text,**extra):
    return dict(dict(id=f"row{i}",source_id=f"src{i}",message_id=f"message{i}",
                     text=text,source_title="无题",version=1,status="active",
                     speaker="user",kind="source_passage",editable=True),**extra)


def sample():
    return [utterance(i,text) for i,text in enumerate([
        "后院陶片修复，我希望新手不看讲义也能独自把断口拼好。还要留下原来釉面的颜色。",
        "因为胶带会粘掉釉，我决定陶片修复改用软夹。",
        "陶片修复周四试了软夹。八个人都独自拼对了，三人的釉面掉色。",
        "陶片修复回看录像，更正一下，软夹那次其实只有两人独自拼好，六人被同伴提醒。三处掉色没变。",
        "下次陶片修复只试不同尺寸的软夹，尚未测试。",
        "陶片盘点，我希望新手不用提醒就能登记编号。八人都登记对了。",
    ])]


def review(rows,query="陶片修复符合最初的构想吗？",**args):
    return assemble(query,rows,{},dict(_review=True,trace_pool=True,**args))


def test_ambiguous_names_and_distinct_results_with_corrected_count():
    rows=sample()
    assert review(rows,ASK)["mode"]=="choose"
    result=review(rows)
    first,second=result["points"]
    assert "只有两人" in first["observations"][0]["text"]
    assert "六人被" in first["observations"][1]["text"]
    assert "协助" in first["gap"]
    assert "釉面掉色" in str(second["observations"])
    assert any("八个人都独自" in r["text"] and r["historical"] for r in result["timeline"])
    assert {"reason","approach","plan","gap"} <= {r["role"] for r in result["timeline"]}
    assert "登记编号" not in str(result["timeline"]+result["points"])


def test_assistant_has_no_unselected_work_pending_suggestions_old_report_or_full_text():
    rows=sample()+[utterance(7,"陶片修复都改成胶水吧。",speaker="assistant",source_id="src0")]
    machine=assemble("陶片修复",rows,{},dict(trace_pool=True))
    assert machine["mode"]=="review" and not machine["pending"] and not machine["choices"]
    assert "pool" not in machine
    for term in ("胶水","登记编号","八个人都独自","full_text"):
        assert term not in str(machine)
    assert "胶水" in str(review(rows)["pending"])


def test_exclusions_override_inclusion_and_do_not_reinstate_corrected_material():
    rows=sample()
    result=review(rows)
    c=result["points"][0]["observations"][0]["id"]
    machine=assemble("陶片修复",rows,{},dict(trace_exclude=[c],trace_include=[c]))
    assert "八个人都独自" not in str(machine)
    assert c not in str(machine)
    excluded=assemble("陶片修复",rows,{("row0","row1"):"exclude"},dict(_review=True))
    assert "胶带" not in str(excluded["timeline"])


def test_audience_and_shared_condition_do_not_override_explicit_switch():
    rows=[utterance(0,"换杯台的想法很简单。我希望新来的观众散场后不用找工作人员也能独自领回自己的杯子。还要保证不会拿错别人的杯子。"),
          utterance(1,"实测换杯台，十人里有九人独自找到杯子，三人拿错了。"),
          utterance(2,"更正上次换杯台的结果，回看录像才发现只有六人独自找到杯子。另三人跟着别人才找到，拿错的还是三人。"),
          utterance(3,"换票台的问卷是另一件事。十位观众都能独自换票，没有人排错队。")]
    result=assemble(ASK,rows,{},dict())
    assert "换票" not in str(result)
    first,second=result["points"]
    assert "跟着别人" in str(first["observations"]) and "跟着别人" not in str(second["observations"])
    assert "拿错" in str(second["observations"])


def test_common_suffix_and_identical_conditions_do_not_prove_identity():
    rows=[utterance(0,"装箱清单，我希望新手能把它迁移到第二台离线电脑。"),
          utterance(1,"实测舞台灯光清单不能迁移到第二台离线电脑。")]
    result=review(rows,ASK)
    assert not result["points"][0]["observations"]
    assert "灯光" in str(result["pending"])
    assert "灯光" not in str(assemble(ASK,rows,{},{}))


def test_manual_start_does_not_create_an_inferred_goal_and_stale_id_is_ignored():
    rows=[utterance(1,"钟楼广场的报到时间是九点。")]
    before=review(rows,ASK)
    assert before["mode"]=="unknown"
    start=before["pool"][0]["id"]
    once=review(rows,ASK,trace_goal=start)
    assert once["mode"]=="review" and once["points"][0]["goal"]["role"]=="note"
    assert review(rows,ASK)["mode"]=="unknown"
    revised=[dict(rows[0],text="十点。",attribution="user_corrected",version=2,trace_text=rows[0]["text"])]
    changed=review(revised,ASK,trace_goal=start)
    assert start in changed["ignored"] and changed["mode"]=="unknown"
    assert "九点" not in str(changed)


def test_shared_cross_language_anchor_and_no_authority_for_artifacts():
    rows=[utterance(1,"Nimbus，我希望新手能独自排版。"),
          utterance(2,"Nimbus: We observed three users finish independently."),
          utterance(3,"Nimbus layout.txt",attribution="work_event")]
    got=review(rows,"Does the latest version meet my original goal?")
    assert "three users" in str(got["points"][0]["observations"])
    assert "layout.txt" in str(got["timeline"]) and "layout.txt" not in str(got["points"])


def test_only_personal_report_withdrawal_can_supply_an_independent_observation():
    rows=[utterance(1,"春季试音，上次遗漏了点评。我希望评委猜不出演唱者，还要保证每人拿到评语。"),
          utterance(2,"春季试音，十篇里没人猜中演唱者。十封评语各自送对了。"),
          utterance(3,"撤回我说春季试音没人猜中演唱者那句。十封评语我重新核过，都对。",
                    kind="decision_change",attribution="user_stated")]
    result=assemble("春季试音",rows,{},dict())
    assert not result["points"][0]["observations"]
    assert "我重新核过" in str(result["points"][1]["observations"])
    assert "十篇里没人" not in str(result)
    rows[-1]["attribution"]="assistant_suggested"
    assert "我重新核过" not in str(assemble("春季试音",rows,{},dict()))


def test_later_goal_has_separate_evidence_and_common_prefix_is_not_identity():
    rows=[utterance(1,"星桥报名表，我希望家长能够预定演出时间。"),
          utterance(2,"星桥报名表暂时不做预定。眼下只想让教师找到组长。"),
          utterance(3,"实测星桥报名表，三人都找到了组长。"),
          utterance(4,"星桥报名处的桌牌做完了，三个人都能找到教室。")]
    result=assemble("星桥报名表是否符合我的想法？",rows,{},dict())
    first,second=result["points"]
    assert not first["observations"] and "找到了组长" in str(second["observations"])
    assert "教室" not in str(result)
