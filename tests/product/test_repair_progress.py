"""Synthetic event proposals exercise local checks only, never a real model."""
import json

import pytest

from northstar_agent_memory import progress


def thread(*turns):
    result = []
    for k, pair in enumerate(turns, 1):
        for i, text in enumerate(pair):
            result.append(dict(id=f"msg-{len(result)+1}", source_id="private-source", turn_id=f"t-{k}",
                               speaker="assistant" if i else "user", origin="assistant_output" if i else "typed",
                               version=1, text=text))
    return result


def event(n, kind, topic="", quote=""):
    return dict(n=n, kind=kind, topic=topic, quote=quote)


def proposal(*events, **fields):
    result = dict(events=list(events), plan=["辨音", "节奏"], current="辨音", decision="shadow",
                  target="节奏", action="愿意试一段拍手练习吗？",
                  exercise="四拍里第二拍休止，请写出四拍里哪几拍应该拍手。")
    return {**result, **fields}


GOAL = "我想把这首歌排好。先练辨音，再练节奏。"
LAST = ("这两个音怎么分？", "留意起音。")
PRACTICE = [("我猜是低音。", "没给辨别依据。"),
            ("我改选高音。", "仍没指出区别。"),
            ("我还是选低音。", "还缺理由。")]
TRACK = [event(1, "goal"), event(2, "try", "辨音"), event(4, "stuck", "辨音"),
         event(6, "stuck", "辨音"), event(8, "talk", "辨音")]


def test_full_utterances_without_internal_keys_and_strict_schema():
    messages = thread((GOAL,), *PRACTICE, LAST)
    packet = progress.packet(messages)
    assert packet["data"][0] == [1, "u", GOAL]
    assert packet["data"][-1] == [9, "a", LAST[1]]
    assert "private-source" not in json.dumps(packet)
    root = packet["schema"]
    for schema in (root, root["properties"]["events"]["items"]):
        assert set(schema["properties"]) == set(schema["required"])
        assert schema["additionalProperties"] is False


def test_requested_exercise_keeps_same_source_rows_schema_and_vetoes():
    rows = thread((GOAL, "了解。"), ("先不练。",), LAST)
    first = progress.packet(rows)
    practice = progress.practice_packet(rows)
    assert first["system"] != practice["system"]
    assert practice["schema"] == first["schema"]
    assert practice["data"] == first["data"]
    assert practice["data"][2] == [3, "u", "先不练。"]
    for events in ([], [event(1, "goal"), event(3, "pause")], [event(1, "goal"), event(3, "uncertain")]):
        assert not progress.resolve(rows, proposal(*events, decision="ask"))["suggestion"]
    with pytest.raises(ValueError):
        progress.practice_packet(thread(("长" * 16_001,)))


def test_later_clarification_binds_selected_edition_without_losing_prior_intent():
    rows = thread(("下周有一场，能陪我排一下吗？", "是哪一类？"), (GOAL,))
    rows[-1].update(start=7, item_id="new-edition", version=2)
    parsed = proposal(event(1, "goal"), event(3, "clarify", quote=GOAL[10:]))
    result = progress.resolve(rows, parsed)
    state = result["state"]
    assert state["goal"]["text"] == rows[0]["text"]
    detail, = state["goal"]["clarifications"]
    assert (detail["start"], detail["end"]) == (17, 7 + len(GOAL))
    assert detail["version"] == 2 and detail["item_id"] == "new-edition"
    assert state["coverage_basis"] == "stated"
    rows[-1]["version"] += 1
    assert state["goal_version"] != progress.resolve(rows, parsed)["state"]["goal_version"]


def test_same_question_first_attempt_stall_and_progress():
    rows = thread((GOAL,), *PRACTICE, LAST)
    result = progress.resolve(rows, proposal(*TRACK), requested=False)
    assert result["suggestion"]["target"] == "节奏"
    assert result["suggestion"]["exercise"] != result["suggestion"]["action"]
    assert len(result["suggestion"]["evidence"]) == 3
    assert result["state"]["current_stage"] == "本人练过"
    first = thread((GOAL,), PRACTICE[0], LAST)
    parsed = proposal(*TRACK[:2], event(4, "talk", "辨音"))
    assert progress.resolve(first, parsed)["suggestion"]
    assert not progress.resolve(first, parsed, requested=False)["suggestion"]
    better = thread((GOAL,), *PRACTICE[:2], ("我按起音区分了。", "现在有依据了。"), LAST)
    parsed = proposal(*TRACK[:3], event(6, "advance", "辨音"), TRACK[4])
    assert not progress.resolve(better, parsed, requested=False)["suggestion"]
    assert not progress.resolve(rows, proposal(*TRACK, decision="ask"), requested=False)["suggestion"]
    rows[-1]["turn_id"] = "other"
    assert not progress.resolve(rows, proposal(*TRACK), requested=False)["suggestion"]


