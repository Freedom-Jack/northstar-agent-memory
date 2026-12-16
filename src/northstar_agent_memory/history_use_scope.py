"""Describe an operation, its output, and any explicitly restricted subject.

Declarations, withdrawals and requests share the same task bindings.
An ordinary mention of the same output is not a creative task.
Subject keys on a message are digests, never a second note.
"""
from __future__ import annotations

import hashlib
import re
import unicodedata
from dataclasses import dataclass


_LABELS = {
    "ideas":"构思", "translation":"翻译", "editing":"校对或改写", "review":"复盘",
    "interview":"面试练习", "research":"调研", "planning":"制订计划", "debug":"排查问题",
    "writing":"起草", "all":"各类工作",
}
_MEDIA = r"节目|栏目|专栏|播客|系列|活动|课程|作品|展览|刊物|专辑|短片|影片|视频|路线|线路|项目|产品|新品|商品|场次|作品集|方案"
_OUTPUTS = {
    "title": ("拟标题", r"标题|题目|篇名|题名|\b(?:titles?|headlines?)\b"),
    "name": ("起名", rf"(?:{_MEDIA})名(?:字|称)?|名字|名称|命名|取名|起名|书名|\b(?:names?|naming)\b"),
    "slogan": ("拟标语", r"口号|标语|宣传语|\b(?:slogans?|taglines?)\b"),
}
_OUTPUT = {k:re.compile(val[1]) for k,val in _OUTPUTS.items()}
_CREATE = re.compile(
    r"(?:构思|脑暴|头脑风暴|想(?:出|想)?|提供|列(?:出)?|生成|提议|推荐|起|取|设计|换|写|拟(?:定)?|出|定|准备|给|来|挑|选)"
    r"(?:(?:[几一二两三四五六七八九十\d]+|若干|一些)(?:个|项|条|种|份|版|组)?|备选|候选|不同|新的?|合适的?|别的|一下|个|条|些|个性化的?|更.{1,5}的|能用的|有.{1,5}的|短|长){0,6}$|"
    r"\b(?:brainstorm\w*|suggest|generate|pitch|propose|write|draft|list|create|come up with|choose|give me|think of|need|looking for)\b[^,.:;!?]{0,45}$")
_STANDALONE = re.compile(r"命名|起名|取名|\bnaming\b")
_ACTIVITY_END = re.compile(
    r"(?:(?:这|那)(?:个|件|种|份)?|(?:我们|我|你)?(?:再|都|能|能否|请|想|可以|需要|能不能|帮我|给我|麻烦|打算|要|想要)|"
    r"关于|做|进行|有个|时|的|[ ,])+$")
_LEADING = re.compile(
    r"^(?:(?:不过|但是|我改主意了[: ,]*|我(?:希望|要求|决定|想|要|的|们)?|请你|请|以后|今后|往后|将来|从现在起|从今往后|从今起|接下来|每次|每回|每当|通常|一般|一律|凡是|"
    r"默认|始终|每逢|我的|有关|改为|针对|关于|用于|有关|只在|只限|限定在|限制在|适用于|说到|在|给|为|替|帮|做|讨论|进行|"
    r"类似的?|同类的?|取消|撤回|撤销|作废|收回|废止|覆盖|解除|之前的?|上次的?|过去的?|原来的?|今天|这次|现在|再|请帮忙|麻烦|"
    r"麻烦你|帮忙|本项目(?:里|中|内)?|这个项目(?:里|中|内)?|[ ,])+)")
_GENERIC = re.compile(
    r"^(?:(?:本|这|目前|当前|类似|同类)?(?:项目|工作|任务|会话|活动|内容|东西|领域)?(?:里|内|中)?|"
    r"每个|任何|所有|下次|有空|时候|需要|同样|[我你]们?|类似|同类|相关|这个|这些|长期|习惯|偏好|"
    r"(?:this|our|the|any|every) (?:project|task|session|activity|idea))$")
_SUFFIX = re.compile(r"(?:这个|这项|这场|这件)?(?:活动|工作|项目|任务)(?:的)?$")


