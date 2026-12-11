"""Verify released LongMemEval input and new temporal boundary without exposing source text."""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

from northstar_agent_memory import config
from northstar_agent_memory.eval import longmemeval as lme
from northstar_agent_memory.eval.delivery import observed


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("dataset", type=Path)
    p.add_argument("receipt", type=Path)
    args = p.parse_args()
    raw = lme.load(args.dataset)  # validates the repository's pinned release digest
    items = lme.to_items(raw)
    del raw
    counts = Counter()
    for item in items:
        prefix = observed(item.haystack,item.question_date)
        original = {m.id for s in item.haystack for m in s.messages}
        visible = {m.id for s in prefix for m in s.messages}
        future = original - visible
        counts["questions"] += 1
        counts["affected_questions"] += bool(future)
        counts["excluded_future_turns"] += len(future)
        counts["excluded_future_evidence_turns"] += len(future.intersection(item.evidence_message_ids))
        counts["source_or_turn_metadata_in_candidate"] += sum(bool(s.meta) + sum(bool(m.meta) for m in s.messages) for s in prefix)
    cfg = config.load()
    splits = lme.select(items,cfg["eval"]["longmemeval"],int(cfg["eval"]["seed"]))
    ids = {split:[i.id for i in group] for split,group in splits.items()}
    result = {"source":"https://huggingface.co/datasets/xiaowu0162/longmemeval-cleaned/resolve/main/longmemeval_s_cleaned.json",
              "release_sha256":lme.sha256_of(args.dataset),"file_bytes":args.dataset.stat().st_size,"counts":dict(counts),
              "splits":{k:len(v) for k,v in ids.items()},"overlap":len(set(ids["dev"]) & set(ids["test"])),
              "ordered_split_sha256":hashlib.sha256(json.dumps(ids,sort_keys=True).encode()).hexdigest(),
              "test_predictions_run":False,"model_calls":0}
    args.receipt.write_text(json.dumps(result,indent=2),encoding="utf-8")
    print(json.dumps(result,indent=2))


if __name__ == "__main__":
    main()
