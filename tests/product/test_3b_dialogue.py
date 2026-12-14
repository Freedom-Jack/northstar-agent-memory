"""Stage 3B directed conversation controls. All turns are synthetic."""
import pytest

from northstar_agent_memory import direction, trajectory


OPEN = "我的目标是排练舞台剧，依次练习走位、台词和谢幕。"
END = ("时刻如何记录？","写上具体时分。")


def transcript(*pairs):
    rows = []
    for index, pair in enumerate(pairs):
        if isinstance(pair,str):
            pair = (pair,)
        for j,text in enumerate(pair):
            rows.append(dict(source_id="scene",turn_id=f"t{index}", id=f"m{len(rows)}",
                             version=1, start=0, speaker="assistant" if j else "user",
                             origin="assistant_output" if j else "typed",text=text))
    return rows


def check(*prior, opening=OPEN, end=END, **kwargs):
    return trajectory.report(transcript(opening,*prior,end),**kwargs)


def test_evidence_time_of_change_and_unanswered_turn():
    rows = transcript(OPEN,"走位我已经独立练过两回了。下一项请换成谢幕，不要再考我走位。",END)
    assert not trajectory.report(rows[:-1])["suggestion"]
    review = trajectory.report(rows)
    state = review["state"]
    assert state["goal"]["text"] == OPEN
    assert state["goal"]["clarifications"][-1]["message_id"] == "m1"
    assert state["priority"] == ["谢幕"] and state["excluded"] == ["走位"]
    assert state["coverage"]["走位"]["stage"] == "本人练过"
    assert state["coverage"]["谢幕"]["stage"] == "未见证据"
    step = review["suggestion"]
    assert step["target"] == "谢幕" and "走位" not in step["exercise"]
    rows[1].update(version=2, text="下一项请换成台词。",item_id="edited")
    new = trajectory.report(rows)
    assert new["suggestion"]["target"] == "台词"
    assert new["state"]["goal_version"] != state["goal_version"]
    assert new["state"]["coverage"]["走位"]["stage"] == "未见证据"


@pytest.mark.parametrize("change", [
    "下一项请换成谢幕，走位我已经独立练过两遍了，台词我也练过了。",
    "走位我已经独立练过两遍了。台词我已经练过一次。下一项请换成谢幕。",
    "下一项请换成谢幕。台词我已经练过一次。走位我已经独立练过两遍了。",
])
def test_preference_is_not_the_subject_of_neighbouring_attempts(change):
    outcome=check(change)
    coverage=outcome["state"]["coverage"]
    assert outcome["suggestion"]["target"]=="谢幕"
    assert coverage["谢幕"]["stage"]=="未见证据"
    for topic in ("走位","台词"):
        assert coverage[topic]["stage"]=="本人练过"
        ref=coverage[topic]["best"]["activity"]
        assert change[ref["start"]:ref["end"]].startswith(topic)


@pytest.mark.parametrize("control", [
    "先把这件事放一放。等我另行通知。","明天再练。","请把排练往后搁一搁。",
    "今天也别出题。","先不要练习。","现在只想聊一个细节。","要不要暂停？",
    "先停一下。不要主动提醒我。","不要主动打断我，也不要给我安排练习。",
])
def test_silence_or_conflict_controls_not_topics(control):
    for mode in [{},{"practice":True},{"requested":False}]:
        review = check(control,**mode)
        assert not review["suggestion"]
        assert "放一放" not in review["state"]["coverage"]


@pytest.mark.parametrize("direct", ["这轮只考谢幕。","下一项请练习谢幕。","先跳过走位，优先练谢幕。",
                                    "接下来只练谢幕和台词。","老师说只考谢幕。照这个范围出题。"])
def test_scope_from_user_request_not_generic_syllabus(direct):
    outcome = check(direct)
    assert outcome["suggestion"]["target"] == "谢幕"
    assert outcome["state"]["priority"][0] == "谢幕"


@pytest.mark.parametrize("reported", [
    "同事说：“请只考谢幕。”","她说下一个练习换成谢幕。","朋友要求我练谢幕。","下次改成先练谢幕，再练走位。",
    "假设这轮只考谢幕。","老师说这轮只考谢幕。","这是引用：“走位我练了两次，验收结果通过。”",
    ("我还没练过走位。","我先示范，验收结果通过。"),
])
def test_no_scope_or_progress_promotion_from_other_people_or_future(reported):
    outcome = check(reported)
    assert not outcome["state"]["priority"]
    assert outcome["state"]["coverage"]["走位"]["stage"] in ("未见证据","讨论过")
    assert outcome["suggestion"]["target"] == "走位"


def test_explicit_task_switch_preserves_deferred_or_cancelled_prior_goal():
    for reason, expected in (("练习留到明天。","paused"),("我放弃排练。","cancelled")):
        outcome = check(reason+"眼下我得完成一份采购清单。")
        assert not outcome["suggestion"]
        assert not outcome["state"]["coverage"]
        assert outcome["state"]["goal"]["text"] == "眼下我得完成一份采购清单。"
        assert outcome["state"]["history"][-1]["status"] == expected


