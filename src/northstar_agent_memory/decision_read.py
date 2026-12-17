"""Validity is supplied by the journal. Retrieval may change order, never authority."""
from __future__ import annotations

from collections import Counter
from pathlib import Path
import re

from .retrieval import tokens

CHOICES = frozenset({"decision", "conclusion", "needs_confirmation", "decision_change"})

# Reading aids only. Locate explicit language in one visible edition.
# Never infer a causal link from proximity or import a superseded reason.
_CUE = re.compile(
    r"(?P<reason>因为|由于|理由是|原因是|为了|以便|\b(?:because|in order to|so that)\b)"
    r"|(?P<condition>仅在|只有在|只在|除非|限于|\b(?:only if|only when|unless|provided that)\b)",re.I)
_UNCLEAR = re.compile(r"[?？“”「」『』\"‘’]|或许|也许|可能是|不是因为|并非|不只是|不限于|据说|"
                      r"\b(?:maybe|perhaps|possibly|not|never|isn't|wasn't|reportedly)\b",re.I)


def reading_cues(row):
    """Unicode code point offsets in the returned text, not the source message."""
    if (row.get("kind") not in {"decision","conclusion"} or row.get("truncated")
            or row.get("status") not in {"active","superseded"}
            or row.get("attribution") not in {"user_stated","user_corrected","adopted_assistant"}):
        return []
    text=row["text"]
    if _UNCLEAR.search(text):
        return []
    cues=[]
    for clause in re.finditer(r"[^。！？!?;；\n.]+",text):
        markers=list(_CUE.finditer(clause[0]))
        for index,m in enumerate(markers):
            end=markers[index+1].start() if index+1<len(markers) else len(clause[0])
            part=clause[0][m.start():end].rstrip(" ,，.")
            if len(part)>len(m[0])+1 and len(part)<=160:
                start=clause.start()+m.start()
                cues.append(dict(kind=m.lastgroup,start=start,end=start+len(part)))
                if len(cues)==3:
                    return cues
    return cues

_CONTEXT = re.compile(r"\b(?:current|now|today|decide\w*|choice|arrangement|switch\w*|changed?|withdraw\w*)\b|"
                      r"决定|目前|现在|何时改|为什么改|怎么改|怎么定|怎么选|换了|照旧|撤回|之前|上次|改主意",re.I)
_KEEP = re.compile(r"[^。；，,;]*(?:照旧|维持原状|保持不变|不变|as before|unchanged)[^。；，,;]*",re.I)
_GENERIC = tokens("现在 目前 今天 之前 方案 决定 我们 为什么 怎么办 改了 变了 current now today decide choice")


def pending(root, scopes, bound, reader, as_of=None):
    """Do not present old choices during an upgrade, paused change or authority transition.

    Only inspect pending metadata for the project. When maintenance is running, a just
    captured ordinary prompt must not itself make continuity unavailable. Inspect at
    most a small batch of already readable, typed, as-yet unprocessed messages.
    """
    from . import policy
    from .maintenance.store import database, review_pending, placeholders
    from .maintenance.extract import explicit_kind
    from .core.reader import normalize_time
    from .core.ids import utc_now
    if as_of and normalize_time(as_of)<utc_now():
        return False
    if not scopes or not (Path(root)/"notebook.db").is_file():
        return False
    with database(root) as db:
        for scope in scopes:
            sources = policy.allowed_sources(root,scope)
            readable = policy.allowed_sources(root,scope,reader,bound=bound)
            if readable==[]:
                continue
            if review_pending(root,scope=scope,source_ids=sources,conn=db):
                return True
            # Avoid disabling unrelated tasks when only a new question is queued.
            if not db.execute("""SELECT 1 FROM unit u JOIN passage p USING(uid) JOIN revision r USING(id)
                    WHERE u.scope=? AND r.kind IN ('decision','conclusion','decision_change') LIMIT 1""",
                    (scope,)).fetchone():
                continue
            query = """ FROM hist.message m JOIN hist.source s ON m.source_id=s.id AND s.tenant_id=m.tenant_id
                LEFT JOIN unit u ON u.uid='m:'||m.id
                WHERE m.tenant_id='local' AND s.scope=? AND s.kind!='northstar_output'
                AND m.speaker='user' AND m.origin='typed' AND m.fidelity IN ('verbatim','reconciled')
                AND (u.state IS NULL OR u.state!='done')"""
            if readable is not None:
                query += f" AND s.id IN ({placeholders(readable)})"
            params = [scope,*(readable or [])]
            if not policy.enabled(root,scope,"update"):
                if db.execute("SELECT 1"+query+" LIMIT 1",params).fetchone():
                    return True
                continue
            for i,(text,) in enumerate(db.execute("SELECT m.text"+query+" LIMIT 33",params)):
                if i==32 or any(explicit_kind(s.strip()) in CHOICES for s in re.split(r"(?<=[。！？.!?])\s*|\n",text) if s.strip()):
                    return True
    return False


