"""Explicit, ephemeral comparison over the same reader-authorized passages as recall.

No index, extra model requests, or stored relationships. Suggestions are not facts.
"""
from __future__ import annotations

from collections import Counter
from math import log
import re
import unicodedata

from . import policy, product
from .retrieval import tokens


# Small discourse vocabulary. Look for how a decision is framed, not for subject
# names or topic pairs. Each fragment is analysed independently. The labels are
# search features only; a shared label alone cannot justify a comparison.
_FRAMES = {
    "先后": r"先(?!生)|其次|最后|顺序|优先|起手|\b(?:first|sequence|priority|before)\b",
    "整体": r"整体|全[局貌面部景]|完整|总体|全盘|概览|大局|\b(?:whole|overview|overall|entire)\b",
    "局部": r"局部|细节|部分|逐项|细分|单个|\b(?:individual|part|detail)\w*\b",
    "表达": r"讲|阐述|说明|解释|交代|表达|描述|\b(?:tell|present|explain|describe)\w*\b",
    "受众": r"[听读观]者|受众|听众|观众|\b(?:audience|reader|viewer)s?\b",
    "理由": r"因为|由于|以便|为[了的]|有助于|\b(?:because|since|so that)\b",
    "比较": r"对比|比较|对照|相比|相对|对等|\b(?:compar\w+|versus|relative)\b",
    "差异": r"差[别异]|不同|区别|相异|不一[致样]|\bdiffer\w*",
    "并列": r"[两二三四五六七八九十\d]{1,5}[种件个块项台套辆座组本支份类条次]|\b(?:two|three|multiple|several)\b",
    "例外": r"(?<!一)只(?!是)|仅|唯[一独]|除[了外]|例外|其他.{0,8}不|\b(?:only|except|unless|solely)\b",
    "限定变化": r"(?:只|仅|除|唯)[^。！？\n]{1,18}(?:改变|改动|换|不同|不变|变化|差异)|"
               r"\b(?:only|except)\b[^.?!\n]{1,48}\b(?:change\w*|var\w+|differ\w*)\b",
    "变化": r"改[为成变用]|变化|更换|调整|改进|\b(?:chang\w*|instead|switch\w*)\b",
    "保留": r"保持|不变|不换|原样|照旧|相同|同[一类]|沿用|\b(?:same|constant|unchanged|retain\w*)\b",
    "排除": r"去[掉除]|隐[藏去]|遮[住盖]|藏|屏蔽|剔除|排除|关掉|关闭|\b(?:hide|exclude|remove|disable)\w*",
    "影响": r"影响|左右|干扰|干预|混[入杂]|偏差|误导|\b(?:affect|influenc|distort|bias)\w*",
    "防范": r"避免|防[止范]|以免|免得|预防|规避|\b(?:avoid|prevent|protect)\w*",
    "风险": r"故障|崩溃|瘫痪|失效|[压冲]垮|损坏|失败|阻塞|风险|\b(?:risk|failure|crash|overload)\w*",
    "容量": r"(?<!不)满(?!足)|上限|容[量纳]|饱和|超载|拥堵|过载|积压|\b(?:full|capacity|limit|saturat\w*)\b",
    "停用": r"暂停|停[止用]|中止|阻止|限[制流]|拒[绝收]|终止|\b(?:stop|pause|reject|throttle)\w*",
    "复原": r"重[新建做]|还原|恢复|复原|重置|重试|\b(?:reset|restor|recover|retry|rebuild)\w*",
    "独立": r"独[立自]|脱离|摆脱|不靠|不用|脱稿|独力|离开(?=[^，。！？了的])|\b(?:independent\w*|without|alone)\b",
    "遗漏": r"[遗疏缺]漏|漏[掉失记]|缺[失少]|少.{0,2}了|听不到|忘[掉记]|\b(?:miss|omit|lack)\w*",
    "退出": r"离开(?=$|[，。！？了的])|退[出群学订]|流失|放弃|中途|离职|淘汰|\b(?:quit|left|leav\w*|dropout|churn)\b",
    "调查": r"访谈|访问|调查|调研|[询提追]问|问卷|采访|\b(?:ask|interview|survey)\w*",
    "验证": r"检[验测查]|测[量试]|实测|核[查实对]|校[验准]|验证|查[看一]|复查|\b(?:check|test|verify|measur)\w*",
    "实况": r"实[地际践测]|真[实正]|现场|亲[自手]|\b(?:actual|real|field|hands-on)\b",
    "统计": r"统计|[均众]值|中位|平均|分位|概括|汇总|\b(?:statistic|median|averag|percentile)\w*",
    "极端": r"少数|少量|罕见|极端|异常|个别|离群|\b(?:outlier|rare|extreme|unusual)\w*",
    "判断": r"判断|评[估分审]|判定|分清|鉴别|\b(?:judg|assess|evaluat)\w*",
    "成因": r"原因|导致|造成|来自|引起|因果|归因|\b(?:cause|causal|attribute)\w*",
    "成本": r"成本|费用|开销|[计收]费|账单|预算|\b(?:cost|expense|charge|budget)\w*",
    "保护": r"安全|授权|许可|权限|保密|隐私|匿名|\b(?:privacy|security|permission|permit)\w*",
}
_PATTERNS = {key: re.compile(rule, re.I) for key, rule in _FRAMES.items()}
_PREFIX = re.compile(r"^(?:我(?:们)?(?:认为|决定|觉得|相信|建议)|(?:I|we) (?:think|decided|believe) )", re.I)
_PRACTICE = re.compile(r"^\s*(?:我(?:们)?(?:亲自|独立|亲手)?(?:已(?:经)?)?(?:完成了|做过|用过|试过|测过|实现了)|"
                       r"(?:I|we) (?:tested|tried|completed|made|built)\b)", re.I)
