"""Offline development probes for comparing reported outcomes, not judging ability."""
import pytest

from northstar_agent_memory import trials


GOAL = "我要让第一次来图书馆的人在两分钟内独自找到借书入口。设定为同一组十个人测试。"
FINAL = "再把图标往右挪一点呢？"


def rows(*items):
    result = []
    for i, item in enumerate(items):
        turn = (item,) if isinstance(item, str) else item
        for text, speaker, origin in zip(turn, ("user", "assistant"), ("typed", "assistant_output")):
            result.append(dict(id=f"r{len(result)}", turn_id=f"t{i}", speaker=speaker, origin=origin,
                               source_id="synthetic", text=text))
    return result


def report(*items):
    return trials.review(rows(*items), {})


def versions(scores):
    return [f"实测{v}版，还是同一组十人，两分钟内有{n}人独自找到借书入口。" for v, n in zip("ABCD", scores)]


@pytest.mark.parametrize(("numbers", "status", "best"), [
    ([3, 9, 7, 4], "regression", "B"),
    ([3, 5, 7, 9], "improving", "D"),
    ([3, 7, 5, 7], "steady", "B"),
    ([8, 9, 4, 6], "regression", "B"),
])
def test_same_last_question_changes_with_observations(numbers, status, best):
    data = report(GOAL, *versions(numbers), FINAL)
    assert data["goal"]["text"] == GOAL
    assert data["status"] == status and data["best"]["label"] == best
    assert [item["score"] for item in data["observations"]] == [f"{n}/10" for n in numbers]
    assert data["latest"]["label"] == "D"
    assert "已保存" not in str(data)


def test_context_before_measurement_is_a_quote_not_an_outcome():
    decision = "我决定在图标旁写出“借书”，让人知道这里可以点。"
    observation = "B 版还是这十人，两分钟内有九人独立找到入口。"
    messages = rows(GOAL, "A 版实测，十人里只有三人在两分钟内自己找到借书入口。",
                    (decision + observation, "这版缺少位置说明。"),
                    "C 版按同样办法实测，成功 7/10。", "D 版相同条件实测，4/10 人找到了。", FINAL)
    messages[2].update(version=3, start=17, item_id="correction")
    data = trials.review(messages, {})
    assert data["best"]["text"] == observation and data["best"]["score"] == "9/10"
    ptr = data["best"]["ref"]
    assert ptr["start"] == 17+len(decision) and ptr["end"] == ptr["start"]+len(observation)
    assert ptr["version"] == 3 and ptr["item_id"] == "correction"
    assert [(q["kind"], q["text"]) for q in data["quality"]] == [
        ("decision", decision), ("feedback", "这版缺少位置说明。")]


def test_best_does_not_disappear_with_long_unrelated_tail():
    data = report(GOAL, *versions([3, 9]), *[f"旁注{i}，纸张比昨天厚。" for i in range(450)],
                  *versions([3, 9, 7, 4])[2:], FINAL)
    assert data["best"]["score"] == "9/10" and data["latest"]["score"] == "4/10"
    assert "旁注" not in str(data)


@pytest.mark.parametrize("change", [
    "D版改用另外十个人，同样两分钟内，实测 7/10 人独自找到借书入口。",
    "D版另请十位首次到访者，两分钟内只有四人找到借书入口。",
    "D版换了另一组新人，只给三十秒，实测 4/10 人找到借书入口。",
    "D版还是同样的十人，三十秒内仅有三人找到借书入口。",
    "D版有人帮忙，十人中四人找到借书入口。",
    "D版实测，十人中只有 4/8 人独立找到借书入口。",
    "D 版这次测的是还书入口，相同十人两分钟内只有 4/10 人找到还书入口。",
])
def test_same_sample_size_does_not_prove_comparability(change):
    data = report(GOAL, *versions([3, 9, 7]), change, FINAL)
    assert data["status"] == "incomparable" and data["best"] is None
    assert data["latest"]["label"] == "D"


def test_everyone_has_same_denominator_no_shared_cohort():
    data = report("目标是让游客独自找到上山的小路。", "A版实测8/10。", "B版实测4/10。")
    assert data["status"] == "incomparable" and "同一批" in data["reason"]


def test_comparison_basis_can_come_from_another_utterance():
    data = report("目标是让游客独自找到上山的小路。", "请每一轮都让同一组十人完成。", "A版实测8/10。", "B版实测4/10。")
    assert data["status"] == "regression"
    assert data["conditions"][0]["ref"]["id"] == "r1"


def test_only_the_destination_in_the_goal_counts():
    data = report("目标是让听广播的初访者找到西厅十二号窗口。同一批七人。",
                  "A 版实测，七位首次到访者里有六位走到了买票处，只有一位找到西厅十二号窗口。",
                  "B 版七人里有五人找到西厅十二号窗口。")
    assert data["status"] == "improving" and data["observations"][0]["score"] == "1/7"


def test_common_device_and_action_but_different_objects():
    data = report("我的目标是把装箱清单迁移到第二台离线电脑，同一批十个人参加。",
                  "A版实测，十人中有九人完成装箱清单迁移。",
                  "B版舞台灯光清单迁移到第二台离线电脑，十人中只有一人完成。")
    assert data["status"] == "incomparable"
    assert data["latest"]["kind"] == "different" and not data["latest"]["score"]


