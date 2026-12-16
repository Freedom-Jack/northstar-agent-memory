"""Local lexical ranking with bilingual tokenization, dates and evidence-only aliases."""
from collections import Counter
from datetime import date, timedelta
from math import log
import re
import unicodedata

from .memory_intent import skip_memory as no_memory

_CN = re.compile(r"[\u3400-\u9fff]+")
_WORD = re.compile(r"[a-z0-9]+(?:[-_.][a-z0-9]+)*")
_STOP = set("the a an and for of i we our to in how what when is my can you me please did do that should project about with remind decided decision previous this why from was have which last find get".split())
_RESUME = re.compile(r"续接|继续上次|接着上次|恢复进度|接着做|上次.*到哪|where (?:were we|did we leave)|pick up where|resume (?:our|my|the|work)",re.I)
_PERSONAL = re.compile(r"(?:我|我们)(?:的(?:目标|决定|项目|理由|约束)|之前|上次|当时|决定|选过)|上次|之前.+(?:决定|选)|\b(?:did|had|have|should) (?:we|i)\b|\b(?:our|my) (?:decision|constraint|plan|goal|previous|project|notes|reason|choice|design)|\b(?:previously|agreed|decided|earlier decision)\b",re.I)
_TASK = re.compile(r"^(?:(?:please|can you|请|帮我)\s*)?(?:implement|add|update|revise|integrate|continue|实现|修改|添加|接入|继续开发)\s*",re.I)
_REVISIT = re.compile(r"我(?:们)?(?:当时|后来)?(?:为什么|怎么)(?:又)?(?:换|改|撤)|"
                      r"(?:现在|目前).{0,20}(?:怎么|如何).{0,16}(?:为什么|何时|怎么)(?:变|换|改)了|"
                      r"\bwhy (?:did|have) (?:we|i) (?:switch|change|withdraw)",re.I)


def intent(query):
    if _RESUME.search(query):
        return "resume"
    if _PERSONAL.search(query) or _REVISIT.search(query):
        return "personal"
    return "work" if _TASK.search(query) else "ordinary"


def tokens(text):
    text = unicodedata.normalize("NFKC",text).casefold()
    out = set(_WORD.findall(text)) - _STOP
    for run in _CN.findall(text):
        out.update(run[i:i+2] for i in range(max(len(run)-1,1)))
    return out


def rank(query, rows, *, today=None):
    words = tokens(query)
    today = today or date.today()
    target = None
    if re.search(r"\byesterday\b|昨天",query,re.I):
        target = today-timedelta(days=1)
    elif re.search(r"\btoday\b|今天",query,re.I):
        target = today
    docs = [tokens(" ".join(str(r.get(k) or "") for k in ("text","topic","reason","occurred_at","work_label"))) for r in rows]
    df = Counter(w for doc in docs for w in doc)
    scored = []
    for row,doc in zip(rows,docs):
        matches = words & doc
        score = sum(1+log((1+len(docs))/(1+df[w])) for w in matches)
        if query.strip() and query.casefold() in row["text"].casefold():
            score += 5
        if target and (row.get("occurred_at") or "").startswith(target.isoformat()):
            score += 2
        if score > 0:
            scored.append((score,row.get("occurred_at") or "",row))
    return [row for _,_,row in sorted(scored,key=lambda val:val[:2],reverse=True)]


def _due(text, anchor):
    match=re.search(r"(?<!\d)(\d{4})[-年/](\d{1,2})[-月/](\d{1,2})(?:日)?(?!\d)",text)
    if match:
        try:
            return date(*map(int,match.groups()))
        except ValueError:
            return None
    if anchor:
        for pattern,days in ((r"\btomorrow\b|明天",1),(r"\btoday\b|今天",0),(r"后天",2)):
            if re.search(pattern,text,re.I):
                return date.fromisoformat(anchor[:10])+timedelta(days=days)
    return None