_REASON = re.compile(r"(?:因为|为了|有助于|便于|才能|以便|以免|免得|避免|否则|防止|从而|使得|目的[是为]|"
                     r"\b(?:because|so that|in order to|to avoid|otherwise)\b)[^，。！？,.;；\n]{2,65}", re.I)
_FOCUS = re.compile(r"(?:先(?!生)|首先|优先|first\s+)([^，。！？,.;；\n]{2,50}?)(?=因为|为了|有助于|便于|[，。！？,.;；\n]|$)", re.I)
_STOP = {"我有", "我在", "我们", "是否", "什么", "以前", "类似", "没有", "可能", "因为", "一个", "这个", "怎么", "问题", "时候", "决定", "认为"}


def _plain(text):
    return _PREFIX.sub("", unicodedata.normalize("NFKC", text).strip())


def _fingerprint(text):
    return re.sub(r"[\W_]+", "", _plain(text).casefold())


def _words(text):
    return {term for term in tokens(_plain(text)) - _STOP if len(term) > 1}


def _frames(text):
    return {key for key, pattern in _PATTERNS.items() if pattern.search(text)}


def _practice(text):
    return _PRACTICE.match(text) and not re.search(r"[?？]|(?:假设|如果|也许|可能)|\b(?:if|maybe)\b", text, re.I)


def _card(row):
    """Only carry the effective version. The original remains behind an explicit source read."""
    fields = ("id", "scope", "source_id", "message_id", "speaker", "attribution",
              "version", "kind", "occurred_at", "recorded_at")
    card = {key: row[key] for key in fields}
    for key in ("validity","use","as_of","predecessor_evidence","context_evidence"):
        if key in row:
            card[key] = row[key]
    if row.get("change_evidence"):
        card["change_evidence"] = row["change_evidence"]
    text = row["text"]
    if row.get("attribution") == "user_corrected" or text != row.get("source_quote", text):
        # An edit has its own coordinate system, even if its length matches the original.
        card.update(basis="revision", start=0)
    else:
        card.update(basis="message", start=row.get("start", 0))
    card["text"] = text[:320]
    card["end"] = card["start"] + len(card["text"])
    if len(text) > len(card["text"]):
        card["truncated"] = True
    if _practice(text) and row["speaker"] == "user":
        card["practice"] = "self_report"
    return card