@pytest.mark.parametrize("kind", ["pause", "deep_dive", "decline", "explore", "uncertain"])
def test_user_controls_override_model_action_until_an_explicit_release(kind):
    rows = thread((GOAL,), ("今天先停。",), ("整理材料。" * 300,), ("现在恢复。",), LAST)
    active = [event(1, "goal"), event(2, kind)]
    result = progress.resolve(rows, proposal(*active))
    assert not result["suggestion"]
    assert result["state"]["constraints"][0]["id"] == "msg-2"
    released = progress.resolve(rows, proposal(event(4, "resume"), *active))
    if kind == "uncertain":
        assert released["suggestion"] is None
    else:
        assert released["state"]["constraints"][0]["ended_by"]["id"] == "msg-4"
        assert released["suggestion"]


def test_releasing_one_limit_cannot_clear_other_limits():
    rows = thread((GOAL,), ("只谈一个音。",), ("暂时停下来。",), ("恢复练习。",))
    parsed = proposal(event(1, "goal"), event(2, "deep_dive"), event(3, "pause"), event(4, "resume"))
    result = progress.resolve(rows, parsed)
    assert result["state"]["status"] == "deep_dive"
    assert not result["suggestion"]


def test_duplicate_or_split_resume_in_one_message_cannot_clear_two_limits():
    rows = thread((GOAL,), ("只练辨音。",), ("先停一下。",), ("恢复练习。现在继续。",))
    for second in ("恢复练习。", "现在继续。"):
        parsed = proposal(event(1, "goal"), event(2, "deep_dive"), event(3, "pause"),
                          event(4, "resume", quote="恢复练习。"), event(4, "resume", quote=second))
        report = progress.resolve(rows, parsed)
        assert report["state"]["status"] == "deep_dive" and not report["suggestion"]
        previous, latest = report["state"]["constraints"]
        assert "ended_by" not in previous and latest["ended_by"]["id"] == "msg-4"


def test_source_offsets_take_priority_over_model_event_order():
    rows = thread((GOAL+"今天先别出题。",))
    parsed = proposal(event(1, "pause", quote="今天先别出题。"), event(1, "goal", quote=GOAL))
    report = progress.resolve(rows, parsed)
    assert report["state"]["goal"]["text"] == GOAL
    assert report["state"]["status"] == "paused" and not report["suggestion"]


def test_overlapping_goal_and_cancellation_abstain_but_nested_pause_survives():
    rows = thread((GOAL,), ("演出取消了。我现在想学速写，先别出题。",))
    cancel = event(2, "cancel", quote="演出取消了。")
    for quote in ("演出取消了。", "取消了。"):
        report = progress.resolve(rows, proposal(event(1, "goal"), cancel, event(2, "goal", quote=quote)))
        assert not report["state"]["goal"] and not report["suggestion"]
    new = "我现在想学速写，先别出题。"
    parsed = proposal(event(1, "goal"), event(2, "pause", quote="先别出题。"),
                      event(2, "goal", quote=new), cancel)
    report = progress.resolve(rows, parsed)
    assert report["state"]["goal"]["text"] == new
    assert report["state"]["history"][0]["status"] == "cancelled"
    assert report["state"]["status"] == "paused" and not report["suggestion"]


def test_cancel_is_terminal_until_another_goal_and_clears_old_progress():
    rows = thread((GOAL,), PRACTICE[0], ("排练取消了。",), ("恢复。",))
    old = [*TRACK[:2], event(4, "cancel"), event(5, "resume")]
    stopped = progress.resolve(rows, proposal(*old))
    assert stopped["state"]["status"] == "cancelled"
    assert stopped["state"]["goal"] is None and not stopped["suggestion"]
    new = rows + thread(("现在请帮我做一次朗读训练。",))
    new[-1].update(id="new", turn_id="new")
    moved = progress.resolve(new, proposal(*old, event(6, "goal")))
    assert moved["state"]["current_stage"] == "未见证据"
    assert moved["state"]["coverage_basis"] == "suggested"
    assert moved["state"]["history"][0]["ended_by"]["id"] == "msg-4"
    assert moved["state"]["goal"]["id"] == "new"
    assert "建议" in moved["suggestion"]["reason"]


def test_attributed_results_require_same_turn_user_attempt_and_distinguish_latest():
    rows = thread((GOAL,), ("第一版我试唱了。", "五人有四人听对。"),
                  ("第二版换了调。", "只剩三人听对。"), ("第三版我又调高了。", "只剩两人。"), LAST)
    parsed = proposal(event(1, "goal"), event(2, "try", "辨音"), event(3, "reported", "辨音"),
                      event(4, "try", "辨音"), event(5, "declining", "辨音"),
                      event(6, "try", "辨音"), event(7, "declining", "辨音"), event(8, "talk", "辨音"),
                      target="辨音", action="要比较初版与第三版吗？",
                      exercise="只保留调高这一项差异，如何比较初版和第三版的听对人数？")
    result = progress.resolve(rows, parsed, requested=False)
    status = result["state"]["coverage"]["辨音"]
    assert status["stage"] == "有表现依据"
    assert status["best"]["result"]["id"] == "msg-3"
    assert status["latest"]["result"]["id"] == "msg-7"
    assert "未独立验证" in status["latest"]["basis"]
    assert result["suggestion"]["kind"] == "compare"
    rows[2]["turn_id"] = "unrelated"
    assert not progress.resolve(rows, parsed, requested=False)["suggestion"]


