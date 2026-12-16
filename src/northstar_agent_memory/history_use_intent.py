"""Interpret the current user's task, separately from capabilities and history retrieval."""
from __future__ import annotations

import hashlib
import re

from . import memory_intent as speech
from . import history_use_scope as scope
from .capture.origin import split_turn


# Activities describe the operation, not the object. A new subject can still
# involve the same operation, and a shared subject is not enough to match.
_ACTIVITY = {
    "ideas": r"头脑风暴|脑暴|发散(?:思考|思维|一下|想)|集思广益|构思|创意(?:征集|发想|会|讨论)|"
             r"(?:想|出|给|列|提|找|收集|设计|起|取|征集|来).{0,16}(?:点子|创意|灵感|新想法|新思路|备选名|命名方案|"
             r"(?:[二两三四五六七八九十几\d]+[个种条款]|一[组批些]).{0,8}(?:名字|名称|口号|标题|题目|点子|方向|想法|思路|构想))|"
             r"\b(?:brain\s?storm\w*|ideation|(?:suggest|generate|pitch|propose|come up with|give me|think of|list|explore)"
             r".{0,42}(?:ideas?|names?|concepts?|alternatives?|possibilities|titles?|slogans?))\b",
    "translation": r"翻译|译成|英译中|中译英|\b(?:translat\w*|translation)\b",
    "editing": r"校对|改写|润色|审稿|纠错字|\b(?:proofread\w*|copyedit\w*|rewrit\w*|polish)\b",
    "review": r"复盘|事后分析|回顾会|\b(?:retrospectives?|post[- ]?mortems?|debrief\w*)\b",
    "interview": r"模拟面试|面试(?:练习|训练|准备)|练.{0,5}面试|\b(?:mock interview|interview practice|interview prep\w*)\b",
    "research": r"调研|资料搜集|研究综述|文献检索|\b(?:research|literature review)\b",
    "planning": r"制订计划|制定.{0,5}计划|做.{0,4}规划|排期|\b(?:planning|make a plan|schedule)\b",
    "debug": r"排错|排查|故障诊断|调试|\b(?:troubleshoot\w*|diagnos\w*|debug\w*)\b",
    "writing": r"写作|起草|撰写|写[^,。;!?:\n]{0,64}(?:初稿|稿子|文案|短文)|\b(?:draft\w*|writing|write)\b",
}
_PATTERNS={k:re.compile(p) for k,p in _ACTIVITY.items()}
_HABIT=re.compile(
    r"以后|今后|往后|将来|从(?:今|现在)起|下(?:一)?次(?:再|遇到|做|有|同类|类似)|每(?:一)?次|一律|总是|默认|"
    r"每逢|每当|凡是|通常|习惯|偏好|长期|每回|只要.{1,24}就|"
    r"\b(?:from now on|going forward|in (?:the )?future|always|never|every time|whenever|by default|"
    r"as a rule|each time|for future|all future|my preference)\b")
_TEMPORARY=re.compile(r"(?:就|仅|只)?破例(?:一|这|这一)(?:回|次|轮)|(?:只|仅)(?:限)?这(?:一)?(?:轮|回|次|个问题)|仅本轮|本轮例外|(?:本|这)(?:次|场|个)?(?:会话|对话|聊天)|"
                      r"(?:本|这|此)一?(?:次|回|轮|问)(?!起|开始|以后|之后)|仅此一次|临时|破例|"
                      r"\b(?:just this|only for this|this (?:time|turn|request|chat|conversation|session)|"
                      r"just for now|today only|one[- ](?:off|time)|for this once)\b")
_HISTORY=re.compile(r"历史(?:对话|聊天|记录|内容|资料|笔记)|(?:我的|你的)(?:历史|记忆)|"
                    r"记忆(?=$|[ ,。]|里|中|功能)|聊天记录|过往记录|"
                    + speech._PAST_ZH+r".{0,8}(?:记录|对话|聊天|材料|资料|想法|点子|决定|方案|笔记|讨论|结论|说过|内容)|"
                    r"\b(?:history|memories|memory(?![- ](?:foam|card|usage|leak))|(?:previous|old|past|prior|saved|earlier) "
                    r"(?:conversations?|messages?|chats?|decisions?|ideas?|notes?|discussions?|plans?))\b")
