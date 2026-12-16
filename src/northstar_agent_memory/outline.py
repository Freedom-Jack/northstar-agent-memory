"""Associate a proposed plan with the user's request for the whole outcome.

Consume only the caller's authorized rows and optional verified snapshot.
Never open a file, grant permission, or turn a proposal into a user decision.
"""
import re

from .progress import _ref


def _rx(pattern):
    return re.compile(pattern, re.I)


_QUOTED = _rx(r"""(?m)^\s*>[^\n]*|\x60+[^\x60]*\x60+|“[^”]*”|「[^」]*」|『[^』]*』|"[^"\n]*"|‘[^’]*’|(?<!\w)'[^'\n]+'(?!\w)""")
_CONTEXT = _rx(
    r"^(?:请(?:你)?|帮我)?(?:翻译|转述|复述|分析这段|举例|举个例子|比如|例如|假如|假设|如果|听说|据说|引文|例子|示例|过去|上次|之前|当时)|"
    r"(?:转述|原话|引用|举例|例子|假设|语录|作示例|这么说|这样说)\s*[:：,，]|"
    r"^[^，。；]{1,12}(?:说|表示|要求我|曾经|提出过|希望我|让我)(?:她|他|要|请|帮|做|[:：]|$)|"
    r"^(?:please )?(?:translate|quote|summarize|suppose|imagine|if |for example|example|previously|last time)|"
    r"\b(?:said|asked me|told me|suggested that|used to|according to them)\b")
_STOP = _rx(
    r"换个?话题|换个?任务|另一个问题|另问|改做|改为|先不做|不做了|取消|作废|别再|不再(?:做|准备)|"
    r"\b(?:new (?:topic|task)|switch (?:to|topics)|instead of|cancel|unrelated|forget that|never mind)\b")
_DISCUSS = _rx(
    r"(?:讲解|解释|想知道|想了解|请问|告诉我|怎么做|想咨询)|"
    r"\b(?:explain|discuss|tell me|curious about|trying to understand|wondering|summarize)\b|"
    r"(?:只|仅|光)(?:需|要|想|用)?(?:谈|说|讨论|规划|研究|分析|告诉|看看|列|写计划)|"
    r"(?:不(?:用|必|要)|别|无需)(?:你|帮我)?(?:做|完成|执行|准备|交付|实现|动手)|"
    r"\b(?:only (?:discuss|explain|plan)|plan only|don.t (?:make|do|build)|no execution)\b")
_ASK = _rx(
    r"请|帮我|替我|为我|我要|我想|我希望|我需要|带我|陪我|交给你|你来|"
    r"把.{1,42}(?:做|变|整理|制|改|交)|(?:^|[，：,])\s*(?:把|做|完成|制作|交付|准备|整理|实现|建|设计)|"
    r"\b(?:please|i (?:want|need|have)|help me|coach me|walk me through|take me through|lead me through|"
    r"prepare|build|deliver|make|finish|create|produce|turn .{1,50} into)\b")
_OUTCOME = _rx(
    r"整(?:个|套|场|份|本|站|体|条|门|轮)|一整|一套|全(?:部|套|场|程|面)|完整|成品|交付|"
    r"直接(?:可|能|使)?用|能用|可(?:用|运行|交给)|从.{1,32}(?:到|做起)|做成|做到|端到端|"
    r"\b(?:entire|complete|whole|all (?:of|the)|full|end.to.end|from .{1,60} to|finished|ready|deliver|working)\b")
_PREP = _rx(r"准备|练|排练|模拟|备考|应试|训练|\b(?:prepare|practice|practise|train|rehearse|prep|covering)\b")
_EVENT = _rx(r"面试|考试|答辩|比赛|试演|考核|演讲|演出|备考|\b(?:interview|exam|audition|presentation|competition)\b")
_QUESTION = _rx(r"[?？]|吗|么|该不该|要不要|是不是|如何|能否|是否|怎么安排|"
                r"^(?:can|could|would|should|how|what|why|is|do|does)\s")
_SENTENCE = _rx(r"(?:[。!！\n]|(?<=[?？])|\.(?=\s|$))")
_BULLET = _rx(
    r"(?:^[ \t]*|(?<=[\s:：;；。，,]))(?:[-*+•][ \t]+(?:\[[xX ]\][ \t]*)?|"
    r"(?:第|步骤|阶段|step\s+|phase\s+)?[（(]?(?:\d{1,2}|[一二三四五六七八九十]+)"
    r"(?:(?:步|项|阶段)[、：:]?|[.)）、:：](?!\d))|[①-⑩])[ \t]*")
_NOT_SECTION = _rx(r"^(?:前提|条件|依赖|限制|进度|进展|状态|备注|变更|风险|时间|授权|示例|背景|问题|要求|"
                   r"dependencies|constraints|status|notes|progress|prerequisites|risks|examples|background|requirements)")