def digest(text):
    return hashlib.sha256(text.encode("utf8")).hexdigest()


def label(operation,output=""):
    if output=="copy":
        return "写文案"
    if output in _DOCUMENTS:
        return "起草"+_DOCUMENTS[output][0]
    return _OUTPUTS[output][0] if output in _OUTPUTS else _LABELS.get(operation,"指定活动")


def _normalize(subject):
    value=unicodedata.normalize("NFKC",subject).casefold()
    value=re.sub(r"\b(?:a|an|the|our|my)\b","",value)
    value=re.sub(r"(?:[ 　\t的、·]+|(?:这|那)(?:个|场|项|次))","",value)
    return value.strip(",，:：。;!?")


def _trim(value):
    value=_LEADING.sub("",value.strip(" ,"))
    value=_ACTIVITY_END.sub("",value)
    if not value or value in {"对","对我","对我的"} or _GENERIC.fullmatch(value):
        return ""
    return value


# The work verb need not touch its output. Parse the role of the subject
# inside the governing clause. Never search for a stored name as a substring.
_DEMAND = re.compile(
    # Modality, quantity, a classifier with or without a number and
    # quality attach to the requested output, not to its subject.
    r"(?:目前|现在|很|也|还|正|一直|仍然?|尚|急|就|恰好){0,3}"
    r"(?:需要|想要|缺少?|得有|要有|想换|征集)"
    r"(?:[一二两三四五六七八九十几\d]+|若干|一些)?(?:个|条|种|份|版|组|款|些)?"
    r"(?:(?:好|新|合适|不同|备选|候选|有趣|响亮|简短)的?|更[^,。;!?]{1,6}的){0,3}$|"
    r"\b(?:needs?|wants?|could use|looking for)\s+(?:(?:a|an|one|some|new|fresh|different|few|\d+)\s+)*$")
_PURPOSE = re.compile(
    r"^(?:(?:这|那)一?(?:次|回|轮)|今天|接下来|现在|再|请|请你|麻烦|帮我|给我|我们?|一起|试着|先|要|准备|想要|能否|能不能|以后|今后|每次|默认| )*"
    r"(?:构思|设计|想想|想出|想|起草|拟定|拟|写|起|取|征集|讨论备选)(?:一?下|几个|几条)?(?:给|为|替)?"
    r"(?P<topic>[^,。!?;:\n]{2,64}?)的(?:(?:一|几)(?:条|个))?(?:新的?|备选|候选)?$")
_OTHER_WORK = re.compile(
    r"校对|改写|检查|润色|评估|翻译|核对|核实|比较|查阅|回顾|复盘|查找|看一下|谁写|已经|以前|上次|之前|原来|旧的|"
    r"\b(?:translate|edit|proofread|review|check|previous|existing)\b")
_INSPIRATION = re.compile(
    r"^(?:请|能否|再|帮我|给我|我想|能不能| )*(?:来|想|给|提|出|找|列|说)(?:给我|给我们|我|我们)?(?:点|些|几条|几个|一些|一点|几个新|一点新)"
    r"(?:灵感|思路|方案|想法|点子|创意|备选)|^\s*(?:any ideas|give me ideas|suggest some)\b")


def _noun_frame(prefix,after):
    """Return the end of the target, leaving _subject to resolve its scope."""
    part=prefix.rsplit(",",1)[-1]
    if _OTHER_WORK.search(part) or _OTHER_WORK.match(after):
        return None
    if demand:=_DEMAND.search(part):
        return len(prefix)-len(part)+demand.start()
    if _PURPOSE.fullmatch(part):
        # _subject strips the governing verb before testing the target.
        return len(prefix)
    prompt=after.lstrip(" ,:。")
    if _INSPIRATION.match(prompt) and not _OUTPUT_MENTION.search(prompt):
        # A fresh output is not necessarily a new subject. Only strip
        # modifiers after a possessive, preserving a name that ends in 新.
        modifiers=re.search(r"的(?:一[条个])?(?:新|备选|候选)的?$",prefix)
        return modifiers.start() if modifiers else len(prefix)
    return None