_READ=re.compile(r"(?:允许|可以|请|需要|记得|应该|优先|要|先)(?:你|先|重新|去|再次|直接|主动|再){0,3}"
                 r"(?:查|翻|用|读|回顾|检索|调|参考|看|对照|找)|"
                 r"(?:记录|资料|历史|记忆|聊天|笔记|决定|讨论)(?:可以|允许|需要)(?:你|先)?(?:查|用|读|看|参考)|"
                 r"\b(?:can|should|may|please|always|do|first|prefer to|feel free to|allowed to) "
                 r"(?:(?:you|first|now|again|please) )*(?:look|read|consult|use|check|access|reference|review|retrieve|search)\b")
_REVIEW=re.compile(
    r"续接|接着上次|继续上次|(?:照|按|沿用|基于|参照|接着|接续|延续|继续).{0,6}(?:上次|上回|原来|之前|先前|原先|以往)|"
    r"(?:我们?|你)(?:当时|之前|上次)?(?:为什么|怎么|为何)(?:又)?(?:改|换|选|决定|撤)|"
    r"(?:我们?|上次|之前|先前|当时|前面).{0,12}(?:为什么|怎么|哪[个些]|定的|说过|说了|提过|到哪|做到|讨论过)|"
    r"(?:上次|上回|之前|先前|当时|此前|那时).{0,12}(?:决定|定下|选了|改了|做完|结论|原话|提到|换了)|"
    r"(?:回顾|核查|对照|找回|复盘|调出|查找|翻查).{0,14}(?:原文|以前|当时|之前|原话|原来的|先前|过去|上次|历史)|"
    r"符合.{0,8}(?:初衷|构想|设想|目标|目的)|"
    r"\b(?:where (?:were we|did we leave)|pick up where|why did (?:we|i)|what did (?:we|i)|"
    r"resume (?:my|our)|continue from|as (?:we|i) discussed|based on (?:our|my) earlier)\b")
_FRESH=re.compile(
    r"不受.{0,10}(?:影响|干扰)|抛开.{0,10}(?:成见|定式|惯性|偏见)|"
    r"当作第一次|不带预设|独立(?:判断|构思|思考|想一想|评估)|盲(?:评|审)(?!结果|过程)|"
    r"只凭.{0,10}(?:材料|信息|数据|这段|这张|这些)|"
    r"\b(?:blind review|review blind|independent assessment|think independently|without preconceptions|"
    r"fresh eyes only|judge (?:it )?on its own merits)\b")
_REFERRED=re.compile(
    r"比如|假如|如果我说|要是我|据说|他(?:们)?说|她(?:们)?说|有人说|原文(?:是|写|:)|引文|转述|举例|"
    r"不(?:赞同|同意|赞成|接受|采纳)|反对|未采纳|其他项目|别的项目|另一个项目|"
    r"复制|粘贴|贴一段|^[\s]*(?:摘录|样例|原话|助手|用户|你说|文档|记录|角色|assistant|user|quote|note|transcript)\s*:|"
    r"(?:上次|曾经|以前|之前|当时).{0,5}(?:说|建议|告诉|要求|问|提到|决定)|"
    r"(?:同事|他|她|别人|朋友|助手|模型|编辑|客户|主管|老师|同学|父亲|母亲|对方|系统|ai)"
    r".{0,8}(?:建议|写|说|要求|认为|想|决定|偏好|希望|提醒|主张|告诉)|"
    r"\b(?:what if|if i said|i used to|said|says|suggested|asked|wrote|quoted|reported|"
    r"according to|should i|would it|example|suppose|copied|pasted|copy of|disagree|reject|other projects?)\b")
