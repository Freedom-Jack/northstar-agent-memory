"""Resolve authored decision changes against the scoped journal, never edit the transcript.

Keep the authority to suppress a claim separate from the evidence needed to
affirm a replacement. A dangling or tied reference is not a latest-wins vote.
"""
from dataclasses import dataclass, replace
import re
import unicodedata

from ..retrieval import tokens

_REPORTED = re.compile(
    r"^[>「“#]|[?？]|^(?:请|帮我|转述|转发|校对|翻译)|"
    r"(?:他说|她说|有人|同事|朋友|对方|他人|助手|文章|报告|老师|客户|别人|团队).{0,12}(?:说|写|称|建议|要求|决定|撤|收回|改用)|"
    r"(?:^|[，, ])(?:他|她|他们)(?:也|已经|要|想|刚才|刚)?(?:撤|改|收回)|"
    r"\b(?:if|unless|suppose|maybe|might|would|could|should|will|said|says|asked|suggests?|quoted?|example)\b|"
    r"如果|假如|假设|要是|也许|可能|是否|打算|准备|考虑|想过|建议(?:撤|改|把|换)|可以|要不要|万一|将来|明天再|"
    r"不(?:想|要|用|是|会|打算|再|能|必)?(?:把.{0,20})?(?:撤|收回|改用|改为|取消|放弃|作废|恢复)|"
    r"没(?:有)?(?:说要|打算|想|决定)?(?:撤|收回|改|取消|放弃|作废|恢复)|"
    r"未(?:撤|改|收回)|别(?:再)?(?:撤|改|收回)|并非|不曾|不是真的|"
    r"(?:撤回|撤销|收回|改用)的?(?:不是|并非)|(?:别|勿|不要|不能)(?:再)?[把将][^，。；]{1,64}(?:撤|改|收回)|"
    r"(?:将会|打算|也许|想要|要不要|以后再|会|要)(?:先|再)?(?:撤回|撤销|收回)|"
    r"\b(?:not|never|didn't|don't|haven't)\s+(?:really\s+)?(?:withdraw|retract|cancel|revoke|change|reverse|restore)",
    re.I)
_WITHDRAW = re.compile(
    r"(?:撤回|撤销|撤消|收回|作废|不作数|不算数|不再作数|取消.{0,32}决定|推翻.{0,32}决定)|"
    r"\b(?:i|we)(?:['’](?:ve|m|re))?\s+(?:(?:hereby|have|am|are|now|formally|just) )*"
    r"(?:withdraw(?:n|ing)?|withdrew|retract(?:ed|ing)?|revok(?:ed?|ing)|cancel(?:l?ed|l?ing)?|"
    r"(?:take|took|taking) back|rescind(?:ed|ing)?|revers(?:e|ed|ing))\b",re.I)
_CHANGE = re.compile(
    r"改(?:用|为|成|按|到|选|挂|走|做|发|放|贴|拿|乘|坐|给|收|开|买|写|看|读|穿|带|装|在|从)|"
    r"换(?:成|用|为)|转用|改变主意|改主意|"
    r"\b(?:i|we)(?:['’](?:ve|m|re))?\s+(?:(?:have|am|are|now) )*"
    r"(?:changed (?:my|our) mind|switch(?:ed|ing)? (?:from|to)|replac(?:e|ed|ing))\b", re.I)
# A new exclusive practice needs an actual time cue. "只要", "只能"
# and "只是" are not statements that a previous practice ended.
_EXCLUSIVE = re.compile(
    r"^(?:现在|目前|从今天起|从现在起|接下来|以后|今后|往后|如今)"
    r"(?P<subject>[^，。；！？]{1,64}?)只(?!有|是|能|好|要|想|需|得|剩|允许)(?=[\u3400-\u9fff]{2,})")
_AGENT = re.compile(
    r"^(?P<subject>[^，。；！？：:\s]{1,16}?)(?:已(?:经)?|刚(?:刚)?|正式|也|又|主动)?"
    r"(?:撤回|撤销|收回|撤消|推翻|取消)(?:了)?(?=[^。！？]{1,160}(?:决定|安排|选择|方案))")
