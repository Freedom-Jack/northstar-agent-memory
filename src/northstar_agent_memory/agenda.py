"""A conversation's stated order and limits, independent of the inferred topic list.

This module sees only the directly authored clauses selected by trajectory. A direct
change can narrow or reorder what is offered. It cannot release a hold, acknowledge an
exercise, or create evidence of performance.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import re


# Recognize grammatical roles. Labels are copied from this conversation.
_PRESENT = r"(?:现在|当下|眼下|目前|此刻|接下来|现阶段|这会儿)"
_SWITCH = re.compile(
    rf"^(?:{_PRESENT}(?:的任务是|的重点是|是要|我要|我得|我需要|我只想|只需|先得|要把|得把|要做的是)"
    r"|(?:我|我们)?(?:先)?(?:改做|改为做|转而|改去|转去|改为处理|改为解决))"
)
# A change of deliverable can be followed by a separate postponed course in
# the same utterance. Keep the new task independent of the old syllabus.
_DELIVERY = re.compile(
    rf"^(?:(?:我|我们)?{_PRESENT}|{_PRESENT}(?:我|我们)?|我(?:们)?(?:决定|想|要|得|需要))(?:先|决定|想|要|得|需要)*"
    r"(?:改(?:成|为)?(?:给|替|帮|去|写|做|整理|处理|设计|编|发|画|制作|准备一份)|转而|转去)"
    r"|^(?:我|我们)?(?:改给|改成给|改为给)"
    r"|^(?:now |instead )?(?:i(?:'d like to| want to| need to) |let['’]s )?(?:switch to |work on |write )",re.I)
_POSTPONE = re.compile(
    rf"^(?:{_PRESENT})?(?:先|暂时|暂且|暂)?不(?:用|再|去)?(?:准备|练习|练|面试|排练|复习|备考)"
    r"|(?:面试|练习|训练|备考|复习|准备).{0,8}(?:放一边|以后再说|先搁置|等会再|先停)")
_LEARN = re.compile(r"练习|复习|学习|演练|排练|模拟|备考|面试|练一|准备.{0,8}考试")
_DELAY = re.compile(r"^(?:等.{0,6}再|明天|过几天|改天|以后|将来|下次|下回|下周|晚点|回头)")
_HOLD = re.compile(r"(?:先|暂且|暂时|暂)?(?:放一放|先放下|搁一搁|搁着|缓一缓|等一等|歇一歇)"
                   r"|(?:训练|练习|备考|复习|准备|面试).{0,6}(?:留到|推到|推迟到|改到|放到)"
                   r"|等我.{0,6}(?:再说|通知|再接|再练|再开始)")
_SKIP = re.compile(r"^(?:不要|别|不想|请勿|先别|不用|暂不|不再|跳过|略过|先跳过|先略过)")
_EXCLUDE = re.compile(
    r"^(?:(?:这轮|这一轮|今天|本轮|这次|请|先|接下来|我|暂时))*"
    r"(?:(?:不要|别|不用|不想|不|不必|不要再|请勿)(?:再)?(?:练习|练|考|做|问|讲)(?:我)?|跳过|略过)"
    r"([^\s，。；！,;?？]{1,24})$"
)
_PREFER = re.compile(
    r"^(?:(?:请|接下来|这次|这一轮|这轮|现在|本轮|我想|我要|我希望|先))*"
    r"(?:下(?:一|个|一个)(?:题|项|轮|个环节|部分|练习|话题)?(?:请|想|先|就|我们|改|优先)*"
    r"(?:换成|换到|换为|改成|改为|练习|练|考|讲|学|做|是|看|讨论|复习)"
    r"|(?:优先|先来|先从)(?:练习|练|考|讲|学|做|看|讨论|复习)?"
    r"|(?:改练|换练|改考|改学|换成|改成|换到))(.{1,40})$"
)
# Never treat a third party's syllabus as the user's own intent unless the user
# independently asks to apply it.
_SCOPE = re.compile(r"(?:只考|仅考|只会考|(?:范围|考点)(?:改为|改成|就限于|只有|仅限于|是|限于)"
                    r"|(?:只要|只练|仅练|只做)(?=[\w +\-]{1,18}[、和与及]))(.{1,44})$")
_OTHER = re.compile(r"他|她|同事|同学|朋友|有人|别人|人家|表示|告诉|说|提到|通知|建议|转述")
_APPLY = re.compile(r"(?:按|照|根据).{0,12}(?:范围|要求|顺序|大纲|安排|这个|这样|上述|来练|来考|出题)")
_PUSH = re.compile(r"^(?:(?:请|这次|我|今天|暂时|先|以后|接下来))*(?:不必|不想|不要|别|不要再|不需要|不用|请勿)"
                   r"(?:再)?(?:主动|自动)(?:给我)?(?:提醒|推荐|建议|推送|安排|出题|打扰|打断)")
_RETAIN = re.compile(r"照旧|不变|按原|保持")
_UNBOUND = re.compile(
    r"^(?:这个|那个|这些|那些|别的|其他|别的部分|这一个|那一个|它|那项|这项|这个部分|第二个|第一个|前者|后者|之前的|原来的|上次的|一题|一道题|题|我|了|一下|任何|习|新的|了吧|下一个|下一项|一遍|更多|一会儿)$"
    r"|放一放|等我|不(?:要|用)|暂停|别再|只有|怎么|什么|能否|一下吧|如果|之后|还没|讲过|练过|做过|再说"
    r"|(?:这个|那个|这一个|之前的|上次的|别的|其他|同样的|一样的|其它|另外的|之后的|剩下的)(?:题|部分|东西|内容)?$"
)


def shift(text):
    return bool((_SWITCH.search(text) or _DELIVERY.search(text))
                and not re.search(r"[?？]|假设|如果|考虑|也许|\b(?:if|maybe)\b",text,re.I))


def replacement(text):
    """Return the user's new activity and any separate deferral of practice."""
    parts = [s.strip() for s in re.split(r"[,，。；;！!\n]+",text) if s.strip()]
    if (not any(_POSTPONE.search(s) or held(s) for s in parts)
            or re.search(r"[?？]|假设|如果|考虑|也许",text)):
        return None
    return next((s for s in parts if shift(s) and task(s)),None)