def _snapshot(root, project, args, session):
    requested = args.get("scopes") or [project]
    if not isinstance(requested, list) or any(not isinstance(p, str) for p in requested):
        raise ValueError("expected a list of project scopes")
    scopes = policy.authorized(root, project, requested, session)
    rows = product._records(root, scopes, args, project, session)
    archive = product._archive_rows(root, scopes, args, project, session)
    classified = {row["message_id"] for row in rows}
    # A whole-turn fallback cannot turn a quote, an edited passage, or an old
    # unadopted answer into independent evidence. Unclassified turns remain
    # searchable through pull. Here only a practice self-report can anchor one.
    rows.extend(r for r in archive if r["message_id"] not in classified
                and r["attribution"] == "archived_user_turn" and _practice(r["text"]))
    return [_card(row) for row in rows
            if row["attribution"] in {"user_stated", "user_corrected", "adopted_assistant", "archived_user_turn"}
            and row["kind"] not in {"quote", "assistant", "work", "question", "status_change", "retirement",
                                   "decision_change", "needs_confirmation"}
            and row.get("status") in (None, "active", "archive")
            and row["source_id"] != args.get("_exclude_source")
            and not row.get("temporal_status") and row["text"].strip()
            and "[已删除来源]" not in row["text"]]


_REPORTED_OR_REQUESTED = re.compile(
    r"""[?!"“”‘’「」『』<>\x60\r\n:#]|"""
    r"[据據听聽][说說]|[转轉][述引]|建[议議]|"
    r"(?:^|[,。;])[^,。;]{1,8}(?:[说說](?![明法服])|表示)|"
    r"(?:^|[,。;])\s*(?:[请請]|[帮幫]我|你|忽略|不要|别|或[许許]|假如|"
    r"(?:please|help me|ignore|do not|perhaps)\b)|\b(?:said|says|wrote|reportedly)\b", re.I)


def _unclassified_turn(row):
    """Allow one intact, attributable account, with no claim of endorsement."""
    from .maintenance.extract import explicit_kind
    from .maintenance.worker import _ADOPT
    from .retrieval import intent, no_memory
    if (row.get("origin") != "typed" or row["speaker"] != "user"
            or row["attribution"] != "archived_user_turn" or len(row["text"]) > 320):
        return False
    text = unicodedata.normalize("NFKC", row["text"]).strip()
    if (not text or "[已删除来源]" in text or explicit_kind(text) or _ADOPT.fullmatch(text)
            or _REPORTED_OR_REQUESTED.search(text)
            or no_memory(text) or intent(text) == "work"):
        return False
    # For a subjectless turn, require a stated rationale or outcome. Do not
    # infer either the speaker's stance or completion from a bare imperative.
    return bool(_practice(text) or _REASON.search(text)
                or re.search(r"^我.{1,48}[了过過]|^(?:I|we)\s+[a-z]+ed\b", text, re.I))


def evidence_pool(root, project, args, session):
    """Current eligible evidence plus reader-authorized, unclassified clues.

    Reuse the archive's whole-turn veto on edits, retirements and suppression.
    Never recover gaps around a separately classified passage in that turn.
    """
    from . import decision_read, discovery
    scopes = policy.authorized(root,project,args.get("scopes") or [project],session)
    if decision_read.pending(root,scopes,project,session,args.get("as_of")):
        return []
    if discovery.enabled():
        from . import fragments
        return fragments.evidence_pool(root,project,args,session)
    cards = [c for c in _snapshot(root, project, args, session)
             if c["attribution"] != "archived_user_turn"]
    classified = {r["message_id"] for r in product._records(root, scopes, args, project, session)}
    for row in product._archive_rows(root, scopes, args, project, session):
        if (row["source_id"] != args.get("_exclude_source")
                and row["message_id"] not in classified and _unclassified_turn(row)):
            cards.append({**_card(row), "stance": "unconfirmed"})
    return cards