def test_assistant_explanation_and_praise_do_not_establish_user_performance():
    rows = thread((GOAL,), ("请先示范一遍。", "我示范了整首，你很棒。"))
    parsed = proposal(event(1, "goal"), event(2, "talk", "辨音"), event(3, "reported", "辨音"))
    result = progress.resolve(rows, parsed)
    assert result["state"]["current_stage"] == "讨论过"
    assert result["state"]["coverage"]["节奏"]["stage"] == "未见证据"


def test_unresolved_discussion_is_not_evidence_of_practice():
    rows = thread((GOAL,), ("示范一下。", "听我唱。"), ("能再示范吗？", "我再唱一遍。"),
                  ("还是没听明白。", "注意开头。"), LAST)
    parsed = proposal(event(1, "goal"), event(2, "talk", "辨音"), event(3, "talk", "辨音"),
                      event(4, "repeat", "辨音"), event(6, "stuck", "辨音"), event(7, "stuck", "辨音"),
                      event(8, "talk", "辨音"), current="听觉训练")
    result = progress.resolve(rows, parsed, requested=False)
    assert result["state"]["current_topic"] == "辨音"
    assert result["state"]["current_stage"] == "讨论过"
    assert len(result["suggestion"]["evidence"]) == 3
    assert all(e["activity"]["speaker"] == "user" for e in result["suggestion"]["evidence"])


def test_local_answer_does_not_double_as_an_overall_user_goal():
    rows = thread(("我选低音。", "为什么？"), LAST)
    parsed = proposal(event(1, "goal", quote=rows[0]["text"]), event(1, "talk", "辨音"))
    result = progress.resolve(rows, parsed)
    assert not result["state"]["goal"] and not result["suggestion"]
    rows[0]["text"] = GOAL + "我选低音。"
    separate = proposal(event(1, "goal", quote=GOAL), event(1, "try", "辨音", "我选低音。"))
    assert progress.resolve(rows, separate)["state"]["current_stage"] == "本人练过"


@pytest.mark.parametrize("bad", [
    event(2, "goal"), event(2, "resume"), event(2, "try", "辨音"), event(1, "goal", quote="无此原文"),
    event(1, "goal", quote="练"), event(0, "goal"), event(3, "goal"), event(True, "goal"),
    event(1, "invalid"), {}, "text",
])
def test_invalid_evidence_never_gives_an_offer(bad):
    result = progress.resolve(thread((GOAL, "我建议换个目标。")), proposal(event(1, "goal"), bad))
    assert not result["suggestion"]
    assert result["state"]["goal"] is None


@pytest.mark.parametrize("fields", [
    dict(action="同意。"), dict(action="要试吗？要不要我代办？"), dict(target="辨音"),
    dict(exercise="要开始吗？"), dict(exercise="https://example.com"), dict(exercise="试试\n多行"),
])
def test_unknown_exercise_or_already_attempted_target_is_blocked(fields):
    assert not progress.resolve(thread((GOAL,), *PRACTICE, LAST), proposal(*TRACK, **fields))["suggestion"]


def test_abstain_and_leave_no_offer_if_model_unavailable_or_thread_is_ambiguous():
    rows = thread((GOAL,), ("暂时只看辨音。",), ("今天不再继续。",))
    offline = progress.local(rows)
    assert not offline["suggestion"] and offline["state"]["clarification"]
    assert [x["id"] for x in offline["state"]["evidence"]] == [r["id"] for r in rows]
    assert "clarification" not in progress.local(rows, requested=False)["state"]
    for change in (dict(text="讲义" * 10000), dict(source_id="different"), dict(origin="pasted")):
        changed = rows[:-1] + [{**rows[-1], **change}]
        with pytest.raises(ValueError):
            progress.packet(changed)
        result = progress.resolve(changed, proposal(event(1, "goal")))
        assert result["state"]["status"] == "unavailable" and not result["suggestion"]
        if "text" not in change:
            assert "evidence" not in result["state"]


@pytest.mark.parametrize("extra", [[("讲义" * 8100,)], [("继续讨论。",)] * 255])
def test_over_limit_keeps_all_authorized_user_ranges_without_any_action(extra):
    rows = thread((GOAL,), ("先不练了。", "知道了。"), *extra)
    rows[1].update(version=2, item_id="revision", start=13)
    result = progress.resolve(rows, proposal(event(1, "goal")))
    assert result["state"]["status"] == "unavailable" and not result["suggestion"]
    refs = result["state"]["evidence"]
    assert [r["id"] for r in refs] == [r["id"] for r in rows if r["speaker"] == "user"]
    assert (refs[1]["version"], refs[1]["start"], refs[1]["end"]) == (2, 13, 13 + len(rows[1]["text"]))
    assert all("text" not in r for r in refs)