def dated_plan(row, reference, outcomes=()):
    if row.get("kind") != "plan":
        return row
    due = _due(row["text"],row.get("occurred_at"))
    if due and due < date.fromisoformat(reference):
        identifiers = set(re.findall(r"(?i)(?<![a-z0-9])[a-z][a-z0-9]+-\d+(?!\d)",row["text"].casefold()))
        related = [r for r in outcomes if r["scope"]==row["scope"] and r["status"]=="active" and r["kind"]=="result"
                   and (r.get("occurred_at") or "")>(row.get("occurred_at") or "") and
                   any(re.search(re.escape(code)+r"(?!\d)",r["text"],re.I) for code in identifiers)]
        if related:
            return {**row,"temporal_status":"past_plan_with_later_evidence","later_results":[r["id"] for r in related],
                    "display":f"曾计划于 {due} 做以下事项。相同编号有后续结果记录。{row['text']}"}
        return {**row,"temporal_status":"past_plan_without_outcome","display":f"曾计划于 {due} 做以下事项，没有后续完成记录。{row['text']}"}
    return row


_ATTRIBUTE=re.compile(
    r"^(?:请问|我想知道|帮我查一下|当时)?(?P<zh>[\u3400-\u9fff]{4,32}?)(?:当时|原来|后来|现在)?"
    r"(?:采用|选用|用|选|定|配|换成|改成|设置成|是)(?:了|的|过)?(?:什么|哪种|哪[个款一]|多少)[^，,。;；?？]{0,16}[?？]?$|"
    r"^(?:what|which) [\w -]{2,28} (?:did (?:i|we) (?:choose|use|pick) for|was (?:chosen|used) for) "
    r"(?:the )?(?P<en>[\w -]{5,54})\??$",re.I)


def specific_attribute(query,ranked):
    """Require the whole named object when a single-attribute question has an exact hit."""
    match=_ATTRIBUTE.fullmatch(query)
    if not match:
        return ranked
    subject=match["zh"] or match["en"]
    if re.search(r"和|跟|与|还是|分别|以及|或者|\b(?:and|or|versus)\b",subject,re.I):
        return ranked
    def clean(text):
        return unicodedata.normalize("NFKC",text).casefold().replace("的","").strip()
    target=clean(subject)
    if (match["zh"] and len(target)<4) or (match["en"] and " " not in target):
        return ranked
    exact=[r for r in ranked if target in clean(r["text"])]
    if not any(r.get("attribution") in {"user_stated","user_corrected","adopted_assistant","archived_user_turn"}
               for r in exact):
        return ranked
    return exact


def historical_comparison(query, history, ranked, limit):
    """Pair dated evidence with the last recorded goal state on explicit then-and-now questions."""
    import calendar
    latest = {r["id"]:r for r in sorted(history,key=lambda r:r["version"])}
    goals = [r for r in latest.values() if r["kind"]=="goal" and r.get("attribution") in {"user_corrected","user_stated"}]
    if not goals:
        return ranked
    current = max(goals,key=lambda r:(r["recorded_at"],r["occurred_at"]))
    pair = [{**current,"display":f"最近记录的目标状态（{current['status']}，{current['recorded_at'][:10]}）：{current['text']}"}]
    # A named date without a year uses the most recent such date represented by the scoped material.
    date_hint = None
    named = re.search(r"\b("+"|".join(list(calendar.month_name)[1:])+r")\s+(\d{1,2})\b",query,re.I)
    chinese = re.search(r"(\d{1,2})月\s*(\d{1,2})日",query)
    iso = re.search(r"\b(\d{4}-\d{2}-\d{2})\b",query)
    if iso:
        date_hint = iso[1]
    elif named or chinese:
        month,day = (list(calendar.month_name).index(named[1].capitalize()),int(named[2])) if named else (int(chinese[1]),int(chinese[2]))
        dates = [r["occurred_at"][:10] for r in history if r.get("occurred_at")]
        if dates:
            cutoff=max(dates)
            candidate=f"{cutoff[:4]}-{month:02d}-{day:02d}"
            date_hint=candidate if candidate<=cutoff else f"{int(cutoff[:4])-1}-{month:02d}-{day:02d}"
    if date_hint:
        # Revision timestamps measure when Northstar learned something. Source dates measure when
        # the person said it. Describe it as a historical statement after an old conversation import.
        before = [r for r in history if r["version"]==1 and (r.get("occurred_at") or "")[:10]<=date_hint and
                  r["kind"] in {"goal","plan","decision","constraint"}]
        relevant = rank(query,before) or sorted(before,key=lambda r:r["occurred_at"],reverse=True)
        for r in relevant[:2]:
            pair.append({**r,"display":f"历史原话（{r['occurred_at'][:10]}）：{r['text']}"})
    included={(r["id"],r["version"]) for r in pair}
    return (pair+[r for r in ranked if (r["id"],r["version"]) not in included])[:limit]
