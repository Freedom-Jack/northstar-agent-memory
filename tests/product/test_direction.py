"""Development regressions for the stateless, source-bound direction reader."""
import json

import pytest

from northstar_agent_memory import direction


def transcript(*pairs):
    rows = []
    for index, pair in enumerate(pairs):
        for speaker, text in zip(("user", "assistant"), pair):
            rows.append({
                "source_id": "fixture", "id": f"m{len(rows)}", "version": 1, "turn_id": str(index),
                "speaker": speaker, "origin": "typed" if speaker == "user" else "assistant_output", "text": text,
            })
    return rows


ORAL = "下周我要去面 AI 系统设计，陪我整体过一遍，帮我留意还有哪些没覆盖。"
TRIALS = [
    ("检索我先取八个候选。", "只给了数量，缺少取舍。"),
    ("检索我试十二个候选。", "仍没有解释。"),
    ("检索我取九个候选。", "还是缺少理由。"),
]
LAST = ("检索候选数怎么选？", "一起比较延迟和遗漏。")


def ask(*turns, requested=False):
    return direction.report(transcript(*turns), requested=requested)


def test_identical_last_turn_depends_on_progress_and_suggested_scope():
    first = ask((ORAL,), TRIALS[0], LAST)
    stalled = ask((ORAL,), *TRIALS, LAST)
    earlier = ask((ORAL,), ("架构练习，我画了请求路径。", "还要补充降级。"), *TRIALS, LAST)
    assert not first["suggestion"]
    assert stalled["state"]["goal"]["text"] == ORAL
    assert stalled["state"]["coverage_basis"] == "suggested"
    assert stalled["suggestion"]["target"] == "架构"
    assert stalled["suggestion"]["exercise"].startswith("请把刚才的检索")
    assert earlier["state"]["coverage"]["架构"]["stage"] == "本人练过"
    assert earlier["suggestion"]["target"] == "评估"
    assert len(earlier["suggestion"]["evidence"]) == 3
    json.dumps(earlier)


def test_ordered_plan_and_inferred_areas_are_distinct():
    ordered = "这次请帮我准备系统设计面试，先练架构，接着练上线，最后看评估。"
    stated = ask((ordered,), ("架构我画了请求路径。", "已记录。"), ("下一步？", "好。"), requested=True)
    assert stated["state"]["coverage_basis"] == "stated"
    assert stated["suggestion"]["target"] == "上线"
    proposed = ask((ORAL,), ("题目有并发和隐私要求。", "可以先讨论。"), requested=True)
    assert proposed["state"]["coverage_basis"] == "suggested"
    assert {"容量","数据权限"} <= proposed["state"]["coverage"].keys()
    assert "建议" in proposed["suggestion"]["action"]


def test_collaborator_suggestions_and_pastes_are_not_user_goals_or_achievements():
    rows = transcript(
        (ORAL, "我的目标是学习法语。"),
        ("架构是什么？", "架构你已经完全掌握，验收结果通过。"),
        ("我的目标是改写文档。", "收到。"),
        ("“我的目标是学琴。”", "收到。"),
        ("转发一段对话。我的目标是停止备考。", "好。"),
        ("请总结：我想准备系统设计面试。", "好。"),
        ("下一步？", "看看。"),
    )
    rows[4]["origin"] = "pasted"
    report = direction.report(rows, requested=True)
    assert report["state"]["goal"]["text"] == ORAL
    assert report["state"]["coverage"]["架构"]["stage"] == "讨论过"
    assert report["suggestion"]["target"] == "架构"


@pytest.mark.parametrize("prompt", [
    "请帮我翻译这句英文：I am preparing for a system design interview.",
    "My coworker said she is preparing for a system design interview.",
    "我下周没有面试，只是帮朋友准备系统设计面试。",
    "Could you translate this: I am preparing for a system design interview?",
    "I am not preparing for a system design interview.",
    "我的同事说：我要去面 AI 系统设计，陪我练习。",
    "我想帮同事准备系统设计面试。",
    "I want to prepare my friend for a system design interview.",
    "她有一场系统设计面试，请陪她练习。",
])
def test_other_people_translation_and_denial_are_not_personal_goals(prompt):
    report = ask((prompt, "收到。"), requested=True)
    assert report["state"]["goal"] is None and report["suggestion"] is None


@pytest.mark.parametrize("prompt", [
    "I am preparing for a system design interview.",
    "Please help me prepare for a system design interview.",
    "我下周有一场系统设计面试，陪我整体过一下。"
])
def test_first_person_interview_goals_keep_their_source(prompt):
    report = ask((prompt, "收到。"), requested=True)
    assert report["state"]["goal"]["text"] == prompt and report["suggestion"]


@pytest.mark.parametrize("feedback", [
    "你回答得好，已经非常熟练。", "如果验收结果通过，就继续。", "验收结果通过了吗？", "测试未通过。"
])
def test_praise_and_counterfactuals_cannot_establish_a_result(feedback):
    state = ask((ORAL,), ("架构我画了服务边界。", feedback))["state"]
    assert state["coverage"]["架构"]["stage"] == "本人练过"


