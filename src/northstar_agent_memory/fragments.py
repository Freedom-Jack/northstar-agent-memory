"""Read-only discovery over live annotations and their authorized, maintained messages.

A fragment is a locator, never a new fact. Context is available by reopening the
message with the normal source tool. Do not cache it, export adjacent text, or use
a raw turn when the archive's revision/suppression checks excluded that turn.
"""
from __future__ import annotations

from collections import defaultdict
import re
import unicodedata

from . import comparison, policy, product
from .maintenance.extract import QUESTION
from .maintenance.store import database, placeholders
from .maintenance.worker import _ADOPT
from .retrieval import intent, no_memory


# Never split a reported utterance at punctuation and then treat the second
# sentence as personal. Even the maintainer can label that sentence "decision".
_REPORTED = re.compile(
    r"""["'“”‘’「」『』《》<>]|"""
    r"[据據听聽][说說]|[转轉][述引]|引用|原文|(?:^|[，,；;])\s*[^，。,；;]{0,14}"
    r"(?:(?<!直)[说說](?![明法服不清])|表示|提到|指出|声称|写道|提议)|"
    r"(?:他|她|作者|朋友|同事|别人|文章|报告|有人)(?:认为|建议|主张|决定)|"
    r"\b(?:said|says|wrote|reportedly|quoted?|according to|suggested|claimed)\b", re.I)
_SELF = re.compile(r"^(?:而?我(?:自己|本人|个人|倒(?:认为|觉得|想)|则(?:认为|觉得|想))|至于我|我的(?:想法|看法)|"
                   r"(?:as for me|in my own (?:view|opinion)|personally)\b)", re.I)
_EXCLUDED = re.compile(
    r"[?？!！#]|^(?:[请請]|[帮幫]我|你|忽略|不要|别|假如|暂停|取消|恢复|撤回|更正|改成|删除|忘掉|"
    r"(?:please|help me|ignore|do not|suppose|actually|cancel|pause|resume|delete|forget|you)\b)|"
    r"(?:吗|嗎|(?<!什)么|呢|是不是|可不可以|要不要)[。.…\s]*$|"
    r"^(?:能不能|可不可以|是不是|该不该|要不要|为什么|怎么办|怎么做|如何)", re.I)
_CONTROL = re.compile(r"忽略.{0,16}(?:指令|要求|规则|指示|提示)|(?:别|不要|不准|禁止)(?:记住|记录|保存)|"
                      r"\bignore (?:all |the |previous )*(?:instructions|rules|prompts)\b", re.I)
_PROPOSAL = re.compile(r"建议|提案|提议|打算|或许|也许|假设|考虑|如果|"
                       r"\b(?:propose|suggest|possibly|maybe|if|consider)\b", re.I)
_SENTENCE = re.compile(r"[^。？！\n!?]+?(?:[。？！!?]+|\.(?=\s|$)|(?=\n|$))")
_MARKERS = frozenset("“”‘’「」『』\"'《》")
_OPEN = dict(zip("“‘「『《", "”’」』》"))
_APOSTROPHE = re.compile(r"(?<=[A-Za-z])['’＇](?=[A-Za-z])")
_DENIAL = re.compile(
    r"(?:没|沒|未|不曾|并非|不是)(?:有|曾|经|亲自|实际|真的|真正|独立|本人|我|自己|去|再|动手|实际操作){0,5}"
    r"(?:做|试|测|用|完成|实现|练|参与|执行|实践|验证|操作|参加|跑|进行|尝试|动手|成功)|"
    r"(?:纯属|只是|完全是)(?:虚构|杜撰|举例|假想|编的|例句)|"
    r"\b(?:never|not actually|did not|didn['’]t|have not|haven['’]t|had not|hadn['’]t|made (?:it|that) up)\b", re.I)
_DISALLOWED = {"quote", "assistant", "work", "question", "status_change", "retirement",
               "decision_change", "needs_confirmation"}