_NONSTEP = _rx(
    r"依赖|取决于|通过后才|才能|不得|无需|不要|别让我|暂不|未完成|还没|已经|已完成|已就绪|"
    r"目前|现在开始|需(?:要)?等|只剩|还剩|倒计时|分钟|小时|时限|截止|"
    r"\b(?:depends? on|requires?|blocked|pending|done|finished|completed|progress|remaining|minutes?|hours?|"
    r"have to wait|do not|don't|only if|before we|already)\b|"
    r"^(?:时间|进度|条件|状态|背景|负责人|依赖|约束|限制|注意|目标|预算|后续|安排如下|"
    r"(?:你|我)(?:来|负责)(?:主持|安排|带练|决定)|[不没]用|禁止|备注|status|note|subject to|waiting|we need)")
# Detect ordered phrases separately from a governed enumeration. A comma
# by itself is neither an introduction nor a step boundary.
_ORDER = _rx(
    r"(?:^|(?<=[,，、;；。.!！:\n：]))\s*(?:"
    r"(?:好[的]?[，,]\s*)?(?:那|今天|这次|接下来)?(?:(?:我|我们)(?:会|打算|将|来|准备|计划)?)?"
    r"(?:首先|先|接着|随后|然后|最后|再|其次)|"
    r"(?:(?:i|we)(?:'ll|’ll| will| plan to)\s+)?(?:and\s+)?"
    r"(?:first(?:ly)?|start with|move on to|wrap up with|then|next|after that|finally|lastly|second(?:ly)?|third(?:ly)?)\b"
    r")\s*[,，:：、]?\s*")
_HEAD = _rx(
    r"包括|涵盖|覆盖|(?:分|拆|划)(?:为|成)|练好|想练|要练|需要练|考查|依次(?:是|为)?|"
    r"(?:流程|安排|计划|步骤|分工|练习|环节|阶段|任务|[一二三四五六七八九十\d]+(?:块|项|部分|步))"
    r"(?:(?:如下|分别为|是|依次为)\s*[:：]?|\s*[:：])|"
    r"\b(?:including|covering|(?:we|i)(?:'ll|’ll| will) cover|includes?|consists? of|practice|steps?:|plan:|stages?:|tasks?:|"
    r"(?:\w+ )?(?:sections|parts|phases):)\s*")
_INTRO = _rx(r"^(?:(?:我们|我)(?:会|打算|将|来|准备|计划)|请(?:你)?(?:帮我)?|"
             r"(?:i|we)(?:'ll|’ll| will| plan to)\s+)")
_LIST = _rx(r"、|，|,|以及|和|\band\b")
# A plan and the consumer must agree on where the operation ends and the
# object begins. Recognition of a step alone never makes it executable.
_OUTPUT_WORDS=(
    r"做出|完成|制作|处理|整理|生成|编写|撰写|绘制|绘画|起草|汇总|梳理|标注|清点|"
    r"检查|测试|准备|设计|修复|建立|创建|核对|调整|改进|添加|练习|"
    r"练|(?:画|写|做)(?=[\u3400-\u9fff]{2})|"
    r"(?:build|create|prepare|compile|generate|write|draw|sketch|test|check|make|draft|collect|"
    r"design|practi[cs]e)\s+(?:(?:the|an?)\s+)?")
OUTPUT_PREFIX=_rx(r"^(?:"+_OUTPUT_WORDS+r")")
_ACTION = _rx(r"^(?:"+_OUTPUT_WORDS+r"|做|写|编|练|画|排|制|校|剪|查|试|印|拍|收|测|选|调|建|录|审|装订|模拟|"
              r"验证|打包|发布|(?:record|edit|review|run|publish)\b)")
_NAMED = _rx(r"按(?:照)?|依照|参照|根据|采用|遵循|照着|\b(?:follow|according to|use)\b")
_DENY_FILE = _rx(r"不用|别用|别按|不(?:要|再)?按|过时|作废|\b(?:don't|do not|obsolete|outdated|superseded)\b")
_ARROW = _rx(r"\s*(?:→|->|⇒)\s*")
_CHAIN = _rx(r"(?<=[\u3400-\u9fff])(?=然后|最后|再(?!次))|(?<!and)\s+(?=(?:and )?(?:move on to|wrap up with)\b)")
_TRIM = " \t\r\n*#。，、,;；.:：!！"


def _task(text):
    for line in _SENTENCE.split(text):
        line = line.strip(_TRIM)
        if (_CONTEXT.search(line) or _QUESTION.search(line) or _DISCUSS.search(line)
                or not _ASK.search(line)):
            continue
        if _OUTCOME.search(line) or _PREP.search(line) and _EVENT.search(line):
            return True
    return False


def _label(raw):
    value = re.split(r"[。\n；;!！]|\.(?=\s|$)", raw, maxsplit=1)[0].strip(_TRIM)
    chunks = re.split(r"[,，]", value)
    if len(chunks) > 1 and _NONSTEP.search(chunks[1]):
        value = chunks[0].strip(_TRIM)
    if not 2 <= len(value) <= 100 or any(p.search(value) for p in (_CONTEXT, _NONSTEP, _QUESTION)):
        return ""
    return value


