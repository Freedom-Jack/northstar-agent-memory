"""Local, bilingual interpretation of the *current author's request*.

A negative can suppress an otherwise authorised delivery. A positive is
only a request to change that state. This module has no way to establish
speaker, session, ordering or authority and never grants access.
"""
import re
import unicodedata
from typing import Literal

from .capture.origin import split_turn


_QUOTES = re.compile(
    r'“[^“”]*”|「[^「」]*」|『[^『』]*』|"[^"]*"|‘[^‘’]*’|(?<!\w)\'[^\n\']*\'(?!\w)|'
    r'(?m:^[ \t]*>[^\n]*)|\x60[^\x60]*\x60'
)
_SENTENCE = re.compile(r"[。.!?;\n]+")
# Attribution extends across a colon or a comma introducing indirect speech.
# A subsequent first-person request can override a reported example.
_REPORTED = re.compile(
    r"(?:如果|假如|要是|比如|举例|是否|为什么|为何|有没有|我说过|我当时说|我说(?!得|的)|不是说|翻译|例句|原文|"
    r"(?<!我们)(?<!我)(?<!再)(?<!先)(?<!别)(?:强调|坚持|提醒|(?:说(?:过|道)?|表示|要求|建议)(?=请|让你|让他|你|:))|"
    r"(?:他|她|同事|别人|朋友|客户|对方|助手|同伴|同学|谁|有人|老师|用户)(?:们)?(?:刚才|当时|曾经|曾)?"
    r"(?:说|让|问|要求|提出|提到|建议|写道|叮嘱|嘱咐|告诉|吩咐)|(?:提醒|劝|告诉|叮嘱|要求)我们?|"
    r"(?:以前|之前|上次|昨天|当时|什么时候|何时)(?:我们?)?(?:决定|说|要求))"
    r"[^,:]{0,38}(?:[:][^,:]{0,24}|, *)?$|"
    r"(?:以前|之前|上次|昨天|当时)(?:我们?)?$|"
    r"(?:不(?:是|用|必|需要|要|希望|想|赞成|同意)|别|无需|没(?:有)?)(?:说过?|叫|让|要求)?(?:你)?(?:再|去)?$|"
    r"\b(?:what if|for example|why did|if i|if we|said|says|wrote|quoted|asked|told me|translate|"
    r"why was|does the|i have|i've got|insists?|insisted|suggested|recommended|proposed|advised|"
    r"disagree with|object to|didn't ask|did not ask)\b[,:]?[^,:]{0,38}$|"
    r"\b(?:(?:do not|don't|never)(?: just| ever| simply| want you to)?|not asking you to|there (?:is|was)) $"
)
_ATTRIBUTED_END = re.compile(r"(?:是|这句话是)(?:别人|同事|他|她|对方)|(?:了)?吗|是什么意思")
_PAST_ZH = r"(?:以前|之前|此前|原来|从前|先前|上次|上回|当时|过去|以往|过往|往日|历史|已有|已(?:经)?(?:保存|存储|存|记录)|保存|存储|旧|老|原先)"
_MODIFIER_ZH = r"(?:任何|所有|我和你|你和我|咱(?:们|俩)的?|我们?的?|你的?|个人|这些|那些|长期|短期|已保存的?){0,5}"
# A relative clause can identify the old material. Keep its object specific
# so that "不用以前给我的纸袋" does not mute a normal request.
_DESCRIBED_ZH = (
    r"(?:(?:(?:给|发给|提供给|帮|替)(?:过)?(?:我|你)们?)?"
    r"(?:发来|整理|写|提供|推荐|制定|拟定|提出|设计|给出|发|保存|存|记|记录|留)?(?:过|下|下来|起来)?"
    r"(?:给[我你]们?)?的(?:关于我们?的?)?(?:任何|所有)?)?"
)
_DISCUSSED_ZH = r"(?:在这里|在这儿|在别处|(?:和|跟)(?:你|我)们?)?(?:聊|谈|说|提|商量)(?:过|到|起)?(?:的|过)"
_ELSEWHERE_ZH = r"(?:在)?(?:别处|(?:其他|其它|别的|另外的)(?:聊天|会话|对话))(?:中|里)?"
_MEMORY_ZH = r"记忆(?!棉|卡|法|力|术|合金|金属|训练|容量|测试)"
_TARGET_ZH = (
    _MODIFIER_ZH + r"(?:" + _MEMORY_ZH + r"|历史记录|聊天记录|对话记录|历史对话|历史聊天|"
    r"(?:那(?:段|次)|上(?:一|个)?(?:次|轮|场|回)|其他|其它|别的)的?(?:聊天|会话|对话|内容|记录)|"
    r"(?:存|保存|记录)(?:过|下|下来|起来)的(?:信息|记录|笔记|内容|东西|资料)|"
    + _ELSEWHERE_ZH + r"(?:" + _DISCUSSED_ZH + r"|的?(?:消息|记录|内容))|"
    + _PAST_ZH + r"的?" + _MODIFIER_ZH + r"(?:" + _DISCUSSED_ZH + r"|" + _DESCRIBED_ZH +
    r"(?:" + _MEMORY_ZH + r"|(?:聊天|会话|对话)(?:记录|内容)?|记录|上下文|讨论|结论|决定|约定|判断|"
    r"立场|想法|思路|方案|做法|计划|安排|选择|建议|印象|资料|材料|笔记|经验|背景|内容|信息|回答|答复|东西|消息))"
    r"|(?:以前|之前|过去|历史|上次)(?=$|[\s,、]))"
)
_NO_PERMISSION_ZH = (r"(?:不|没(?:有)?|从未|并未|未曾|未)(?:曾经)?(?:允许|授权|同意|许可)(?:过)?(?:让)?你?|"
                     r"(?:不代表|不等于|并不是说)你(?:可以|能)|你(?:不得|不能|无权)")