def task(text):
    return bool((shift(text) or re.search(r"只(?:写|改|做|交付|帮我|处理|解决|输出|校对)",text))
                and not _LEARN.search(text) and not re.search(r"\b(?:practi[cs]e|learn|interview)\b",text,re.I))


def adopts(text):
    return bool(_APPLY.search(text) and not conflicted(text))


def conflicted(text):
    return bool(re.search(r"(?:不要|别|不必|不用|不|是否|要不要|不确定).{0,5}(?:按|照|根据).{0,10}(?:范围|要求|顺序|大纲|安排)",text))


def deferred(text):
    return bool(_DELAY.match(text) and (re.search(r"(?:改|换|调整|优先|(?:再|先)练|再考|再学)",text)
                                        or _RETAIN.search(text)))


def held(text):
    return bool(_HOLD.search(text) or (_DELAY.match(text)
                and re.search(r"再.{0,4}(?:准备|继续|复习|备考)|再练(?:习)?[吧了。！!?？ ]*$",text)))


def labels(value):
    result = []
    for part in re.split(r"[、与和及]|(?:然后|再练|再考)",value):
        part = re.sub(r"^(?:练习|练|看|学|复习|检查|讲|做|过)+", "", part.strip())
        part = re.sub(r"(?:开始|入手|这部分|这一项|这项|部分|吧|了|一下)$","",part)
        if (not re.fullmatch(r"[\w+\- ]{1,24}",part) or _UNBOUND.search(part) or _SKIP.search(part)):
            return []
        if part not in result:
            result.append(part)
    return result if len(result)<=8 else []


def changes(text,*,endorsed=False):
    """Return scoped directives only. Unknown objects veto a proposal."""
    if re.search(r"[?？]|要不要|是否|如果|假设|也许|可能|(?:还|尚)未决定|不确定",text):
        return []
    apply = endorsed or adopts(text)
    changeset = []
    for clause in re.split(r"[,，。！!；;\n]+",text):
        clause = clause.strip()
        if not clause or _DELAY.match(clause) or re.search(r"不要只|别只|不应只|别的|任何|别再给",clause):
            continue
        if _PUSH.match(clause):
            changeset.append(("mute",[]))
            continue
        if _OTHER.search(clause) and not apply:
            continue
        for kind,pattern in (("scope",_SCOPE),("exclude",_EXCLUDE),("priority",_PREFER)):
            if match := pattern.search(clause):
                items = labels(match[1])
                if not items and kind=="exclude":
                    # A generic refusal remains a refusal, not an exclusion of
                    # one item. Let the general control recognizer process it.
                    break
                changeset.append((kind if items else "uncertain",items))
                break
    return changeset


def general_limits(text):
    """A prohibition scoped to a topic or to push alone doesn't forbid a manual review."""
    clauses = []
    for clause in re.split(r"[,，。！!；;\n]+",text):
        clause = clause.strip()
        if not clause:
            continue
        updates = changes(clause)
        if (updates and all(kind in {"mute","exclude","scope"} for kind,_ in updates)
                and not re.search("暂停|停下|出题了|练习了|先不练|等我|不要出题|拒绝",clause)):
            continue
        clauses.append(clause)
    return "，".join(clauses)


@dataclass
class Agenda:
    priority: list[str] = field(default_factory=list)
    scope: list[str] = field(default_factory=list)
    excluded: list[str] = field(default_factory=list)
    muted: bool = False

    def apply(self, changeset):
        for kind,names in changeset:
            if kind=="scope":
                self.scope = self.priority = names
            elif kind=="priority":
                self.priority = names
            elif kind=="exclude":
                self.excluded = list(dict.fromkeys([*self.excluded,*names]))
            elif kind=="mute":
                self.muted = True

    def allowed(self,topic):
        return ((not self.scope or topic in self.scope)
                and not any(name in topic or topic in name for name in self.excluded))

    def candidates(self,topics):
        named = self.priority or self.scope
        return [topic for topic in dict.fromkeys([*named,*topics]) if self.allowed(topic)]