def _checked(items):
    labels = [s for s in items if s]
    return labels if 2 <= len(labels) <= 16 and len(set(labels)) == len(labels) else []


def _numbered(text):
    labels = []
    skip = False
    for line in text.splitlines():
        heading = line.strip(_TRIM)
        if _BULLET.match(heading):
            line = heading
        elif line.lstrip().startswith("#") or line.rstrip().endswith((":", "：")):
            if len(labels) >= 2:
                break
            skip = bool(_NOT_SECTION.search(heading))
            continue
        if skip or _CONTEXT.search(heading) or _NOT_SECTION.search(heading):
            continue
        bullets = list(_BULLET.finditer(line))
        for m, following in zip(bullets, bullets[1:]+[None]):
            labels.append(_label(line[m.end():following.start() if following else None]))
    return _checked(labels)


def _ordered(text):
    text = _CHAIN.sub("，", text)
    markers = list(_ORDER.finditer(text))
    start = next((i for i,m in enumerate(markers) if re.search(r"先|\b(?:first(?:ly)?|start with)\b", m[0], re.I)), None)
    if start is None:
        return []
    labels = []
    for i in range(start, len(markers)):
        cut = markers[i+1].start() if i+1<len(markers) else len(text)
        piece = text[markers[i].end():cut]
        label = _label(piece)
        actions = [s.strip() for s in _LIST.split(label)]
        labels.extend(actions if all(_ACTION.search(s) for s in actions) else [label])
        if re.search(r"[。!！?？]\s*\S", piece):
            break
    return _checked(labels)


def _enumerated(text):
    """Only a governed list of topics or a parallel series of proposed actions."""
    for clause in _SENTENCE.split(text):
        clause = clause.strip(_TRIM)
        if not clause or _CONTEXT.search(clause) or _QUESTION.search(clause):
            continue
        head = _HEAD.search(clause)
        intro = _INTRO.search(clause)
        if not head and not intro:
            continue
        body = clause[(head or intro).end():].strip(_TRIM)
        body = re.sub(r"^(?:[一二三四五六七八九十\d]+(?:项|部分|步|块)\s*[:：]|先)", "", body)
        # A governing verb can itself introduce a labelled list. Consume
        # only a complete heading so a colon inside an actual task survives.
        if head:
            body = re.sub(r"^(?:(?:these|the|our|following|next|\d+|two|three|four|five)\s+){0,3}"
                          r"(?:sections|parts|phases|stages|tasks|steps)\s*[:：]\s*", "", body, flags=re.I)
        fields = [_label(s) for s in _LIST.split(body) if s.strip()]
        if not head and not all(_ACTION.search(s) for s in fields):
            continue
        if result := _checked(fields):
            return result
    return []


def _extract(clean):
    if numbered := _numbered(clean):
        return numbered
    # Process complete passages in order, ending before progress/metadata.
    for block in re.split(r"(?<=[。\n!?！])(?=\s*(?:进度|依赖|状态|进展|风险|目前|现在|问题|备注|Status|Progress))",clean):
        if _NOT_SECTION.search(block.strip(_TRIM)) or _CONTEXT.search(block.strip(_TRIM)):
            continue
        for line in block.splitlines():
            if _ARROW.search(line):
                labels = [_label(_ORDER.sub("",s.strip(),count=1)) for s in _ARROW.split(line.split("：")[-1])]
                if steps := _checked(labels):
                    return steps
        first = _SENTENCE.split(block, maxsplit=1)[0]
        if _HEAD.search(first) and not _ORDER.search(first):
            if steps := _enumerated(first):
                return steps
        if steps := _ordered(block) or _enumerated(block):
            return steps
    return []


def parts(text):
    """Read one proposal. Every label must occur verbatim in its source."""
    if not isinstance(text, str) or not text.strip():
        return []
    labels = _extract(_QUOTED.sub(" ", text))
    return labels if all(label in text for label in labels) else []


def find(rows, document=None):
    """Return (request index, proposal index, labels, author, source reference)."""
    start = None
    for i, row in enumerate(rows):
        speaker = row.get("speaker")
        if start is not None and rows[start].get("source_id") != row.get("source_id"):
            start = None
        text = _QUOTED.sub(" ", row["text"]).strip()
        if speaker == "user":
            if row.get("origin") != "typed":
                start = None
                continue
            if _STOP.search(text):
                start = None
            if _task(text):
                start = i
            elif start is not None and (_CONTEXT.search(text) or _DISCUSS.search(text)):
                start = None
        elif speaker != "assistant" or row.get("origin") not in {None, "assistant_output"}:
            continue
        if start is None or _CONTEXT.search(text):
            continue
        if (speaker == "user" and document and document.get("ref") and document["ref"] in text
                and _NAMED.search(text) and not _DENY_FILE.search(text)
                and document.get("source_id", row.get("source_id")) == row.get("source_id")):
            if steps := parts(document["text"]):
                return start, i, steps, "document", document
        if steps := parts(row["text"]):
            return start, i, steps, speaker, {**_ref(row), "text": row["text"]}
    return None
