"""A prior choice on explicit historical pulls, from already authorized editions.

A passage, its acceptance and its later disposition have distinct authors
and roles. Never build a transition from text similarity or adjacency.
"""
import re

from .retrieval import tokens


_WHY=re.compile(r"为什么|为何|原因|理由|怎么选|\b(?:why|reason|rationale)\b",re.I)
_RELATED=re.compile(
    r"因为|为了|便于|有助于|方便|这样(?:可以|能|就)|(?:时|后|下)(?:也|还)?(?:可以|能|便于)|"
    r"\b(?:because|so that|this (?:allows|lets|helps|can|means)|in order to)\b",re.I)
_OTHER=re.compile(
    r"建议|推荐|提议|另[一外]|还可以|改用|不|没|据说|表示|假如|如果|除非|举例|[「『“”」』\x22\x60<>?？]|"
    r"\b(?:suggest|recommend|propose|instead|another|unless|if|example|said|not|never|don't)\b",re.I)


def _key(row):
    return (row["source_id"],row["message_id"]) if row else None


def links_change(old,head,change):
    """Both directions must name the exact, visible, next edition of this choice."""
    return (old.get("action")=="adopt" and old.get("attribution")=="adopted_assistant"
            and old.get("status")=="superseded" and old["speaker"]=="assistant"
            and old["text"]==old.get("source_quote") and old.get("change_evidence") is not None
            and old["scope"]==head["scope"]==change["scope"] and old["id"]==head["id"]
            and _key(old)==_key(head) and head["version"]==old["version"]+1
            and head["action"] in {"natural_withdraw","supersede"}
            and head["status"] in {"retracted","superseded"}
            and change["kind"] in {"decision_change","decision"}
            and change["speaker"]=="user" and change["status"]=="active"
            and change["attribution"]=="user_stated" and change["text"]==change.get("source_quote")
            and _key(change)==_key(head.get("change_evidence"))!=_key(old["change_evidence"])
            and any(ref["id"]==head["id"] and ref["version"]==head["version"]
                    and _key(ref)==_key(head) for ref in change.get("predecessor_evidence",())))


def _context(query,old,rows):
    """Quote at most one following sentence. Never infer that the owner accepted it."""
    if not _WHY.search(query):
        return None
    parents=[r for r in rows if r["kind"]=="assistant" and r["status"]=="active"
             and r["attribution"]=="not_adopted" and r["version"]==1 and r["start"]==0]
    if len(parents)!=1:
        return None
    parent=parents[0]
    text=parent["text"]
    start=old["end"]
    if (text!=parent.get("source_quote") or parent["end"]!=len(text)
            or text[old["start"]:start]!=old["text"]):
        return None
    part=re.match(r"[ \t]*([^。！？!?；;\n.]{1,160}[。！!；;.])",text[start:])
    if not part or not _RELATED.search(part[1]) or _OTHER.search(part[1]):
        return None
    left,right=start+part.start(1),start+part.end(1)
    if any(r["id"]!=parent["id"] and r["start"]<right and r["end"]>left for r in rows):
        return None
    return dict(id=f"context:{old['id']}:{left}:{right}",version=1,scope=old["scope"],
                message_id=old["message_id"],source_id=old["source_id"],topic=old["topic"],
                start=left,end=right,kind="source_passage",speaker="assistant",status="archive",
                attribution="assistant_context",use="evidence_only",action="read_source",
                text=part[1],source_quote=part[1],evidence_type="adjacent_context",basis="message",
                occurred_at=old["occurred_at"],recorded_at=old["recorded_at"])