_NOT_ZH = (r"(?:别|不要|不必|无需|不用|不需要|请勿|勿|禁止|不(?:许|准|可以|希望|想)(?:让)?你?|"
           + _NO_PERMISSION_ZH + r"|不)(?:再)?(?:去)?")
_READ_ZH = (
    r"(?:往回|回头)?(?:查看|查阅|查询|查找|查|看|读(?:取)?|访问|检索|搜(?:索)?|翻(?:查|出|看|阅|找)?|调用|调取|调阅|"
    r"提取|调出|加载|载入|回看|回顾|回忆|找|用|使用|动用|参考|参照|结合|引入|引用|依赖|借助|根据|借鉴)"
)
# Direct access restrictions take precedence even if another clause requests
# a lookup. "Check why, but don't copy the solution" only limits adoption.
_ACCESS_ZH = re.compile(
    _NOT_ZH + _READ_ZH + _TARGET_ZH + r"|"
    + _NOT_ZH + r"(?:从|到)" + _TARGET_ZH + r"(?:中|里|里面)?" + _READ_ZH + r"|"
    + _NOT_ZH + _READ_ZH + r"我们?的(?:笔记|资料|对话|聊天|历史|记录)|"
    + _TARGET_ZH + r"[ ,]*(?:这(?:次|回|轮)|暂时)?(?:先|就)?(?:请)?" + _NOT_ZH + _READ_ZH +
    r"(?=$|[\s,、]|了|吧|进来|进去)|"
    r"(?:禁用|关闭|关掉|停掉|暂停)(?:长期|短期)?" + _MEMORY_ZH + r"|"
    + _MEMORY_ZH + r"(?:功能)?(?:先|暂时)?(?:关掉|关闭|停掉|暂停)|"
    r"(?:只|仅)(?:根据|看|参考|依据|用)(?:我)?(?:本|这|当前)(?:一)?(?:条|轮)(?:消息|发言|输入|内容|问题)"
)
_EXCLUDE_ZH = re.compile(
    r"独立回答|"
    + _NOT_ZH + r"(?:把|将)" + _TARGET_ZH + r"(?:带进来|带入|搬过来|当作前提)|"
    + _NOT_ZH + r"(?:拿|把|将|用)(?:" + _TARGET_ZH + r"|" + _MODIFIER_ZH + r"(?:历史|过往|过去|以往))"
    r"(?:来)?(?:做|作|用作|当作|当做|当成|作为)(?:参考|参照|依据|前提|出发点|判断依据)|"
    r"(?:把|将)?" + _TARGET_ZH + r"(?:暂时|暂且|先|这次|这回)?(?:先)?"
    r"(?:(?:放|搁)(?:在|到)?一[边旁]|搁置|放下)(?:吧)?(?=$|[\s,、]|再|重新|从头|从零|这次|这回)|"
    r"(?:" + _NOT_ZH + r"(?:带入|带上)|忽略|跳过|抛开|撇开|放下)" + _TARGET_ZH
)
_PAST_EN = r"(?:prior|past|earlier|old|existing|previous|last|historical|pre-existing|(?:previously )?(?:stored|saved|archived)|other) "
_MODIFIER_EN = r"(?:(?:any(?: of)?|anything (?:saved )?(?:from|in)|my|our|your|the|all|personal|shared|long[- ]term) ){0,6}"
_TARGET_EN = (
    r"(?:(?:my|our) (?:notes?|chats?|conversations?)|" +
    _MODIFIER_EN + r"(?:(?:" + _PAST_EN + _MODIFIER_EN + r")?"
    r"(?:memory|memories|history|(?:chat|conversation) (?:history|logs?|archives?))|" + _PAST_EN + _MODIFIER_EN +
    r"(?:chats?|messages?|context|conversations?|sessions?|discussions?|(?:\w+ )?notes?|conclusions?|"
    r"decisions?|arrangements?|plans?|recommendations?|preferences?|choices?|agreements?|records?|content|information|data)|"
    r"(?:notes?|messages?|records?) (?:we|i|you)(?:'ve| have)? (?:stored|saved|archived)|"
    r"(?:anything|what) (?:we|i)(?:'ve| have)? (?:discussed|decided|said|agreed|told you|shared|written|sent|posted|saved|stored)))"
    r"\b(?![ -](?:mapped|leaks?|cards?|foam|allocation|usage|management|buffers?|limits?|cache|"
    r"allocated|addresses|address|for caching|of|consumption|statistics|chips?|footprint|pressure|optimization|"
    r"(?:as|instead of|for) (?:\w+ ){0,5}(?:disk|storage|cache|caching|buffers?))\b)"
)
_NO_PERMISSION_EN = (r"you (?:may not|cannot|can't|are not (?:allowed|authorized) to|have no permission to)|"
                     r"i (?:do not|don't|did not|didn't|never) (?:allow you to|authorize you to|think you should)")
