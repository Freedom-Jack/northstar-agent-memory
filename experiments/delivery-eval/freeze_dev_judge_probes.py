"""Freeze reference-linked, locally curated judge probes. Never writes benchmark text to the repository.

Run from the project root after placing authored.txt and stale-markers.json under the
ignored .local/holdout-judge/dev-curation directory. Check an existing freeze by
rerunning the same command. A byte difference fails instead of replacing a freeze.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "experiments/delivery-eval/evidence"
LOCAL = ROOT / ".local/holdout-judge/dev-curation"
DATA = ROOT / ".local/public-bench/longmemeval_s_cleaned.json"
KINDS = ("positive", "wrong_on_topic", "partial", "vague", "stale")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def dev_rows(ids):
    """The pinned upstream file is indented JSON, with question_id first in each object.

    Read only that header for non-allowlisted objects. Decode JSON bodies solely for the
    50 frozen dev IDs. The whole-file hash is checked before relying on this format.
    """
    selected = {}
    block = None
    with DATA.open("rb") as stream:
        for line in stream:
            if line == b"    {\n":
                header = next(stream)
                match = re.fullmatch(rb'        "question_id": "([^"]+)",\n', header)
                if match is None:
                    raise ValueError("Unexpected release layout")
                uid = match[1].decode()
                block = [line, header] if uid in ids else None
            elif block is not None:
                if line.rstrip() in (b"    },", b"    }"):
                    block.append(b"    }")
                    rec = json.loads(b"".join(block))
                    if uid in selected or uid != rec["question_id"]:
                        raise ValueError("Duplicate or mismatched development item")
                    selected[uid] = rec
                    block = None
                else:
                    block.append(line)
    if set(selected) != set(ids):
        raise ValueError("Incomplete development split")
    return selected


def at(raw):
    return datetime.strptime(raw, "%Y/%m/%d (%a) %H:%M")


def audit_stale(rec, markers):
    """Require two ordered, labelled user turns in answer sessions before the question."""
    old_times, new_times = [], []
    for when, sid, turns in zip(rec["haystack_dates"], rec["haystack_session_ids"], rec["haystack_sessions"], strict=True):
        if sid not in rec["answer_session_ids"] or at(when) > at(rec["question_date"]):
            continue
        for turn in turns:
            if turn["role"] == "user" and turn.get("has_answer"):
                for needle, dest in zip(markers, (old_times, new_times), strict=True):
                    if needle.casefold() in turn["content"].casefold():
                        dest.append(at(when))
    if not any(old < new for old in old_times for new in new_times):
        raise ValueError("Stale probe lacked a dated replacement before the cutoff")


def keep_or_verify(path, payload):
    try:
        with path.open("xb") as out:
            out.write(payload)
    except FileExistsError:
        if path.read_bytes() != payload:
            raise ValueError(f"Different existing freeze at {path.name}")


def main():
    split_path = EVIDENCE / "longmemeval-complete-dev-retrieval.json"
    split = json.loads(split_path.read_bytes())
    ids = split["items_frozen"]
    with DATA.open("rb") as stream:
        release = hashlib.file_digest(stream, "sha256").hexdigest()
    if release != split["dataset_sha256"] or len(set(ids)) != 50 or len(ids) != 50:
        raise ValueError("Unexpected release or development split")
    rows = dev_rows(set(ids))
    authored = (LOCAL / "authored.txt").read_bytes()
    parts = [line.split("|") for line in authored.decode("utf-8").splitlines()]
    if [p[0] for p in parts] != [str(i) for i in range(1, 51)] or any(len(p) != 6 for p in parts):
        raise ValueError("Invalid authored table or unexpected number of rows")
    stale_file = (LOCAL / "stale-markers.json").read_bytes()
    markers = json.loads(stale_file)
    if set(markers) != {p[0] for p in parts if p[-1]}:
        raise ValueError("Stale record or evidence missing")

    probes = []
    normalized_answers = set()
    positive_contains_gold = 0
    for uid, (index, *answers) in zip(ids, parts, strict=True):
        rec = rows[uid]
        abstention = uid.endswith("_abs")
        gold = str(rec["answer"])
        if not all(answers[:2]) or (abstention and (answers[2] or answers[4])):
            raise ValueError("Missing core probe or incompatible genre")
        if answers[4]:
            if rec["question_type"] != "knowledge-update":
                raise ValueError("Incompatible stale probe")
            audit_stale(rec, markers[index])
        for kind, answer in zip(KINDS, answers, strict=True):
            if not answer:
                continue
            normalized = " ".join(answer.casefold().split())
            norm_gold = " ".join(gold.casefold().split()).strip(" .")
            contains_gold = re.search(r"(?<!\w)" + re.escape(norm_gold) + r"(?!\w)", normalized) is not None
            if normalized in normalized_answers or normalized.strip(" .") == norm_gold:
                raise ValueError("Duplicate probe or unchanged reference")
            if kind != "positive" and contains_gold:
                raise ValueError("Negative contains the complete gold")
            positive_contains_gold += int(kind == "positive" and contains_gold)
            normalized_answers.add(normalized)
            probes.append(dict(item_id=uid, question_type=rec["question_type"], abstention=abstention,
                               question=rec["question"], gold_answer=gold, kind=kind, answer=answer, family="openai"))
    payload = b"".join((json.dumps(p, ensure_ascii=False, sort_keys=True) + "\n").encode() for p in probes)
    keep_or_verify(LOCAL / "probes.jsonl", payload)
    summary = dict(
        protocol="DEV-judge-probes-01", release_sha256=release, split_receipt_sha256=digest(split_path.read_bytes()),
        ordered_dev_ids_sha256=digest("\n".join(ids).encode()), curator_sha256=digest(authored), stale_evidence_sha256=digest(stale_file),
        script_sha256=digest(Path(__file__).read_bytes()), probes_sha256=digest(payload), items=len(ids),
        positive_reference_exact_after_normalization=0, positive_contains_complete_gold=positive_contains_gold,
        negative_contains_complete_gold=0, duplicate_probe_texts=0, probes=len(probes),
        counts_by_kind=dict(Counter(p["kind"] for p in probes)),
        counts_by_item_type=dict(Counter(rows[i]["question_type"] for i in ids)),
        abstention_items=sum(i.endswith("_abs") for i in ids),
        dated_old_and_new_values_checked=len(markers), model_requests_during_freeze=0,
        author="OpenAI Codex session, reference-guided curation. Original authored challenges are not human-validated labels.",
        candidate_output_or_test_records_consulted=False,
    )
    keep_or_verify(EVIDENCE / "longmemeval-dev-judge-probe-freeze.json",
                   (json.dumps(summary, indent=2, ensure_ascii=False) + "\n").encode())
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