_RESET=re.compile(r"(?:撤回|撤销|取消|收回|废止|作废|解除).{0,64}(?:要求|偏好|惯例|规则|限制|约定|习惯)|"
                  r"(?:偏好|规则|限制|约定).{0,12}(?:作废|取消|不再适用)|"
                  r"\b(?:withdraw|cancel|revoke|drop|remove|forget) (?:my |the )?(?:standing |previous |old )?(?:rule|preference|request|restriction)\b")
_NOT_RESET=re.compile(
    r"(?:不|别|没有|没|不要|不想|不能|无需|不必|打算|想过|考虑|是否|需要|如果|假如|要是).{0,7}(?:撤回|撤销|取消|收回|废止|作废|解除)|"
    r"\b(?:not|never|don't|didn't|won't|can't|if|whether|unless|planning|considering|might|should i|can i|could i)\b")
_GLOBAL=re.compile(r"所有(?:任务|问题|工作|活动|请求)|每次(?:提问|回答|请求|对话|聊天)|任何(?:任务|问题|工作)|"
                   r"\b(?:all (?:tasks|requests|questions)|every (?:task|request|question|chat|conversation))\b")
_NEGATIVE=re.compile(r"(?:"+speech._NO_PERMISSION_ZH+r"|不要|不许|别|不准|不可以|不用|避免|禁止|不要再|无需|不需要|不(?:想|希望)(?:让)?你)"
                     r".{0,8}(?:参考|检索|回顾|查|翻|用|读|看|调|带入)|"
                     r"\b(?:"+speech._NO_PERMISSION_EN+r"|avoid|never|do not|don't|without|please refrain from) (?:using|reading|relying|"
                     r"looking|checking|accessing|consulting|access|use|read|look|check|consult|refer|search|include)\b")
_NONPERSONAL=re.compile(r"\b(?:history (?:of|books?|class|course|exam|lesson)|memory[- ](?:card|foam|leak|usage))\b")
_UNCERTAIN=re.compile(r"可能|或许|还没决定|还在想|考虑一下|该不该|能否|要不要|不确定|也许|"
                      r"有必要|会不会|是不是|凭什么|怎么能|谁说|是否允许|是否应该|不是让你|不是要你|没让你|"
                      r"\b(?:maybe|perhaps|might|undecided|unsure|not sure|considering|should you|"
                      r"do you think|would you normally|may you|are you allowed|do you have (?:my )?permission|"
                      r"not (?:saying|asking|suggesting)|didn't (?:ask|say)|did i (?:say|authorize|ask))\b")
_EXCEPTION=re.compile(r"除非|例外|除了|但仅当|\b(?:unless|except(?: when)?|only if)\b")
_NAMED=re.compile(r"(?:以后|今后|每次|每当)(?:做|进行|遇到)?(?:类似的?|同类的?)?([\u3400-\u9fff]{2,10}?)(?:时|都|一律|默认|请|不要|不能|别|先查)|"
                  r"\b(?:for future|during future|whenever (?:we|i|you) (?:do|run)) ([a-z]+(?: [a-z]+){0,2}?)(?:,| please| always| (?:do not|never))\b")
_EXTERNAL = re.compile(
    r"(?m)^(?:[ \t]*(?:以下|下面|这段|这份|附上|转发|我)?(?:是|为)?(?:从.{0,15})?(?:复制|粘贴|转录|摘录|引文|记录如下|对话记录|原文如下|转述)|"
    r"[ \t]*(?:原文|助手|用户|同事|对方|用户说|他说|她说|assistant|user|system|human|quote|transcript|copy|example)\s*[:：]|"
    r"[ \t]*(?:copied|pasted|here (?:is|are) (?:a |the )?(?:copy|transcript))\b|\x60{3})|"
    r"(?:翻译|改写|解释|校对|translate|rewrite|proofread)[^:：。.\n]{0,24}[:：]|"
    r"(?:复制|粘贴|转录|摘录|引文|以下原文|转述|复制粘贴|转发|引用|"
    r"(?:他|她|别人|同事|对方|助手|模型|系统|编辑|老师|用户|ai)(?:说|建议|提出|要求|问|写道)|"
    r"\b(?:said|says|suggested|responded|wrote|requested))(?:内容)?(?:如下)?\s*[:：]")
