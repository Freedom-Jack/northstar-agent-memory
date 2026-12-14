"""Conservative ownership of evidence within a pre-authorized set of spans.

Titles are navigation clues only. A weak association never expands the set of
terms that can attach other records. All decisions are recomputed from the
caller's current ordered documents, including manual overrides.
"""
from __future__ import annotations

from collections import Counter, defaultdict
import re

from . import intents, trace_identity


_SEPARATE = re.compile(
    r"另一件事|另(?:一个|一项|一份|一组)(?:项目|工作|任务|问题|实验)|不相干|无关|顺便问|换个话题|"
    r"\b(?:separate (?:task|project|question|show|event|test|trial)|another project|unrelated|switch topics?)\b",re.I)
_GENERIC = re.compile(
    r"我们?|现在|当初|一开始|刚开始|最初|原始|原来|起初|之前|过去|未来|早先|如何|初衷|目的|目标|工作|"
    r"构想|想法|希望|预期|要求|设想|愿望|方案|符合|对得上|实现|偏离|验证|结果|更正|记录|原话|"
    r"现在做|做出来|东西|有没有|到底|能否|是否|两个|几条|分开|看看|对照|帮忙|问题|提议|建议|测试|"
    r"实际|已经|数据|一次|这次|本次|那次|试过|试了|旁观|通过|失败|成功|实测|已经|有人|一人|同伴|"
    r"需要|不靠|求助|能够|可以|不用|不看|还得|还要|同时|独立|自己|独自|自行|第一次|头一回|提醒|师傅|"
    r"观众|来宾|来访者|参观者|初次|访客|新来的|别人|其他人|大家|在[一-龥]{2,5}时(?=自[己行]|独[自立])|"
    r"\b(?:from|really|same|could|able|should|does|would|have|has|their|users?|team|participants?|"
    r"visitors?|trials?|volunteers?|beginners?|people|first|newcomers?|learners?|results?|two|four|five|six|seven|"
    r"eight|nine|ten|what|how|where|that|it|intent|aim|achieve|achieved|goals?|meets?|originally|purpose|"
    r"are|still|building|original|wanted|versions?|latest|current|saw|actually|observed|thought|goal|aim|"
    r"initial|fit|idea|vision|intended|plans?|intention|align(?:ed)?|corrected|correction|now|made|built)\b",re.I)
_CONNECT = re.compile(
    r"^(?:还|也|因为|由于|所[以]|而|但|于是|下次|这次|[这那]个|原来|改用|另有|此外|其中|其余|"
    r"后来|刚才|之前|上次|更正|回看|复核|复查|先|另[零一二两三四五六七八九十\d])|"
    r"^(?:and|but|because|so|also|then|of those|the other|another|this|next|correction|actually|on review)\b",re.I)
_CONTEXT = frozenset({"reason","gap","plan","approach","implementation"})
_RESULT = frozenset({"observation","correction","revision","withdrawal"})
_INTRO = re.compile(r"^([^，,。.!！？?：:]{2,18})[，,：:]\s*(?:我|希望|要让|目标|最初|i |we |our |my )",re.I)
_SHIFT = re.compile(r"(?:隔壁|旁边|对面|附近)的([^，。]{2,15})是另一件事")


def _terms(text):
    """Discard repeated measuring conditions, names of audiences and mere counts."""
    text=re.sub(r"(?<=[一-龥])了(?=[一-龥])","",text)
    return {w for w in intents._features(_GENERIC.sub(" ",text))
            if not w.isdigit() and len(w)>1}


def _phrase(terms,text):
    return intents._phrase(terms,text) if terms else ""


def _owner(row):
    return row.get("actor") in ("user","adopted","artifact") and row.get("role") not in {"other","question"}


def _competing_name(subject,words,text):
    """Only some characters of an explicit work name reappear in another name."""
    if not subject or subject.casefold() in text.casefold():
        return False
    fragment=_phrase(words,text)
    if not fragment:
        return False
    # A location qualifier may disappear, leaving a still distinctive suffix.
    return not (len(fragment)>=3 and subject.endswith(fragment))


def _query_subject(query,matched):
    # Require two consecutive content words for an English name. A single
    # family name shared by two objects is not a sufficient identifier.
    for pair in re.finditer(r"(?=([a-z][\w-]+)\s+([a-z][\w-]+))",query,re.I):
        a,b=pair.groups()
        if {a.casefold(),b.casefold()}<=matched:
            return f"{a} {b}"
    phrase=_phrase(matched,query)
    if len(phrase)>=3 and re.fullmatch("[一-龥]+",phrase):
        return phrase
    return None