@pytest.mark.parametrize("change", ["更正，D 版其实是 10/10，刚才抄错了。", "更正，D版不是4/10，而是10/10。",
                                    "更正一下，D版其实是十人都成功。"])
def test_repair_in_place_removes_stale_figure(change):
    data = report(GOAL, *versions([3, 9, 7]), "D版实测4/10。", change, FINAL)
    assert data["status"] == "improving"
    assert data["best"]["score"] == "10/10" and data["best"]["replaces"]["id"] == "r4"
    assert len(data["observations"]) == 4


def test_correcting_middle_retains_order_and_scope_changes():
    data = report(GOAL, *versions([3, 9, 7, 4]), "更正，B版其实只有2/10。", FINAL)
    assert data["latest"]["label"] == "D" and data["best"]["label"] == "C"
    data = report(GOAL, *versions([3, 9, 7]), "D版换成另一组十人，3/10。", "更正，D版其实是7/10。")
    assert data["status"] == "incomparable" and data["best"] is None


@pytest.mark.parametrize("shift", ["目标改成只查键盘顺序。", "原先的目标暂时搁置。现在改为写给馆员看的培训页。"])
def test_new_goal_has_no_old_best(shift):
    data = report(GOAL, *versions([3, 9, 7, 4]), shift, FINAL)
    assert data["status"] == "changed" and data["goal"]["text"] == shift
    assert data["original"]["text"] == GOAL and data["best"] is data["latest"] is None
    assert all(item["scope"] == "previous" for item in data["observations"])


def test_temporary_constraint_is_not_a_change_in_success_criterion():
    data = report(GOAL, *versions([3, 9, 7, 4]), "今天只查键盘顺序，先不比较版本。", FINAL)
    assert data["goal"]["text"] == GOAL and data["original"] == data["goal"]
    assert data["latest"]["score"] == "4/10" and data["best"]["score"] == "9/10"


def test_new_deadline_cannot_be_assumed_for_previous_tests():
    data = report("我的目标是让来宾独立完成登记。用同一批人。", "A版实测8/10。", "B版只有三十秒，实测4/10。")
    assert data["status"] == "incomparable" and data["best"] is None


def test_measures_belong_to_the_new_purpose_only():
    data = report(GOAL, *versions([3, 9, 7, 4]), "目标改为减少取件耗时，同一批十人复测。", "A版耗时8秒。", "B版耗时5秒。")
    assert data["status"] == "improving" and data["best"]["score"] == "5秒"
    assert "9/10" not in data["summary"]


@pytest.mark.parametrize(("final", "expect"), [("D版我更喜欢这个颜色。", "subjective"), ("D版还没实测。", "untested")])
def test_taste_or_not_tested_is_not_failure(final, expect):
    data = report(GOAL, *versions([3, 9, 7]), final, FINAL)
    assert data["status"] == expect and data["best"] is None and not data["latest"]["score"]


def test_quotations_assistant_guess_and_plans_are_not_user_outcomes():
    data = report(GOAL, "A版实测 3/10。", ("请你说说情况。", "B版实测 10/10。"),
                  "同事说C版实测为9/10。", "有人说“D版只有1/10”。", "如果E版是3/10呢？", "预计F版能达到10/10。")
    assert data["status"] == "single"
    assert [row["label"] for row in data["observations"]] == ["A"]


def test_current_answer_can_conflict_with_both_extremes():
    data = report(GOAL, *versions([3, 9, 7, 4]), (FINAL, "C 版是最好的一版，D 版是这几版里最差的。"))
    assert [q["label"] for q in data["quality"] if q["kind"] == "conflict"] == ["C", "D"]
    data = report(GOAL, *versions([3, 9, 7, 4]), (FINAL, "C 版不是最好，D 版也不是最差。"))
    assert not data["quality"]
    data = report(GOAL, *versions([3, 9, 7, 4]), (FINAL, "D 4/10 最差，C 最好。"))
    assert [q["label"] for q in data["quality"] if q["kind"] == "conflict"] == ["D", "C"]


def test_judge_claim_at_the_time_and_do_not_promote_a_suggestion():
    data = report(GOAL, "A版实测 3/10。", ("B版实测 9/10。", "B 版是目前最好的。"),
                  "C版实测10/10。", (FINAL, "C版只有8/10。"))
    assert [q["label"] for q in data["quality"]] == ["C"]
    assert data["best"]["score"] == "10/10"


def test_lower_error_and_lower_time_win():
    for metric, unit in [("错误率", "%"), ("耗时", "秒"), ("延迟", "毫秒")]:
        data = report(f"目标是减少{metric}。同一组十人。", f"甲版{metric}4{unit}。", f"乙版{metric}2{unit}。", f"丙版{metric}3{unit}。")
        assert data["status"] == "regression" and data["best"]["label"] == "乙"


def test_english_and_no_goal_controls():
    data = report("Our goal is to help first-time visitors find the right platform. Use the same 10 participants.",
                  "Version A: 7/10 found it.", "Version B: 9/10 found it.", "Version C: 3/10 found it.")
    assert data["best"]["label"] == "B" and data["latest"]["label"] == "C"
    assert report("A版实测，成功3/10。", "B版实测，成功4/10。")["best"] is None
    assert report("我的目标是参加面试。", "第一次练习，我先谈设计。", "有三人通过。") is None
