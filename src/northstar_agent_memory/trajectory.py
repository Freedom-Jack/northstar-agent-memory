"""On-demand local progress with auditable controls. No I/O, storage, consent or delivery.

The first pass maintains coordinates from current utterances. The second pass can
only inspect the selected originals. Timing is diagnostic and is never a trigger.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime
import re

from . import agenda, compression, direction, practice_evidence, progress
from .maintenance.extract import _reported_ranges


# Normalize only for matching. Never use the normalized copy for evidence or display.
_SCRIPT = str.maketrans("準備試設計統體練習幫學習標換暫復開關講職進題別轉換順序",
                        "准备试设计统体练习帮学习标换暂复开关讲职进题别转换顺序")
_LABEL = re.compile(r"【[^】]*】")
_REPORTED = re.compile(r"^[^，。]{0,14}(?:说|写道|表示|问道|发来)[:：]|^(?:有人|同事|朋友|老师|她|他)(?:说|问|写|让|请)")
_RELEASE = re.compile(
    r"^(?:(?:我们|现在|请|好|可以|重新|还是|那就|已经|我想|我决定|我们现在|那)[ ,，]*)*"
    r"(?:恢复(?:练习|训练|原目标|目标|主线|备考|面试|学习|提醒|出题|推进|整体|正常)?(?=[吧了。！!；;\s]|$)|"
    r"回到?(?:原来(?:的)?|之前的|原|整场|整体|整个)?(?:目标|主线|模拟|复习|训练|计划|面试)|"
    r"按原目标|(?:撤销|取消|解除).{0,8}(?:限制|暂停)|"
    r"(?:please |let['’]s )?(?:resume(?: (?:practice|training|now|the session))?|back to (?:the )?(?:goal|plan))[.!]?$)", re.I)
_CANCEL = re.compile(r"取消|作废|放弃|终止|不再.{0,5}(?:准备|训练|学习|继续)|"
                     r"\b(?:cancel(?:led|ed|ling|ing)?|abandon(?:ed)?|no longer|changed my mind|switch to)\b",re.I)
_HOLD = re.compile(r"暂缓|搁置|停一停|先停|歇一|休息|(?:先|暂时|今天)?不(?:用|需要|想|再)?(?:继续|练|出题|提醒|推荐|建议)"
                   r"|(?:先不|晚点再|等会再|别再|别给|不要再|不要给|先别).{0,8}(?:(?<!话)题|提醒|推荐|建议|恢复|推送)"
                   r"|(?:请停|停下|停一下|够了|停止|等我(?:通知|说|确认))"
                   r"|(?:^|[，。；\s]|今天|暂时|现在|就|先|这次)到(?:这[里儿]|此)"
                   r"|(?:别(?!只)|不(?:许|得|准|想|需要|必|能|用|再|打算|要(?!只)|安排)|无[须需]|禁止|请勿)"
                   r"[^，。！？\n]{0,18}(?:练|提醒|建议|推荐|(?<!话)题|下一步|催|继续|指引|作业|推送)"
                   r"|(?:不想|别|不要|不再|请勿|不希望|拒绝|不做|不接受|不安排|无需)"
                   r"[^，。！？\n]{0,14}(?:打扰|打断|练习|训练|催促|提醒|推送|出题)"
                   r"|(?:练习|训练|任务|备考|复习|出题|提醒)[^，。！？\n]{0,6}(?:放一放|先放下|缓一缓|推迟|搁置)"
                   r"|\b(?:never|not to|no)\b[^.!?;\n]{0,30}\b(?:interrupt|disturb|prompt|practice|train|remind|exercises?)\b"
                   r"|\b(?:don['’]t|do not|stop|no more|skip|hold off|not now|leave it|wait|rather not)\b",re.I)
_DIVE = re.compile(r"只(?:想|关注|聊|看|谈|研究|讨论|练|解决|做|考虑|查|检查|核对|改|调整)|就(?:聊|谈|看|练)|专注|深挖|先不(?:切换|换|转|聊别的)|"
                   r"(?:我|想|先|请|还要).{0,24}(?:多挖|多钻研|钻研一会|多钻一会|深入一会|再深究|多花点时间|多研究一会|多聊一会)|"
                   r"在我.{0,12}(?:结束|说完|喊停|叫停).{0,10}前|"
                   r"(?:不要|别)(?:往|推进|换|切换|转|打断|跳)|"
                   r"\b(?:focus (?:only )?on|stay (?:with|on)|dig deeper|until i say|just (?:talk|discuss|study|explore|practice))\b",re.I)
_UNCLEAR = re.compile(r"(?:不是不|并非不|不是说|没有说|没有让|不确定|要不要|是否|考虑要|暂时不打算|不想|不能|别|不再|不要|不用)"
                      r".{0,16}(?:恢复|继续|取消|暂停|回到|解除|放弃|停下|改目标|转向)|"
                      r"(?:不想|不再|不要|不打算|并非|不是|没要).{0,8}(?:练习|面试|准备|训练|目标)")
_DISOWN = re.compile(r"(?:我|已经|^)(?:不准备|不参加|不备考|不复习|不(?:再|去)?面(?!向|对)|不打算参加|没(?:有)?说(?:过)?我|没(?:有)?打算|从没想过)"
                     r"|(?:面试|应聘|考试|备考|目标|训练|练习)(?:这件事|的事|这事)?(?:就)?(?:到此为止|到这[里儿]|结束了)"
                     r"|\b(?:i do not|i don't|i never|i am not)\b.{0,30}\b(?:plan|prepare|want|said|preparing)\b",re.I)
_UNSPECIFIED = re.compile(r"(?:请|希望|想让).{0,12}(?:陪我|和我|一起).{0,12}(?:练|复习|过一遍|准备|复盘)")
_DETAIL = re.compile(r"^(?:是|想练|主要是|主题是|具体是).{0,36}(?:面试|技术面|备考|考试|比赛|模拟|排练|训练|练习|复习)")
_CAREER = re.compile(r"面试|(?:技术|业务|专业|项目|模拟)面(?:试)?|面.{1,20}(?:岗位|设计)|考官|\binterview\b",re.I)
_INTENT = re.compile(r"(?:我|请).{0,16}(?:要|得|准备|打算|希望|想|参加|复习|练习|整体|模拟|系统地)|陪我|帮我|带我|请当")
_COACH = re.compile(r"(?:咱们|我们|陪我|帮我|带我|请你).{0,18}(?:过一遍|练一|复习|模拟|查漏|训练|演练|练习)")
_REVIEW = re.compile(r"^(?:我(?:们)?(?:现在|接下来|最近|这次)?(?:要|需要|得|想|打算|希望|正在|在)?"
                     r"(?:准备|复习|学会|学习|系统学|备考|练习|排练|改善|改进|掌握|搞懂)|"
                     r"我(?:们)?(?:现在|接下来|最近|这次)?(?:要|需要|想|打算|希望)(?:让|使得)|"
                     r"(?:现在|这次|这回|今天|本次|目前)(?:我|我们)?(?:要|想|准备|希望|打算)(?:让|练习|改进|设计|学习|准备)|"
                     r"(?:现在|这次|接下来)(?:只关注|改为|改成|转向)|(?:把)?(?:新)?目标(?:换|调|改|更新)(?:为|成|整为))")
_ORDER = re.compile(r"(?:依次|先.{1,45}(?:再|然后|最后|接着)|按顺序|分别|逐项|逐个)")
_NEGATED_PRACTICE = re.compile(r"没(?:有)?|还未|并未|如果|假如|假设|也许|可能|应该|能否|只(?:听|看|读)|[?？]|"
                               r"(?:打算|想要|计划|准备|明天|下次|下周|下个月|过几天|以后|将来)"
                               r".{0,12}(?:开始|动手|试|练|画|做|改|写|答|测|设计|解决)|"
                               r"\b(?:if|never|not|might)\b", re.I)
_ATTEMPT = re.compile(r"我(?:也)?(?:已经|已|这次|又|继续|先|刚才|曾经|再|就|会先|实际|刚|来)?(?:独立|单独|亲自|自己)?"
                      r"(?:讲|答|说|给出|拿|画|选|试|练|答|写|改|用|比较|记录|做|算|测|取|填|设计|完成|构建|构造|调整|演示)")
_RESULT = re.compile(r"(?:实测|复测|测出).{0,24}[一二三四五六七八九十百\d]+(?:毫秒|秒|分|%|％|成|人|项)")
_METRIC = re.compile(r"读对|答对|得分|正确率|通过率|准确率|完成率|延迟|耗时|失败率|错误率")
_NO_RESULT = re.compile(r"未达|未能|并未|未通过|没(?:有)?通过|假如|假设|例如|如果|可能|示范|不满足|不能确认|[?？]|"
                        r"不(?:符合|满足)|没(?:有)?(?:满足|达到|符合|完成)|不代表|(?:据说|听说|他说|她说)")
_NUMBER = re.compile(r"[0-9零一二三四五六七八九十百千万]+(?:\.\d+)?([人条个项份次张分小时米件秒%])")


@dataclass(frozen=True)
class _Intent:
    events: tuple[tuple[str,str], ...] = ()
    skip: bool = False


def _intent(text):
    original = text.strip()
    plain = original.translate(_SCRIPT)
    # Use the same quotation boundaries as maintenance, including apostrophes
    # adjacent to Chinese text. Preserve positions in the unmodified message.
    chars = list(plain)
    for left,right in _reported_ranges(plain):
        chars[left:right] = " "*(right-left)
    masked = _LABEL.sub(lambda m:" "*len(m[0]),"".join(chars))
    if re.match(r"^(?:[>]|<pasted_content>|<northstar-context>|\[Pasted text|" + "\x60"*3 + ")", masked):
        return _Intent(skip=True)
    # A quoted release cannot grant permission. An independent instruction after a
    # quotation still suppresses action. Ambiguous mixed passages stay conservative.
    # Split at quotation boundaries before filtering speech by other people.
    # In “A said ‘...’, I want to stop” the trailing instruction belongs to the user.
    pieces = [s.strip(" ，,") for s in re.split(r"(?<=[。！？!?；;\n])|(?<=\.)\s+|\s{3,}", masked) if s.strip(" ，,")]
    direct = [s for s in pieces if not _REPORTED.search(s) and not direction._QUOTED.search(s)]
    if masked!=plain and re.search(r"我(?:刚才|之前)?(?:说|要求|强调|提到)",masked) and _HOLD.search(plain):
        return _Intent((("uncertain",original),))
    if not direct:
        return _Intent(skip=True)
    value = " ".join(direct)
    mixed = len(direct) != len(pieces) or masked != plain
    if agenda.conflicted(value):
        return _Intent((("uncertain",original),))
    if (mixed and masked==plain and agenda.adopts(value)
            and any(kind=="scope" for kind,_ in agenda.changes(plain))
            and not (_HOLD.search(value) or _CANCEL.search(value) or _DIVE.search(value)
                     or _UNCLEAR.search(value) or direction._PAUSE.search(value) or agenda.held(value))):
        # A reported scope becomes relevant only when the user's own clause
        # adopts it. It still cannot establish performance or unpause a task.
        return _Intent((("agenda",original),),skip=True)
    if mixed and not (_DISOWN.search(value) or _HOLD.search(value) or _DIVE.search(value) or direction._PAUSE.search(value)
                      or _CANCEL.search(value) or _UNCLEAR.search(value) or agenda.held(value)):
        return _Intent(skip=True)
    if (not mixed and _CAREER.search(direct[0]) and _COACH.search(value)
            and not direction._OTHER_OR_DENIED.search(value) and not _REPORTED.search(value)):
        # e.g. an event in one sentence and an unambiguous request in another.
        goal = direct[0]
    else:
        goal = ""
    events = []
    agenda_change = False
    endorsed = not mixed and agenda.adopts(value)
    task_shift = None
    deferred = False
    for sentence in direct:
        if not mixed and (replacement:=agenda.replacement(sentence)):
            goal = task_shift = replacement
            events.append(("defer",sentence))
            continue
        if _DISOWN.search(sentence):
            goal = ""
            events.append(("cancel",sentence))
            continue
        if not mixed and agenda.deferred(sentence) and not _HOLD.search(sentence) and not agenda.held(sentence):
            deferred = True
            continue
        if not mixed and agenda.shift(sentence) and not _HOLD.search(sentence):
            goal = sentence
            if agenda.task(sentence):
                task_shift = sentence
            continue
        if not mixed and (updates:=agenda.changes(sentence,endorsed=endorsed)):
            if any(kind=="uncertain" for kind,_ in updates):
                return _Intent((("uncertain",original),))
            agenda_change = True
            unscoped = agenda.general_limits(sentence)
            if (not _HOLD.search(unscoped) and not direction._PAUSE.search(unscoped)
                    and not _CANCEL.search(sentence) and not agenda.held(sentence)
                    and not direction._goal(sentence)):
                continue
        if (_UNCLEAR.search(sentence) and not re.search(r"(?:已|已经)取消",sentence)
                and not re.search(r"(?:不要|别|不用)(?:再)?(?:给我)?安排(?:训练|练习)",sentence)):
            events.append(("uncertain",original))
            break
        clauses = re.split(r"[,，]",sentence)
        release = any(_RELEASE.match(c.strip()) for c in clauses)
        if release and (mixed or re.search(r"(?:明天|以后|之后|待会|晚点|下次|过几天|将来|如果|再说|不|别|[?？])", sentence)):
            events.append(("uncertain",original))
            break
        # A release applies to a particular restriction. It must never hide a
        # separate cancellation or revive a goal from earlier in this message.
        cancel_text = re.sub(r"取消[^，,。；;]{0,8}(?:暂停|限制)","",sentence) if release else sentence
        if _CANCEL.search(cancel_text):
            if re.search(r"如果|可能|[?？]",sentence):
                return _Intent((("uncertain",original),))
            goal = ""
            events.append(("cancel",sentence))
            continue
        elif (not mixed and not release and not direction._OTHER_OR_DENIED.search(sentence)
              and not re.search(r"如果|假如|假设|[?？]",sentence)
              and not direction._PAUSE.search(clauses[0]) and not _HOLD.search(clauses[0])
              and (direction._goal(sentence) or _REVIEW.search(sentence)
                   or (_CAREER.search(sentence) and _INTENT.search(sentence)
                       and not re.search(r"^(?:把|暂停|先停)",sentence)))):
            goal = sentence
        elif (_ORDER.search(sentence) and direction._outline(sentence) and not agenda.held(sentence)
              and not _practice(original) and not _practice(sentence)
              and re.search(r"(?:依次|分别|顺序|逐[个项]|先(?:练|看|学|复习|讲|讨论|过|从|准备))",sentence)
              or _DETAIL.search(sentence) and not mixed):
            events.append(("clarify",original))
        if release:
            events.append(("resume",original))
    if goal:
        # Use a precise source span for a replacement following a cancellation.
        pos = plain.find(goal)
        wording = original[pos:pos+len(goal)] if task_shift or any(k=="cancel" for k,_ in events) else original
        events = [(k,q) for k,q in events if k!="clarify"] + [("goal",wording)]
        if task_shift and any(agenda.held(s) for s in direct if s!=task_shift):
            events.insert(0,("defer",original))
    if agenda_change and not task_shift:
        events.append(("agenda",original))
    if not any(k=="uncertain" for k,_ in events):
        change = None
        scope = re.sub(r"(?:不应|不要|别|不能)只(?:练|做|看|学|讲|讨论)","",value)
        if task_shift:
            # A delivery task supersedes the syllabus; no implied exercise.
            if _HOLD.search(task_shift) or direction._PAUSE.search(task_shift):
                change = "pause"
        elif not any(k=="resume" for k,_ in events):
            limits = agenda.general_limits(value) if agenda_change else value
            if _HOLD.search(limits) or direction._PAUSE.search(limits) or agenda.held(value):
                change = "pause"
            elif (_DIVE.search(scope) or direction._DEPTH.search(scope)) and (
                    not agenda_change or _DIVE.search(limits) or direction._DEPTH.search(limits)):
                change = "deep_dive"
            elif direction._EXPLORE.search(value):
                change = "explore"
            elif not deferred and direction._DECLINE.search(limits):
                change = "decline"
        elif (_HOLD.search(value) or _DIVE.search(value)
              or direction._PAUSE.search(re.sub(r"(?:解除|取消)[^，,。；;\s]{0,8}?暂停","",value))):
            # A release in one clause cannot erase a second, competing hold.
            change = "uncertain"
        if change:
            events.append((change,original))
    if not events and not mixed and _UNSPECIFIED.search(value):
        return _Intent((("pending",original),))
    return _Intent(tuple(events),mixed or deferred)


def _plan(text):
    plain = text.translate(_SCRIPT)
    if stated := practice_evidence.outline(plain):
        return stated, False
    if stated := direction._outline(plain):
        return stated, False
    # A free list of topics can be in the middle of a goal, not just after
    # "first". Only short labels, never commands or pasted prose.
    match = re.search(r"(?:把|包括|涵盖|复习|涉及)([\w +\-]{1,16}、[\w 、+\-]{2,65}?)(?:都|全部|逐个|[。；]|$)",plain)
    if match:
        labels = [s.strip() for s in re.split(r"[、和与及]",match[1]) if s.strip()]
        if 2 <= len(labels) <= 8:
            return list(dict.fromkeys(labels)), False
    if _CAREER.search(plain) and re.search(r"工程|开发|设计|架构|技术|software|system",plain,re.I):
        return ["架构","评估","上线",*sorted(direction._NAMES.keys()-{"架构","评估","上线"})], True
    if _CAREER.search(plain) and re.search(r"分析|数据|研究|调研|analytics|analyst",plain,re.I):
        return ["统计推断","业务问题","数据质量","结果沟通"],True
    topics, _ = direction._plan(plain, [])
    if topics:
        return topics, True
    if _CAREER.search(plain):
        return ["岗位需求", "经历与证据", "风险与取舍"], True
    return ["目标与条件", "方法选择", "效果验证"], True


def _practice(text):
    if (answer := practice_evidence.practice(text)) is not None:
        return answer
    return (not _NEGATED_PRACTICE.search(text)
            and not re.search(r"(?:我(?:打算|计划|准备|想要|还未|还没|从未|并未)|(?:别人|朋友|他|她|同事)(?:替|帮|代)我)",text)
            and bool(direction._TRY.search(text) or _ATTEMPT.search(text)
                     or re.search(r"我会(?:先|从).{0,12}(?:取|拿|做|写|给|用|选|算|画|统计)",text)))


def _measured(text):
    return (not _NO_RESULT.search(text)
            and not re.search(r"(?:打算|计划|预期|希望|建议|准备|我会|目标|假定|举例|比如).{0,48}"
                              r"(?:通过|正确率|得分|准确率|失败率|错误率|耗时|延迟)",text)
            and bool(direction._RESULT.search(text) or _RESULT.search(text)
                     or compression.metric(text)
                     or _METRIC.search(text) and direction._WORSE.search(text) and _NUMBER.search(text)))


def _paired(user, answer):
    # The original feedback isn't a review of a subsequently edited answer.
    if not progress._pair(user,answer):
        return False
    if user.get("version",1)==1:
        return True
    try:
        return datetime.fromisoformat(user["recorded_at"]) <= datetime.fromisoformat(answer["recorded_at"])
    except (KeyError,TypeError,ValueError):
        return False


def _assessment(topic,user,answer):
    turn = direction._turn(topic,user,answer)
    if not _practice(user["text"]):
        return replace(turn,stage=1,result=None,trend="unknown")
    for row in (answer,user):
        if row and _measured(row["text"]):
            return replace(turn,stage=3,result=row,trend=(
                "declining" if direction._WORSE.search(row["text"]) else "reported"))
    return replace(turn,stage=2,result=None,trend="improving" if turn.trend=="improving" else "unknown")


def _coverage(topics,events):
    records = direction._coverage(topics,events)
    for topic, record in records.items():
        record.update(practice_evidence.profile([e for e in events if e.topic==topic]))
        observations = [event for event in events if event.topic==topic and event.result]
        measured = [(compression.metric(event.result["text"]),event) for event in observations]
        if (len(measured)>1 and all(value for value,_ in measured)
                and len({(value[0],e.result["speaker"]) for value,e in measured})==1):
            # "Best" refers to the reported figure, never to mastery or a
            # verified improvement. The last attempt remains independent.
            best = max(measured,key=lambda pair:pair[0][1])[1]
            record["best"] = best.evidence()
    return records


def _record_controls(rows):
    entries, skipped = [], set()
    pending = None
    # A broad request for silence applies across topic changes. Record live
    # holds independently; a replacement must not implicitly grant permission.
    holds = []
    preferences = agenda.Agenda()
    active = False
    for i, row in enumerate(rows):
        if row["speaker"] != "user":
            continue
        intent = _intent(row["text"])
        if intent.events or intent.skip:
            skipped.add(i)
        for kind, phrase in intent.events:
            ref = progress._ref(row,phrase)
            event = (i,kind,"",{**ref,"text":phrase})
            if kind=="defer":
                entries.append(event)
                active = False
                continue
            if kind=="agenda":
                if active:
                    preferences.apply(agenda.changes(phrase.translate(_SCRIPT)))
                    entries.append((i,"clarify","",event[3]))
                if not intent.skip and _practice(phrase):
                    skipped.discard(i)
                continue
            if kind in ("goal","cancel"):
                preferences = agenda.Agenda(muted=preferences.muted)
                active = kind=="goal"
            if kind == "pending":
                pending = (i,"goal","",event[3])
                continue
            if kind=="clarify" and pending and i==pending[0]+2 and rows[i-1]["speaker"]=="assistant":
                entries.append(pending)
                active = True
            if kind=="clarify" and not active:
                continue
            pending = None
            if kind=="goal":
                entries.extend([event,*holds])
                continue
            if kind in ("pause","decline","uncertain"):
                holds.append(event)
            elif kind=="resume" and holds:
                snapshot,_ = progress._replay(entries)
                live = next((c for c in reversed(snapshot["constraints"]) if "ended_by" not in c),None)
                if live and live["id"]==holds[-1][3]["id"] and live["kind"]!="uncertain":
                    holds.pop()
            entries.append(event)
    state, _ = progress._replay(entries)
    start = max((i for i,k,_,_ in entries if k in ("goal","cancel")),default=-1)
    goal = state["goal"]
    if goal and goal.get("version",1)>1:
        # The transcript is ordered by turn, not by edit time. A later
        # correction of the opener can invalidate the entire former syllabus.
        # Keep the older scope reachable without attaching it to the new task.
        def older(ref):
            if ref["id"]==goal["id"]:
                return False
            try:
                return datetime.fromisoformat(ref["recorded_at"]) < datetime.fromisoformat(goal["recorded_at"])
            except (KeyError,TypeError,ValueError):
                return True
        stale = [ref for ref in goal.get("clarifications",[]) if older(ref)]
        if stale:
            state["evidence"] = stale
            state["goal"] = {k:v for k,v in goal.items() if k!="clarifications"}
            state["scope_conflict"] = True
            if state["status"]=="active":
                state["status"]="uncertain"
    return state, skipped, start, preferences


def _attempt_spans(user, topics):
    """Bind each trial to its own clause, even when a change comes first.

    Exact coordinates include an adjacent score, never the next directive.
    A score in the assistant's reply cannot disambiguate multiple attempts.
    """
    text = user["text"]
    parts = list(re.finditer(r"[^，,。；;！？!?\n]+[，,。；;！？!?]*",text))
    if len(parts)<2 or re.search(r"^(?:假如|假设|如果|示范|例如|明天|以后|下次|下周)",text):
        return []
    trials = []
    for i,part in enumerate(parts):
        body = part[0]
        if not _practice(body) or direction._QUOTED.search(body) or _REPORTED.search(body):
            continue
        topic = direction._topic(body,topics)
        if not topic:
            continue
        if trials and re.search(r"从.{1,20}到|包括|包含|涵盖",body):
            # A list of components in the description of an earlier attempt
            # is not evidence of an independent exercise for each component.
            continue
        end = part.end()
        if i+1<len(parts):
            following = parts[i+1]
            if (_measured(following[0]) and not _practice(following[0])
                    and not direction._topic(following[0],topics) and not agenda.changes(following[0])):
                end = following.end()
        span = dict(user,text=text[part.start():end],start=user.get("start",0)+part.start())
        trials.append((topic,span))
    return trials


def _observe(rows, topics, skipped, start):
    entries = []
    for i in range(start+1,len(rows)):
        user = rows[i]
        if i in skipped or user["speaker"]!="user":
            continue
        answer = rows[i+1] if i+1<len(rows) and _paired(user,rows[i+1]) else None
        name = direction._topic(user["text"],topics)
        # A concrete answer can follow a single named question. Only borrow
        # its subject from the adjacent paired exchange, never from the reply
        # that grades this answer or from an arbitrary earlier discussion.
        if (not name and _practice(user["text"]) and i>=2 and i-2 not in skipped
                and _paired(rows[i-2],rows[i-1]) and re.search(
                    r"[?？]|请(?:你|回答|说|讲|给)|再(?:试|答|讲)|补充",rows[i-1]["text"])):
            subjects = [t for t in topics if direction._topic(rows[i-1]["text"],[t])]
            if len(subjects)==1:
                name = subjects[0]
        trials = _attempt_spans(user,topics)
        if trials and (len(trials)>1 or agenda.changes(user["text"]) or trials[0][0]!=name):
            for subject,span in trials:
                entries.append((i, _assessment(subject,span,answer if len(trials)==1 else None)))
        else:
            entries.append((i, _assessment(name,user,answer)))
    if not entries:
        return [], None, True, None, False
    # An otherwise unnamed quantity can be part of a run of revisions.
    # Require two adjacent, explicitly named attempts with the same unit.
    for j in range(len(entries)-2):
        (i,first),(_,second),(_,third) = entries[j:j+3]
        if first.topic is None and second.topic and second.topic==third.topic:
            units = [_NUMBER.findall(t.user["text"]) for t in (first,second,third)]
            if all(t.stage==2 for t in (first,second,third)) and len(units[0])==1 and units.count(units[0])==3:
                entries[j] = i, replace(first,topic=second.topic)
    prior = [e for _,e in entries[:-1] if e.topic]
    i,last = entries[-1]
    current = last.topic or direction._current(prior, topics, rows[i:i+2])
    # An incidental overlap with a question or demonstration is not a signal
    # that the reader wants to skip a never-practised item in a stated order.
    if not last.topic and current and not any(e.topic==current and e.stage>=2 for e in prior):
        if len([e for e in prior if e.topic==current])<2:
            current = None
    events = prior + ([replace(last,topic=current)] if current else [])
    recent = [v for _,v in entries[-4:-1]]
    consecutive = (len(recent)==3 and len({t.user.get("turn_id") for t in recent})==3
                   and all(t.topic==current and t.feedback for t in recent))
    quiet = not consecutive or last.stage>1 or not last.feedback
    detail,repeat = practice_evidence.detail([e for _,e in entries])
    return events, current, quiet, detail, repeat


def _exercise(target, topic, goal, coverage):
    # Prefer a task-specific situation when available, with a checkable output.
    if re.search(r"故障|容错|应急|应变|异常处理|可靠性|incident",target,re.I):
        return (f"要试一轮「{target}」吗？",
                "运行中一部分请求突然超时，刚改过的组件和上游都可能是原因。"
                "请说出如何先减小影响、用哪个信号区分两种原因，再怎样确认恢复。"
                if _LEARNING_TECH.search(goal) else
                "现场进行到一半，关键设备突然无法使用。先保住哪一项结果？如何验证替代办法可用？")
    if (re.search(r"架构|系统全貌|端到端|评估|测评|评测|验证|测量|观测|测温|上线|发布|部署|^(?:曝光|检索)$",target)
            and (_LEARNING_TECH.search(goal.translate(_SCRIPT)) or re.search(r"测量|观测|测温|^曝光$",target))):
        return direction._activity(target,topic)
    if re.search("理由|观点|论证|说服|表达|回应|辩论",target):
        scenario = f"针对「{target}」，请选刚才讨论中的一个主张，用两句话向持不同意见的人说明理由。哪一个反例足以改变结论？"
    elif re.search("数据|量化|估算|分析|推断|统计|概率|样本",target):
        scenario = "两个方案各随机分给 100 名新用户，分别有 20 人和 24 人完成注册。怎样判断这点差距能否排除抽样波动？请给出假设和一种检验办法。"
    elif re.search("岗位|经历|经验",target):
        scenario = "面试官想了解你如何在进度落后的情况下与人协作。你做了什么？请列出一项行动、能核对的结果，以及仍无法归因于你的部分。"
    else:
        # Use the actual task and its upstream/downstream dependencies. Never
        # turn an arbitrary pasted clause or user instruction into a prompt.
        context = re.split(r"[，,。！!；;\n]",goal,maxsplit=1)[0].strip()
        prefix = f"你提出过「{context}」。" if progress._plain(context,60) else ""
        others = [name for name in coverage if name != target and progress._plain(name,24)]
        if others:
            pair = others[0]
            scenario = (prefix+f"请做一次「{target}」的微型演练，给出第一步和可核对的产出。"
                        f"如果这一步出了问题，会怎样影响「{pair}」？请给出一个具体信号和调整办法。")
        else:
            scenario = (prefix+f"围绕「{target}」，假设可用时间临时减半。请演示最关键的一步，"
                        "说出一个不能省掉的检查和出现异常时的处理办法。")
    return f"要试一题关于「{target}」的练习吗？",scenario


_LEARNING_TECH = re.compile(r"系统|工程|技术|软件|开发|设计|平台|服务|\bsystem\b",re.I)
_STUDY = re.compile(r"练|学习|复习|面试|申请|答辩|备考|比赛|准备考试|上课|培训|训练|模拟|掌握|搞懂|学会|理解|"
                    r"\b(?:learn|study|practi[sc]e|interview|rehearse|rehearsal|training)\b",re.I)


def _offer(state, prior, quiet, preferences, repeat=False):
    topic, coverage = state["current_topic"],state["coverage"]
    recent = prior[-3:]
    stalled = not quiet and direction._repeated(recent)
    metrics = [set(_METRIC.findall(e.result["text"])) for e in recent if e.result]
    regression = (not quiet and len(metrics)==3 and set.intersection(*metrics)
                  and recent[0].trend=="reported" and all(e.trend=="declining" for e in recent[1:]))
    if regression and not preferences.priority and preferences.allowed(topic):
        offer = direction._offer(state["goal"],coverage,False,recent,topic,False)
        return offer, bool(offer)
    candidates = preferences.candidates(coverage)
    if any(not preferences.allowed(t) for t in preferences.priority):
        return None,False
    # When the current question is incidental (no identifiable topic), an
    # inferred lexical overlap must not take precedence over stated order.
    target = next((name for name in candidates if (name!=topic or name in preferences.priority)
                   and coverage[name]["stage"] in progress._STAGES[:2]),None)
    if not target or not progress._plain(target,64):
        return None,False
    action, exercise = _exercise(target,topic,state["goal"]["text"],candidates)
    level = coverage[target]["level"]
    context = state.get("focus_detail") or (topic if stalled else None)
    prefix = "按你指定的顺序，" if preferences.priority else "按建议的范围，" if state["coverage_basis"]=="suggested" else ""
    if context and not prefix:
        prefix = f"最近都在讨论「{context}」，"
    finding = {"demonstrated":"有助手示范，未见你亲自尝试",
               "discussed":"有讨论，未见你亲自尝试"}.get(level,"还没有练习记录")
    reason = f"{prefix}「{target}」{finding}。"
    if repeat and state["coverage_basis"]=="stated":
        stalled = True
    return dict(kind="coverage",target=target,action=action,exercise=exercise,reason=reason,
                source_id=state["goal"]["source_id"],evidence=[e.evidence() for e in recent]),stalled


def _evaluate(rows, diagnostics, requested):
    state, skipped, start, preferences = _record_controls(rows)
    pending = len(rows)<2 or not _paired(rows[-2],rows[-1])
    state.update(answer_pending=pending,muted=preferences.muted,task_only=False,
                 plan=[],training=False,focus_detail=None)
    if state.get("scope_conflict"):
        state.update(diagnostics=diagnostics,timing="suppressed",priority=[],excluded=[],
                     clarification="目标已更正，先前的练习顺序仍适用吗？请在聊天里重新说明当前目标和范围。")
        return dict(state=state,suggestion=None,practice_available=False)
    goal = state["goal"]
    intent = goal and goal["text"]
    for note in (goal or {}).get("clarifications",[]):
        if not agenda.changes(note["text"].translate(_SCRIPT)):
            intent = note["text"]
    topics, inferred = _plan(intent) if intent else ([],True)
    task_only = bool(goal and agenda.task(goal["text"].translate(_SCRIPT)))
    if task_only:
        topics,inferred = [],False
    if preferences.scope:
        topics,inferred = preferences.scope,False
    topics = list(dict.fromkeys([*preferences.priority,*topics]))
    if inferred and goal:
        # A user-named abbreviation can anchor a local discussion without
        # committing the user to a technical syllabus.
        last = next((row["text"] for i,row in reversed(list(enumerate(rows)))
                     if i>start and i not in skipped and row["speaker"]=="user"),"")
        if not direction._topic(last,topics) and (label:=re.match(r"^([A-Z][A-Z0-9]{1,11})(?![A-Za-z0-9])",last)):
            topics.append(label[1])
    training = bool(goal and not task_only and
                    (_STUDY.search(intent) or _STUDY.search(goal["text"]) or preferences.priority or preferences.scope))
    if not training and inferred:
        topics = []
    events,current,quiet,detail,repeat = _observe(rows,topics,skipped,start)
    coverage = _coverage(topics,events)
    stage = coverage[current]["stage"] if current else "讨论过" if len(rows)>start+1 else "未见证据"
    state.update(coverage=coverage,current_topic=current,current_stage=stage,
                 task_only=task_only,plan=topics,training=training,focus_detail=detail,
                 priority=preferences.priority,excluded=preferences.excluded,
                 coverage_basis="suggested" if inferred else "stated",diagnostics=diagnostics)
    step = None
    eligible = False
    if not goal or state["status"]!="active":
        state["clarification"] = {
            "uncertain":"这段话的限制不够明确。请在新会话重新说明目标、已练的内容和仍有效的限制，再检查进度。",
            "cancelled":"这项目标已取消。如需继续，请在当前聊天里说明新目标。",
            "no_goal":"还没找到明确的整体目标。请在当前聊天里说明想完成什么，再查看进度。"
        }.get(state["status"],"按你的要求暂不出题。想继续时，请在原聊天明确恢复，再检查进度。")
    elif pending:
        state["clarification"] = "末问还没有配对的答复。先回答当前问题，再来检查。"
    elif task_only:
        state["clarification"] = "当前任务已经改变，先按新要求完成眼前的工作。"
    elif not training:
        state["clarification"] = "这次没有提出学习或演练要求，先按当前目标核对工作。"
    else:
        prior = events[:-1] if current else events
        step, eligible = _offer(state,prior,quiet,preferences,repeat)
        if preferences.muted or diagnostics.get("tail_gap") or len(rows)-2 in skipped:
            eligible = False
        if not step:
            state["clarification"] = "没找到新的练习方向。可以在聊天中补充想检查的范围。"
    state["timing"] = "eligible" if eligible else "quiet" if step else "suppressed"
    return dict(state=state,suggestion=step if requested or eligible else None,practice_available=False)


class Tracker:
    """Incremental evidence selector for one authorized, ordered conversation.

    Append changes only selection hints. Every review requires a fresh authorized
    snapshot and discards hints after any edit, removal, reordering or scope change.
    The shipping path uses a disposable tracker and retains no derived profile.
    """
    def __init__(self):
        self.selection = compression.Selection()
        self.topics = []
        self.source = None
        # Bounded hints, never copies of the transcript. A later measure or
        # successful retry should not evict the earlier question or critique.
        self.milestones = {}
        self.prior = None

    def append(self,row):
        progress._validate_sources([row])
        if not row.get("source_id") or self.source and self.source != row["source_id"]:
            raise ValueError("ambiguous source")
        self.source = row["source_id"]
        text = row["text"]
        user = row["speaker"]=="user"
        intent = _intent(text) if user else _Intent()
        reset = False
        for kind,phrase in intent.events:
            if kind in ("goal","cancel"):
                reset = True
                self.topics = []
                self.milestones.clear()
            if kind in ("goal","clarify"):
                self.topics = _plan(phrase)[0]
            elif kind=="agenda":
                for update,names in agenda.changes(phrase.translate(_SCRIPT)):
                    if update in ("priority","scope"):
                        self.topics = list(dict.fromkeys([*names,*self.topics]))
        topic = direction._topic(text,self.topics) if user and not intent.skip and not intent.events else None
        attempted = user and _practice(text)
        score = 3 if (attempted or not user) and _measured(text) else 2 if attempted else 1
        trials = _attempt_spans(row,self.topics) if user and not intent.skip and attempted else []
        split = trials and (len(trials)>1 or trials[0][0]!=topic)
        if self.prior and not user:
            previous,subject,stage = self.prior
            if subject and row.get("turn_id")==previous:
                if stage >= 2 and practice_evidence.critique(text):
                    self.milestones[subject,"critique"] = len(self.selection.signatures)-1
                elif stage==1 and practice_evidence.example("",text):
                    self.milestones[subject,"example"] = len(self.selection.signatures)-1
        if user and topic and not attempted and practice_evidence.request_example(text):
            self.milestones[topic,"request"] = len(self.selection.signatures)
        self.prior = (row.get("turn_id"),topic,score) if user else None
        self.selection.remember(row,pin=bool(intent.events or split),topic=topic,stage=score,reset=reset)

    def report(self,current_messages,*,requested=True,practice=False):
        try:
            progress._validate_sources(current_messages)
            signatures = self.selection.signatures
            if len(signatures)>len(current_messages) or any(
                sig!=compression.digest(row) for sig,row in zip(signatures,current_messages)
            ):
                self.__init__()
            for row in current_messages[len(self.selection.signatures):]:
                self.append(row)
            pins = self.selection.pins
            try:
                self.selection.pins = pins.union(self.milestones.values())
                rows, diagnostics = self.selection.pick(current_messages)
            finally:
                self.selection.pins = pins
            diagnostics["request"] = "practice" if practice else "review" if requested else "shadow"
            if rows:
                return _evaluate(rows,diagnostics,requested)
            message = "必要的原话超过单次核对上限。请在新会话说明目标、仍有效的限制和已尝试的内容，再检查进度。"
        except ValueError:
            self.__init__()
            diagnostics = dict(input_rows=len(current_messages),input_chars=0,kept_rows=0,kept_chars=0,
                               reason="ambiguous_source_or_span",mode="unavailable",positions=[])
            message = "无法唯一核对会话或原话位置。请重新选择一段有明确目标和发言来源的会话。"
        state = progress._empty("unavailable")
        state.update(timing="suppressed",clarification=message,diagnostics=diagnostics)
        return dict(state=state,suggestion=None,practice_available=False)


def report(messages: list[dict], *, requested: bool=True, practice: bool=False) -> dict:
    return Tracker().report(messages,requested=requested,practice=practice)
