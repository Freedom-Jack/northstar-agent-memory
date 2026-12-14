"""Question and source discovery. Scoring never creates evidence or a stored relationship."""
from __future__ import annotations

from collections import Counter
from functools import lru_cache
import hashlib
from math import log
import os
from pathlib import Path
import re
import unicodedata

from . import comparison


def _terms(text):
    text = re.sub(r"[\W_]", "", unicodedata.normalize("NFKC", text).casefold())
    return Counter(text[i:i+n] for n in (1, 2) for i in range(len(text) - n + 1))


def _characters(query, cards):
    docs = [_terms(r["text"]) for r in cards]
    df = Counter(t for doc in docs for t in doc)

    def vector(counts):
        weights = {t: log((len(docs)+1) / (df[t]+1)) * (1+log(count))
                   for t, count in counts.items()}
        norm = sum(v*v for v in weights.values()) ** .5 or 1
        return {t: v/norm for t, v in weights.items()}

    q = vector(_terms(query))
    scores = []
    for doc in docs:
        v = vector(doc)
        scores.append(sum(weight * v.get(t, 0) for t, weight in q.items()))
    return scores


# Only the explicitly selected, known CPU conversion. Load the bytes we verify,
# with no network fallback or on-disk index. Process cache holds model only.
_FILES = {
    "tokenizer.json": (17082730, "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39"),
    "model_int8.onnx": (118054593, "4d24e2bc01a447951524466ef533e52944bf48509e6552810bcee1a2711cb02c"),
}


def _verified(directory, name):
    size, sha = _FILES[name]
    path = Path(directory) / name
    if not path.is_file() or path.stat().st_size != size:
        raise ValueError("unexpected encoder file")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != sha:
        raise ValueError("invalid encoder checksum")
    return data


@lru_cache(maxsize=1)
def _encoder(directory):
    import numpy
    import onnxruntime as ort
    from tokenizers import Tokenizer
    tokenizer = Tokenizer.from_str(_verified(directory, "tokenizer.json").decode("utf8"))
    tokenizer.enable_padding(pad_id=tokenizer.token_to_id("<pad>"), pad_token="<pad>")
    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    options.inter_op_num_threads = 1
    session = ort.InferenceSession(_verified(directory, "model_int8.onnx"), sess_options=options,
                                   providers=["CPUExecutionProvider"])
    return numpy, tokenizer, session


def _semantic(query, cards, directory):
    np, tokenizer, model = _encoder(directory)

    def vectors(texts):
        encoded = tokenizer.encode_batch(texts)
        if any(len(x.ids) > 512 for x in encoded):
            raise ValueError("outside local encoder capacity")
        ids = np.asarray([x.ids for x in encoded], dtype=np.int64)
        mask = np.asarray([x.attention_mask for x in encoded], dtype=np.int64)
        output, = model.run(["last_hidden_state"], dict(input_ids=ids, attention_mask=mask,
                                                        token_type_ids=np.zeros_like(ids)))
        pooled = (output * mask[..., None]).sum(axis=1) / mask.sum(axis=1, keepdims=True)
        return pooled / np.linalg.norm(pooled, axis=1, keepdims=True)

    q, = vectors(["query: " + query])
    scores = []
    for start in range(0, len(cards), 16):
        batch = vectors(["passage: " + r["text"] for r in cards[start:start+16]])
        scores.extend((batch @ q).tolist())
    return scores


def _distinct(rows, limit):
    output = []
    messages = set()
    for row in rows:
        if row["message_id"] not in messages:
            messages.add(row["message_id"])
            output.append(row)
            if len(output) == limit:
                break
    return output


def _objectives(text):
    """Prefer evidence about a purpose over a near duplicate of the question's setting."""
    from .discovery import _choice
    choice = _choice(text)
    if choice:
        return comparison._words(choice.effect)
    return set()


def _focus(query):
    # A question often starts with the setting and ends with the choice.
    # Keep the original retrieval as an independent signal below.
    tail = re.split("[，,。；;\n]", query.strip())[-1]
    return comparison._words(tail) if len(tail) >= 5 else set()


_RELATIONS = {
    "before": r"(?<!先)前(?!提|往|进)|先(?!生)|之初|起[初点]|开[始头]|事先|\bbefore\b",
    "after": r"后(?!果)|下[一次]|接着|再(?!次)|\b(?:after|then|next)\b",
    "ordinal": r"第[一二三四五六七八九十\d]+|最[先后]|首[位个]|末[尾位]|\b(?:first|last)\b",
    "concurrent": r"同时|一起|一并|同步|当时|\b(?:simultaneously|together)\b",
    "separate": r"分[别开]|独[立自]|单[独个]|各自|逐.|\b(?:separately|independently)\b",
    "common": r"同一|共[享同用]|一致|[一两二三四五六七八九十\d]+.{0,7}都|\b(?:common|share[ds]?|same)\b",
    "iterate": r"重[做复新]|反复|再[次三]|又|来回|频[繁率]|(.)来\1去|\b(?:repeat|again)\b",
    "limit": r"高于|多于|大于|超过|低于|少于|小于|至[多少]|不[到足]|\b(?:above|below|exceed)\b",
    "scale": r"总[共量数]|平均|占比|比例|规模|大[批量]|小[批量]|\b(?:per|total|ratio)\b",
    "some": r"有的|有些|部分|几[个件批人]|抽[样查取]|一[批半些]|\b(?:some|part|half)\b",
    "all": r"每[个位次]|全部|所有|整体|均[为可]|都|每一|\b(?:all|each|every)\b",
    "necessary": r"只有|才能|必须|一定要|需要|不得不|\b(?:must|need|require)\b",
    "risk": r"容易|可能|难以|很难|否则|免得|怕|不然|\b(?:risk|might|otherwise)\b",
}
_SYNTAX = {k: re.compile(expr, re.I) for k,expr in _RELATIONS.items()}