_STOP = re.compile(
    r"不再(?:保留|留出|预留|采用|使用|选择|安排|发放|提供|继续|用|留|挂|发|做|放|给|收|开|走|买|带|拿|写|戴|贴)|"
    r"不(?:需要|继续|再)?(?:保留|预留|留出|使用|采用|用|留|挂|发|做|放|给|收|开|走|买|带|拿|写|戴|贴)了|"
    r"(?:停用|废弃|淘汰)(?:了)?|(?:免|省)(?:了|掉)(?=[，。；！？,;!?\s]|$)|"
    r"\b(?:i|we)(?:['’](?:ve|m|re))?\s+(?:(?:have|am|are|now) )*"
    r"(?:no longer(?: going to)?|(?:won['’]t|will not) (?:be )?(?=.+\b(?:anymore|any more|again)\b)|"
    r"(?:stopped|quit|abandoned|dropped))\b",re.I)
_HOLD = re.compile(
    r"如果|假[如设]|也许|可能|打算|考虑|暂(?:时|且)|仅此一次|只(?:有)?这次|(?:还|尚)?没(?:有)?(?:想好|决定)|"
    r"先别|要不要|并不|不要|没有要|没(?:有)?说|不是说|不确定|没改|不想|(?:^|[，,])别|"
    r"\b(?:if|maybe|perhaps|suppos(?:e|ing)|imagine|might|could|would|hypothetically|"
    r"temporarily|for now|just this once|only this time|considering|not sure|never|"
    r"(?:did|have|am|are|do) not|didn['’]t|haven['’]t|don['’]t)\b", re.I)
_VOICE = re.compile(
    r"替我|代我|代表我|据说|转述|转告|转发|转贴|引用|帮我翻译|"
    r"(?:同事|朋友|伙伴|别人|对方|他人|助手|老师|她|他|客户|作者|团队|经理|主管|老板)"
    r".{0,12}?(?:说|写|称|让|宣布|提醒|建议|决定|要求|撤|收回|改|换|不再|采纳)|"
    r"(?:称|说|让我|提到|宣布|告诉我|建议|希望我)[：:，, ]*(?:我们?|要我)|"
    r"\b(?:on (?:my|our) behalf|said|says|suggests?|suggested|announced|"
    r"claims?|claimed|quote[ds]?|wrote|told|asked|reported|recommended|according to)\b",re.I)
_RESTORE = re.compile(
    r"(?:恢复|重新启用|重新采纳|还是按|回到).{0,60}(?:决定|原方案|原计划|先前的方案)|"
    r"\b(?:i|we)\s+(?:have )?(?:reinstate[d]?|restore[d]?)\b.*\bdecision\b",re.I)
_SCAFFOLD = re.compile(
    r"我(?:们)?(?:已|刚刚|明确|正式|现在|的)?|之前|此前|上次|先前|上一(?:个|条)|原来|刚才|原先|原本|那(?:个|条|项)|"
    r"以后|后来|今后|从现在起|往后|接下来|从今往后|以后都|[那这]一?[层项份件块条张段种次套把本只个]|[那这就的]|"
    r"这(?:个|条|项|件事|事)|采用|选用|选定|选择|使用|决定|方案|刚刚|的|已经|原定|关于|暂时|只把|^把|^只|^将|^了|"
    r"恢复|重新启用|重新采纳|还是按|回到|采纳|建议|你|选择|刚才|这一|那一|^了|"
    r"\b(?:withdraw|retract|revoke|choice|proposal|commitment|hereby|earlier|use|using|old|prior|that|original|"
    r"those|it|now|again|anymore|any more|going to|decide|switched to|instead|before|previously)\b",
    re.I)
_REASON = re.compile(r"因为|由于|为了|以便|这样|免得|(?:\s+)(?:because|in order to|so that)\b", re.I)


@dataclass(frozen=True)
class Transition:
    action: str
    anchor: str
    deictic: bool
    adoption: bool
    slot: tuple[str,str] | None = None
    context: str = ""


