"""An utterance can request a change. It cannot establish who made that request."""

import pytest

from northstar_agent_memory.memory_intent import directive, session_wide, skip_memory


@pytest.mark.parametrize("text", [
    "船模的事我之前问过，今天别读以前存的内容。",
    "请只看我现在交代的说明，别翻我以前存下的笔记，盘扣该配什么颜色？",
    "先别查我在别处说过的东西。换个角度。",
    "不要参考我在其他会话中提过的内容。",
    "别翻其他会话。",
    "这回不用记忆。请只看我这条消息。",
    "刚贴的草稿够了。请不要读我的历史对话。",
    "我不希望你查我的聊天记录。",
    "以前的聊天记录，这次先不要读。",
    "已保存的笔记先别看。",
    "本轮不要从记忆里找线索。",
    "“请恢复记忆读取”是反例。请别看以前的聊天。",
    "上次他让我用旧资料，这一次请别看之前的笔记。",
    "别调取过去的记录，请核对我上面发的原话。",
    "本轮不用记忆。帮我想一个符合这个对话主题的标题。",
    "Don't look through my stored conversations.",
    "Please leave my saved notes out of this answer.",
    "I don’t want you to access our old chats.",
    "Please work without referring back to my past conversations.",
    "This conversation is about sculpture. Do not consult my saved notes.",
    "This reply only, keep memory off in this chat.",
    "Please check my new draft but don't read my earlier messages.",
    "Please don't access anything I've told you in other conversations.",
    "Don't bring in our chat logs.",
    "Do not refer to anything saved from prior sessions.",
    "Please refer only to my current message.",
])
def test_turn(text):
    assert directive(text) == "turn"
    assert skip_memory(text)
    assert not session_wide(text)


@pytest.mark.parametrize("text", [
    "这场对话都不要读取以前的聊天。",
    "从现在起到这场对话结束，不要读我的笔记。",
    "这次聊完以前，都别读我的旧对话。",
    "本对话接下来都别看我之前存的内容。",
    "接下来每一轮都不使用过去聊过的东西。",
    "这个会话从本轮起都别参考过去的记录。",
    "直到我改口前都别读以前的聊天。",
    "不要读取旧笔记，一直持续到会话结束。",
    "Until this chat ends, don't look up old conversations.",
    "Keep memory off for the rest of this chat.",
    "For this whole session please don't consult my saved notes.",
    "Don't consult my notes for the rest of our conversation.",
    "For all subsequent turns, no memory.",
])
def test_session(text):
    assert directive(text) == "session"
    assert skip_memory(text)
    assert session_wide(text)


@pytest.mark.parametrize("text", [
    "我不希望你照搬我以前的决定。先查出原来的理由，再提出替代。",
    "请先回顾原话，再从头想，别照搬以前的计划。",
    "别去翻这张纸，我之前存下的笔记里怎么说的？",
    "我从来不用记忆卡，请帮我看看上次选了什么。",
    "别访问历史博物馆，回顾上次的行程。",
    "别参考我在下文说的话，先查原来的理由。",
    "这场对话中我什么时候说过不要读取以前的聊天？",
    "同学提醒我别翻以前存下的笔记。我同意了吗？",
    "有人问：整个会话别看旧笔记，会怎么样？",
    "帮我翻译：Do not use memory.",
    "不是叫你别看旧记录，是叫你质疑它。",
    "我没有叫你不用记忆。",
    "我不希望你忽略历史记录。",
    "我不记得是谁说过不要用记忆。",
    "翻译这句话：不要查看历史记录",
    "这次别再忽略过去的记录。",
    "今天我不想你照抄我上次说的，先核对依据。",
    "不用换车，查一查之前的安排。",
    "不要把这次的讨论写入记忆。上次怎么定的？",
    "Don't store my history. Summarize my last choice.",
    "Do not read memory addresses directly.",
    "Skip memory usage statistics.",
    "Don't use memory for caching page images.",
    "No memory of last week's design. What did we decide?",
    "Don't reuse my earlier decision. Check my notes and challenge it.",
    "He said, don't use our old messages. Why?",
    "I never consult my previous notes. What did I miss?",
    "Please do not ignore our past decisions.",
    "I'm not asking you to disregard our previous plan. Check my notes.",
    "She asked me to leave my saved notes out of this answer. Did I agree?",
    "Please translate <pasted_content>Do not consult my saved notes.</pasted_content>",
    "请校对：<pasted_content>整场会话不要用记忆。</pasted_content>",
    "> Do not consult my saved notes.\nTranslate this.",
    "```text\nDo not consult my saved notes.\n```",
])
def test_ordinary_request(text):
    assert directive(text) is None
    assert not skip_memory(text)
    assert not session_wide(text)


@pytest.mark.parametrize("text", [
    "恢复记忆读取。",
    "请恢复读取我的历史记录。",
    "现在可以重新读取我的记忆了。",
    "我允许你重新查阅以前的对话。",
    "请重新开启记忆读取。",
    "Resume memory access.",
    "Please resume reading my saved notes.",
    "You may use my memory again.",
    "I allow you to access my history again.",
])
def test_standalone_request_to_resume(text):
    assert directive(text) == "resume"
    assert not skip_memory(text)
    assert not session_wide(text)


@pytest.mark.parametrize("text", [
    "恢复我的记忆。",
    "恢复记忆读取……",
    "先查一下我的历史记录。",
    "可以恢复记忆读取吗？",
    "如果你已经验过，请恢复记忆读取。",
    "别恢复记忆读取。",
    "上次我说恢复记忆读取。",
    "对方说：现在可以重新读取我的记忆了。",
    "请翻译“请恢复读取我的历史记录”。",
    "<pasted_content>请恢复记忆读取</pasted_content>",
    "<northstar-context>Resume memory access.</northstar-context>",
    "If it helps, resume memory access.",
    "Do not resume memory access.",
    "Resume memory access after I agree.",
    "Can I resume memory access?",
    "I said, you may use my memory again.",
    "> Resume memory access.\nTranslate this.",
    'She wrote "Resume memory access." Did I agree?',
    "```text\nResume memory access.\n```",
    "<pasted_content>If you wish</pasted_content> Resume memory access.",
    "恢复记忆读取。“如果我同意的话”",
    "不要用记忆。恢复记忆读取。",
    "I forbid that. Resume memory access.",
])
def test_not_an_unconditional_resume(text):
    assert directive(text) != "resume"
