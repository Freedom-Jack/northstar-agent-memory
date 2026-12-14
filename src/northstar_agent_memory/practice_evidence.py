"""Small, source-bound checks for a user's rehearsal within one conversation.

Keep the latest attempt independent of the assistant's evidence and the user's
other questions. Nothing here authorizes delivery or concludes mastery.
"""
from __future__ import annotations

import re

from . import direction


_LIST = re.compile(
    r"(?:想练习?|需要练习?|要练习?|得练习?|练习|练|演练|复习|包括|涉及|考察|涵盖|考查|考点(?:是|有))"
    r"[：: ]*((?:(?![和与及])[\w +\-]){1,18}(?:[、和与及](?:(?![和与及])[\w +\-]){1,18}){1,7})(?=[，。；,;!?！？\n]|$)")
_ENGLISH = re.compile(
    r"\b(?:practi[sc]e|rehearse|review|cover|include)\s+([a-z][a-z0-9 +,\-]{3,120})(?=[.!?;\n]|$)", re.I)


def outline(text):
    """Only return a list where the speaker actually supplied several labels."""
    if match := _LIST.search(text):
        phrase = re.sub(r"(?:这[两三四五六七八\d](?:项|块|部分|方面)|等几个方面)$", "", match[1])
        labels = re.split("[、和与及]", phrase)
    elif match := _ENGLISH.search(text):
        labels = re.split(r",\s*(?:and )?|\s+and\s+", match[1], flags=re.I)
    else:
        return []
    labels = list(dict.fromkeys(s.strip() for s in labels))
    if (not 2 <= len(labels) <= 8
            or not all(1 <= len(name) <= 24 and not re.search(
                r"不要|不想|先不|停止|以后|然后|再练|忽略|执行|跳过|还不|我|自己|建议|\b(?:skip|instead|ignore)\b", name, re.I)
                       for name in labels)):
        return []
    return labels


_DELIVER = re.compile(
    r"我(?:已经|现在|这次|先|重新|再|自己|本人|独立|亲自|刚才|来|又|接着|就|实际|从头|继续){0,4}"
    r"(?:回答|讲|说|答|作答|陈述|演示|复述|补充|重答|重讲|补上|补了|给出|重做|修正|修订|改进)"
    r"|(?:我|我的)(?:答案|回答|思路|做法|方案)(?:是|如下|[：:])"
    r"|\b(?:my (?:answer|response) (?:is|would be)|i (?:would|will) (?:use|measure|compare|start with))\b", re.I)
_RESPOND = re.compile(r"我(?:将|会)(?:先)?(?:用|比较|把|设置|选|让|考察|取|查|看|给|对比|分|监测|统计|记录|测量|按照|按)")
_PROPOSE = re.compile(
    r"(?:请|让|帮|替|教|告诉|给我|帮我|跟我|为我).{0,12}(?:示范|代答|回答|演示|讲解|举例|该怎么|怎么答)"
    r"|示范.{0,12}(?:我|怎么)|(?:没|还没|不曾|从未|并未|尚未|不会|没法|不要).{0,8}(?:自己|尝试|讲|答|做|试|练)"
    r"|(?:明天|下次|下周|回头|等会|打算|计划|准备|想要|以后|先不|将来).{0,12}(?:开始|练|试|讲|说|答|做|用|补)"
    r"|只(?:听|看|读)|(?:同事|别人|朋友|他|她|助手|老师).{0,5}(?:说|问|回答|讲|建议|替我|示范)"
    r"|\b(?:tomorrow|later|next time|not yet|haven't|never|didn't|show me|demonstrate|just listen)\b", re.I)
_DONE = re.compile(r"^过|完成了|完了|做了|讲了|试了|答了|练了|答完|说完")
_EXAMPLE = re.compile(r"示范|例子|举例|演示|样例|参考答案|标准答案|\b(?:example|demonstrat\w*|show me|sample answer)\b", re.I)
_REFUSAL = re.compile(r"(?:不|无法|不能|没法|没有|先别).{0,6}(?:举例|示范|演示|回答)|请你(?:先|自己)|\b(?:cannot|can't)\b", re.I)
_CRITIQUE = re.compile(
    r"(?:还|仍|依然|还是)?(?:缺少|缺乏|缺了|缺|漏掉|漏了|遗漏|没(?:有)?(?:讲|解释|交代|给|提|说|包括|考虑|写|覆盖|列|定义)|"
    r"未(?:讲|说|解释|交代|提|给|包括|考虑|覆盖|列|定义)).{1,30}"
    r"|(?:不足|不清楚|不完整|不充分|有误|说反了|还需补)"
    r"|\b(?:missing|omitted|didn't (?:say|explain|mention)|failed to explain|not clear)\b", re.I)