def _other_agent(text):
    """Reject subject–withdrawal–object clauses without first-person agency.

    Do not infer that a named person speaks for the user. This is separate
    from an object-first construction such as '那个决定我撤回了'.
    """
    for clause in re.split(r"[，,；;]",text.strip()):
        if not (match := _AGENT.search(clause.strip())):
            continue
        leading = match["subject"]
        if not (re.search(r"我们?(?:已经|刚刚|决定|正式|明确|已|刚|也|又|本人)*$",leading) or re.fullmatch(
                r"(?:刚刚|刚才|刚|现在|今天|昨天|已经|正式|当场|如今|本人|决定|明确|在此|再次|还是|也|已)+",leading)):
            return True
    return False


def guarded_kind(text):
    """Avoid falling through to a broad affirmative rule after rejecting a change."""
    if not re.search(r"决定|撤回|撤销|改|换|不再|不用了|不留了|采纳|收回|作废|"
                     r"\b(?:decid\w*|decision|withdraw\w*|withdrew|revoke\w*|gladly accept|"
                     r"switche?d?|no longer|instead of|replac\w*)\b",text,re.I):
        return None
    if _VOICE.search(text) or _other_agent(text):
        return "quote"
    if _HOLD.search(text):
        return "hypothesis"
    return None


def assertion(text):
    """Exclude explanations from the action. A constraint in a reason is not the decision."""
    return _REASON.split(text,1)[0].strip() or text


def choice_slot(text):
    """Only a *named* choice of material or method can match a later plain decision."""
    sentence = assertion(text).strip("，, ;；。.")
    zh = re.fullmatch(r"(?:我们?决定)?(.{2,52}?)(?:我们?(?:已经|已)?决定(?:采|选)?用|改用|换用|换成)(.+)",sentence)
    en = re.fullmatch(r"(?:i|we) (?:decided to use|switched to) (.+?) for (.+)",sentence,re.I)
    if zh:
        name,option = zh.groups()
    elif en:
        option,name = en.groups()
    else:
        return None
    name = _clean(name).casefold()
    if len(name)<2 or not _terms(name):
        return None
    return name,option.casefold()


def decision_event(text, *, previous=""):
    if event := classify(text):
        if _EXCLUSIVE.search(text) and not (_CHANGE.search(text) or _STOP.search(text)):
            # Resolve an ellipsis only within the same authored turn. A
            # prior sentence cannot establish an event on its own.
            last = re.split(r"[。！？\n]",previous.strip("。！？ \n"))[-1]
            if last and observation(last,text,True) and _terms(last) & _terms(event.anchor):
                return replace(event,context=last)
            # A shared time alone cannot distinguish a new task from a
            # replacement. Retain the assertion without creating a binding.
            name = _DAY.sub(" ",event.anchor)
            for group in _CONDITIONS:
                name = re.sub("|".join(group)," ",name,flags=re.I)
            if not _terms(name):
                return None
        return event
    if guarded_kind(text):
        return None
    if slot := choice_slot(text):
        return Transition("supersede",slot[0],False,False,slot)
    return None


def _clean(subject):
    return _SCAFFOLD.sub(" ", subject).strip(" 我们的把将就以了，。,:：.!！")


def _first(text):
    return re.split(r"[，,；;。.!！]",text,maxsplit=1)[0]