_NOVEL = re.compile(
    r"意料之外|意想不到|出其不意|出人意料|打破常规|前所未有|脑洞大开|天马行空|跳出.{0,6}(?:框架|常规|套路)|"
    r"\b(?:outside the box|unexpected|surprise me|wildly different|offbeat|unconventional|unorthodox)\b")
_FACT = re.compile(
    r"(?:先|请|需要|可以|务必|要|请你|得)?(?:核对|核实|查证|核查|查清|查出|查一下|确认|找出|调出|对照|找回|翻出|查阅|回看)"
    r"[^,。!\n]{0,20}(?:"+speech._PAST_ZH+r"|当初|原话|原件|原文|初版)|"
    r"(?:之前|上次|过去|当时|原来|起初|那次|先前|最早|以前|上回).{0,15}"
    r"(?:定|选|写|做|叫|说|改|决定|用|确认|采用|提|讨论)(?:了|的|过|是|为|到|成){0,3}(?:什么|哪[个些条种]|多少|谁|怎样)|"
    r"^\s*(?:please )?remind me (?:what|where|when|why|how) (?:we|i) (?:named|called|chose|decided|agreed|used)\b|"
    r"\b(?:verify|look up|review|confirm|check|find|retrieve)\b.{0,30}"
    r"\b(?:previously|original|originally|agreed|earlier|prior|old|last time|previous|recorded|our decision|we chose)\b")


def _typed(text):
    parts=split_turn(text)
    return " ".join(span.text(text) for span in parts.spans if span.origin=="typed").casefold()


def request(text):
    """Keep the typed instruction above a transcript, attachment or pasted block."""
    return speech._request(_EXTERNAL.split(_typed(text),maxsplit=1)[0])


def work_request(text):
    """Keep direct requests after closed quotations for restriction checks only.

    Authority is still limited to request(). A reported permission, a quote
    or a bare pasted transcript cannot turn into a new owner instruction.
    """
    typed=_typed(text)
    cut=_EXTERNAL.search(typed)
    clean=speech._request(typed[:cut.start()] if cut else typed)
    work=task(clean)
    if cut:
        tail=typed[cut.end():].lstrip()
        quote=speech._QUOTES.match(tail)
        if quote:
            suffix=speech._request(tail[quote.end():]).lstrip(" ,。.!?\n")
            if suffix and activity(suffix):
                return clean,work+"\n"+suffix,True
    return clean,work,False


def fingerprint(term):
    return hashlib.sha256(term.encode("utf8")).hexdigest()


def activity(text,*,declaration=False):
    found=[k for k,pattern in _PATTERNS.items() if pattern.search(text)]
    if "ideas" not in found and scope.output_task(text):
        found.append("ideas")
    if "writing" not in found and scope.writing_task(text,declaration=declaration):
        found.append("writing")
    return found


def task(text):
    """Separate the work to do from an earlier operation mentioned as context."""
    # A switch must introduce a concrete replacement. Never strip a new
    # imperative simply because the previous clause mentions an old event.
    tail=re.split(r"(?:现在|这一次|这次|今天|现在开始)(?:我)?(?:只|先|改为|改成)|"
                  r"\b(?:instead (?:please )?|now (?:just|only) )",text)[-1]
    return tail if activity(tail) else text


def named_keys(text):
    """Only evaluate uncommon activity labels when such a setting exists."""
    for run in re.findall(r"[\u3400-\u9fff]{2,}",text[:4096]):
        for n in range(2,min(10,len(run))+1):
            for start in range(len(run)-n+1):
                yield fingerprint("local:"+run[start:start+n])
    words=re.findall(r"\b[a-z]+\b",text[:4096])
    for n in range(1,4):
        for start in range(len(words)-n+1):
            yield fingerprint("local:"+" ".join(words[start:start+n]))


