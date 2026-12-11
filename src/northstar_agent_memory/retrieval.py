"""Local lexical ranking with bilingual tokenization, dates and evidence-only aliases."""
from collections import Counter
from datetime import date, timedelta
from math import log
import re
import unicodedata

_CN = re.compile(r"[\u3400-\u9fff]+")
_WORD = re.compile(r"[a-z0-9]+(?:[-_.][a-z0-9]+)*")
_STOP = set("the a an and for of i we our to in how what when is my can you me please did do that should project about with remind decided decision previous this why from was have which last find get".split())
_RESUME = re.compile(r"续接|继续上次|接着上次|恢复进度|接着做|上次.*到哪|where (?:were we|did we leave)|pick up where|resume (?:our|my|the|work)",re.I)
_PERSONAL = re.compile(r"(?:我|我们)(?:的(?:目标|决定|项目|理由|约束)|之前|上次|当时|决定|选过)|上次|之前.+(?:决定|选)|\b(?:did|had|have|should) (?:we|i)\b|\b(?:our|my) (?:decision|constraint|plan|goal|previous|project|notes|reason|choice|design)|\b(?:previously|agreed|decided|earlier decision)\b",re.I)
_TASK = re.compile(r"^(?:(?:please|can you|请|帮我)\s*)?(?:implement|add|update|revise|integrate|continue|实现|修改|添加|接入|继续开发)\s*",re.I)
_INDEPENDENT = re.compile(r"不(?:要)?(?:使用|用|参考|读取|调用|结合)(?:任何|我的|个人|之前的|历史|过去的)*记忆|独立回答|不参考(?:历史|之前)|(?:(?:do not|don['’]t|without|no|ignore|skip|disable) (?:use |using |read |refer to )?(?:any |my |personal |prior |past |saved |our )*(?:memory|memories|history|previous chats))",re.I)


def no_memory(query):
    return bool(_INDEPENDENT.search(query))


def intent(query):
    if _RESUME.search(query):
        return "resume"
    if _PERSONAL.search(query):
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
    docs = [tokens(" ".join(str(r.get(k) or "") for k in ("text","topic","reason","occurred_at"))) for r in rows]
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