def classify(text):
    """Interpret one non-quoted clause, after the source and role checks."""
    text = assertion(text)
    if (not text or _REPORTED.search(text) or _HOLD.search(text) or _VOICE.search(text) or _other_agent(text)
            or re.search(r"(?:^|我|我们)建议",text)):
        return None
    restore = _RESTORE.search(text)
    withdraw = _WITHDRAW.search(text)
    change = _CHANGE.search(text)
    stop = _STOP.search(text)
    exclusive = _EXCLUSIVE.search(text)
    if exclusive and not (withdraw or restore or stop or change):
        subject = _clean(exclusive["subject"])
        if _terms(subject):
            return Transition("supersede",subject,False,False)
        return None
    if not (withdraw or restore or change or stop):
        return None
    if restore:
        # Only the action being restored needs to match the old decision.
        # The reinstatement verb itself cannot occur in that original action.
        action = "reinstate"
        subject = re.sub(r"^(?:i|we)\s+(?:have )?(?:reinstated?|restored?)\s+",
                         "",text,flags=re.I)
    elif stop:
        # Keep both the named subject and the discarded object. Do not use
        # words from the new option or a clause explicitly kept unchanged.
        prefix, tail = text[:stop.start()],text[stop.end():]
        if change and change.start()<stop.start():
            clause = re.split(r"[,，;；]",prefix[change.end():])
            prefix = prefix[:change.start()]+" "+(clause[-1] if len(clause)>1 else "")
        after = re.split(r"[,，;；]",tail)
        old = _first(after[0])
        if change and change.start()>stop.start():
            old = old.split(change[0])[0]
        alternative = any(re.search(r"直接|一律|以后|现在|照排|从此|就按|instead|now (?:we|i)",a,re.I)
                          and not re.search(r"照旧|不变|不改|as before",a,re.I) for a in after[1:])
        action = "supersede" if change or alternative else "withdraw"
        subject = prefix + " " + old
        if not tokens(_clean(subject)):
            return None
    elif change:
        # Use the old object, not the alternative or an unrelated exception.
        action = "supersede"
        subject = text[:change.start()]
        if change[0].lower().endswith(" from"):
            subject += " "+re.split(r"\s+to\b",text[change.end():],1,flags=re.I)[0]
        elif re.search(r"\breplac",change[0],re.I):
            subject += " "+re.split(r"\s+with\b",text[change.end():],1,flags=re.I)[0]
        elif not _clean(subject) or "主意" in change[0]:
            subject = _first(text[change.end():].lstrip("了，, "))
        if withdraw and withdraw.start() < change.start():
            subject = _WITHDRAW.sub(" ", subject)
        if ("主意" in change[0] or "mind" in change[0].lower()) and not subject.strip("。！! ."):
            action = "withdraw"
    else:
        action = "withdraw"
        subject = _WITHDRAW.sub(" ", text, count=1)
    subject = _REASON.split(subject,1)[0]
    subject = re.split(r"[；;。.!！]",subject)[0]
    deictic = bool(re.search(r"决定|主意|刚才|这事|那个|上次|之前|原先|刚刚|方案|\b(?:decision|choice|mind)\b", text, re.I))
    adoption = bool(re.search(r"采纳|你的建议|your (?:proposal|suggestion)", text, re.I))
    return Transition(action, _clean(subject), deictic or adoption, adoption)


_CONDITIONS = (
    (r"工作日|平日|平时|weekdays?",r"周末|双休日|weekends?"),
    (r"上午|早上|清晨|晨班|早班|morning",r"下午|afternoon",r"夜间|晚上|夜班|晚班|evening"),
    (r"室内|indoor",r"室外|户外|outdoor"),
)

_DAYS = ("monday","tuesday","wednesday","thursday","friday","saturday","sunday")
_DAY = re.compile(r"(?:周|星期|礼拜)([一二三四五六日天])|\b("+"|".join(_DAYS)+r")s?\b",re.I)


def _days(text):
    return {"一二三四五六日".index(m[1].replace("天","日")) if m[1] else _DAYS.index(m[2].casefold())
            for m in _DAY.finditer(text)}


def has_specific_day(text):
    return bool(_DAY.search(text))


def is_exception(event,base_text):
    """A named day is narrower than a general practice, not its replacement."""
    if not event or event.action not in {"supersede","withdraw"}:
        return False
    base = assertion(base_text)
    return _narrower_day(event.anchor,base)


def _narrower_day(anchor,base):
    days = _days(anchor)
    if not days or _days(base) or _different_conditions(anchor,base):
        return False
    rest = _DAY.sub(" ",anchor)
    terms = _terms(rest)
    return bool(terms and 2*len(terms & _terms(base))>len(terms))


def _terms(words):
    """Names, actions and conditions matter. A shared entity alone is insufficient."""
    words = unicodedata.normalize("NFKC",words).casefold()
    for group in _CONDITIONS:
        for equivalent in group:
            words = re.sub(equivalent,equivalent.split("|")[0],words)
    return {term for term in tokens(_clean(words)) if not re.fullmatch(r"[\u3400-\u9fff]",term)}


