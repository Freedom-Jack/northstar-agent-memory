"""Offline LongMemEval dev source-recall diagnostic; emit counts and opaque IDs only."""
import argparse
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import tempfile
import time

from northstar_agent_memory import config
from northstar_agent_memory.eval import baselines, longmemeval
from northstar_agent_memory.eval.delivery import observed, retrieve
from northstar_agent_memory.eval.tokens import fit_to_budget


def score(ids, gold):
    selected = set(ids)
    return {"unique_delivered":len(selected),"hits":len(selected & gold),"gold_turns":len(gold),
            "all_observable_gold":bool(gold) and gold<=selected}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("dataset",type=Path)
    p.add_argument("receipt",type=Path)
    p.add_argument("--whole-dev",action="store_true",help="include every fixed development item")
    args=p.parse_args()
    with tempfile.TemporaryDirectory(prefix="northstar-lme-dev-") as tmp:
        os.environ["NORTHSTAR_HOME"]=tmp
        cfg=config.load()["eval"]
        items=longmemeval.to_items(longmemeval.load(args.dataset))
        groups=longmemeval.select(items,cfg["longmemeval"],int(cfg["seed"]))["dev"]
        ordered=[next(i for i in groups if i.question_type==t and not i.abstention) for t in cfg["longmemeval"]["types"]]
        if args.whole_dev:
            ordered=list(groups)
        del items,groups
        receipt={"dataset_sha256":longmemeval.sha256_of(args.dataset),"script_sha256":hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                 "selection":"entire frozen development split" if args.whole_dev else "fixed first non-abstention dev item of each of four configured question types in release split order",
                 "items_frozen":[i.id for i in ordered],"source":"LongMemEval_S cleaned","budget":cfg["token_budget"],
                 "candidate":"default local maintenance and actual scoped explicit pull","model_calls":0,"records":[]}
        if args.receipt.exists():
            existing=json.loads(args.receipt.read_text(encoding="utf-8"))
            if any(existing[k]!=receipt[k] for k in ("dataset_sha256","script_sha256","items_frozen","budget")):
                raise ValueError("previous receipt differs")
            receipt=existing
        args.receipt.write_text(json.dumps(receipt,indent=2),encoding="utf-8")
        completed={r["id"] for r in receipt["records"]}
        for item in ordered:
            if item.id in completed:continue
            prefix=observed(item.haystack,item.question_date)
            # All source metadata, question labels and gold answers stay out of both retrieval calls.
            fit_input=replace(item,haystack=prefix,gold_answer="",question_type="",evidence_message_ids=[],meta={})
            rounds=baselines.all_rounds(fit_input)
            order=baselines.bm25_rank([r.text for r in rounds],item.question)
            fitted=fit_to_budget(order,cfg["token_budget"],key=lambda k:rounds[k].render()+"\n\n")
            _,ids=baselines._context_of([rounds[k] for k in sorted(fitted.blocks)],fitted)
            start=time.monotonic()
            ctx=retrieve(prefix,"study",item.question,mode="pull",read=True,budget=cfg["token_budget"])
            ids_visible={m.id for s in prefix for m in s.messages}
            gold=set(item.evidence_message_ids)&ids_visible
            n=len(set(ctx.message_ids))
            # A separate equal-turn comparator keeps at most n turns, in ranked round order.
            ranked_ids=[mid for k in order for mid in rounds[k].message_ids]
            result={"id":item.id,"type":item.question_type,"abstention":item.abstention,"visible_turns":len(ids_visible),
                    "gold_after_cutoff":len(set(item.evidence_message_ids)-gold),"product":score(ctx.message_ids,gold),
                    "bm25_budget":score(ids,gold),"bm25_equal_turns":score(ranked_ids[:n],gold),
                    "product_seconds":round(time.monotonic()-start,3)}
            receipt["records"].append(result)
            args.receipt.write_text(json.dumps(receipt,indent=2),encoding="utf-8")
            print(result,flush=True)


if __name__=="__main__":
    main()