def explain(query,words,visible,archive,ranked,limit,*,exclude=None):
    """A confirmation such as 'the second one' has no lexical subject.

    Follow the stored acceptance edge, never the order in the search results.
    An adjacent explanation stays an assistant quotation, even if it explains
    the chosen suggestion perfectly. No new source is read for this join.
    """
    if limit<2 or len(words)<2:
        return ranked
    choices=[]
    for row in visible:
        if (row["source_id"]==exclude or row.get("action")!="adopt" or row["status"]!="active"
                or row.get("attribution")!="adopted_assistant" or row["speaker"]!="assistant"
                or row["text"]!=row.get("source_quote") or not row.get("change_evidence")):
            continue
        overlap=len(words & tokens(row["text"]))
        if overlap>=2 and overlap*3>=len(words)*2:
            choices.append((overlap,row))
    if not choices:
        return ranked
    best=max(n for n,_ in choices)
    winners=[r for n,r in choices if n==best]
    if len(winners)!=1:
        return ranked
    choice=winners[0]
    if _WHY.search(query) and any(r["kind"]=="decision" and r["status"]=="active"
            and len(words & tokens(r["text"]))>best for r in ranked):
        return ranked
    key=_key(choice["change_evidence"])
    if key[0]!=choice["source_id"]:
        return ranked
    replies=[r for r in [*archive,*visible] if _key(r)==key and r["speaker"]=="user"
             and r["scope"]==choice["scope"] and r.get("version")==1
             and r["text"]==r.get("source_quote") and r["kind"]!="needs_confirmation"
             and r["attribution"] in {"archived_user_turn","user_stated"}]
    if not replies:
        return ranked
    ordered=[dict(choice,choice_part="proposal"),dict(replies[0],choice_part="confirmation")]
    nearby=_context(query,choice,[r for r in visible if _key(r)==_key(choice)])
    if nearby:
        ordered.append(dict(nearby,choice_part="context"))
    rest=[r for r in ranked if _key(r) not in {key,_key(choice)}]
    return (ordered+rest)[:limit]


def recover(query,history,ranked,limit,*,exclude=None,endpoints=(),subject=None):
    """Both typed endpoints must be visible and the superseded choice unambiguous."""
    if limit<4:
        return ranked
    users={_key(r):r for r in [*endpoints,*ranked] if r.get("speaker")=="user" and r["source_id"]!=exclude
           and r["status"] in {"active","archive"} and r["kind"]!="needs_confirmation"
           and r.get("attribution") in {"user_stated","archived_user_turn"}}
    heads={}
    for row in history:
        if row["id"] not in heads or row["version"]>heads[row["id"]]["version"]:
            heads[row["id"]]=row
    choices=[]
    words=subject or tokens(query)
    for old in history:
        if (old.get("action")!="adopt" or old.get("attribution")!="adopted_assistant"
                or old["status"]!="superseded" or old["source_id"]==exclude
                or old["speaker"]!="assistant" or old["text"]!=old.get("source_quote")):
            continue
        head=heads[old["id"]]
        if subject and len(words & tokens(old["text"]))*3<len(words)*2:
            continue
        accept=users.get(_key(old.get("change_evidence")))
        change=users.get(_key(head.get("change_evidence")))
        if (not accept or not change or not links_change(old,head,change)
                or len(words & tokens(old["text"]) & tokens(change["text"]))<2):
            continue
        choices.append((old,accept,change,head))
    if len(choices)!=1:
        return ranked
    old,accept,change,head=choices[0]
    evidence=dict(old,disposition=head["change_evidence"],disposition_status=head["status"])
    context=_context(query,old,[r for r in history if _key(r)==_key(old)])
    current=[r for r in ranked if r["kind"]=="decision" and r.get("validity")=="current"
             and r["source_id"]==change["source_id"] and r is not change
             and len(words & tokens(r["text"]) & tokens(old["text"]))>=2]
    if len(current)>1:
        return ranked
    ordered=[*current,dict(evidence,choice_part="proposal"),dict(accept,choice_part="confirmation"),
             dict(change,choice_part="disposition")]
    if context and len(ordered)<limit:
        ordered.append(dict(context,choice_part="context"))
    # Give original user observations from the visit recording the change
    # a chance before weaker matches on a shared place or topic title.
    visits={accept["source_id"],change["source_id"]}
    used={_key(old),_key(accept),_key(change)}
    rest=[r for r in ranked if r not in ordered and _key(r) not in used]
    rest.sort(key=lambda r:(r["source_id"] not in visits,r["source_id"]!=change["source_id"]))
    return (ordered+rest)[:limit]