def _different_conditions(anchor,words):
    days,prior = _days(anchor),_days(words)
    if days and prior and days.isdisjoint(prior):
        return True
    if days and ((max(days)<5 and re.search(_CONDITIONS[0][1],words,re.I)) or
                 (min(days)>=5 and re.search(_CONDITIONS[0][0],words,re.I))):
        return True
    for group in _CONDITIONS:
        left = {key for key in group if re.search(key,anchor,re.I)}
        right = {key for key in group if re.search(key,words,re.I)}
        if left and right and left.isdisjoint(right):
            return True
    return False


def observation(text,change,same_message):
    """Context, never causal inference. Only an adjacent firsthand observation is eligible."""
    if (_HOLD.search(text) or _VOICE.search(text) or _different_conditions(change,text) or
            re.search(r'["“「>？?]|决定|建议|假如|请|计划|\b(?:decided|if|plan|please|decision)\b',text,re.I)):
        return False
    if same_message and "了" in text and _EXCLUSIVE.search(change) and _terms(change) & _terms(text):
        return True
    if not re.search(r"实测|试过|试了|试验|测试|结果|发现|昨天|昨晚|连续|观察|亲眼|看到|记录到|上次|"
                     r"\b(?:test(?:ed|ing)?|observed|noticed|measured|found|yesterday|last night|results?)\b",text,re.I):
        return False
    return same_message or bool(_terms(change) & _terms(text))


def conflicts_with_target(event,words):
    """Do not let shared project/shift words overwhelm a changed verb or object.

    A named withdrawal must be supported by the prior statement itself, in
    the same order. Filler and scope qualifiers can be omitted. Referral by
    a bare pronoun remains subject to the ambiguity check in resolve().
    """
    if event.action!="withdraw" or not event.anchor or event.anchor.isascii():
        return False
    def ordered(text):
        normalized = unicodedata.normalize("NFKC",text).casefold()
        for group in _CONDITIONS:
            for equivalent in group:
                normalized = re.sub(equivalent,equivalent.split("|")[0],normalized)
        return re.sub(r"(?:了|用|在|给|把|将|继续|原定|现在|一律|都|还|再|[\s，,。.!！：:；;])","",_clean(normalized))
    wanted = ordered(event.anchor)
    if not wanted:
        return False
    available = iter(ordered(assertion(words)))
    return not all(char in available for char in wanted)


def resolve(event, candidates):
    """Return (targets, ambiguous). Keep all equally plausible claims out of current use."""
    terms = _terms(event.anchor)
    # The named object after a possessive (or the final clause of a named
    # withdrawal) must also match. A long shared project name can dominate
    # every bigram score even when the actions themselves are unrelated.
    named = re.split(r"[\s，,：:]+",event.anchor)
    focus = _terms(named[-1]) if len(named)>1 and re.search(r"[\u3400-\u9fff]",named[-1]) else set()
    if event.adoption:
        candidates = [r for r in candidates if r["attribution"]=="adopted_assistant"]
    matches = []
    for row in candidates:
        if event.slot:
            prior = choice_slot(row["words"])
            if prior and prior[0]==event.slot[0] and prior[1]!=event.slot[1]:
                matches.append((1,row))
            continue
        subject = _REASON.split(row["words"], 1)[0]
        if (_different_conditions(event.anchor,subject) or _narrower_day(event.anchor,subject)
                or conflicts_with_target(event,subject)):
            continue
        common = terms & _terms(subject)
        if focus and common.isdisjoint(focus):
            continue
        if event.action=="withdraw" and event.anchor.isascii() and terms!=common:
            continue
        # Affirming a previously abandoned choice requires every named
        # constraint, not merely the shared subject of two alternatives.
        if event.action == "reinstate" and terms != common:
            continue
        if common and len(common)*2>len(terms):
            extra = len((_terms(event.context)-terms) & _terms(subject)) if event.context else 0
            if not event.context or extra:
                matches.append(((len(common),extra),row))
    if matches:
        best = max(n for n,_ in matches)
        selected = [r for score,r in matches if score == best]
        return selected, len(selected) != 1
    # A named, unrelated object must not erase the only available decision.
    if event.deictic and not terms:
        return candidates, len(candidates) != 1
    return [], False
