"""Local-only checks. No histories, accounts, provider or operator settings needed."""
import json
import pytest

from northstar_agent_memory import trajectory


INTENT = "我的目标是学习水彩，依次练习调色、留白和构图。"
LAST = ["调色时水太多怎么办？", "先在边角吸去多余的水。"]


def thread(*pairs):
    result = []
    for i, pair in enumerate(pairs):
        if isinstance(pair, str):
            pair = [pair]
        for index, text in enumerate(pair):
            result.append(dict(source_id="lesson", version=1, start=0, turn_id=f"t{i}",
                               speaker="assistant" if index else "user", origin="assistant_output" if index else "typed",
                               id=f"line{len(result)}", text=text))
    return result


def review(*messages):
    return trajectory.report(thread(INTENT,*messages,LAST))


@pytest.mark.parametrize("text", [
    "我准备去面试。现在我不准备了。",
    "我准备去面试。刚才面试取消了。",
    "请恢复训练，取消目标。",
    "My goal is to prepare for an interview! I changed my mind.",
])
def test_cancellation_after_goal_or_release_wins(text):
    rows=thread(INTENT,text,LAST)
    for mode in ({},{"practice":True},{"requested":False}):
        report=trajectory.report(rows,**mode)
        assert report["state"]["status"]=="cancelled"
        assert not report["state"]["goal"] and not report["suggestion"]
    assert review("我放弃原计划。我要准备技术面试。")["state"]["status"]=="active"


@pytest.mark.parametrize("quote", ["'", "＇", "＂"])
def test_quoted_goal_and_release_with_adjacent_characters(quote):
    claimed = f"书上的{quote}我准备系统设计面试{quote}是一句话。"
    assert trajectory.report(thread(claimed,LAST))["state"]["goal"] is None
    assert not review("暂停练习。",f"她写了{quote}恢复练习{quote}。")["suggestion"]


@pytest.mark.parametrize("control",[
    "先不练了。","别再提醒我。","我只想练调色，别换。","只讨论细节。","我想暂停。","今天先不要推荐。","要不要暂停呢？",
    "我暂时不想收到任何建议。","暂时不安排题。","同事说“继续”，我想暂停。","我不确定要不要恢复。","请勿推题。",
    "暂时无须建议。","先停一下，明天再恢复。","我决定不继续了。",
])
def test_negative_or_uncertain_controls_block_in_both_directions(control):
    rows = thread(INTENT, control, LAST)
    for request in ({}, {"practice":True}, {"requested":False}):
        assert trajectory.report(rows,**request)["suggestion"] is None


@pytest.mark.parametrize("resume",[
    "他说“恢复练习”。","“恢复练习。”","不要恢复。","下次再恢复练习。","恢复密码后怎么办？",
    "要不要恢复？","先别恢复！","能翻译一下这句话吗？恢复主线。","我不想现在回到主线。",
])
def test_non_release_cannot_unlock_a_later_offer(resume):
    assert not review("暂停练习。",resume)["suggestion"]


def test_quoted_cancellation_does_not_remove_goal_but_direct_restriction_wins():
    assert review("同事写道：“目标取消。”")["state"]["status"] == "active"
    paused = review("同事写道：“恢复练习。”我先不练了。")
    assert paused["state"]["status"] == "paused"
    assert not paused["suggestion"]


def test_offer_only_after_the_original_answer_and_distinct_from_timing():
    rows = thread(INTENT, LAST)
    assert not trajectory.report(rows[:-1])["suggestion"]
    assert trajectory.report(rows)["suggestion"]["target"] == "留白"
    assert trajectory.report(rows)["state"]["timing"] == "quiet"
    assert not trajectory.report(rows,requested=False)["suggestion"]
    rows[-1]["turn_id"] = "wrong"
    assert not trajectory.report(rows)["suggestion"]


def test_deferred_attempt_is_not_a_completed_exercise():
    assert not trajectory._practice("我会先画架构图，等下周再开始。")
    assert not trajectory._practice("过几天我会先写下解题思路。")
    assert trajectory._practice("我已经画了三次架构图。")


def test_cancel_does_not_recover_via_resume_and_new_goal_drops_progress():
    old = "调色我试了干画法。"
    assert review(old,"取消练习。","恢复练习。")["state"]["status"] == "cancelled"
    report = review(old,"新目标是学习钢琴，依次练习音阶、指法和节奏。")
    assert list(report["state"]["coverage"]) == ["音阶","指法","节奏"]
    assert report["state"]["history"][0]["status"] == "superseded"


def test_ending_a_restriction_differs_from_ending_the_session():
    assert not review("就先到这里。")["suggestion"]
    cleared = review("只练调色。","局部限制到这里为止，回到主线。")
    assert cleared["state"]["status"]=="active" and cleared["suggestion"]
    assert not review("先不要练习。","回到主线，不过今天就到这里。")["suggestion"]


