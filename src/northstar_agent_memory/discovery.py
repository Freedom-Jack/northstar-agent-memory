"""Ephemeral discovery. Never creates an edge or treats a ranking as assent."""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from difflib import SequenceMatcher
from itertools import combinations
import os
import re
import threading

from . import comparison, policy
from .core import vault

_lock = threading.Lock()
_bindings = {}


def enabled():
    return os.environ.get("NORTHSTAR_DISCOVERY") == "1"


@contextmanager
def local_judge(root, project, reader, callback):
    """Process-local capability for a single explicitly bound encrypted trial reader."""
    if not vault.enrolled(root) or not policy.enabled(root,project,"read",reader):
        raise PermissionError("encrypted, readable trial required")
    binding = (root.resolve(),project,reader)
    with _lock:
        if binding in _bindings:
            raise ValueError("local provider already bound")
        _bindings[binding] = callback
    try:
        yield
    finally:
        with _lock:
            _bindings.pop(binding,None)


def _overlap(a, b):
    match = SequenceMatcher(None,a,b,autojunk=False).find_longest_match()
    return a[match.a:match.a+match.size].strip(" ，。,.、")


def _reasons(text):
    if re.search(r"否认|不[应是为想要可再能必会愿得该]|并非|假如|如果|未[能曾]|没有|别把|拒绝|禁止|"
                 r"\b(?:not|never|without|unless|no longer|if)\b|n['’]t\b",text,re.I):
        return []
    reasons = [m.group(0) for m in comparison._REASON.finditer(text)]
    # Purpose adjuncts can also be separate clauses following the action.
    reasons.extend(re.findall(r"(?<=[，,；;])(?:方便|这样就能|好让|从而能|以求)[^，。！？,.;；\n]{2,65}",text))
    return reasons


@dataclass(frozen=True)
class _Choice:
    action: str
    rationale: str
    effect: str
    direction: str
    sequence: tuple[str, str] | None


_MOTIVE = re.compile(
    r"(?P<cue>因为|为了|以便|便于|方便|免得|避免|以免|防止|好让|以求)"
    r"(?P<body>[^，,。！？；;.!?\n]{2,60})(?=[。.!！\n]|$)")
_PREVENT = re.compile(r"^(?:防止|避免|免得|以免|预防|减少|降低|减轻|减小|缩减)")
_CAUTION = re.compile(r"并非|没有|假如|假设|或许|如果|不要|不[能愿会该可想是再需应必]|"
                      r"未曾|还没|别把|否认|别先|放弃|拒绝|禁止|撤[回销]|取消|不准|"
                      r"不(?:为|方便|便|想)|未能|并不|除非|请勿|不得|从未|切勿|"
                      r"\b(?:not|never|if|unless|no longer|without)\b|n['’]t\b", re.I)
_ORDERED = re.compile(r"先(?!生)([^，,。！？;；]{2,40}?)[，,]?(?:然后|之后再|再|才)([^，,。！？;；]{1,40})$")
_LOSS = re.compile(r"(?:完|后|一旦|就|一经).{0,10}(?:没法|无法|很难|难以|来不及)"
                   r"(?:再|重新)?(?:改|调|恢复|修|补|更正|返回|取回|复原|纠正|挽回|撤|退)")
_REPEAT = re.compile(r"返[工修]|重[来做制建写画印]|重新|从头.{0,6}再|推倒重来|白[做忙费]")
_FACT_QUERY = re.compile(r"(?:哪[里儿个]|何处|多少|几[点号]|名单|编号|哪条|谁).{0,12}[？?]?$|"
                         r"能(?:否|不能)?换算|同一[处个].{0,12}吗|\b(?:where|who|how many|what time)\b", re.I)


def _choice(text):
    """Parse an action followed by one explicit reason, retaining the original wording."""
    if len(text) > 180 or _CAUTION.search(text):
        return None
    motive = _MOTIVE.search(text)
    if not motive:
        return None
    action = text[:motive.start()].rstrip("，,；; ")
    if not 4 <= len(action) <= 64 or re.search(r"[。！？!?]|[从未没不莫勿别](?:再)?先", action):
        return None
    effect = re.sub(r"^(?:这样|我)?(?:想要|需要|想|要|能)?", "", motive["body"])
    direction = ("prevent" if _PREVENT.match(motive["cue"]) or _PREVENT.match(effect)
                 else "cause" if motive["cue"] == "因为" and motive["body"] == effect else "enable")
    effect = _PREVENT.sub("", effect)
    if len(effect) < 2:
        return None
    sequence = _ORDERED.search(action)
    return _Choice(action, motive[0], effect, direction, sequence.groups() if sequence else None)