_OUTPUT_MENTION = re.compile("|".join(_OUTPUTS[k][1] for k in _OUTPUT))


def _outputs(text,*,declaration=False):
    """Yield the output and its work verb's position. Ignore editing and fact requests."""
    for kind,pattern in _OUTPUT.items():
        for obj in pattern.finditer(text):
            prefix=text[:obj.start()]
            verb=_CREATE.search(prefix)
            if verb:
                yield kind,verb.start(),obj.end()
            elif (boundary:=_noun_frame(prefix,text[obj.end():])) is not None:
                yield kind,boundary,obj.end()
            elif (_STANDALONE.fullmatch(obj[0])
                  or (obj[0]=="name" and re.fullmatch(r"\s*(?:(?:please|help me|could you|can you|now) )*",prefix)
                      and not re.match(r"\s+of\b",text[obj.end():]))
                  or declaration and re.search(r"(?:时|偏好|规则|要求|习惯|约定|限制|默认)",text[obj.end():])
                  or re.match(r"(?:怎么(?:起|写|拟|取)|如何(?:起|写|拟|取)|有什么(?:灵感|想法)|给点灵感|\s+(?:ideas|suggestions)\b)",text[obj.end():])):
                yield kind,obj.start(),obj.end()


def output_task(text):
    return any(_outputs(text))


def _subject(main,start,end):
    """Bind an object by grammatical position, independent of project name or genre."""
    before=main[:start]
    after=main[end:]
    if re.search(r"[a-z]",main) and not re.search(r"[\u3400-\u9fff]",main):
        match=re.match(r"(?: sessions?)?\s+(?:for|about|on|in)\s+([^,.;!?]{2,64})",after)
        if match:
            value=re.split(r"\s+(?:please|do not|always|never|without)\b",match[1])[0].strip()
            return "" if _GENERIC.fullmatch(value) else value
        return ""
    # A topic in a separate leading clause is binding only with an explicit label.
    parts=before.split(",")
    part=parts[-1]
    if len(parts)>1 and not _trim(part):
        previous=parts[-2].strip()
        if re.search(r"(?:关于|针对|限定在|只在|只限|在|为|给|用于|帮|替)",previous):
            part=previous
    purpose=_PURPOSE.fullmatch(part)
    value=_trim(purpose["topic"] if purpose else part)
    # Do not turn unrelated temporal or permission text into an object.
    if re.search(r"(?:偏好|记录|历史|习惯|规则|每次|资料|一律|以后|先查|先看|允许|不要|不再)",value):
        return ""
    return value


_COPY = re.compile(
    r"(?:起草|撰写|编写|写|拟)(?:出|点|个|几句|[几一两三四五六七八九十\d]+[句条段版份行种款])?"
    r"(?P<object>[^,。;!?:\n]{0,64}?)文案|"
    r"\b(?:draft(?:ing)?|writ(?:e|ing)|compos(?:e|ing)|creat(?:e|ing)|needs?|wants?)\b[^,.;!?:\n]{0,80}?\bcopy\b")
_EN_FOR = re.compile(r"\b(?:for|about|on)\s+([^,.;!?]{2,140})")
_EN_KIND = re.compile(
    r"\b(routes?|trails?|products?|shows?|episodes?|programs?|posters?|flyers?|brochures?|newsletters?|ads?)"
    r"(?=\s+(?:names?|titles?|headlines?|slogans?|copy|for)\b|$)")
_EN_STOP = re.compile(r"\s+(?:please|do not|don't|always|never|without|before|after|when|unless|i (?:want|prefer))\b")