def _positive(text):
    # Require a positive reading action to govern a history reference in
    # the same clause. Mentioning human memory, then reading research, is
    # not a request to use the owner's past.
    for part in re.split(r"[,，:]|\b(?:and|but|or)\b",text):
        if _NEGATIVE.search(part) or _NONPERSONAL.search(part):
            continue
        actions=list(_READ.finditer(part))
        # A bare imperative is possible after a separate one-turn marker.
        if imperative:=re.match(r"\s*(?:look|consult|read|check|use|review)\b",part):
            actions.append(imperative)
        for action in actions:
            # A temporal modifier before the verb may itself start a
            # history phrase. Only match the object governed by this verb.
            for target in _HISTORY.finditer(part,action.end()):
                if target.start()>=action.end():
                    gap=part[action.end():target.start()].strip()
                    # Chinese verb reduplication softens a request. It does not
                    # insert a second operation or license a wider phrase.
                    verb=action[0][-1]
                    if verb in "查翻看找读用" and gap.startswith(verb):
                        gap=gap[1:]
                    if re.fullmatch(r"(?:一下|看|出|找|用|取|回|阅|翻|我的|我|你的|我们的|所有|已保存的|之前的){0,4}|"
                                    r"(?:(?:at|into|through|back|up|the|my|our|your|saved|chat|conversation|relevant)\s*){0,5}",gap):
                        return True
            if any(target.start()<=action.start()<target.end()<=action.end()
                   for target in _HISTORY.finditer(part)):
                return True
    return False


def deferred_read(text):
    """A separate instruction to wait still governs the preceding question."""
    if not _HISTORY.search(text):
        return False
    return any(not _REFERRED.search(s) and _NEGATIVE.search(s) and re.search(
        r"先(?:不|别)|暂时|等我|等到|只(?:问|说|回答|告诉)|"
        r"\b(?:yet|for now|until|just (?:answer|tell)|not now)\b",s)
        for s in speech._SENTENCE.split(text))


def current(text):
    """Only the current question can request an exception, never a stored quote."""
    clauses=[s.strip() for s in speech._SENTENCE.split(text) if s.strip() and not _REFERRED.search(s)]
    review=any((_REVIEW.search(s) or _positive(s)) and not _UNCERTAIN.search(s)
               and not _NEGATIVE.search(s) and not re.search(r"除非|如果|要是|\b(?:if|unless)\b",s)
               for s in clauses)
    fresh=any(speech._direct(part,_FRESH) for s in clauses for part in s.split(","))
    return review,fresh


def fact_check(text):
    """A request for a particular past fact can accompany independent judgment."""
    for sentence in speech._SENTENCE.split(text):
        # Modality in the later judgement belongs to that judgement.
        # Keep negative, conditional and reported language sentence-wide.
        first=re.split(r",\s*(?:然后|接着|再|随后|then )?\s*(?=独立(?:判断|评估)|independently (?:judge|assess))",sentence,maxsplit=1)[0]
        if (not _REFERRED.search(sentence) and not _UNCERTAIN.search(first)
                and not re.search(r"如果|除非|要是|(?:不要|别|不用|无需|不必).{0,6}(?:告诉|提起|提到|提醒|说|核对|核实)|"
                                  r"\b(?:if|unless|never|don't|do not)\b",sentence)
                and not _NEGATIVE.search(sentence) and speech._direct(first,_FACT)):
            return True
    return False


def exception(text):
    """A new direct request to use old material, not a mention of it."""
    for sentence in speech._SENTENCE.split(text):
        if (_REFERRED.search(sentence) or _UNCERTAIN.search(sentence) or _NEGATIVE.search(sentence)
                or _NONPERSONAL.search(sentence)
                or re.search(r"如果|除非|要是|吗\s*$|能不能|可不可以|是否|\b(?:if|unless|may i|can i|can we)\b",sentence)):
            continue
        if _positive(sentence):
            return True
        if speech._direct(sentence,speech._REVIEW):
            return True
    return False