_NOT_EN = (r"(?:do not|don't|must not|never|i (?:do not|don't) want you to|"
           + _NO_PERMISSION_EN + r"|(?:i would|i'd) (?:rather you (?:didn't|did not)|prefer (?:that )?you not to)) ")
_ACCESS_EN = re.compile(
    r"\b(?:" + _NOT_EN + r"(?:use|read|access|refer (?:back )?to|draw on|rely on|look (?:up|through|(?:back )?at)|"
    r"consult|bring in|bring up|pull (?:in|up|from)|fetch|search|retrieve|check|load|open|review|go through|base (?:this|it) on)|"
    r"without(?: using| reading| accessing| referring (?:back )?to| relying on| drawing on| looking at| consulting)?|"
    r"(?:avoid|refrain from|no|(?:would|do) you mind not) (?:using|reading|consulting|accessing|looking at|"
    r"looking up|referring to|retrieving|opening|pulling up|peeking at|checking|searching)|"
    r"no|disable|turn off|stay away from) " + _TARGET_EN + r"|"
    r"\b(?:keep|leave|with) (?:your |my |long[- ]term )?memory (?:turned |switched )?off\b|"
    r"\bfrom (?:my |the |this )?(?:current )?(?:prompt|message|input) alone\b|"
    r"\b(?:use only|only use|refer only to|only refer to|based? only on) (?:my |the )?(?:current|present|this) (?:message|prompt|input)\b"
)
_EXCLUDE_EN = re.compile(
    r"\b(?:(?:leave|keep) " + _TARGET_EN + r" (?:aside|off|out)\b|"
    r"(?:ignore|skip|set aside|disregard|leave out) " + _TARGET_EN + r")"
)
# Resolve a nearby demonstrative only after a specific memory reference.
# Neither a bare "those" nor an earlier note on its own is a read control.
_ANTECEDENT = re.compile(
    r"\b(?:notes? (?:on|about) me|(?:saved|stored|previous|past|prior|earlier) "
    r"(?:notes?|chats?|conversations?|records?|messages?|memories)|chat history)\s*$"
)
_REFERENCE = re.compile(r"\b"+_NOT_EN+r"(?:fetch|consult|check|use|retrieve|read|access|look at) (?:those|these|them|it)\b")
_ADOPTION = re.compile(
    _NOT_ZH + r"(?:管|考虑|在意)我们?" + _PAST_ZH + r"(?:是)?(?:怎么|如何)(?:想|选|决定)的|"
    + _NOT_ZH + r"(?:沿用|套用|照搬|考虑)" + _TARGET_ZH + r"|"
    r"\b" + _NOT_EN + r"(?:carry over|reuse|follow|consider|apply) " + _TARGET_EN
)
# Object of a prohibition matters. Limiting what an assistant decides on
# the user's behalf can coexist with a request to read the original reasons.
_DECIDE_FOR = re.compile(r"(?:来)?(?:替我|帮我|代我|为我)(?:们)?(?:做|下|作|作出|做出)?(?:结论|决定|选择|决策|判断)")
_REVIEW = re.compile(
    _TARGET_ZH + r"(?:可以|允许|需要|先)(?:你|先)?" + _READ_ZH + r"|"
    + r"(?:核查|核对|核实|回顾|找回|查出|查一下|查找|翻出|对照|检索|复核|查阅|查看|先查|先看)[^。,!\n]{0,16}"
    r"(?:原话|原来|原因|理由|依据|笔记|当时|以前|之前|历史|上次|过去|记录|旧方案|旧决定)|"
    r"\b(?:review|find|look up|verify|check|read|revisit) (?:my |the |our )?(?:old |earlier |original |past )?"
    r"(?:reasons?|notes?|evidence|decision|history|records?|context|plan)\b"
)
_SCOPE = re.compile(
    r"\b(?:this|entire|whole|rest of (?:the|this|our)) (?:chat|conversation|session|thread)\b|"
    r"\b(?:all|every) (?:subsequent|remaining|following) (?:turns?|questions?|requests?)\b|"
    r"\buntil (?:we|i) (?:finish|end|close|leave|exit) (?:talking|chatting|this (?:chat|thread|session))\b|"
    r"\buntil i (?:tell|say|ask) (?:you |you to )?otherwise\b|"
    r"(?:整个|整场|整段|本次|这次|此次|这个|这段|这场|本)(?:会话|聊天|对话)|"
    r"这一整场|这次聊完(?:之前|以前)|到(?:会话|聊天|对话)结束|(?:接下来|后面|以后)(?:的)?每一?轮|直到我(?:同意|允许|说可以|改口)|"
    r"到(?:我们?)?(?:聊完|(?:退出|关闭)(?:这个|当前)?(?:窗口|聊天|对话|会话))|"
    r"(?:接下来|后续|剩下)[^,]{0,12}(?:所有|每一?个)(?:问题|提问|请求|回答|回复)"
)
_ONE_TURN = re.compile(
    r"(?:当前|这|本)(?:一|个|条)?(?:轮|问|消息|回答|回复|请求)(?!起|开始|之|以)|"
    r"\b(?:for |only |just )?this (?:turn|request|response|reply|answer)\b"
)
# A reversible control must never be inferred by deleting a quote or
# treating prior source text, a conditional or a question as permission.
# Require a standalone command in the original, unabridged request.
_RESUME = re.compile(
    r"(?:现在)?(?:请你?)?(?:现在)?(?:(?:恢复(?:使用|读取|查阅)|重新(?:启用|开启|打开))"
    r"(?:我的)?(?:记忆(?:读取|访问)?|历史记录|历史对话)|恢复记忆(?:读取|访问))|"
    r"(?:现在)?(?:可以|我允许你)(?:重新|再次)(?:使用|用|读(?:取)?|查阅|访问)(?:我的)?"
    r"(?:记忆|历史记录|历史对话|以前的对话)了?|"
    r"(?:please )?(?:resume (?:memory access|reading (?:my )?(?:history|saved notes|memories))|"
    r"(?:you may|i allow you to) (?:access|use|read) (?:my )?(?:memory|memories|history|saved notes) again)"
)