def _consequence(query, left, right, anchored):
    """A bounded, conditional transfer. Do not assign an outcome or infer endorsement."""
    if left.direction != right.direction:
        return None
    if left.direction == "prevent" and left.sequence and right.sequence:
        locked = [c for c in (left, right) if _LOSS.search(c.action)]
        # A stated loss of reversibility on only one side, two ordered
        # interventions and two stated costs of redoing work are all needed.
        if (len(locked) == 1 and all(_REPEAT.search(c.effect) for c in (left,right))
                and (anchored or (_REPEAT.search(query) and "先" in query))):
            fixed = locked[0]
            trial = right if fixed is left else left
            check, commit = fixed.sequence
            probe, finish = trial.sequence
            return dict(
                detail=f"两次都想减少重做。区别在于哪一步之后难以改变。「{fixed.action}」把准备工作留在难以挽回的步骤之前。另一处先「{probe}」，有机会在「{finish}」前发现问题。",
                application=f"这次若能小范围、低成本地修改，先试一次并根据反馈调整。在像「{commit}」那样难改的步骤之前，再参照「{check}」的做法逐项复核。",
                boundary="先确认试做本身能否撤销、样本能否暴露主要问题。试做也有不可逆后果时，先核对条件。原话不能证明这样一定减少了损失。")
    if (left.effect != right.effect or len(left.effect) < 4
            or (not anchored and left.effect not in query) or left.direction != "prevent"):
        return None
    effect = left.effect
    if (left.sequence and right.sequence and
            all(re.search(r"分别|分开|独[立自]|各自|单独", c.sequence[0]) for c in (left, right))):
        a,b = left.sequence
        c,d = right.sequence
        return dict(
            detail=f"两处都在防范「{effect}」。一处先「{a}」再「{b}」，另一处先「{c}」再「{d}」。共同点是先保留独立的一步，把可能产生干扰的环节推后。",
            application=f"这次可以先把各自的结果单独记录下来，再进行下一步。这样才有机会发现「{effect}」是否改变了最初结果。",
            boundary="只有后一步会干扰前一步时，分开做才有帮助。若第一步需要共同信息，先把必需条件讲清楚。没有证据证明换序就会奏效。")
    if left.rationale != right.rationale and not (left.sequence and right.sequence):
        return dict(
            detail=f"两段原话都在防范「{effect}」，但手段不同。一处是「{left.action}」，另一处是「{right.action}」。",
            application=f"先记录「{effect}」在这次可能发生在哪一步，再检查两种操作中哪一种能把它拦在那一步之前。",
            boundary=f"若这次「{effect}」发生的环节不同，原来的做法可能完全不起作用。原话说明了目的，效果仍待核实。")


def _contrast(query, rows, anchor):
    if not anchor and _FACT_QUERY.search(query):
        return None
    usable = [(r, _choice(r["text"])) for r in ([anchor] if anchor else []) + list(rows)]
    for (a, left), (b, right) in combinations(usable, 2):
        if ((anchor and a != anchor) or not left or not right or a["message_id"] == b["message_id"]
                or a.get("truncated") or b.get("truncated")
                or comparison._fingerprint(left.action) == comparison._fingerprint(right.action)):
            continue
        detail = _consequence(query, left, right, bool(anchor))
        if detail and all(len(t) <= 220 for t in detail.values()):
            basis = "grounded_contrast" if left.sequence and right.sequence else "shared_text"
            return dict(status="compared", items=[a,b], basis=basis,
                        comparison=dict(status="hypothesis", **detail))