# A publication can be the grammatical object, or the enclosing document
# of a requested headline. The author/beneficiary remains a separate role.
_DOCUMENTS = {
    "newsletter":("通讯",r"通讯稿|简报|\bnewsletters?\b"),
    "description":("描述",r"描述|介绍(?:词|文)?|简介|说明文|\b(?:descriptions?|blurbs?)\b"),
    "caption":("配文",r"配文|图注|\bcaptions?\b"),
    "invitation":("邀请函",r"邀请函|请柬|\binvitations?\b"),
    "notice":("公告",r"公告|通告|通知稿|\bannouncements?\b"),
}
_DOCUMENT=re.compile("|".join(f"(?P<{key}>{p})" for key,(_,p) in _DOCUMENTS.items()))
_WRITING=re.compile(
    r"(?:起草|撰写|编写|写|拟)(?:出|点|个|[几一两三四五六七八九十\d]+[句条段版份行种款篇])?|"
    r"\b(?:draft(?:ing)?|writ(?:e|ing)|compos(?:e|ing)|creat(?:e|ing)|needs?|wants?)\b")
_DOC_LEAD=re.compile(
    r"^.*?\b(?:for|about|regarding|writing|write|draft|compose|create|when)\s+|"
    r"^(?:but |and )?(?:any |every |all )?")
_DOC_PROLOGUE=re.compile(r"^(?:(?:any|all|every|a|an|the|our|new|next|short|fresh|brief|some|few|one|two|\d+) )+")
_DOC_EDITION=re.compile(r"(?:^| )(?:(?:this|next|last|new|monthly|weekly|annual|summer|fall|autumn|winter|spring) )+$")


@dataclass(frozen=True)
class Binding:
    output: str
    subject: str
    # The verb and output bound the possible legacy spellings.
    start: int
    end: int


def _documents(text,*,declaration):
    for obj in _DOCUMENT.finditer(text):
        left=text[:obj.start()]
        clause=re.split(r"[,。;!?：:.\n]",left)[-1]
        right=text[obj.end():].split(",")[0]
        verbs=list(_WRITING.finditer(clause))
        if _OTHER_WORK.search(clause) or _OTHER_WORK.match(right):
            continue
        if not verbs and not (declaration and (
                re.search(r"\b(?:for|regarding|about)\s+",clause)
                or re.match(r"\s+(?:writing|drafting)\b|(?:写作|起草)",right))):
            continue
        start=len(left)-len(clause)+(verbs[-1].start() if verbs else 0)
        if obj[0].isascii():
            tail=_EN_FOR.match(right.lstrip())
            # Prefer an explicit beneficiary. In "a title for X's
            # newsletter", the owner appears after the production verb.
            lead=re.split(r"\b(?:for|about|regarding)\s+",clause)[-1]
            lead=_DOC_LEAD.sub("",lead,count=1)
            lead=_DOC_PROLOGUE.sub("",lead)
            lead=lead.strip()
            owner=re.sub(r"'s$|'$","",lead)
            if tail:
                beneficiary=_EN_STOP.split(tail[1])[0].strip()
                owner=(beneficiary+" "+owner).strip()
            elif not owner:
                front=_EN_FOR.search(text[:start])
                if front:
                    owner=front[1].strip()
        else:
            inside=clause[verbs[-1].end():] if verbs else clause
            owner=_subject(text,start,obj.end())+_trim(inside)
        yield Binding(obj.lastgroup,owner,start,obj.end())


def writing_task(text,*,declaration=False):
    return (any(not _OTHER_WORK.search(text[:m.start()].rsplit(",",1)[-1]) for m in _COPY.finditer(text))
            or any(_documents(text,declaration=declaration)))


def _english_subject(text,start,end):
    """Separate the object being produced from the beneficiary of the task."""
    tail=text[end:].split(",",1)[0]
    beneficiary=_EN_FOR.search(tail)
    phrase=text[start:end]+(tail[:beneficiary.start()] if beneficiary else tail)
    medium=_EN_KIND.search(phrase.strip())
    if beneficiary:
        subject=_EN_STOP.split(beneficiary[1])[0].strip()
    else:
        # Fronted beneficiary, e.g. "For the theatre, write ...".
        lead=_EN_FOR.search(text[:start])
        subject=lead[1].strip() if lead else ""
        if not subject and re.match(r"(?:needs?|wants?)\b",text[start:]):
            subject=text[:start].rsplit(",",1)[-1].strip()
    if _GENERIC.fullmatch(subject):
        subject=""
    if medium:
        # Preserve the complete identity for editing and supersession.
        # Project onto an organizer only when matching a later task.
        return (subject+" "+medium[1].rstrip("s")).strip()
    return subject