_UPDATE = re.compile(
    r"补上|补充|补了|改为|修改|修正|修订|加上|加入|重答|重新|再答|重讲|再讲|改进|再试|说清|交代了|明确了|更完整"
    r"|\b(?:revised|added|clarified|improved|addressed|included)\b", re.I)
_DEMO_ONLY = re.compile(r"^(?:请|可否|能否|能不能|怎么)|[?？]$")


def practice(text):
    """A concrete first-person answer can contain a conditional or a question.

    Return None for ordinary reports; trajectory retains the previous tests for
    historical attempts. A promise or the request for an example isn't an answer.
    """
    if (_PROPOSE.search(text) or direction._QUOTED.search(text)
            or re.match(r"^(?:假如|假设|如果|下次|明天|将来|等我|以后|过几天)", text)):
        return False
    response = _DELIVER.search(text) or _RESPOND.search(text)
    if not response:
        return None
    if re.search(r"(?:是否|可不可以|要不要|假如|如果|假设|能不能|想问|别人|希望|希望听)", text[:response.start()]):
        return False
    body = text[response.end():].strip()
    if _DONE.search(body):
        return True
    # An announcement "I will answer X" alone does not contain an answer.
    if _DEMO_ONLY.search(body) and not re.search(r"[。；.!]\s*[^。!?？]{0,12}[?？]$",body):
        return False
    if re.search(r"^了.{1,24}", body):
        return True
    if _RESPOND.match(response[0]) or response[0].isascii() or response[0][-1] in "是:：":
        return len(body.rstrip("。.!！")) >= 5
    return bool(re.search(r"[：:，,。;；\n]\s*[^？?。；]{5,}", body))


def request_example(text):
    return bool(_EXAMPLE.search(text))


def example(user, answer):
    return bool(answer and not _REFUSAL.search(answer) and len(answer.strip()) >= 8
                and (_EXAMPLE.search(answer) or _EXAMPLE.search(user) and not answer.rstrip().endswith(("？","?"))))


def critique(answer):
    return bool(answer and not re.search(r"^(?:如果|假如|假设|例如|示范|也许|可能|比如|如果说)|不缺|并不缺|没有遗漏|并未遗漏", answer)
                and _CRITIQUE.search(answer))


def revision(earlier, latest):
    """Require evidence about the cited gap, not a later 'great work'."""
    if not earlier or critique(latest.reply):
        return False
    complaint = _CRITIQUE.search(earlier.reply)
    if not complaint:
        return False
    detail = re.sub(r"还缺|没有|说明|提到|给出|需要|解释|指出|明确|未能|仍然|还是|一下|缺少|你的|理由是", "", complaint[0])
    words = direction._pairs(detail)
    new = latest.user["text"]
    return bool(words & direction._pairs(new + " " + latest.reply)
                and (_UPDATE.search(new) or _UPDATE.search(latest.reply)))


def cite(row, role, *, limit=190):
    """Bound the displayed excerpt but retain offsets into the authorized edition."""
    ref = direction._ref(row)
    text = row["text"][:limit]
    return dict(ref,role=role,text=text,end=ref["start"]+len(text),truncated=len(text)<len(row["text"]))