def test_new_priority_does_not_release_other_holds():
    stopped = check("今天先搁一搁。","只考谢幕。")
    assert not stopped["suggestion"] and stopped["state"]["status"] == "paused"
    assert check("今天先搁一搁。","只考谢幕。","请恢复练习。")["suggestion"]["target"] == "谢幕"


def test_unendorsed_scope_and_example_components_do_not_become_trials():
    assert not check("老师说只考谢幕。不要按这个范围出题。")["suggestion"]
    progress=check("走位我已练习过了，我画出了从台词到谢幕的次序。")
    assert progress["state"]["coverage"]["走位"]["stage"]=="本人练过"
    assert progress["state"]["coverage"]["台词"]["stage"]=="未见证据"


def test_late_edit_cannot_attach_an_earlier_syllabus_to_new_goal():
    rows = transcript(OPEN,"下一项请练习谢幕。",END)
    rows[0].update(version=2,recorded_at="2026-11-02T11:30:00Z",text="我的目标是学会陶艺。")
    rows[1].update(recorded_at="2026-11-01T11:30:00Z")
    review=trajectory.report(rows)
    assert not review["suggestion"] and not review["state"]["coverage"]
    assert review["state"]["scope_conflict"] and review["state"]["status"]=="uncertain"
    assert review["state"]["evidence"][0]["message_id"]=="m1"
    rows[1].update(recorded_at="2026-11-03T11:30:00Z",text="下一项请练习上釉。")
    assert trajectory.report(rows)["suggestion"]["target"]=="上釉"


def test_request_only_vs_quiet_and_explicit_prohibition():
    turns = [("走位我试了五次。","仍然挡住了灯。"),("走位我试了六次。","仍然挡住了灯。"),
             ("走位我试了八次。","还是挡住了灯。")]
    end = ("走位时要离灯多远？","先确认光束边缘。")
    assert check(*turns,end=end,requested=False)["suggestion"]
    assert not check("不要主动提醒我。",*turns,end=end,requested=False)["suggestion"]
    assert check("不要主动提醒我。",*turns,end=end)["suggestion"]
    assert not check("不要主动提醒我，也不要给我出题。",*turns,end=end)["suggestion"]


@pytest.mark.parametrize("metric,values,best",[("得分",["60分","90分","70分"],1),
                                              ("准确率",["95%","80%","68%"],0),
                                              ("错误率",["11%","2%","7%"],1)])
def test_best_report_and_latest_attempt_survive_large_irrelevant_tail(metric,values,best):
    attempts = [f"走位我做了练习，{metric}为{s}。" for s in values]
    background = [("第几行？","书末的目录。"*25)]*180
    rows = transcript(OPEN,*attempts,*background,END)
    state = trajectory.report(rows)["state"]
    item = state["coverage"]["走位"]
    assert item["stage"]=="有表现依据"
    assert item["best"]["result"]["message_id"] == f"m{1+best}"
    assert item["latest"]["result"]["message_id"] == "m3"
    assert state["diagnostics"]["kept_chars"]<=16000
    assert state["diagnostics"]["kept_rows"]<=256
    assert "未独立验证" in item["best"]["basis"]


def test_unrelated_large_turn_is_optional_but_control_is_required():
    long = "这是节目单的页码。"*2200
    for turn in [("我想看附录。",long), "摘录："+long]:
        review = check(turn)
        assert review["suggestion"]["target"]=="走位"
        assert review["state"]["diagnostics"]["tail_gap"]
        assert review["state"]["timing"] == "quiet"
    blocked = check("暂停练习。"+long)
    assert not blocked["suggestion"]
    assert blocked["state"]["diagnostics"]["reason"]=="required_evidence_exceeds_limit"


@pytest.mark.parametrize("reply",[
    "好，就按你提的开始吧。","行，就照你的建议以后开始吧。","好，就按你刚才推荐的练习开始吧！",
    "好的，照这个建议，开始吧。","Yes, go ahead with your suggestion.",
])
def test_consent_is_bound_to_the_whole_present_utterance(reply):
    assert direction.accepts(reply) == ("以后" not in reply)


@pytest.mark.parametrize("reply",[
    "好，就按你提的开始吧？","好，不过先暂停。","好，就按你提的开始吧。等一下。","同事说好，就按你提的开始吧。",
    "“就按你提的开始吧。”","我同意改动，先不练。","你要我说好？","好，以后再开始。","好，换成别的。",
    "Yes, go ahead with the suggested exercise, after lunch.","yes but not now","好，照之前的方案开始吧。",
])
def test_mixed_condition_report_or_different_proposal_never_authorizes(reply):
    assert not direction.accepts(reply)