def bindings(text,operation,pattern,*,declaration=False):
    """Every independent deliverable must be accounted for before a scoped recall."""
    outputs=[]
    if operation=="ideas":
        outputs=list(_outputs(text,declaration=declaration))
    elif operation=="writing":
        documents=list(_documents(text,declaration=declaration))
        yield from documents
        for match in _COPY.finditer(text):
            if not _OTHER_WORK.search(text[:match.start()].rsplit(",",1)[-1]):
                outputs.append(("copy",match.start(),match.end()))
        if (documents or outputs) and pattern:
            # A second clause with an unclassified deliverable is still
            # a separate task. The named exception cannot cover it.
            spans=[(b.start,b.end) for b in documents]+[(a,b) for _,a,b in outputs]
            for verb in pattern.finditer(text):
                if not any(a<=verb.start()<b for a,b in spans):
                    if declaration and re.match(r"writing\b",verb[0]) and any(
                            text[b.end:verb.start()].strip()=="" and b.end<=verb.start() for b in documents):
                        continue
                    outputs.append(("",*verb.span()))
            if not outputs:
                return
    if not outputs and pattern:
        outputs=[("",*m.span()) for m in pattern.finditer(text)]
    for kind,start,end in outputs:
        if kind and re.search(r"[a-z]",text[start:end]):
            subject=_english_subject(text,start,end)
        else:
            subject=_subject(text,start,end)
            if kind=="copy":
                inside=_COPY.match(text,start)["object"] or ""
                subject+=_trim(inside)
            if kind=="name" and (attached:=_ATTACHED.search(text[start:end])):
                subject+=attached[1]
            if kind in {"name","copy"}:
                entity,medium=_roles(subject,"")
                subject=entity+medium
        yield Binding(kind,subject,start,end)


def selectors(main,operation,pattern):
    return list(bindings(main,operation,pattern,declaration=True)) or [Binding("","",0,0)]


def resolved(text,binding):
    """Missing evidence of scope is not evidence of unrestricted scope."""
    if binding.output in _DOCUMENTS and not binding.subject:
        # Explicit generic quantifier, not a failed owner parse.
        return bool(re.search(r"\b(?:any|all|every)\s+\w+$",text[:binding.end])
                    and not re.match(r"\s+(?:writing\s+)?(?:in|for|about|with|of|from|during)\b",
                                     text[binding.end:]))
    if binding.output=="copy" and binding.subject in _PURPOSES:
        # A deliberate change to a purpose-wide rule is different from
        # dropping an unparsed name. Require an unqualified control prefix.
        return not _trim(text[:binding.start])
    if binding.output:
        return bool(_roles(binding.subject,"")[0])
    if binding.subject or not binding.start:
        return True
    prefix=text[:binding.start].rsplit(",",1)[-1]
    # The normal generic case has no beneficiary after removing control
    # language. Leftover scope markers mean parsing lost an operand.
    if re.search(r"[\u3400-\u9fff]",prefix):
        return not _trim(prefix)
    return not re.search(r"\b(?:for|about|regarding|with|on behalf of)\s+(?!future\b)",prefix)


def _identity(subject):
    # In particular, "A B" and "AB" must not overwrite each other's controls.
    if re.search("[a-z]",subject):
        return re.sub(r"^(?:the|a|an|our|my) ",""," ".join(subject.casefold().split()))
    return _normalize(subject)


def build(operation,output,subject):
    """Generic settings retain the version-1 key for supersession."""
    target=digest(_identity(subject)) if subject else ""
    if not target and not output:
        return digest(operation),{}
    key=digest("when:"+operation+":"+output+":"+target)
    spec={"operation":operation,"output":output,"target":target,"scope_version":3}
    if subject and operation in {"ideas","writing"}:
        entity,medium=_roles(subject,"")
        if medium:
            # Keep the complete target for supersession. A separate digest
            # can protect an elliptical follow-up without a subject index.
            spec["medium"]=digest(medium)
            spec["entity"]=digest(_identity(entity)) if entity else ""
    return key,spec