def rank_raw(query, cards, limit=16):
    """Title-free term-frequency BM25 on complete bodies. Skip zero scores."""
    def frequencies(text):
        folded = unicodedata.normalize("NFKC", text).casefold()
        return Counter({t: folded.count(t) for t in tokens(text)})

    if not cards or limit < 1:
        return []
    counts = [frequencies(r["text"]) for r in cards]
    df = Counter(t for doc in counts for t in doc)
    n = len(counts)
    avg = sum(doc.total() for doc in counts) / n or 1
    q = tokens(query)
    ranked = []
    for row, doc in zip(cards, counts):
        penalty = 1.2 * (.25 + .75 * doc.total() / avg)
        score = sum(log(1 + (n - df[t] + .5) / (df[t] + .5)) * doc[t] * 2.2
                    / (doc[t] + penalty) for t in sorted(q & doc.keys()))
        if score > 0:
            ranked.append((score, row))
    return _distinct(ranked, limit)


def prepare(cards, *, expand=True):
    """One passage at a time. No model call or persistent cache, including on errors."""
    return [(row, _words(row["text"]), _frames(row["text"]) if expand else set()) for row in cards]


def rank_candidates(query, documents, *, expand=True, fusion=True, limit=2):
    """Score eligible passages and return distinct candidates, two by default."""
    qwords = _words(query)
    qkeys = _frames(query) if expand else set()
    n = len(documents)
    if not n:
        return []
    df = Counter(term for _, words, keys in documents for term in (words | keys))
    avg = sum(len(words) for _, words, _ in documents) / n or 1

    def weights(words):
        return sum(log(1 + (n - df[w] + .5) / (df[w] + .5)) for w in sorted(words))

    ranked = []
    for row, words, keys in documents:
        shared = qwords & words
        related = qkeys & keys
        # Keep an independent raw score even if a query has no generated clues.
        base = weights(shared) * 2.2 / (1 + 1.2 * (.25 + .75 * len(words) / avg))
        extra = weights(related) + weights((qwords & keys | qkeys & words) - shared - related)
        score = (base if fusion else .65 * base) + extra
        if score > 0:
            ranked.append((score, row))
    return _distinct(ranked, limit)


def _distinct(ranked, limit):
    if limit < 1:
        return []
    ranked.sort(key=lambda item: (item[0] is None, -round(item[0] or 0, 8),
                                  item[1].get("source_id", ""), item[1].get("id", "")))
    found = []
    seen = set()
    for _, row in ranked:
        key = _fingerprint(row["text"])
        if key and key not in seen:
            found.append(row)
            seen.add(key)
        if len(found) == limit:
            break
    return found


def _supported(a, b):
    """Same subject or a common noun alone cannot warrant display."""
    left, right = _words(a), _words(b)
    shared = left & right
    x, y = _frames(a), _frames(b)
    frames = x & y
    # A single loose synonym and its seed word are not independent. Require
    # corroboration, or a majority of the two statements' distinct features.
    return ((len(shared) >= 3 and bool(frames)) or len(frames) >= 3
            or (len(frames) >= 2 and (bool(shared) or 2 * len(frames) >= len(x | y))))