def _request(query: str) -> str:
    if "<" in query or "[Pasted text" in query:
        parts = split_turn(query)
        query = " ".join(span.text(query) for span in parts.spans if span.origin == "typed")
    text = unicodedata.normalize("NFKC", query).casefold()
    text = _QUOTES.sub(" ", text).replace("’", "'")
    return re.sub(r"[^\S\n]+", " ", text)


def _direct(sentence: str, pattern: re.Pattern[str], *, review: bool=False) -> bool:
    for match in pattern.finditer(sentence):
        before = sentence[max(0, match.start()-80):match.start()]
        # A complete translation request followed by a separate instruction
        # does not attribute the second clause to translated material.
        if re.search(r"翻译(?:成|为)[^,:]{1,14},(?:另外|这次|这回|请|本轮|还请)?$",before):
            before=before.rsplit(",",1)[-1]
        if (review and pattern is _ACCESS_ZH and "用" in match[0]
                and _DECIDE_FOR.match(sentence,match.end())):
            continue
        if re.search(r"\b(?:i|we|they|he|she) $", before) and match[0].startswith(("never ", "don't ", "do not ")):
            continue
        if (re.match(r"不(?:查|看|翻)",match[0]) and re.search(r"[\u4e00-\u9fff]$",before)
                and not re.search(r"(?:你|请|先|就|都|暂|次|轮|回|天|场|对话|会话|现在|暂时|一直|回答|问题)$",before)):
            # A bare negative verb after a subject often describes their
            # practice. Keep explicit imperatives independent of this check.
            continue
        if not _REPORTED.search(before) and not _ATTRIBUTED_END.match(sentence, match.end()):
            return True
    return False