def _candidates(text,start,end):
    subject=_subject(text,start,end)
    if subject:
        yield subject
    before=text[:start].rstrip(" ,")
    # Cover an explicit topic followed by a short question, without pairing
    # it to another subject introduced more recently in the same request.
    head=before.split(",")[-1]
    if not _trim(head) and "," in before:
        head=before.rsplit(",",1)[0].split(",")[-1]
    yield _trim(head)
    for marker in re.finditer(r"(?:给|替|针对|为|帮|说到|关于|用于|只限|还是|想让|在)",head):
        if not _trim(head[:marker.start()]):
            yield _trim(head[marker.end():])


_ATTACHED = re.compile(rf"({_MEDIA})名(?:字|称)?$")
_EDITION = re.compile(r"(?:第[一二三四五六七八九十百\d]+|[这本下上新]一?|下个|下一个)(?:期|季|集|届|版|月|周|回)$")
_PURPOSES=("招募","招聘","招生","征集","招新","报名","募捐")
_FORMAT = re.compile(rf"(?:的(?:新|下一个|下一期|本期)?)?(?P<kind>{_MEDIA}|导览牌|指示牌|告示牌|宣传册|海报|展板|招牌|{'|'.join(_PURPOSES)})$")
_QUALIFIER = re.compile(
    r"(?:的?(?:上|本|这|下|下下)(?:一?个)?(?:月|周|季|年|期|场|轮|次|届|回)|"
    r"(?:的|给|为|替)(?:新|下次|下期|本次|本期))的?[^,。;!?:]{0,10}$")
_EN_EVENT=re.compile(
    r"'s? (?:(?:new|upcoming|summer|fall|autumn|winter|spring|weekly|monthly|annual|next|children's|family) ){0,3}"
    r"(?:ride|trek|walk|hike|trip|outing|concert|show|production|event|festival|season|tour|campaign|matinee|performance)$")
_ORG_END=r"(?:团|队|社|局|组|院|馆|站|厂|校|店|协会|工作室|中心|俱乐部|公司|基金会|研究所)"
_ORGANIZATION=re.compile(_ORG_END+r"$")
_ORG_PURPOSE=re.compile(rf"(?P<org>[\u3400-\u9fff]{{1,48}}{_ORG_END})的?"
                        r"(?:(?:[春夏秋冬]季|年度|周末|下周|本周|本月|下月)的?)?(?P<purpose>[\u3400-\u9fff]{2,18})")
_SEASON=re.compile(r"(?:[春夏秋冬]季?|本季|当季|年度|季度|每月|每周|本期|下一期)$")
_EVENT=re.compile(r"(?:[春夏秋冬]季?|年度|新年|儿童|亲子|公益|周末)(?:音乐会|演出|公演|演唱会|展览|专场|演奏会|活动)$")
_CAMPAIGN=re.compile(rf"({'|'.join(_PURPOSES)})活动$")


def _parent_scope(subject):
    """One directional projection from an event to its named organizer.

    Never reduce a declaration or a withdrawal to a parent. For permission
    the complete remaining role must be a named organization.
    """
    subject=_CAMPAIGN.sub(r"\1",subject)
    root,kind=_roles(subject,"")
    if root.isascii():
        if "'s " in root or "' " in root:
            parent=_EN_EVENT.sub("",root)
            parent=re.sub(r"'s?$","",_DOC_EDITION.sub("",parent+" ").strip())
            if parent and parent!=root:
                return (parent+" "+kind).strip()
        return subject
    parent=_EVENT.sub("",root) if not kind else _SEASON.sub("",root)
    parent=parent.rstrip("的")
    if parent!=root and _ORGANIZATION.search(parent):
        return parent+kind
    return subject