def _relations(text):
    # No subject names or pair labels. These are search hints only.
    generic = {"先后", "理由", "防范", "并列", "独立"}
    features = comparison._frames(text) - generic
    features.update(key for key, expr in _SYNTAX.items() if expr.search(text))
    return features


def _structure(query, docs, *, selective=False):
    """Compare relations, discounting common ones in the authorized pool."""
    target = _relations(query)
    features = [_relations(doc["text"]) for doc in docs]
    df = Counter(f for row in features for f in row)
    def mass(keys):
        return sum(log((len(docs)+1)/(df[k]+1)) for k in sorted(keys))
    out = []
    for row in features:
        common = row & target
        # Require at least two signals. An isolated number or timing marker
        # cannot displace a topical match.
        weight = (2 * mass(common) / (mass(row) + mass(target) or 1)
                  if len(common) >= 2 else 0)
        if selective:
            # Two common time markers or one repeated quantifier are weak
            # evidence. Require several independent dimensions to show a clue.
            distinct = common - {"before", "after", "risk", "all", "保留"}
            if len(distinct) < 2 or weight < .4:
                weight = 0
        out.append(weight)
    return out


def _combine(query, docs, scores):
    """Saturating boosts. A reason can matter even if its object has changed."""
    words = comparison._words(query)
    tail = _focus(query)
    relation = _structure(query, docs)
    for i, row in enumerate(docs):
        text = row["text"]
        goal = len(words & _objectives(text))
        clause = len(tail & comparison._words(text))
        scores[i] += .18 * min(goal, 3) / 3 + .09 * min(clause, 3) / 3 + .25 * relation[i]


def _rerank(query, candidates, folder):
    """Late fusion over the fixed reverse window; never add an unseen row."""
    try:
        semantic = _semantic(query, candidates, folder)
    except Exception:
        return candidates
    bodies = [{"text": comparison._plain(row["text"])} for row in candidates]
    lexical = _characters(comparison._plain(query), bodies)

    def ranks(scores):
        order = sorted(range(len(candidates)), key=lambda i: -scores[i])
        return {i: rank for rank, i in enumerate(order)}

    a, b = ranks(lexical), ranks(semantic)
    order = sorted(range(len(candidates)), key=lambda i: a[i] + b[i])
    return [candidates[i] for i in order]


def window(query, cards, anchor=None, limit=16):
    """Select at most one complete passage per message *after* scoring."""
    if limit < 1 or not query.strip():
        return []
    limit = min(16, limit)
    fingerprints = set()
    docs = []
    for row in sorted(cards, key=lambda r: hashlib.sha256(r["text"].encode()).digest()):
        fp = comparison._fingerprint(row["text"])
        if fp and fp not in fingerprints and not row.get("truncated"):
            fingerprints.add(fp)
            docs.append(row)
    same = comparison._fingerprint(query)
    eligible = [i for i, r in enumerate(docs) if comparison._fingerprint(r["text"]) != same
                and (not anchor or r["message_id"] != anchor["message_id"])]
    if not eligible:
        return []
    head = []
    scores = None
    folder = os.environ.get("NORTHSTAR_E5_DIR")
    if folder and not anchor:
        try:
            scores = _semantic(query, docs, folder)
        except Exception:
            # The optional native runtimes use their own exception classes.
            # No failed request or model path is logged or sent to a provider.
            pass
        else:
            head = comparison.rank_raw(query, [docs[i] for i in eligible], len(eligible))
    if scores is None:
        scores = _characters(query, docs)
        _combine(query, docs, scores)
    ranked = comparison._distinct([(scores[i], docs[i]) for i in eligible], len(eligible))
    candidates = _distinct(head + ranked, 16)
    if folder and anchor and len(candidates) > 1:
        candidates = _rerank(query, candidates, folder)
    return candidates[:limit]


def leads(query, rows, anchor=None, limit=2):
    """Only surface leads with substantive overlap. An anchor needs stronger support."""
    from .discovery import _FACT_QUERY
    if limit < 1:
        return []
    if not anchor and _FACT_QUERY.search(query):
        return []
    words = comparison._words(query)
    tail = _focus(query)
    objective = _objectives(query) if anchor else words
    structural = _structure(query, rows, selective=True)
    usable = []
    for i, row in enumerate(rows):
        if row.get("truncated") or anchor and row["message_id"] == anchor["message_id"]:
            continue
        text = row["text"]
        doc = comparison._words(text)
        shared = len(words & doc)
        why = len(objective & _objectives(text))
        focus = len(tail & doc)
        if not (why >= 2 or structural[i] or (shared >= 5 if anchor else shared >= 2)):
            continue
        usable.append((why >= 2, structural[i], focus >= 2, row))
    usable.sort(key=lambda x: x[:3], reverse=True)
    usable = [row for _, _, _, row in usable]
    return _distinct(usable, min(limit, 1 if anchor else 2))

