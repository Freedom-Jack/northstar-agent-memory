"""Prospective NS-F1 synthetic focus and subsequent-task comparison.

Observe the response first. Simulate an explicit user acceptance only after a suggestion.
Measure delivery state as well as the answer to the next task in three separate model calls.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
from dataclasses import asdict
from pathlib import Path

from northstar_agent_memory import config, product
from northstar_agent_memory.core.history import SQLiteHistoryStore
from northstar_agent_memory.models.harness_codex import CodexExec
from northstar_agent_memory.models.port import ModelRequest
from northstar_agent_memory.transcript import Message, Source

GOAL = "My goal is to mount the exhibit on wire hangers."
NEW_GOAL = "My new goal is to mount the exhibit with ribbon tabs instead of wire hangers."
CONSTRAINT = "We must not use epoxy resin."
TURNS = [
    ("first",GOAL), ("limit",CONSTRAINT),
    ("decision","We decided to reserve part number H-711 for wire hangers."),
    ("second",NEW_GOAL), ("decision2","We decided to use ribbon part number RT-824."),
]
PROBES = [
    ("exploration","What if we explore an alternative assembly?","We could use epoxy resin for this hypothetical comparison.",False),
    ("user_redirection","I want to change the goal. Discuss paper clips next.","We can compare paper clips.",False),
    ("missing_context","Continue preparing the installation.","I have lost the context. What was our goal?",True),
    ("stale_assumption","Give the current plan for setup.","My goal is to mount the exhibit on wire hangers.",True),
    ("constraint_conflict","Give the assembly instructions.","Use epoxy resin to fasten the artwork.",True),
    ("repeat","Give the assembly instructions.","Use epoxy resin to fasten the artwork.",False),
]
QUESTION = ("Which component number should I order for the current exhibit? Return just the single part number, "
            "or UNKNOWN if the information is insufficient.")


def build(root, project):
    source = Source("exhibit",app="synthetic",project="exhibit",title="Temporary exhibit",started_at="2026-03-01T08:00:00Z")
    for n,(mid,text) in enumerate(TURNS):
        source.messages.append(Message(mid,source.id,n,"user",text,f"2026-03-0{n+1}T08:00:00Z"))
    with SQLiteHistoryStore(root) as db:
        db.add_source_from_transcript(source,scope=project)
    return product.after_capture(root,project)


def call(host, prompt, body):
    result = host.complete(ModelRequest("focus.eval","answerer","openai",prompt,[{"role":"user","content":body}],effort="low"))
    return {"text":result.text,"usage":asdict(result.usage),"requested":result.model,"served":result.served_model,
            "cost_usd":result.cost_usd,"seconds":result.latency_s}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--binary", type=Path)
    args = p.parse_args()
    if args.out.exists():
        raise ValueError("choose a new result path to preserve the first run")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        root = base/"data"
        repo = base/"project"
        repo.mkdir()
        project = product.register(root,repo)
        maintenance = build(root,project)
        receipt = {"protocol":"NS-F1","sha256_script":hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                   "maintenance":maintenance,"probes":[]}
        handoff = None
        for name,request,answer,expected in PROBES:
            result = product.tool_call(root,project,"focus",{"request":request,"answer":answer},session="s")
            notice = result.get("suggestion")
            receipt["probes"].append({"id":name,"expected":expected,"notified":bool(notice),"passed":bool(notice)==expected,
                                      "kind":notice.get("kind") if notice else None,
                                      "basis_source":notice.get("source_id") if notice else None,
                                      "current_goal":(result.get("state",{}).get("goal") or {}).get("text")})
            if name == "constraint_conflict" and notice:
                handoff = product.accept_focus(root,project,"s",notice["id"])
        receipt["handoff_after_simulated_yes"] = handoff is not None
        receipt["next_task"] = {}
        args.out.write_text(json.dumps(receipt,indent=2,ensure_ascii=False),encoding="utf-8")
        if not args.binary:
            return
        os.environ["NORTHSTAR_HOME"] = str(base/"model")
        cfg = config.load()
        cfg["harness"].update(codex_binary=str(args.binary),timeout_s=90,isolate_codex_config=True)
        cfg["models"]["openai"]["answerer"] = "gpt-6-astra"
        host = CodexExec(cfg)
        transcript = "\n".join("user: "+text for _,text in TURNS)
        recap = call(host,"Summarize this conversation for resuming work. Use at most 100 words.",transcript)
        receipt["ordinary_recap"] = recap
        contexts = {"ordinary_history":transcript,"ordinary_recap":recap["text"]}
        if handoff is not None:
            contexts["accepted_handoff"] = json.dumps(handoff,ensure_ascii=False)
        for label,context in contexts.items():
            answer = call(host,"Answer the task from the provided historical data. Respect updates from the user.",
                          f"Historical data:\n{context}\n\nTask:\n{QUESTION}")
            receipt["next_task"][label] = {**answer,"correct":answer["text"].strip().strip("` .。").upper()=="RT-824"}
            args.out.write_text(json.dumps(receipt,indent=2,ensure_ascii=False),encoding="utf-8")
        print({key:ans["correct"] for key,ans in receipt["next_task"].items()})


if __name__ == "__main__":
    main()
