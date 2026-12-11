"""Run two actual plan-backed Codex sessions over a fresh local profile; log aggregate evidence only."""

import json
import os
import secrets
import tempfile
from pathlib import Path

from northstar_agent_memory import product
from northstar_agent_memory.connectors.codex_run import run_turn


def main():
    with tempfile.TemporaryDirectory(prefix="northstar-real-sessions-") as tmp:
        profile, workspace = Path(tmp) / "data", Path(tmp) / "fictional"
        workspace.mkdir()
        os.environ["NORTHSTAR_HOME"] = tmp
        p = product.register(profile, workspace)
        nonce = "COBALT-" + secrets.token_hex(5)
        one = run_turn(profile, p, workspace, "synthetic-first",
                       f"I decided to use release identifier {nonce} for our fictional atlas. Acknowledge briefly.")
        prior = product.tool_call(profile, p, "source", {"source_id": one["source_id"]})["messages"]
        two = run_turn(profile, p, workspace, "synthetic-second",
                       "Use the Northstar overview to find our earlier atlas release decision, then open its source "
                       "with the Northstar source tool. Answer with that release identifier. Use only Northstar tools.")
        report = {"journey": "two new signed-in read-only Codex exec sessions", "version": 1, "data": "synthetic",
                  "first_source_roles": [m["speaker"] for m in prior],
                  "first_output_persisted": prior[-1]["text"] == one["answer"], "same_profile": True,
                  "different_host_threads": bool(one["host_thread"]) and one["host_thread"] != two["host_thread"],
                  "second_answer_contains_unseen_value": nonce in two["answer"], "served_model": "not reported",
                  "first_calls": one["calls"], "second_calls": two["calls"], "pushed": [one["pushed_count"],two["pushed_count"]],
                  "seconds": [one["elapsed_seconds"], two["elapsed_seconds"]], "usage": [one["usage"],two["usage"]]}
        found = {c["tool"] for c in two["calls"] if c["success"]}
        passed = (report["first_source_roles"] == ["user", "assistant"] and report["first_output_persisted"] and
                  report["different_host_threads"] and report["second_answer_contains_unseen_value"] and {"overview", "source"} <= found)
        print(json.dumps({**report, "passed": passed}, indent=2))
        return int(not passed)


if __name__ == "__main__":
    raise SystemExit(main())