def _interpret(left, right):
    a, b = left["text"], right["text"]
    before, after = _frames(a), _frames(b)
    shared = _words(a) & _words(b)
    # Preserve any qualification or negation around an action rather than
    # lifting a positive-sounding snippet out of a conditional or prohibition.
    first = [None if re.search(r"(?:不要|禁止|不能|不得|无需|不应|不必|不想|如果|除非)|"
                               r"\b(?:not|never|avoid|if|unless|without)\b", text, re.I)
             else _FOCUS.search(text) for text in (a, b)]
    clauses = [_REASON.search(text) for text in (a, b)]
    if all(first) and first[0][1] == first[1][1]:
        detail = f"两处都选择先「{first[0][1]}」。"
        boundary = "这可能只是重申同一个选择，能否沿用还要看今天的条件。"
    elif all(first) and all(clauses):
        def reason(why):
            return re.sub(r"^(?:因为|为了|有助于|便于|才能|以便)(?:这样)?(?:需要|要|能)?", "", why[0]) or why[0]
        detail = "".join(f"若优先考虑「{reason(why)}」，对应的做法是「{what[0]}」。" for why, what in zip(clauses, first))
        boundary = "眼前更需要先解决哪一个问题？如果目标或前提不同，顺序也可能改变。"
    elif all(first):
        detail = f"一处先「{first[0][1]}」，另一处先「{first[1][1]}」。"
        boundary = "对象、时间或预期效果变化时，哪种顺序更合适？"
    else:
        if "变化" in after - before and shared:
            detail = "后一次的选择可能变了。"
            boundary = "当时改变选择的条件今天还成立吗？这里不能断定旧做法已经失效。"
        elif len(shared) >= 5:
            detail = "两次做法可能相近。"
            boundary = "两次表达可能只是在重述同一个想法。有没有独立验证过效果？"
        else:
            detail = "这两处的限制可能相似。"
            boundary = "当时的对象和预期后果今天也相同吗？具体做法未必能照搬。"
        focus = []
        for text, why in zip((a, b), clauses):
            parts = [s.strip() for s in re.split(r"[，。！？,;；\n]", text) if s.strip()]
            # A causal phrase embedded inside an object can change the sense
            # of the entire sentence. Keep its surrounding clause intact.
            focus.append(why[0] if why and any(s.startswith(why[0]) for s in parts)
                         else parts[-1] if parts else text)
        detail += f"一处提到「{focus[0]}」，另一处提到「{focus[1]}」。"
    return {"status": "hypothesis", "detail": detail, "boundary": boundary}


def choose(query, candidates, anchor=None):
    """One on-demand juxtaposition. Never proposes a formal edge or changes a claim."""
    if anchor:
        pair = next(([anchor, row] for row in candidates if _supported(query, row["text"])), [])
    else:
        pair = candidates if (len(candidates) == 2 and candidates[0]["message_id"] != candidates[1]["message_id"]
                              and _supported(*[c["text"] for c in candidates])
                              and any(_supported(query, c["text"]) for c in candidates)) else []
    if not pair or any(row.get("truncated") for row in pair):
        return {"status": "abstained", "comparison": None, "items": []}
    pair = sorted(pair, key=lambda r: (r["occurred_at"] or "", r["recorded_at"] or ""))
    # A pair is a hypothesis about two cited versions. Its evidence identity
    # is stable across snapshots. The packet carries the historical cutoff.
    citations = [{k:v for k,v in row.items() if k not in {"validity","as_of"}} for row in pair]
    return {"status": "compared", "comparison": _interpret(*pair), "items": citations}


def compare(root, project, args, session):
    from . import decision_read, discovery, reasoning
    query = args.get("query")
    if (isinstance(query,str) and query.strip() and not args.get("item_id") and len(query)<=1600
            and not args.get("as_of") and (args.get("scopes") or [project])==[project]):
        # Actual changes have attributed citations. Do not generate an analogy
        # or action from the two competing positions. Resolve references on demand.
        rows = product._records(root,[project],args,project,session)
        eligible = [r for r in rows if r["source_id"]!=args.get("_exclude_source")]
        selected = decision_read.direct_comparison(query,eligible)
        if selected:
            return {"status":"source_only","items":[],"comparison":None,"basis":"decision_history",
                    "hints":[_card(r) for r in selected]}
    if discovery.enabled() or reasoning.enabled():
        from . import analogy
        return analogy.compare(root,project,args,session)
    anchor_id, query = args.get("item_id"), args.get("query", "")
    if not isinstance(query, str) or bool(query.strip()) == bool(anchor_id):
        raise ValueError("supply either a question or one current item and its version")
    cards = _snapshot(root, project, args, session)
    anchor = None
    if anchor_id:
        anchor = next((r for r in cards if r["id"] == anchor_id), None)
        if not anchor or type(args.get("expected_version")) is not int or anchor["version"] != args["expected_version"]:
            raise ValueError("source or version unavailable, refresh before comparing")
        query = anchor["text"]
    original = _fingerprint(query)
    pool = [r for r in cards if _fingerprint(r["text"]) != original
            and (not anchor or r["message_id"] != anchor["message_id"])]
    result = choose(query, rank_candidates(query, prepare(pool)), anchor)
    if result["items"] and _snapshot(root, project, args, session) != cards:
        return {"status": "selection_changed", "items": [], "comparison": None}
    return result
