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


def recover(query,history,ranked,limit,*,exclude=None):
    """Require both typed endpoints in this pull and one intact, superseded choice."""
    if limit<4:
        return ranked
    users={_key(r):r for r in ranked if r.get("speaker")=="user" and r["source_id"]!=exclude
           and r["status"] in {"active","archive"} and r["kind"]!="needs_confirmation"
           and r.get("attribution") in {"user_stated","archived_user_turn"}}
    heads={}
    for row in history:
        if row["id"] not in heads or row["version"]>heads[row["id"]]["version"]:
            heads[row["id"]]=row
    choices=[]
    words=tokens(query)
    for old in history:
        if (old.get("action")!="adopt" or old.get("attribution")!="adopted_assistant"
                or old["status"]!="superseded" or old["source_id"]==exclude
                or old["speaker"]!="assistant" or old["text"]!=old.get("source_quote")):
            continue
        head=heads[old["id"]]
        accept=users.get(_key(old.get("change_evidence")))
        change=users.get(_key(head.get("change_evidence")))
        if (not accept or not change or accept is change or head["version"]!=old["version"]+1
                or head["action"] not in {"natural_withdraw","supersede"}
                or head["status"] not in {"retracted","superseded"}
                or change["kind"] not in {"decision_change","decision"}
                or not any(ref["id"]==head["id"] and ref["version"]==head["version"]
                           and _key(ref)==_key(head) for ref in change.get("predecessor_evidence",()))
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
    ordered=[*current,evidence,accept,change]
    if context and len(ordered)<limit:
        ordered.append(context)
    # Give original user observations from the visit recording the change
    # a chance before weaker matches on a shared place or topic title.
    visits={accept["source_id"],change["source_id"]}
    rest=[r for r in ranked if r not in ordered and _key(r)!=_key(old)]
    rest.sort(key=lambda r:(r["source_id"] not in visits,r["source_id"]!=change["source_id"]))
    return (ordered+rest)[:limit]
