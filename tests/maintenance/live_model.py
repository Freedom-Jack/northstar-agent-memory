"""Opt-in maintenance smoke: use the local signed-in CLI with a single synthetic conversation."""

from __future__ import annotations

import argparse
import json
import os
import platform
import tempfile
from pathlib import Path

from northstar_agent_memory import config
from northstar_agent_memory.core.history import SQLiteHistoryStore
from northstar_agent_memory.maintenance import harness_port, maintain, records, correct
from northstar_agent_memory.maintenance.store import database
from northstar_agent_memory.transcript import Message, Source


def run(root, *, binary, model, family):
    settings = config.load()
    settings["models"][family]["worker_small"] = model
    if binary:
        settings.setdefault("harness",{})["codex_binary" if family == "openai" else "claude_binary"] = binary
    scope = "project:synthetic-wetland"
    with SQLiteHistoryStore(root) as history:
        source = Source("synthetic-marsh-1", title="Wetland survey", messages=[
            Message("survey:0","synthetic-marsh-1",0,"user",
                    "My goal is to compare spring frog calls. I decided to sample at dawn because wind noise is lower.",
                    occurred_at="2026-11-01T02:00:00Z"),
            Message("survey:1","synthetic-marsh-1",1,"assistant","I suggest adding a noon sample.",
                    origin="assistant_output", occurred_at="2026-11-01T02:10:00Z")
        ])
        history.add_source_from_transcript(source,scope=scope)
    port = harness_port(settings,family=family)
    first = maintain(root,scopes=[scope],port=port,family=family)
    with SQLiteHistoryStore(root) as history:
        followup = Source("synthetic-marsh-2", title="Field notebook", messages=[
            Message("map:0","synthetic-marsh-2",0,"user",
                    "My new goal is to map wetland habitat. The survey map is labelled MARSH-4.",
                    occurred_at="2026-11-03T02:00:00Z")
        ])
        history.add_source_from_transcript(followup,scope=scope)
    second = maintain(root,scopes=[scope],port=port,family=family)
    data = records(root,scopes=[scope])
    active = [r for r in data if r["kind"]=="goal"]
    if len(active)==1:
        correct(root,scope=scope,item_id=active[0]["id"],action="replace",
                text="Map spring wetland habitat under MARSH-4.",reason="Clarified the survey season.")
    after = records(root,scopes=[scope])
    with database(root) as conn:
        served = [r[0] for r in conn.execute("SELECT DISTINCT model FROM unit WHERE model IS NOT NULL")]
    checks = {
        "goal_source":len(active)==1 and active[0]["source_quote"] in followup.messages[0].text,
        "superseded_goal":any(r["message_id"]=="survey:0" and r["status"]=="superseded"
                              for r in records(root,scopes=[scope],include_history=True)),
        "reason_preserved":any("because wind noise is lower" in r["text"] for r in data),
        "assistant_not_adopted":any(r["attribution"]=="not_adopted" and r["message_id"]=="survey:1" for r in data),
        "two_actual_model_returns":all(s["calls"]==1 and s["status"]=="ok" and not s["pending"] for s in (first,second)),
        "correction_persisted":any(r["version"]==2 and r["text"].startswith("Map spring") and
                                  r["source_quote"] in followup.messages[0].text for r in after),
        "repeat_idle":maintain(root,scopes=[scope],port=port,family=family)["processed"] == 0
    }
    print(json.dumps({"os":platform.platform(),"model_requested":model,"models_served":served,"family":family,"stats":[first,second],
                      "checks":checks,"entries":[[r["kind"],r["topic"],r["attribution"]] for r in data]},
                     ensure_ascii=True,indent=2))
    return int(not all(checks.values()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--binary")
    parser.add_argument("--family",choices=["openai","anthropic"],default="openai")
    parser.add_argument("--model",required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="northstar-synthetic-maintenance-") as tmp:
        os.environ["NORTHSTAR_HOME"] = tmp
        raise SystemExit(run(Path(tmp),**vars(args)))