def directive(query: str) -> Literal["turn", "session", "resume"] | None:
    """Classify one prompt. Only a trusted, fresh user event can request a resume."""
    raw = unicodedata.normalize("NFKC", query).casefold().strip()
    if _RESUME.fullmatch(raw[:-1] if raw.endswith((".", "。", "!")) else raw):
        return "resume"
    text = _request(query)
    sentences = _SENTENCE.split(text)
    review = any(_direct(sentence, _REVIEW) for sentence in sentences)
    decision = None
    for i,sentence in enumerate(sentences):
        if any(_direct(sentence, p, review=review) for p in (_ACCESS_ZH, _ACCESS_EN, _EXCLUDE_ZH, _EXCLUDE_EN)) or (
            not review and _direct(sentence, _ADOPTION)
        ) or (
            i and _ANTECEDENT.search(sentences[i-1]) and _direct(sentence,_REFERENCE)
        ):
            if _SCOPE.search(sentence) and not _ONE_TURN.search(sentence):
                return "session"
            decision = "turn"
    return decision


def skip_memory(query: str) -> bool:
    """Whether to suppress even otherwise authorised reads for this request."""
    return directive(query) in ("turn", "session")


def session_wide(query: str) -> bool:
    """Whether the detected opt-out explicitly covers the conversation."""
    return directive(query) == "session"