def _different_subject(query,name):
    """A shared prefix is not consent to substitute one named work for another."""
    if not name or trace_identity.contains(query,name):
        return False
    parts=_GENERIC.sub(" ",query).casefold()
    name=name.casefold()
    if name.isascii():
        first,*tail=name.split()
        if len(first)<3 or not tail:
            return False
        return bool(re.search(r"\b"+re.escape(first)+r"\s+\w{3,}",parts))
    if len(name)<3:
        return False
    for phrase in re.findall("[一-龥]{3,}",parts):
        if phrase.startswith(name[:2]) and not name.startswith(phrase):
            return True
    return False


def _adjacent(anchor,part):
    if part["role"] in {"goal","other","question"}:
        return False
    if anchor["role"] in _RESULT:
        return part["role"] in _RESULT or part["role"] in {"reason","gap"}
    if anchor["role"]=="note":
        return part["role"]=="revision" or (
            part["role"]=="observation" and re.match(r"^(?:有|其中|一共).{0,3}[人名位]",anchor["text"]))
    if anchor["role"] in _CONTEXT:
        return part["role"] in _CONTEXT or (
            part["role"] in _RESULT and (part.get("continuation") or _CONNECT.search(part["text"])))
    return anchor["role"]=="goal" and part["role"] in _CONTEXT


