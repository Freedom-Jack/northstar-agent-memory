"""Size the frozen LongMemEval study without reading semantic answers or generating text.

Use an installed project environment. The optional standalone tokenizer counts B0
user messages offline. No inference, predictions or semantic labels are produced.
"""

import argparse
import hashlib
import json
import math
import re
import statistics
import subprocess
from collections import Counter
from dataclasses import replace
from pathlib import Path

from northstar_agent_memory import config
from northstar_agent_memory.eval import baselines, longmemeval, runner
from northstar_agent_memory.eval.delivery import observed
from northstar_agent_memory.eval.tokens import estimate_tokens
from northstar_agent_memory.eval.types import QAItem

CORPUS = "d6f21ea9d60a0d56f34a05b609c79c88a451d2ae03597821ea3d5a9678c3a442"
SPLIT = "8fd4b297557ce5951b5ddba931fa2dc4ba59e2afd0851eb9832d4b1d608426dd"
QWEN_GGUF = "7485fe6f11af29433bc51cab58009521f205840f5b4ae3a32fa7f92e8534fdf5"
ARMS = ("none", "B0", "B1", "B2", "B3", "B4", "state", "northstar")


def checksum(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def records(path):
    # CORPUS fixes this pretty-printed layout. Never decode a reference value.
    record = None
    removed = 0
    with path.open("rb") as file:
        for line in file:
            stripped = line.rstrip()
            if stripped == b"    {":
                record = bytearray(b"{\n")
            elif stripped in (b"    },", b"    }"):
                record.extend(b"}")
                row = json.loads(record)
                if row.get("answer") != "[omitted]":
                    raise ValueError("reference field was not redacted")
                yield row
                record = None
            elif record is not None:
                if line.lstrip().startswith(b'"answer":'):
                    comma = b"," if stripped.endswith(b",") else b""
                    record.extend(b'"answer":"[omitted]"' + comma + b"\n")
                    removed += 1
                else:
                    record.extend(line)
    if removed != 500:
        raise ValueError("unexpected reference field layout")


def span(values):
    return {
        "min": min(values),
        "median": statistics.median(values),
        "max": max(values),
        "sum": sum(values),
        "above_32768": sum(value > 32768 for value in values),
        "above_131072": sum(value > 131072 for value in values),
    }


def qwen_lengths(tokenizer, gguf, prompts):
    # A reserved token separates independent BPE runs. Keep all public inputs off argv.
    boundary = "<|endoftext|>"
    if any(boundary in prompt for prompt in prompts):
        raise ValueError("reserved delimiter appears in an input")
    cmd = [
        str(tokenizer), "--offline", "--device", "none", "--gpu-layers", "0",
        "-m", str(gguf), "--stdin", "--ids", "--no-bos",
    ]
    raw = subprocess.run(
        cmd, input=boundary.join(prompts).encode(), capture_output=True, timeout=120, check=True
    )
    data = re.search(rb"(?m)^\[([0-9,\s]+)\]", raw.stdout)
    if not data:
        raise ValueError("tokenizer did not return IDs")
    segments = re.split(rb"(?:^|,\s*)151643(?=,|$)", data[1])
    if len(segments) != len(prompts):
        raise ValueError("tokenizer lost a prompt boundary")
    return [segment.strip(b" \r\n,").count(b",") + 1 for segment in segments]


def main(path, tokenizer=None, gguf=None):
    if checksum(path) != CORPUS:
        raise ValueError("unexpected release checksum")
    if gguf and checksum(gguf) != QWEN_GGUF:
        raise ValueError("unexpected Qwen vocabulary file")

    cfg = config.defaults()["eval"]
    metadata = [
        QAItem(
            row["question_id"], "longmemeval_s", "", "", row["question_type"], [],
            abstention=row["question_id"].endswith("_abs"),
        )
        for row in records(path)
    ]
    groups = longmemeval.select(metadata, cfg["longmemeval"], cfg["seed"])
    ids = {split: [item.id for item in items] for split, items in groups.items()}
    if hashlib.sha256(json.dumps(ids, sort_keys=True).encode()).hexdigest() != SPLIT:
        raise ValueError("frozen split changed")
    split_of = {item_id: split for split, group in ids.items() for item_id in group}
    b0_groups = {
        "dev": set(ids["dev"]),
        "test": {item.id for item in longmemeval.b0_subset(groups["test"], cfg["longmemeval"])},
    }
    totals = {split: {arm: Counter() for arm in ARMS} for split in groups}
    estimated_lengths = {split: [] for split in groups}
    exact_lengths = {split: [] for split in groups}
    sessions = Counter()
    unique_blocks = {split: set() for split in groups}
    batch = []

    def flush():
        if batch:
            lengths = qwen_lengths(tokenizer, gguf, [prompt for _, prompt in batch])
            for (split, _), length in zip(batch, lengths, strict=True):
                exact_lengths[split].append(length)
            batch.clear()

    for row in records(path):
        split = split_of.get(row["question_id"])
        if split is None:
            continue
        item = longmemeval.to_items([row])[0]
        item = replace(item, haystack=observed(item.haystack, item.question_date), split=split)
        blocks = [
            baselines.render_turns(session.id, session.started_at, session.messages)
            for session in item.haystack
        ]
        sessions[split] += len(blocks)
        unique_blocks[split].update(hashlib.sha256(block.encode()).digest() for block in blocks)
        for arm in ARMS:
            if arm == "B0" and item.id not in b0_groups[split]:
                continue
            counter = totals[split][arm]
            counter["predictions"] += 1
            for call in runner._calls_for(arm, item, cfg["token_budget"]):
                counter["calls"] += 1
                counter["estimated_input"] += call.input_tokens
                counter["estimated_output"] += call.output_tokens
        if item.id in b0_groups[split]:
            if sum(estimate_tokens(block + "\n\n") for block in blocks) > baselines.DEFAULT_MAX_CONTEXT:
                raise ValueError("runner would shorten a full-history input")
            prompt = baselines.question_message(item, "\n\n".join(blocks))
            estimated_lengths[split].append(estimate_tokens(prompt))
            if tokenizer:
                batch.append((split, prompt))
                if len(batch) >= 5:
                    flush()
    flush()

    results = {}
    for split, counts in totals.items():
        rows = sum(count["predictions"] for count in counts.values())
        results[split] = {
            "items": len(ids[split]),
            "B0_items": len(b0_groups[split]),
            "visible_sessions": sessions[split],
            "unique_B4_serialized_session_inputs": len(unique_blocks[split]),
            "B0_question_user_message_chars_per_token_estimate": span(estimated_lengths[split]),
            "arms": counts,
            "B0_question_user_message_Qwen_tokenizer": span(exact_lengths[split]) if tokenizer else None,
            "prediction_rows": rows,
            "minimum_one_call_per_prediction_plus_B4_build": rows + sessions[split],
            "planned_calls_with_four_B2_steps": sum(count["calls"] for count in counts.values()),
            "nominal_batches_for_all_predictions_at_eight": math.ceil(rows / 8),
        }
    return {
        "corpus_sha256": CORPUS,
        "split_sha256": SPLIT,
        "source": "repository runner preflight plus observed prefixes",
        "context_budget": cfg["token_budget"],
        "includes_state": True,
        "model_calls": 0,
        "gold_answer_fields_decoded": 0,
        "tokenizer_gguf_sha256": QWEN_GGUF if tokenizer else None,
        "estimator_output_budget_per_answer": runner.ANSWER_OUT_TOKENS,
        "results": results,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--tokenizer", type=Path)
    parser.add_argument("--gguf", type=Path)
    options = parser.parse_args()
    if bool(options.tokenizer) != bool(options.gguf):
        parser.error("supply both the local vocabulary counter and its model")
    print(json.dumps(main(options.dataset, options.tokenizer, options.gguf), indent=2))