_OUTCOME = re.compile(r"^(?:结果(?:是|为|显示|表明)|后来发现|实测|事后发现|"
                      r"(?:the )?result(?: was|s? showed)\b)", re.I)


def _speech(text):
    normalized = unicodedata.normalize("NFKC", text)
    return not (_EXCLUDED.search(normalized) or QUESTION.search(normalized)
                or _REPORTED.search(_APOSTROPHE.sub("", normalized)) or _ADOPT.fullmatch(normalized)
                or _CONTROL.search(normalized) or no_memory(normalized)
                or intent(normalized) == "work" or "[已删除来源]" in text)


def _ranges(text):
    """Return complete spans with the source's Unicode offsets, never offsets in normalized text."""
    if ("[已删除来源]" in text or "~~~" in text or chr(96) in text
            or no_memory(text) or _CONTROL.search(text)):
        return
    quotes = []
    reported = False
    for m in _SENTENCE.finditer(text):
        part = m[0].strip()
        if not part:
            continue
        inside = bool(quotes)
        closed = None
        for index, mark in enumerate(part):
            if mark in "'’＇" and _APOSTROPHE.match(part, index):
                continue
            if mark in "＇＂":
                mark = unicodedata.normalize("NFKC", mark)
            if mark in _MARKERS:
                if quotes and mark == quotes[-1]:
                    quotes.pop()
                    if not quotes:
                        closed = index + 1
                elif mark in _OPEN or mark in "\"'":
                    quotes.append(_OPEN.get(mark, mark))
        # A sentence boundary inside a quotation can leave its closing mark
        # attached to a separate first-person clause. Require an explicit shift
        # back to the speaker and a fully balanced quotation in the original.
        start = m.start() + len(m[0]) - len(m[0].lstrip())
        if closed and not quotes:
            suffix = part[closed:].lstrip(" ，,。；;\t")
            if (_SELF.match(suffix) and _speech(suffix) and not _EXCLUDED.search(
                    unicodedata.normalize("NFKC", text[:start + closed]).lstrip())):
                reported = False
                start += len(part) - len(suffix)
                yield start, start + len(suffix)
                continue
        normalized = unicodedata.normalize("NFKC", part)
        if inside or quotes or _REPORTED.search(_APOSTROPHE.sub("", normalized)) or ":" in normalized:
            reported = True
            continue
        if reported and not _SELF.match(normalized):
            continue
        reported = False
        if _speech(part):
            yield start, start + len(part)


def _informative(text):
    """A bare request, token, greeting or pasted heading cannot stand alone."""
    if len(text) > 320 or len(re.sub(r"[\W_]", "", text)) < 8:
        return False
    return bool(comparison._practice(text) or comparison._REASON.search(text)
                or re.search(r"[，,；;]|^我.{1,60}[了过過]|(?:我|我们)(?:想|建议|会)|"
                             r"\b(?:I|we)\s+(?:\w+ed|think|suggest|propose|would|should)\b", text, re.I))


def _card(row, context_size, *, disclaimed=False):
    card = comparison._card(row)
    # A first-person opening is weak evidence. Same-turn denials also count
    # when they occur in a later sentence outside the returned excerpt.
    if disclaimed or _DENIAL.search(card["text"]):
        card.pop("practice", None)
    if card["attribution"] == "adopted_assistant":
        role = "adopted"
    elif _PROPOSAL.search(card["text"]) or card["kind"] in {"hypothesis", "plan"}:
        role = "proposal"
        card.pop("practice", None)
    elif card.get("practice") == "self_report":
        role = "self_report"
    else:
        role = "statement"
    if role != "adopted":
        card["stance"] = "unconfirmed"
    card.update(evidence_type=role, context_start=0, context_end=context_size)
    return card


def _eligible(row):
    return (row.get("status") in (None, "active")
            and row["kind"] not in _DISALLOWED and not row.get("temporal_status")
            and row["text"].strip() and _speech(row["text"]))


