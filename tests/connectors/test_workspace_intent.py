"""A request to start afresh covers the whole turn, including queryless reads."""
import pytest

from northstar_agent_memory import policy, product, runtime_cli
from northstar_agent_memory.connectors.hooks import callback
from northstar_agent_memory.memory_intent import session_wide, skip_memory


FRESH = (
    "我之前的安排先放一边，这次从零重新想，灯箱用什么材料？",
    "之前我们用的是竹片。这次重新考虑，别拿我的历史做参考。",
    "先别把上次的结论当成依据，重新想一遍。",
    "前面说过很多了。我们的旧方案暂且搁在一旁，先看看这次的要求。",
    "这次请不要用我们过去的讨论作参考。",
    "不要将以前的建议作为出发点，给个独立想法。",
    "请把之前的笔记放到一边。",
    "我以前的想法先搁置，先独立分析这个案例。",
    "请把以前的安排放一边再说。",
    "我从前的决定先搁一边，帮我想想。",
    "之前的决定先放一边重新考虑。",
    "不要拿我的过往做参考。",
)
REVIEW = (
    "我之前的决定值得重新考虑吗？请用原话核实。",
    "我之前的安排先放一边了吗？帮我找证据。",
    "以前的笔记先放一边是同事的提议，后来我接受了吗？",
    "对方说别拿我的历史做参考。我当时怎么回应的？",
    "请翻译“之前的计划先放一边”。",
    "如果我之前的想法先搁置，会有什么影响？",
    "不要把之前的想法放一边，先核对上次的原话。",
    "先把旧票据放一边，之前我们定的规则是什么？",
    "别拿错材料，找出之前的安排。",
    "我之前的安排不一定对，帮我按原话核实并从零重估。",
    "上次我们拿历史做参考的理由是什么？",
)


@pytest.mark.parametrize("request_text", FRESH)
def test_independent_request(request_text):
    assert skip_memory(request_text)


@pytest.mark.parametrize("request_text", REVIEW)
def test_review_remains_available(request_text):
    assert not skip_memory(request_text)


@pytest.mark.parametrize(("text", "whole"), [
    ("这个会话里只有这一轮别拿我的历史做参考。", False),
    ("这个对话里，仅本轮请把上次的方案放一边。", False),
    ("Just for this turn, ignore my memory in this chat.", False),
    ("整场对话都不要拿我们的旧方案做参考。", True),
    ("整段会话别用我的历史作依据。", True),
])
def test_duration_comes_from_explicit_scope(text, whole):
    assert skip_memory(text)
    assert session_wide(text) is whole


@pytest.mark.parametrize(("host","turn_id"), [("codex","turn_id"), ("claude-code","prompt_id")])
def test_bound_turn_denies_workspace_push_and_handoff_then_recovers(tmp_path, host, turn_id):
    root = tmp_path / "data"
    workspace = tmp_path / "work"
    workspace.mkdir()
    pid = policy.register(root, workspace)
    choice = "我决定用竹片制作灯箱骨架。"
    runtime_cli.remember(root, pid, choice, "earlier")
    reader = "workspace-review"

    def invoke(name, **args):
        return product.tool_call(root, pid, name, args, session=reader)

    def event(number, kind, text=""):
        return callback(root, pid, workspace, host, reader, {
            "cwd":str(workspace), "session_id":"new-chat", turn_id:str(number),
            "hook_event_name":kind, "prompt":text, "last_assistant_message":"好的。",
        })

    denied = {"items":[], "status":"read_off"}
    assert choice in str(invoke("handoff"))
    for turn, prompt in enumerate(FRESH[:2]):
        # Even without a callback the query itself must be respected.
        assert invoke("workspace", query=prompt) == denied
        assert invoke("recall", query=prompt, mode="push") == denied
        assert event(turn,"UserPromptSubmit",prompt) == {}
        # The host may issue a narrower query or no query at all.
        assert invoke("workspace",query="骨架") == denied
        assert invoke("recall",query="我之前的决定",mode="push") == denied
        assert invoke("handoff") == denied
        assert event(turn, "Stop") == {}
        assert choice in str(invoke("handoff"))

    assert event(2,"UserPromptSubmit",REVIEW[0]).get("hookSpecificOutput")
    assert choice in str(invoke("recall",query=REVIEW[0],mode="push"))
    event(2,"Stop")
    assert event(3,"UserPromptSubmit","整个对话里仅本轮别拿我的历史做参考。") == {}
    assert invoke("handoff") == denied
    event(3,"Interrupt")
    assert choice in str(invoke("handoff"))
    assert event(4,"UserPromptSubmit","整场对话都别拿我的历史做参考。") == {}
    event(4,"Stop")
    assert invoke("handoff") == denied
    event(4,"SessionEnd")
    assert choice in str(invoke("handoff"))