def test_clipping_does_not_pair_a_response_to_an_unrelated_turn():
    rows = transcript((ORAL,), ("架构我画了服务边界。", "验收结果通过。"))
    rows[-1]["turn_id"] = "different"
    entry = direction.report(rows)["state"]["coverage"]["架构"]
    assert entry["stage"] == "本人练过" and "feedback" not in entry["best"]


def test_rated_result_and_regression_have_separate_sources():
    report = ask(
        ("我的目标是优化教学海报，依次检查配色、内容和格式。",),
        ("配色我试了高对比度。", "测试通过，正确率为九十分。"),
        ("配色我调浅了底色。", "正确率降到七十分。"),
        ("配色我又调浅了一点。", "正确率下降到五十分。"),
        ("配色还需要调整吗？", "可以试试别的底色。"),
    )
    entry = report["state"]["coverage"]["配色"]
    assert entry["best"]["result"]["message_id"] == "m2"
    assert entry["best"]["result"]["speaker"] == "assistant"
    assert "未独立验证" in entry["best"]["basis"]
    assert entry["latest"]["result"]["message_id"] == "m6"
    assert entry["latest"]["trend"] == "declining"
    assert "正确率" in report["suggestion"]["exercise"]
    assert report["suggestion"]["kind"] == "compare"


def test_progress_and_negative_metrics_are_not_a_regression():
    report = ask(
        (ORAL,), *TRIALS[:2],
        ("检索我试了十五个，比较了漏召率和延迟。", "已经有改善，仍缺长尾样本。"),
        LAST,
    )
    assert report["suggestion"] is None
    report = ask((ORAL,), ("检索我先试了一下。","测试通过。"),
                 ("检索我改了两次。","延迟下降了。"), ("检索我试了缓存。","耗时下降了。"), LAST)
    assert report["suggestion"] is None


@pytest.mark.parametrize("control", [
    "先别推进，今天我只想深挖。", "暂停面试准备。", "临时探索一下，之后再回主线。",
    "别再提醒。", "先不要。", "暂停，过两天再恢复。",
])
def test_restriction_survives_long_turns_and_is_ended_only_by_user(control):
    initial = [(ORAL,), (control, "回到主线。"), ("背景。" * 5_000,)] + TRIALS
    stopped = ask(*initial, LAST, requested=True)
    assert not stopped["suggestion"]
    assert stopped["state"]["goal"]["text"] == ORAL
    assert "ended_by" not in stopped["state"]["constraints"][0]
    resumed = ask(*initial, ("取消刚才的限制，回到主线。",), LAST)
    assert resumed["state"]["constraints"][0]["ended_by"]["speaker"] == "user"
    assert resumed["suggestion"]["target"] == "架构"


def test_many_controls_and_explicit_goal_change():
    sequence = [(ORAL,), *((f"第{i}轮先别切换。",) for i in range(42))]
    state = ask(*sequence, *TRIALS, LAST)["state"]
    assert len(state["constraints"]) == 42
    changed = ask(*sequence, *TRIALS, ("目标换成理解木材。",), LAST)
    assert changed["state"]["goal_version"] != state["goal_version"]
    assert not changed["state"]["constraints"]
    assert "检索" not in changed["state"]["coverage"] and not changed["suggestion"]


def test_version_and_range_follow_the_selected_edition():
    rows = transcript(("  我的目标是理解声波。详细解释示例。",))
    rows[0].update(start=7, item_id="i", version=2)
    state = direction.report(rows)["state"]
    goal = state["goal"]
    assert goal["start"] == 9 and goal["end"] == 9 + len(goal["text"])
    assert goal["item_id"] == "i" and goal["version"] == 2
    rows[0]["version"] = 3
    assert direction.report(rows)["state"]["goal_version"] != state["goal_version"]
    assert direction.report([])["state"]["goal"] is None


@pytest.mark.parametrize("reply", ["好", "行，开始吧。", "好的，请开始下一题！", "好，就按你说的做", "Yes, go ahead."])
def test_whole_affirmative(reply):
    assert direction.accepts(reply)


@pytest.mark.parametrize("reply", [
    "好？", "好，但我改了主意", "好。先别开始", "好，换别的吧。", "我说“好”。", "先暂停。", "拒绝", "yes?","可以吗",
])
def test_mixed_or_quoted_text_never_accepts(reply):
    assert not direction.accepts(reply)


def test_explicit_requests_are_separate_from_timing():
    assert direction.requested("下一步")
    assert direction.requested("整体还有哪些空白？")
    assert direction.requested("我还缺什么？")
    assert not direction.requested(ORAL)
    assert not direction.requested("先不想知道下一步。")
    assert not direction.requested("下一步先别提。")
    assert not direction.requested("我的下一步是看文档。")
    assert not direction.requested("他问：下一步是什么？")
    assert ask((ORAL,), requested=True)["suggestion"]["target"] == "架构"
    assert not ask(("你好。","你好。"), requested=True)["suggestion"]