def align(query, rows, anchor=None):
    """Prefer a bounded contrast. A shared phrase on its own is only a lexical lead."""
    contrast = _contrast(query, rows, anchor)
    if contrast:
        return contrast
    if not anchor and _FACT_QUERY.search(query):
        return None
    parsed = [(r, _choice(r["text"]), _reasons(r["text"]))
              for r in ([anchor] if anchor else []) + list(rows)]
    for (a,first_choice,left),(b,second_choice,right) in combinations(parsed,2):
        if (anchor and a != anchor) or not left or not right:
            continue
        if (a["message_id"]==b["message_id"] or a.get("truncated") or b.get("truncated")
                or comparison._fingerprint(a["text"])==comparison._fingerprint(b["text"])):
            continue
        first, second = a["text"], b["text"]
        if (first_choice and second_choice and first_choice.direction != second_choice.direction
                and (first_choice.direction == "prevent" or second_choice.direction == "prevent")
                and first_choice.effect == second_choice.effect):
            continue
        common = max((_overlap(x,y) for x in left for y in right),key=len)
        # Alignment may be normalized for retrieval, quotations never are.
        action = _overlap(comparison._PREFIX.sub("",first.strip()),
                          comparison._PREFIX.sub("",second.strip()))
        if (len(common)>=5 and (anchor or len(_overlap(common,query))>=4)
                and max(len(first),len(second))<=180):
            detail = f"两段原话都提到「{common}」。可以核对各自采取了什么办法，以及条件改变后是否应该换做法。"
            # Copy action sequences *with* their conditions. The shared words
            # may begin with a connective and are not themselves a command.
            actions = [text.partition(reason)[0].rstrip(" ，,；;") for text,reason in
                       ((first,next(x for x in left if common in x)),
                        (second,next(x for x in right if common in x)))]
            if all(4<=len(t)<=70 for t in actions):
                application = (f"把「{actions[0]}」和「{actions[1]}」分别代入今天的问题。"
                               "哪种顺序能更早发现问题？如果第一步做错了，还能改吗？"
                               if all("先" in t for t in actions) else
                               f"比较「{actions[0]}」与「{actions[1]}」。哪个做法的前提在今天仍成立？")
            else:
                application = "先对照两次选择各自的条件。哪一次的目标和限制更接近今天的问题？"
        elif (not anchor and len(action)>=6 and len(_overlap(action,query))>=5
              and re.search("为什么|为何|什么理由|什么原因",query)
              and all(len(_overlap(query,t))>=5 for t in (first,second))):
            action = action.rstrip("和与及、").lstrip("前后")
            repeated = _overlap(action,query)
            if len(repeated)<5:
                continue
            if any(re.search(r"不|没|未|勿|别|禁止|放弃|停止|取消|拒绝",s.partition(repeated)[0])
                   for s in (first,second,query)):
                continue
            tails = [re.split("[，,。；;]",s.partition(action)[2],1)[0] for s in (first,second)]
            detail = f"两处都写到「{action}」。一处给的理由是「{left[0]}」，另一处是「{right[0]}」。"
            if tails[0]!=tails[1] and all(1<=len(t)<=25 for t in tails):
                application = f"把共同做法和具体对象分开看。两处分别是「{action+tails[0]}」与「{action+tails[1]}」。"
            else:
                application = "重用共同做法之前，逐一对照两段话中处理的对象和需要避免的后果。"
        else:
            continue
        return {"status":"compared","items":[a,b],"basis":"shared_text",
                "comparison":{"status":"hypothesis","detail":detail,"application":application,
                              "boundary":"这只能核对文字中的共同点。目的、约束或代价不同，做法可能相反。不能据此推定实际表现。"}}


def decide(root, project, session, query, rows, anchor, guard, *, single_project):
    from . import analogy, ranking
    key = (root.resolve(),project,session)
    with _lock:
        provider = _bindings.get(key) if single_project and not anchor else None
    if provider:
        if not guard() or not vault.enrolled(root):
            return analogy.empty("selection_changed")
        try:
            parsed = provider(analogy.packet(query,rows))
        except (ValueError,OSError,TimeoutError):
            parsed = None
        with _lock:
            if _bindings.get(key) is not provider:
                return analogy.empty("selection_changed")
        # A direct textual comparison has priority even when the experimental
        # provider treats the reader's request as a factual lookup.
        direct = align(query,rows)
        if direct:
            return direct
        if parsed is not None:
            result = analogy.resolve(rows,None,parsed)
            result["basis"] = "local_model"
            return result
    # No provider or explicit reverse lookup. Never call a remote fallback.
    result = align(query,rows,anchor)
    if result:
        return result
    leads = ranking.leads(query,rows,anchor,limit=1 if anchor else 2)
    return dict(analogy.empty("source_only"),hints=leads,basis="local_leads")