def _subject(row):
    # A preserved exception is not the target of the change.
    text = row["text"]
    if row.get("predecessor_evidence"):
        text = _KEEP.sub(" ",text)
    return tokens(text)-_GENERIC


def _conditions(query, text):
    from .maintenance.decisions import _CONDITIONS, _days
    score = 0
    requested, present = _days(query), _days(text)
    if present:
        score += (2 if requested & present else -2) if requested else -1
    for variants in _CONDITIONS:
        asked = {term for term in variants if re.search(term,query,re.I)}
        if not asked:
            continue
        found = {term for term in variants if re.search(term,text,re.I)}
        if found:
            score += 1 if asked & found else -1
    return score


def evidence(row, as_of=None):
    """Never put an archive hit, uncertainty or withdrawal on the same footing as a choice."""
    if as_of or row.get("as_of"):
        from .core.reader import normalize_time
        return {**row,"as_of":normalize_time(as_of or row["as_of"]),
                "validity":"historical","use":"evidence_only"}
    if row.get("status") not in ("active","archive"):
        validity = "historical"
    elif row["kind"] == "needs_confirmation":
        validity = "pending"
    elif row["kind"] == "decision_change":
        from .maintenance.decisions import classify
        event = classify(row["text"])
        validity = {"withdraw":"withdrawal","reinstate":"reinstatement"}.get(
            event.action if event else None,"change")
    elif row.get("status")=="archive" or row.get("attribution") in {
            "not_adopted","system_inference","quoted_material","archived_paste"}:
        validity = "unconfirmed"
    elif row["kind"] in {"decision","conclusion"}:
        validity = "current"
    else:
        return row
    return {**row,"validity":validity,"use":"evidence_only"}


def linked_editions(items,rows):
    """Describe only editions this search can already verify.

    The browser can compare these with the open map. A missing edition, an
    unconfirmed source or a newer head keeps the full overview fallback.
    Do not fetch other records here or use client-supplied identifiers.
    """
    owners={"user_stated","user_corrected","adopted_assistant"}
    refs=set()
    for item in items:
        if item.get("attribution") not in owners:
            continue
        if (item["kind"] not in {"decision","decision_change","needs_confirmation"}
                and item["attribution"]!="adopted_assistant" and not item.get("predecessor_evidence")):
            continue
        for ref in (item,*item.get("predecessor_evidence",()),*item.get("exception_evidence",())):
            refs.add(tuple(ref.get(k) for k in ("id","version","source_id","message_id")))
    if not refs or len(refs)>48:
        return []
    heads={key[0]:0 for key in refs}
    selected=[]
    for row in rows:
        if row["id"] not in heads:
            continue
        heads[row["id"]]=max(heads[row["id"]],row["version"])
        key=(row["id"],row["version"],row["source_id"],row["message_id"])
        if key in refs and row.get("attribution") in owners:
            selected.append(row)
    if len(selected)!=len(refs):
        return []
    fields=("id","version","source_id","message_id","status","kind","validity","attribution","text")
    return [dict({k:r[k] for k in fields if k in r},latest=heads[r["id"]]) for r in selected]


def ordered(query, ranked):
    """Rerank only already retrieved hits. A topic title is not evidence for a condition."""
    if not ranked or not _CONTEXT.search(query):
        return ranked
    terms = tokens(query)-_GENERIC
    choices = [row for row in ranked if row["kind"] in CHOICES
               and row.get("attribution") in {"user_stated","user_corrected","adopted_assistant"}]
    if not choices:
        return ranked
    counts = Counter(w for row in choices for w in _subject(row))
    def relevance(row):
        common = terms & _subject(row)
        text = _KEEP.sub(" ",row["text"]) if row.get("predecessor_evidence") else row["text"]
        return (bool(common),_conditions(query,text),sum(1/counts[w] for w in sorted(common)),
                bool(row.get("predecessor_evidence")))
    best = max(choices,key=relevance)
    if not relevance(best)[0]:
        return ranked
    return [best]+[r for r in ranked if r is not best]


def direct_comparison(query, rows):
    """If a decision has a known change, offer its references instead of inferring an analogy."""
    if not _CONTEXT.search(query):
        return []
    terms = tokens(query)-_GENERIC
    candidates = [r for r in rows if r["kind"] in CHOICES and r.get("predecessor_evidence")
                  and r.get("status")=="active" and r.get("attribution") in {"user_stated","user_corrected"}
                  and terms & _subject(r) and _conditions(query,_KEEP.sub(" ",r["text"]))>=0]
    if not candidates:
        return []
    return ordered(query,candidates)[:2]