def single_task(text,activities):
    """An exception cannot be shared with an independently scoped task.

    The host has a single read window. A fact to check and one deliverable
    can share that window. Distinct requests cannot safely share it.
    """
    if not activities:
        return True
    if scope.one_document_part(text,activities):
        activities=["writing"]
    if len(activities)!=1:
        return False
    name=activities[0]
    bindings={(b.output,b.subject) for sentence in speech._SENTENCE.split(text)
              for b in scope.bindings(sentence,name,_PATTERNS[name])}
    return len(bindings)<=1 and not any(scope.compound(subject) for _,subject in bindings)


def novel(text):
    """An open search for unusual alternatives has little use for precedent."""
    return any(_NOVEL.search(s) and "ideas" in activity(s) and not _REFERRED.search(s)
               for s in speech._SENTENCE.split(text))


def declarations(text,*,describe=False):
    """Return bounded rules about activities. Unknown or ambiguous permission never grants."""
    result={}
    for sentence in speech._SENTENCE.split(text):
        if not sentence or _REFERRED.search(sentence) or _TEMPORARY.search(sentence):
            continue
        reset=_RESET.search(sentence)
        if reset and (_NOT_RESET.search(sentence) or _EXCEPTION.search(sentence)
                      or re.search(r"如果|假如|假设|要是|才会|万一",sentence)):
            continue
        if not reset and not _HABIT.search(sentence):
            continue
        if not reset and not _HISTORY.search(sentence):
            continue
        if (_UNCERTAIN.search(sentence) or re.search(r"吗\s*$|能不能|可不可以|\b(?:can|could|would) i\b",sentence)
                or (not reset and re.search(r"如果|假如|\bif\b",sentence) and not _EXCEPTION.search(sentence))):
            continue
        # Never promote an exception clause into the default.
        main=_EXCEPTION.split(sentence,maxsplit=1)[0]
        activities=activity(main,declaration=True)
        if not activities and _GLOBAL.search(main):
            activities=["all"]
        if not activities and (match:=_NAMED.search(main)):
            name=next(value for value in match.groups() if value)
            if not re.search(r"聊天|对话|提问|这里|自己|计划|原来|过去|记忆|记录|历史|希望|我们?|你的|可以|允许|可能",name):
                activities=["local:"+name]
        if not activities:
            continue
        if reset:
            effect="clear"
        else:
            if not _HISTORY.search(main):
                continue
            parts=re.split(r"[,，]|但是|但又|同时|\b(?:but|yet|and)\b",main)
            denied=bool(speech.directive(main) in ("turn","session") or _NEGATIVE.search(main))
            allowed=any(_positive(part) for part in parts)
            if not (denied or allowed):
                continue
            effect="conflict" if denied and allowed else "independent" if denied else "recall"
            if effect=="recall" and (_EXCEPTION.search(sentence) or len(activities)>1):
                continue
        for name in activities:
            bindings=scope.selectors(main,name,_PATTERNS.get(name))
            if effect in {"recall","clear"} and len(bindings)!=1:
                continue
            for binding in bindings:
                output,subject=binding.output,binding.subject
                if effect in {"recall","clear"} and not scope.resolved(main,binding):
                    # An unresolved beneficiary cannot create a universal
                    # exception or remove a wider restriction.
                    continue
                code,settings=scope.build(name,output,subject)
                choice="conflict" if code in result and result[code]["effect"]!=effect else effect
                result[code]={"effect":choice,"named":name.startswith("local:"),**settings}
                if describe:
                    focus=name.removeprefix("local:") if name.startswith("local:") else subject or "本项目内同类任务"
                    result[code].update(activity=scope.label(name,output),scope=focus)
    return result