def _roles(subject,phrase):
    if en:=_EN_KIND.search(subject):
        if en.end()==len(subject):
            return subject[:en.start()].strip(),en[1].rstrip("s")
    attached=_ATTACHED.search(phrase)
    suffix=_FORMAT.search(subject)
    kind=attached[1] if attached else suffix["kind"] if suffix else ""
    root=subject[:suffix.start()] if suffix and not attached else subject
    if kind:
        root=re.sub(r"(?:给|为|替)$","",root.rstrip("的"))
    return _EDITION.sub("",root).rstrip("的"),kind


def _restricted_targets(subject,phrase,rule):
    """Compare whole grammatical roles, never arbitrary prefixes of names.

    Older receipts have only an opaque digest. Construct bounded alternative
    spellings from the current request without opening the old conversation.
    These less certain matches can only restrict, never invite, a read.
    """
    if rule["operation"] not in {"ideas","writing"}:
        return
    root,kind=_roles(subject,phrase)
    if len(root)<2:
        return
    # A free adjective or an event is weak evidence. Only a restriction
    # may use this shorter form. Neither clearance nor recall can use it.
    roots={root,_QUALIFIER.sub("",root).rstrip("的"),_EVENT.sub("",root).rstrip("的")}
    for split in re.finditer(r"'s? ",root):
        roots.add(root[:split.start()])
    roots.update(re.split(r"以及|和|与|、| & | and ",root))
    forms=set()
    for name in roots:
        if len(name)<2:
            continue
        forms.add(name)
        if kind:
            forms.add(name+(" " if kind.isascii() else "")+kind)
            if rule.get("scope_version")==2:
                forms.update(name+marker+kind for marker in ("给","为","替"))
    legacy=rule.get("scope_version",1)==1
    if legacy:
        forms.add(subject)
        if not kind and rule["output"]=="name":
            forms.update(root+medium for medium in _MEDIA.split("|"))
    for form in forms:
        yield form
        if not legacy:
            continue
        for prefix in ("从今往后","从今起"):
            for marker in ("","给","为","替"):
                yield prefix+marker+form


def _uncertain_owner(subject,rule):
    """Only veto on a complete, grammatically separated beneficiary.

    A product can be specified by a concrete object instead of a category.
    Never index proper-name substrings or grant on this lossy projection.
    """
    if rule.get("output") not in {"name","title","copy",*_DOCUMENTS}:
        return False
    owner=rule.get("entity") or rule["target"]
    root,_=_roles(subject,"")
    if not owner or not root:
        return False
    if re.match(r"^(?:this|these|those|that)\s+",root) and not re.search(r"'s? | for ",root):
        return True
    if re.match(r"^(?:这|那)(?:一|几|两|\d+)?(?:批|款|个|套|件|组|条|份)",root):
        return True
    boundaries=re.finditer(r"'s? |的|(?:新|这|那)?[一两三四五六七八九十几\d]+(?:款|种|件|套|批)",root)
    for boundary in boundaries:
        left=root[:boundary.start()].rstrip("的 ")
        right=root[boundary.end():]
        if not left or not right or re.search(r"^(?:分店|分部|分团|分社|分校|分园|分站|分会|子公司|branch|annex)",right):
            continue
        if left.isascii() or _ORGANIZATION.search(left):
            if digest(_identity(left))==owner:
                return True
    return False


def _purpose_variants(sentence,binding):
    """Conservative reordering of the output modifier and beneficiary.

    Recover unfamiliar purposes from an actual verb slot or a complete
    organizational role. No name fragments, stored text or permission.
    """
    phrase=_COPY.match(sentence,binding.start)
    if phrase and phrase["object"]:
        obj=_trim(phrase["object"])
        if len(obj)>=2:
            yield obj,"purpose"
    if (roles:=_ORG_PURPOSE.fullmatch(binding.subject)) and not _ORGANIZATION.search(roles["purpose"]):
        yield roles["purpose"],"purpose"
        yield roles["org"]+roles["purpose"],"related"