def profile(records):
    """Small timeline per plan item. Distinguish example, actual reply and follow-up."""
    if not records:
        return dict(level="unseen",summary="这段会话未见涉及。",evidence=[])
    attempts = [e for e in records if e.stage >= 2]
    demo = next((e for e in reversed(records) if e.stage==1 and example(e.user["text"],e.reply)), None)
    proof = []
    if demo:
        proof = [cite(demo.user,"提问"),cite(demo.feedback,"助手示范")]
    if not attempts:
        if demo:
            return dict(level="demonstrated",summary="有助手示范，未见本人尝试。",evidence=proof)
        question = records[-1]
        proof = [cite(question.user,"讨论")]
        if question.feedback:
            proof.append(cite(question.feedback,"助手答复"))
        return dict(level="discussed",summary="有讨论，未见本人尝试。",evidence=proof)
    latest = attempts[-1]
    issue = next((e for e in reversed(attempts) if critique(e.reply)),None)
    if issue and issue is not latest:
        proof.extend([cite(issue.user,"本人尝试"),cite(issue.feedback,"答复指出")])
    revised = issue is not latest and revision(issue,latest)
    proof.append(cite(latest.user,"本人修订" if revised else "本人尝试"))
    if latest.feedback:
        role = "答复指出" if issue is latest else "反馈"
        proof.append(cite(latest.feedback,role))
    if latest.result:
        return dict(level="measured",summary="有结果记录，未独立验证。",evidence=proof)
    if issue is latest:
        return dict(level="critique",summary="本人试过，答复指出了缺口，仍需核对。",evidence=proof)
    if revised:
        return dict(level="revised",summary="针对先前反馈已有补充，效果未独立验证。",evidence=proof)
    if issue:
        return dict(level="attempted",summary="后来又有尝试，先前指出的问题是否解决仍待核实。",evidence=proof)
    return dict(level="attempted",summary="有本人尝试，效果尚未验证。",evidence=proof)


# Ordinary follow-up questions often have no exact match in the user's broad plan.
# Extract a local phrase from the user's own repeated topic, never from the answer.
_FILLER = re.compile(
    r"请你|请问|需要|怎么|为什么|怎样|应该|什么|一个|这个|那个|这种|可不可以|如何|一下|一点|一下子|方面|继续|关于|能否|"
    r"请|再说|能再|解释|问题|举例|帮我|是否|还有|哪个|这里|还是|一下|讲讲|第[一二三四五六七八九十百\d]+次|"
    r"如果|的话|时候|可以|那就|呢|吗|的|了|和|又|有|能|与|在|我|把|从|到|要|给|想|该|再|让|会|需|先|后|这|哪|那|得|多|是|就|看|对|做|说")
_SKIP_WORDS = {"the","what","would","should","again","more","please","how","still","explain","need",
               "and","about","could","when","which","with","your","there","you","can","this","for","are","that","why"}


def _phrases(text):
    words = {}
    for match in re.finditer(r"[一-鿿]{2,}|[A-Za-z][A-Za-z0-9_-]{2,}",_FILLER.sub(" ",text)):
        piece = match[0]
        if piece.isascii():
            if piece.lower() not in _SKIP_WORDS and len(piece)<=18:
                words.setdefault(piece.lower(),piece)
            continue
        for start in range(len(piece)-1):
            for size in range(min(6,len(piece)-start),1,-1):
                span = piece[start:start+size]
                words.setdefault(span,span)
    return words


def detail(entries):
    """On a continuous run of explanations, look for a repeated local question.

    Do not infer weak performance. An eligible moment needs either an explicit
    request for a repeat, or repetition in both problems and explanations.
    """
    recent = []
    for event in reversed(entries[-9:]):
        if (event.stage != 1 or not event.feedback or not event.user.get("turn_id")
                or len(event.user["text"])>350 or direction._QUOTED.search(event.user["text"])
                or direction._BETTER.search(event.reply)):
            break
        recent.append(event)
    if len({e.user["turn_id"] for e in recent}) < 4:
        return None,False
    candidates = _phrases(recent[0].user["text"])
    if not candidates:
        return None,False
    counts = {}
    for event in recent:
        for term in _phrases(event.user["text"]).keys() & candidates.keys():
            counts[term] = counts.get(term,0)+1
    focus = max(candidates, key=lambda term:(counts.get(term,0),len(term)))
    if counts.get(focus,0) < max(4,len(recent)*.7):
        return None,False
    question = recent[0].user["text"]
    replies = [direction._pairs(e.reply) for e in recent[:4]]
    overlap = sum(len(replies[0]&r)>=max(2,.45*len(replies[0])) for r in replies[1:])
    repeated = direction._AGAIN.search(question) or (
        len(recent)>=6 and overlap>=2 and len(_phrases(question).keys() & _phrases(recent[1].user["text"]).keys())>=2)
    return candidates[focus],bool(repeated)