def link(query,cards,goals,*,selected=None,include=(),exclude=(),decisions=None):
    """Choose an objective, then return evidence IDs and human-readable reasons.

    Only an explicit choice, a single matching goal, or a unique content match
    selects a goal. Explicit exclusions have priority over temporary inclusions.
    """
    include,exclude=set(include),set(exclude)
    decisions=decisions or {}
    by_id={c["id"]:c for c in cards}
    by_goal={g["id"]:g for g in goals if g["id"] in by_id}
    linked,pending={},{}
    result=dict(selected=None,choices=list(by_goal),linked=linked,pending=pending)
    if not by_goal:
        return result
    prior={}
    messages=defaultdict(list)
    owners={}
    terms={}
    nearest={}
    profiles={}
    separate=set()
    shifted=set()
    subjects={}
    initial={}
    recent={}
    for pos,c in enumerate(cards):
        cid=c["id"]
        sid=c["source_id"]
        key=sid,c["message_id"]
        terms[cid]=_terms(c["text"])
        messages[key].append(cid)
        if _SEPARATE.search(c["text"]):
            prior.pop(sid,None)
            shifted.add(key)
            if re.search(r"^(?:那是|这是|that|this)",c["text"],re.I):
                separate.update(messages[key])
        if cid in by_goal:
            shifted.discard(key)
            prior[sid]=cid
            recent[sid]=pos
            features=set(terms[cid])
            if heading:=_INTRO.search(c["text"]):
                subjects[cid]=heading[1]
            for n,earlier in enumerate(reversed(messages[key][-3:-1])):
                lead=by_id[earlier]
                if (lead["role"]!="note" or not _owner(lead) or n and
                        not re.fullmatch(r"[^，,]{2,12}[，,]",lead["text"])):
                    break
                if _SEPARATE.search(lead["text"]):
                    if shift:=_SHIFT.search(lead["text"]):
                        features.update(_terms(shift[1]))
                        subjects[cid]=shift[1]
                    break
                features.update(terms[earlier])
            profiles[cid]=features
            initial[cid]=pos
        elif key in shifted:
            separate.add(cid)
        if sid in prior:
            gid=prior[sid]
            owners[cid]=gid
            nearest[cid]=pos-recent[sid]
            if c["role"]=="goal" and c.get("continuation") and nearest[cid]<=4 and _owner(c):
                profiles[gid].update(terms[cid])
    labels=trace_identity.identities(cards,by_goal,exclude,decisions)
    for gid,(name,_) in labels.items():
        profiles[gid].update(_terms(name))
        subjects[gid]=name
    named=[gid for gid,name in subjects.items() if trace_identity.contains(query,name)]
    population=Counter(w for words in profiles.values() for w in words)
    query_terms=_terms(query)
    def rank(gid):
        common=profiles[gid] & query_terms
        return sum(1/population[t] for t in common),len(common-pop_shared)
    pop_shared={term for term,n in population.items() if n>1}
    order=sorted(by_goal,key=rank,reverse=True)
    result["choices"]=order
    if selected is not None and selected not in by_goal:
        return result
    explicit=selected is not None
    if not explicit:
        best=rank(order[0])
        if len(named)==1:
            selected=named[0]
        elif len(named)>1:
            return result
        elif len(order)==1 and (best[0] or not query_terms):
            selected=order[0]
        elif len(order)>1 and best[1] and not rank(order[1])[1]:
            selected=order[0]
        else:
            return result
        if not named and _different_subject(query,subjects.get(selected)):
            result.update(choices=[],conflict=True)
            return result
    result["selected"]=selected
    goal=by_goal[selected]
    target=profiles[selected]
    requested=_query_subject(query,target&query_terms)
    subject=subjects.get(selected) if selected in labels else requested or subjects.get(selected)
    name_row=labels.get(selected,(None,None))[1]
    shared_name=subject and sum(1 for label in subjects.values() if label.casefold()==subject.casefold())>1
    if name_row:
        result["name"]=subject
    if requested:
        # Accept a script bridge only if the question explicitly pairs an
        # alternate title and a name present in the chosen goal's own text.
        alias=re.search(r"《([^》]{2,32})》\s*"+re.escape(requested),query,re.I)
        if alias:
            target=target|_terms(alias[1])
    subject_terms=_terms(subject) if subject else set()
    competitors=population.keys()-target
    # A goal can name a broad object while the question names one operation
    # on it. Look for independent confirmation of the longer phrase in an
    # actual trial. A competing operation shares only the broader object.
    specific=set()
    seed=requested or _phrase(target&query_terms,query)
    if seed and not seed.isascii():
        for r in cards:
            if (r["role"]!="observation" or not _owner(r) or r.get("historical")
                    or r["id"] in exclude or decisions.get((goal.get("item_id"),r.get("item_id")))=="exclude"):
                continue
            longer=_phrase(terms[r["id"]]&query_terms,r["text"])
            if (longer.startswith(seed) and len(longer)>=len(seed)+2
                    and longer in query and longer in r["text"]):
                specific.add(longer)
        if specific and not subject:
            requested=subject=seed
            subject_terms=_terms(subject)
    # Preserve a longer object name that two independent first-hand
    # statements have in common. A short prefix alone may name a place
    # shared by two different tasks. Do not propagate speculative matches.
    supported=[_phrase(target & terms[r["id"]],r["text"]) for r in cards
               if r["source_id"]!=goal["source_id"] and _owner(r) and r["role"]=="observation"
               and r["id"] not in exclude and decisions.get((goal.get("item_id"),r.get("item_id")))!="exclude"]
    linked[selected]="你选择的起点。" if explicit else "目标原话。"
    goal_item=goal.get("item_id",selected)
    blocked=set()
    methods=set()
    direct=set()
    weak={}
    mismatched=set()
    stated=set()
    for pos,c in enumerate(cards):
        cid=c["id"]
        if cid==selected:
            continue
        manual=decisions.get((goal_item,c.get("item_id",cid)))
        if cid in exclude or manual=="exclude":
            blocked.add(cid)
            continue
        if cid==name_row:
            linked[cid]="本人在这段讨论中给这项工作取的名字。"
            continue
        if cid in include or manual=="accept":
            linked[cid]="你选来核对的记录。" if cid in include else "你确认过属于这件工作。"
            if _owner(c):
                direct.add(cid)
            continue
        if cid in by_goal or cid in separate:
            blocked.add(cid)
            continue
        local=owners.get(cid)==selected
        rival=cid in owners and not local
        common=terms[cid]&target
        distinct=common-pop_shared
        other=terms[cid]&competitors
        shared=_phrase(common,c["text"])
        key=c["source_id"],c["message_id"]
        if shared_name and not local and not distinct and trace_identity.contains(c["text"],subject):
            weak[cid]="不止一项工作使用同一个名字，还需核对这条属于哪一项。"
            blocked.add(cid)
            mismatched.add(key)
            continue
        if key in mismatched and subject.casefold() not in c["text"].casefold():
            blocked.add(cid)
            continue
        if (c["role"]=="observation" and not local and common and common<=subject_terms
                and requested and re.search(re.escape(requested)+r"[一-龥]{2}",c["text"])
                and ((specific and not any(x in c["text"] for x in specific))
                     or re.search(r"^(?:隔壁|另一处|旁边|对面|另外一处)",c["text"]))):
            weak[cid]="与问题有共同对象，但这次试验可能是另一件事。"
            blocked.add(cid)
            mismatched.add(key)
            continue
        if (c["role"]=="observation" and not local and len(common)==1 and len(shared)==2
                and any(shared in phrase[:-1] and len(phrase)>3 for phrase in supported)
                and re.search(re.escape(shared)+r"[一-龥]",c["text"]) and not subject):
            weak[cid]="另一处实测和目标有更完整的共同描述，此处只出现部分名称。"
            blocked.add(cid)
            continue
        same_message=key in stated and bool(distinct-subject_terms) and not other
        if (c["role"]!="revision" and not same_message
                and _competing_name(subject,subject_terms&common,c["text"])):
            weak[cid]="只对上了名称的一部分，可能是另一件工作。"
            blocked.add(cid)
            if c["role"] in _RESULT or c["role"]=="implementation":
                mismatched.add(key)
            continue
        if other and not distinct:
            blocked.add(cid)
            continue
        if not _owner(c):
            if local or common:
                pending[cid]="同一段讨论或主题，须另核作者与采纳范围。"
            continue
        if rival and not distinct:
            blocked.add(cid)
            continue
        if name_row and not shared_name and trace_identity.contains(c["text"],subject) and not rival:
            linked[cid]=f"这条记录用了你在原会话中给出的名字「{subject}」。"
        elif c["role"]=="goal" and c.get("continuation") and (
            local and nearest[cid]<=4 or len(by_goal)==1 and 0<pos-initial[selected]<=4
        ):
            linked[cid]="紧接目标提出的另一项要求。"
        elif distinct and not other and not rival:
            linked[cid]=f"目标和这段原话都提到「{shared}」。"
        elif local and nearest[cid]<=4 and c["role"] in _CONTEXT and (
                c["message_id"]==goal["message_id"] or _CONNECT.search(c["text"]) or
                re.search(r"^(?:只采纳|先|不.{1,8}，先|i(?:'ll| will) keep)",c["text"],re.I)):
            linked[cid]="同一会话中紧接目标的说明。"
        elif local and nearest[cid]<=3 and c["role"] in _RESULT and (
                c.get("continuation") or _CONNECT.search(c["text"])):
            linked[cid]="同一会话内承接前文的记录。"
        elif common or local or (goal.get("source_title") and goal.get("source_title")==c.get("source_title")):
            weak[cid]="有相近线索，不能仅凭同名或同一会话归属。"
        if cid in linked:
            direct.add(cid)
            if subject and trace_identity.contains(c["text"],subject):
                stated.add(key)
    # Complete the two halves of a method in the same utterance before
    # collecting vocabulary. Never grow this vocabulary from another source.
    for ids in messages.values():
        for left,right in zip(ids,ids[1:]):
            c=by_id[right]
            if (left in direct and right not in blocked and _owner(c)
                    and c["role"]=="approach" and by_id[left]["role"] in {"approach","reason","note"}):
                linked.setdefault(right,"与前面的做法出自同一条发言。")
                direct.add(right)
    for cid in direct:
        c=by_id[cid]
        if c["role"] in {"approach","implementation"}:
            methods.update(terms[cid]-population.keys())
    active={}
    for ids in messages.values():
        first=by_id[ids[0]]
        sid=first["source_id"]
        if any(cid in blocked for cid in ids):
            active.pop(sid,None)
        elif sid in active and _owner(first):
            active.pop(sid)
            if first["role"]=="gap" or re.search(r"^(?:有.{1,3}[人位名]|其中|其余|另[外有]|但实际)",first["text"]):
                linked.setdefault(first["id"],"同一会话里紧随前一条记录的条件或补充。")
        if any(cid in direct and _owner(by_id[cid]) for cid in ids):
            active[sid]=True
        for cid in ids:
            if cid in blocked or cid in linked:
                continue
            c=by_id[cid]
            if _owner(c) and (method:=_phrase(methods&terms[cid],c["text"])):
                if c["role"] in _CONTEXT:
                    linked[cid]=f"与做法共同提到了「{method}」。"
                else:
                    weak[cid]=f"也提到「{method}」，需要核对是否在做同一件事。"
        anchors={i for i,cid in enumerate(ids) if cid in linked and _owner(by_id[cid])}
        for i,cid in enumerate(ids):
            if cid in linked or cid in blocked:
                continue
            c=by_id[cid]
            if not _owner(c):
                if anchors:
                    pending[cid]="同条消息中的其他说法，须另核作者。"
                continue
            if c["role"]=="note" and i-1 in anchors and i+1 in anchors:
                linked[cid]="出自同一条发言，位于两处相关原话之间。"
                continue
            if c["role"]=="note" and i-1 in anchors and by_id[ids[i-1]]["role"] in {
                    "approach","withdrawal","goal"} and re.search(
                    r"^(?:先别|不然|那一|这一|but no|instead)",c["text"],re.I):
                linked[cid]="紧接前一句说明选择或限制的原话。"
                continue
            if any(a in anchors and _adjacent(by_id[ids[a]],c) and
                   all(k not in blocked and _owner(by_id[k]) for k in ids[min(i,a)+1:max(i,a)])
                   for a in (i-2,i-1,i+1,i+2)):
                linked[cid]="与已关联的片段出自同一条发言，请对照前后文。"
    pending.update({k:v for k,v in weak.items() if k not in linked})
    return result