def _match_one(rule,sentence,binding,restrictive):
    if rule["output"] and rule["output"]!=binding.output:
        return None
    if not rule["target"]:
        # In earlier receipts a lost qualifier looked exactly like a
        # stand-alone output. It cannot supersede an existing refusal.
        return "exact" if restrictive or rule.get("scope_version",1)>=3 else None
    target=rule["target"]
    current=rule.get("scope_version",1)>=3
    subject=binding.subject
    if subject and digest(_identity(subject) if current else _normalize(subject))==target:
        return "exact"
    parent=_parent_scope(subject)
    if current and parent!=subject and digest(_identity(parent))==target:
        return "parent"
    if (current and not rule.get("entity") and rule.get("medium")==target
            and binding.output=="copy" and (purpose:=_roles(subject,"")[1]) in _PURPOSES
            and digest(purpose)==target):
        return "purpose"
    if not restrictive:
        return None
    if binding.output=="copy":
        for purpose,basis in _purpose_variants(sentence,binding):
            if digest(_identity(purpose) if current else _normalize(purpose))==target:
                return basis
    root,medium=_roles(subject,"")
    if medium and rule.get("medium") and digest(medium)!=rule["medium"]:
        if any(medium in group and rule["medium"] in {digest(k) for k in group}
               for group in (("商品","产品","新品"),("路线","线路"),("product","item"))):
            if not rule.get("entity") or not root or digest(_identity(root))==rule["entity"]:
                return "related"
        return None
    if not root and (binding.output or rule.get("entity")):
        return "ambiguous"
    if rule.get("medium") and not rule.get("entity") and medium:
        return "related"
    if medium and digest(_identity(medium) if current else _normalize(medium))==target:
        # Older rules may store the entire purpose as one opaque subject.
        return "related"
    if rule.get("entity") and not medium and digest(_identity(root))==rule["entity"]:
        return "ambiguous"
    if _uncertain_owner(subject,rule):
        return "ambiguous"
    # The alternatives below help recognise paraphrases and old receipts.
    # They are never used to grant, edit or clear preferences.
    phrase=sentence[binding.start:binding.end]
    for candidate in {subject,*_candidates(sentence,binding.start,binding.end)}-{""}:
        for option in (candidate,_SUFFIX.sub("",candidate),*_restricted_targets(candidate,phrase,rule)):
            if digest(_identity(option) if current else _normalize(option))==target:
                return "related"
    return None


def one_document_part(text,activities):
    """Writing one heading of a publication is a single deliverable."""
    if set(activities)!={"writing","ideas"}:
        return False
    if re.search(r"[,;。.!?\n].*\b(?:write|draft|give|suggest|name|create|brainstorm)\b|\b(?:and|also|plus|or)\b",text):
        return False
    documents=list(_documents(text,declaration=False))
    outputs=list(_outputs(text))
    if len(documents)!=1 or len(outputs)!=1 or outputs[0][0]!="title":
        return False
    first=outputs[0]
    return bool(re.fullmatch(r"\s+for\s+[^,.;?!]+",text[first[2]:documents[0].end]))


def compound(subject):
    """A narrow exception cannot be shared between named beneficiaries."""
    return bool(re.search(r"、|以及|[&+]|\b(?:and|or|plus)\b",subject)
                or any(_ORGANIZATION.search(subject[:m.start()]) for m in re.finditer(r"[与和及]",subject)))


def match_basis(rule,text,activities,patterns):
    operation=rule["operation"]
    if operation not in activities:
        return None
    restrictive=rule.get("effect") in {"independent","conflict"}
    if not restrictive and len(activities)>1 and not (operation=="writing" and one_document_part(text,activities)):
        return None
    result=None
    for sentence in re.split(r"[。.!?;\n]",text):
        for binding in bindings(sentence,operation,patterns[operation]):
            if not restrictive and rule.get("entity") and compound(binding.subject):
                return None
            basis=_match_one(rule,sentence,binding,restrictive)
            if restrictive and basis=="exact":
                return basis
            if not restrictive and basis is None:
                # The host has one memory window for the whole turn.
                # A second task outside the exception keeps that window shut.
                return None
            result=basis or result
    return result


def matches(rule,text,activities,patterns):
    return bool(match_basis(rule,text,activities,patterns))
