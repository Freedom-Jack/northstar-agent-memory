"""Assemble a bounded, source-backed work brief only when the reader explicitly requests one."""
import re
from collections import Counter
from math import log

from .core.history import SQLiteHistoryStore
from .retrieval import tokens


_REQUEST = re.compile(r"\b(?:(?:work|project|task|agent|AI)\s+){0,3}(?:context (?:packet|brief)|handoff (?:packet|brief))\b|工作交接(?:材料|摘要|简报)|(?:工作|项目|任务)(?:的)?上下文包",re.I)
_CHOICE = re.compile(r"\b(?:i|we) (?:am |are |have )?(?:decided|chose|selected|replac(?:e|ed|ing)|switched|settled on)\b|(?:我|我们)(?:决定|选择|改用|采用|已将)",re.I)
_STATUS = re.compile(r"(?:^|[.!?。！？]\s*)(?:pause|resume|suspend|stop|restart)\b|\b(?:is|are|remain|remains|currently) (?:paused|blocked|suspended|on hold|waiting|complete)\b|暂停|恢复执行|已完成|仍在等待|目前受阻",re.I)
_UNCERTAIN = re.compile(r"\b(?:uncertain|unresolved|unanswered|insufficient evidence|do not know|not proven|hypothesis to test)\b|尚不确定|还不能确定|证据不足|尚待验证|未解决",re.I)
_GENERIC = set("current work project state status direction unresolved issues reason reasons short brief context packet evidence information prepare handoff task had could will would have still with that this draft recent please background should source selected ai agent concise assemble summarize create".split())
_USER = {"archived_user_turn","user_stated","user_corrected","adopted_assistant"}
_GOAL = re.compile(r"\b(?:my|our) (?:new |current )?(?:goal|objective|aim)\b|\b(?:i|we) (?:want|aim) to\b|(?:我|我们)(?:的)?(?:新|当前)?目标|我希望",re.I)
_LIMIT = re.compile(r"\b(?:must|cannot|constraint|requirement|open question|result)\b|必须|不能|约束|未决|测得",re.I)
_REASON = re.compile(r"^(?:because\b|the reason\b|this is because\b|we chose (?:it|this|that) because\b|因为|原因是|理由是)",re.I)
_PRIOR_REASON = re.compile(r"^(?:the (?:prior|earlier|old|previous|original)\b|(?:原先|之前|原有|原来))",re.I)
_CAUSAL = re.compile(r"\b(?:rationale|reason|because|failed|failure|unsupported)\b|失败|无效|原因|理由|依据",re.I)
_HOLD = re.compile(r"\b(?:paus(?:e|ed)|suspend(?:ed)?|on hold|blocked)\b|暂停|暂缓|受阻",re.I)
_FOLLOWUP = re.compile(r"\b(?:reconsider|reassess|revisit|review again|reevaluate)\b|重新(?:评估|检查|讨论)|复评|复查",re.I)
_SENTENCE = re.compile(r"[^\n]+?(?:[。！？!?]+|\.(?=\s|$)|(?=$|\n))",re.M)


def requested(query):
    return bool(_REQUEST.search(query))


def _words(text):
    def stem(w):
        if len(w)>6 and w.endswith("ing"):
            return w[:-3]
        if len(w)>5 and w.endswith("ed"):
            return w[:-2]
        return w[:-1] if len(w)>4 and w.endswith("s") else w
    return {stem(w) for w in tokens(text)-_GENERIC}


def _excerpt(group,facet,original):
    row = group["row"]
    body = row["text"]
    sentences = []
    for match in _SENTENCE.finditer(body):
        start = match.start()+len(match[0])-len(match[0].lstrip())
        end = match.start()+len(match[0].rstrip())
        if end>start:
            sentences.append((start,end))
    patterns = {"goal":(_GOAL,), "choice":(_CHOICE,), "status":(_STATUS,), "uncertainty":(_UNCERTAIN,_LIMIT),
                "review_condition":(_FOLLOWUP,)}
    types = {"goal":{"goal"}, "choice":{"decision","correction"}, "status":{"retirement","status_change"},
             "uncertainty":{"question","result","constraint","hypothesis"},"review_condition":set()}
    support = [r["text"].strip() for r in group["support"] if r["kind"] in types[facet]]
    best = None
    for index,(start,end) in enumerate(sentences):
        text = body[start:end]
        if end-start>650:
            continue
        pattern_hit = any(p.search(text) for p in patterns[facet])
        if facet=="uncertainty" and text.endswith(("?","？")):
            pattern_hit = True
        label_hit = any(note.startswith(text) for note in support)
        if pattern_hit or label_hit:
            score = (pattern_hit,label_hit)
            if best is None or score>best[0]:
                best = score,index
    if best is None:
        return None
    index = best[1]
    start,end = sentences[index]
    if index+1<len(sentences):
        next_start,next_end = sentences[index+1]
        following = body[next_start:next_end]
        explains_prior = (facet=="choice" and _PRIOR_REASON.search(following) and _CAUSAL.search(following)
                          and _words(body[start:end]) & _words(following))
        if next_end-start<=650 and (_REASON.search(following) or explains_prior):
            end = next_end
    text = body[start:end]
    # Return only the selected excerpt and its identifying metadata. A whole source, topic, previous
    # wording or model-generated rationale may contain a second unrelated private subject.
    item = {k:row[k] for k in ("id","scope","source_id","message_id","speaker","attribution","kind","status",
                               "occurred_at","recorded_at","version","action","validity","use",
                               "predecessor_evidence") if k in row}
    item.update(text=text,excerpt=True,facet=facet)
    if row["attribution"]=="user_corrected":
        item.update(span_basis="user_revision",revision_start=start,revision_end=end)
        return item
    offset = (row.get("start") or 0)+start
    if original[offset:offset+len(text)]!=text:
        offset = original.find(text)
        if offset<0 or original.find(text,offset+1)>=0:
            return None
    return {**item,"source_quote":text,"start":offset,"end":offset+len(text),"span_basis":"source_message"}


