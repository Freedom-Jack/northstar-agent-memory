"""Find primary evidence for an explicitly disputed prior draft. All input rows are pre-authorized."""
import re

from .retrieval import rank, tokens


_ARTIFACT = re.compile(r"\b(?:draft|summary|recap|write[- ]?up)\b|草稿|摘要|总结稿",re.I)
_REVIEW = re.compile(r"misrepresent|misstat|inaccurat|incorrect|mistake|wrong|revise|what should replace|fact[- ]?check|纠错|有误|哪些错|不准确|失实|曲解|核对",re.I)
_CORRECTION = re.compile(r"misrepresent|(?:that|this) (?:is|was) (?:wrong|incorrect)|correction|\bactually\b|纠正|更正|曲解|不准确",re.I)
_ACTION = re.compile(r"\b(?:I|we) (?:am |are |have )?(?:cho(?:se|ose)|replac(?:e|ed|ing)|select(?:ed)?|decided|switched)|(?:我|我们)(?:决定|改用|采用|选用)",re.I)
_USER = {"archived_user_turn","user_stated","user_corrected"}
_GENERIC = {"draft","summary","recap","said","using","only","this","that","you","have","here","your","would","does","did","current","source","user"}


def requested(query):
    return bool(_ARTIFACT.search(query) and _REVIEW.search(query))


def _ground_terms(text):
    return {word.removesuffix("s").removesuffix("ing")
            if word.isascii() and word.isalpha() and len(word) >= 6 else word
            for word in tokens(text) - _GENERIC}


def evidence(query,rows,archive,fallback,limit):
    drafts=[r for r in rows if r["attribution"]=="not_adopted" and _ARTIFACT.search(r["text"])]
    ordered=rank(query,drafts)
    if not ordered:
        return fallback
    draft=ordered[0]
    candidates={}
    for item in [*rows,*archive]:
        if item["scope"]!=draft["scope"] or item["attribution"] not in _USER:
            continue
        mid=item["message_id"]
        if mid not in candidates or item["kind"]=="source_passage":
            candidates[mid]=item
    sources=list(candidates.values())
    result=[draft]
    used={draft["message_id"]}

    def add(record):
        if record["message_id"] not in used:
            result.append(record)
            used.add(record["message_id"])

    def observed(record):
        return record.get("occurred_at") or record.get("recorded_at") or ""

    replies=[r for r in sources if _CORRECTION.search(r["text"]) and observed(r)>=observed(draft)]
    for correction in (rank(query,replies) or sorted(replies,key=observed,reverse=True))[:1]:
        add(correction)
    draft_text=draft["text"][:12000]
    words=_ground_terms(draft_text)
    # Present the reply separately from the evidence that was available when the draft was written.
    earlier = sorted((r for r in sources if observed(r) <= observed(draft)), key=observed)
    vocab=[(r,_ground_terms(r["text"])) for r in earlier]
    df={w:sum(w in terms for _,terms in vocab) for w in words}
    for clause in re.split(r"[.!?。！？；;\n，、]|,(?!\d)|\band\b|而且|并且",draft_text,flags=re.I)[:30]:
        clues=_ground_terms(clause)
        if not clues or len(result)>=limit-1:
            continue
        matches=[]
        for row,terms in vocab:
            shared=clues & terms
            score=sum(1/df[w] for w in shared if df.get(w))
            if score:
                matches.append((score,row))
        if matches:
            add(max(matches,key=lambda val:val[0])[1])
    actions=[r for r in sources if _ACTION.search(r["text"]) and words & tokens(r["text"])]
    if actions:
        add(max(actions,key=observed))
    for r in fallback:
        add(r)
    return result[:limit]