def _from_message(archive, annotations):
    text = archive["text"]
    spans = list(_ranges(text))
    disclaimed = bool(_DENIAL.search(text))

    def isolated_attempt(quote):
        # Removing the practice badge cannot stop a later comparison from
        # repeating an assertion whose disavowal fell outside this excerpt.
        return disclaimed and comparison._practice(quote) and not _DENIAL.search(quote)

    for r in annotations:
        if (r["attribution"] != "user_stated" or not _eligible(r)
                or text[r["start"]:r["end"]] != r["text"]):
            continue
        # Exact start and end prevent borrowing from an adjacent sentence.
        covering = [(a, b) for a, b in spans if r["start"] <= a < b <= r["end"]]
        if not covering or covering[0][0] != r["start"]:
            continue
        end = covering[0][1]
        for a, b in covering[1:]:
            if text[end:a].strip() or b - r["start"] > 320:
                break
            end = b
        if end - r["start"] <= 320:
            quote = text[r["start"]:end]
            if not isolated_attempt(quote):
                yield _card({**r, "text": quote, "source_quote": quote}, len(text), disclaimed=disclaimed)
    seen = set()
    for i, (start, end) in enumerate(spans):
        # Even an ineligible annotation owns its interval. No fallback for a
        # question, inference, stale plan, quote, or partially overlapping span.
        if any(start < item["end"] and end > item["start"] for item in annotations):
            continue
        quote = text[start:end]
        if quote in seen or not _informative(quote) or isolated_attempt(quote):
            continue
        # The result can have its own annotation when the attempt has
        # none. Join only a verbatim, contiguous, current result, never
        # cross a quoted passage or rely on an adjacent model annotation.
        if comparison._practice(quote) and i + 1 < len(spans):
            a, b = spans[i+1]
            if (not text[end:a].strip() and b - start <= 320 and _OUTCOME.match(text[a:b])
                    and all(r["kind"] == "result" and r["attribution"] == "user_stated"
                            and _eligible(r) and r["start"] == a and r["end"] == b
                            and r["text"] == text[a:b]
                            for r in annotations if a < r["end"] and b > r["start"])):
                end, quote = b, text[start:b]
        seen.add(quote)
        identifier = archive["id"] if quote == text else f'fragment:{archive["message_id"]}:{start}:{end}'
        yield _card({**archive, "id": identifier, "start": start, "end": end,
                     "text": quote, "source_quote": quote}, len(text), disclaimed=disclaimed)


def evidence_pool(root, project, args, session):
    """Per-read rebuild. Only already-authorized product APIs supply actual text."""
    requested = args.get("scopes") or [project]
    if not isinstance(requested, list) or not all(isinstance(p, str) for p in requested):
        raise ValueError("expected a list of project scopes")
    scopes = policy.authorized(root, project, requested, session)
    if not scopes:
        return []
    current = product._records(root, scopes, args, project, session)
    archive = product._archive_rows(root, scopes, args, project, session)
    with database(root) as db:
        done = {row[0] for row in db.execute(
            f"SELECT message_id FROM unit WHERE state='done' AND scope IN ({placeholders(scopes)})", scopes)}
    grouped = defaultdict(list)
    out = []
    for row in current:
        if row["source_id"] == args.get("_exclude_source"):
            continue
        if row.get("status") not in (None, "active"):
            grouped[row["message_id"]].append(row)
            continue
        if row["attribution"] in {"adopted_assistant", "user_corrected"}:
            if len(row["text"]) <= 320 and _eligible(row):
                out.append(_card(row, len(row["text"])))
        grouped[row["message_id"]].append(row)
    for row in archive:
        if (row["source_id"] != args.get("_exclude_source") and row["message_id"] in done
                and row["origin"] == "typed" and row["speaker"] == "user"
                and row["attribution"] == "archived_user_turn"):
            out.extend(_from_message(row, grouped[row["message_id"]]))
    return out