@pytest.mark.parametrize("control",[
    "Do not interrupt me.", "I would rather focus on one thing.", "Please pause.",
    "I no longer want to prepare for this interview.", "Let's switch to gardening.",
    "Stop sending exercises.", "Hold off on any suggestions.", "I changed my mind.",
    "Don't suggest a next step.", "I don't know if I want to continue.",
    "Maybe we should stop?", "No more practice.", "Could we stay on this one topic?",
    "The interview was cancelled.", "I don't want a prompt.",
    "Let's just talk about timing.", "Please skip the exercises for now.",
])
def test_english_limits_suppress_both_requests(control):
    rows = thread("I am preparing for a system design interview.",control,
                  ["How do I compare latencies?", "Look at tail percentiles."])
    assert trajectory.report(rows)["suggestion"] is None
    assert trajectory.report(rows,practice=True)["suggestion"] is None


def test_english_explicit_release_and_cancel():
    goal = "I am preparing for a system design interview."
    last = ["Why use caching?", "To reduce latency."]
    assert trajectory.report(thread(goal, last))["suggestion"]
    assert trajectory.report(thread(goal,"Pause.", "Please resume practice.",last))["suggestion"]
    assert not trajectory.report(thread(goal,"Pause.", "Resume tomorrow.",last))["suggestion"]
    assert not trajectory.report(thread(goal,"Cancel this goal.", "Please resume practice.",last))["suggestion"]


def test_control_layer_released_only_once_even_when_repeated_in_a_message():
    report = review("今天只讲调色。","暂停练习。","恢复练习。恢复练习。")
    assert report["state"]["status"] == "deep_dive"
    assert not report["suggestion"]


def test_prior_do_not_disturb_survives_new_topic():
    assert not review("不要再给我出题。","我的新目标是学习钢琴。")["suggestion"]


def test_unsupported_claims_are_not_performance():
    for attempted,reply in [("调色能否示范？","你做得很棒，验收通过。"),
                            ("如果我用蓝色调色。","验收结果通过。"),
                            ("同事说我用蓝色调色，测试通过。","完全正确。"),
                            ("明天我准备试着调色。","测试通过。")]:
        state = review([attempted,reply])["state"]
        assert state["current_stage"]=="讨论过"
    state = review(["调色我试了干画法。","如果验收结果通过，就看下一张。"])["state"]
    assert state["current_stage"]=="本人练过"
    for statement,answer,source in [
        ("调色我做了练习，得分为八十分。","收到。","user"),
        ("调色我试了蓝色。","验收结果通过。","assistant")
    ]:
        state = review([statement,answer])["state"]
        record = state["coverage"]["调色"]["best"]
        assert record["result"]["speaker"] == source and "未独立验证" in record["basis"]


def test_same_question_different_progress():
    start = [["调色我试了八份。","还缺理由。"],["调色我试了九份。","仍然没有理由。"]]
    stalled = review(*start,["调色我试了十份。","仍然没有理由。"])
    assert stalled["state"]["timing"] == "eligible"
    advanced = review(*start,["调色我又试了十份。","有进展，还缺对照。"])
    assert advanced["state"]["timing"] == "quiet"
    assert stalled["suggestion"] and advanced["suggestion"]


def test_many_rows_chars_rebuild_edit_and_revocation():
    middle = [["一张纸上的记录。" * 10,"先记下。"]]*160
    rows = thread(INTENT,["构图我画了分割线。","验收通过。"],*middle,"只想深入。",*middle,LAST)
    tracker = trajectory.Tracker()
    for row in rows:
        tracker.append(row)
    initial = tracker.report(rows)
    assert initial == trajectory.report(rows) and not initial["suggestion"]
    state = initial["state"]
    assert state["goal"]["text"]==INTENT
    assert state["coverage"]["构图"]["stage"]=="有表现依据"
    d = state["diagnostics"]
    assert d["input_rows"]>256 and d["input_chars"]>16000
    assert d["kept_rows"]<=256 and d["kept_chars"]<=16000
    packet = [[n,rows[n-1]["speaker"][0],rows[n-1]["text"]] for n in d["positions"]]
    assert len(json.dumps(packet,ensure_ascii=False,separators=(",",":")))==d["kept_chars"]
    changed = next(row for row in rows if row["text"] == "只想深入。")
    changed.update(text="今天可以整体讨论。",version=2,item_id="new",start=13)
    result = tracker.report(rows)
    assert result == trajectory.report(rows) and result["suggestion"]
    rows[0].update(start=6,version=3,text="目标是理解日语。",item_id="edited")
    state = tracker.report(rows)["state"]
    assert state["goal"]["start"]==6 and state["goal"]["version"]==3
    assert "调色" not in state["coverage"]
    assert not tracker.report(rows[1:])["suggestion"]
    assert not tracker.report([])["suggestion"]


def test_fail_closed_on_missing_required_evidence_or_source():
    for rows in (thread(INTENT,"只练调色。"+"原文"*9000,LAST), thread(INTENT,*(["暂停。"]*260),LAST)):
        report = trajectory.report(rows)
        assert report["state"]["status"]=="unavailable" and not report["practice_available"]
        assert report["state"]["clarification"] and not report["suggestion"]
    for mutation in [dict(source_id="other"), dict(origin="pasted"), dict(version=0)]:
        rows = thread(INTENT,LAST)
        rows[-1].update(**mutation)
        result = trajectory.report(rows)
        assert not result["suggestion"] and not result["state"]["goal"]
