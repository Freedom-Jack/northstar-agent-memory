"""Explicit origin questions. Preserve proposals and responses as separate evidence."""
from collections import defaultdict
import re

from .trace_links import _phrase, _terms


_WHO=re.compile(r"谁(?:先|最早|首先)?(?:提(?:议|出|的)|说的|建议)|who (?:first )?(?:proposed|suggested|said)",re.I)
_RESPONSE=re.compile(r"采纳|采用|就按|照.{1,8}(?:办|做)|保留|接受|同意|不选|不做|先别|不加|拒绝|"
                     r"\b(?:accept|adopt|use|keep|reject|skip|leave out|go with)\b",re.I)


def linked(query,rows,archive,limit,exclude=None):
    """Require a named subject at both ends and a response to an adjacent proposal.

    Work solely on authorized, current material. Require an independent shared
    detail between suggestion, reply and later work. Don't label that adoption.
    """
    if not _WHO.search(query):
        return None
    terms=_terms(query)
    if not terms:
        return None
    def current(r):
        return r["source_id"]!=exclude and r["status"] in {"archive","active"}
    by_source=defaultdict(dict)
    for r in [*rows,*archive]:
        if current(r) and r.get("attribution") in {"archived_user_turn","user_stated","user_corrected","not_adopted"}:
            by_source[r["source_id"]][r["message_id"]]=r
    # The same name has to identify an earlier question and a later outcome.
    # A single partial hit, or two different strong names, stays in ordinary search.
    named=defaultdict(list)
    for source,items in by_source.items():
        for r in items.values():
            if r["attribution"]=="not_adopted":
                continue
            phrase=_phrase(terms & _terms(r["text"]),r["text"])
            if len(phrase)>=3 and phrase.casefold() in query.casefold():
                named[phrase.casefold()].append(r)
    names=[matches for matches in named.values() if len(matches)>1]
    if len(names)!=1:
        return None
    def when(r):
        return r.get("occurred_at") or r["recorded_at"]
    candidates=sorted(names[0],key=when)
    latest=candidates[-1]
    for anchor in reversed(candidates[:-1]):
        sequence=sorted(by_source[anchor["source_id"]].values(),key=when)
        i=sequence.index(anchor)
        if i+2>=len(sequence):
            continue
        proposal,response=sequence[i+1:i+3]
        if (proposal["attribution"]!="not_adopted" or response["attribution"]!="archived_user_turn"
                or not _RESPONSE.search(response["text"])
                or not when(anchor)<when(proposal)<when(response)<when(latest)):
            continue
        common=_terms(proposal["text"]) & _terms(response["text"]) & _terms(latest["text"])
        if not common:
            continue
        return [dict(r,use="evidence_only",origin_check=label)
                for r,label in ((latest,"后来记录"),(proposal,"助手提议，采纳范围待查"),
                                (response,"本人对提议的回应"),(anchor,"当时的问题"))][:limit]
    return None