def packet(root,query,rows,archive,limit):
    # Group only evidence already authorized at the current read's scope and recording cutoff. A
    # suppressed raw turn does not appear here, and user-corrected text cannot be widened back to it.
    messages = {}
    for row in [*rows,*archive]:
        if (row.get("attribution") not in _USER or
                row["kind"] in {"needs_confirmation","decision_change","hypothesis"}):
            continue
        ref = (row["scope"],row["message_id"])
        group = messages.setdefault(ref,{"row":row,"kinds":set(),"support":[]})
        group["kinds"].add(row["kind"])
        group["support"].append(row)
        if row["kind"]=="source_passage" or row["attribution"]=="user_corrected":
            group["row"] = row
    candidates = list(messages.values())
    for c in candidates:
        c["words"] = _words(c["row"]["text"])
    freq = Counter(word for c in candidates for word in c["words"])
    selected = []
    anchors = _words(query)

    def overlap(words):
        return sum(log((len(candidates)+1)/(freq[w]+0.5)) for w in words & anchors)

    def choose(facet,predicate,need_overlap=False,latest=False):
        relevant = [c for c in candidates if c not in selected and predicate(c)]
        if need_overlap:
            relevant = [c for c in relevant if overlap(c["words"])>0]
        if not relevant or len(selected)>=min(limit,5):
            return
        def priority(c):
            when = c["row"].get("occurred_at") or ""
            relevance = overlap(c["words"])
            return (when,relevance) if latest else (relevance,when)
        best = max(relevant,key=priority)
        best["facet"] = facet
        selected.append(best)
        anchors.update(best["words"])

    choose("goal",lambda c:"goal" in c["kinds"],need_overlap=bool(anchors))
    choose("choice",lambda c:bool(c["kinds"] & {"decision","correction"}) or _CHOICE.search(c["row"]["text"]),
           need_overlap=bool(anchors),latest=True)
    choose("status",lambda c:bool(c["kinds"] & {"status_change","retirement"}) or _STATUS.search(c["row"]["text"]),
           need_overlap=bool(anchors),latest=True)
    # A later acknowledgement of a hold can omit the initiating reason and scheduled review.
    # Bind the earlier support by overlapping subject and status; never widen its source scope.
    status=next((c for c in selected if c["facet"]=="status"),None)
    basis=None
    if status and _HOLD.search(status["row"]["text"]):
        subject=status["words"]-{"pause","paused","blocked","hold","suspended","remain"}
        prior=[c for c in candidates if c is not status and c["row"]["scope"]==status["row"]["scope"]
               and (c["row"].get("occurred_at") or "")<=(status["row"].get("occurred_at") or "")
               and subject & c["words"] and _HOLD.search(c["row"]["text"]) and _CAUSAL.search(c["row"]["text"])]
        if prior:
            basis=max(prior,key=lambda c:c["row"].get("occurred_at") or "")
            if basis not in selected and len(selected)<limit:
                basis["facet"]="status"
                selected.append(basis)
    choose("uncertainty",lambda c:bool(c["kinds"] & {"constraint","question","result"}) or _UNCERTAIN.search(c["row"]["text"]),
           need_overlap=bool(anchors))
    result = []
    with SQLiteHistoryStore(root) as store:
        for candidate in selected:
            row = candidate["row"]
            raw = store.conn.execute("""SELECT m.text FROM message m JOIN source s ON s.id=m.source_id
                AND s.tenant_id=m.tenant_id WHERE m.tenant_id='local' AND s.scope=? AND s.id=? AND m.id=?""",
                (row["scope"],row["source_id"],row["message_id"])).fetchone()
            if raw and (excerpt:=_excerpt(candidate,candidate["facet"],raw[0])) is not None:
                result.append(excerpt)
                if candidate is basis or candidate is status:
                    condition=_excerpt(candidate,"review_condition",raw[0])
                    if condition and len(result)<limit and condition["text"]!=excerpt["text"]:
                        result.append(condition)
    return result[:limit]
