"""Exercise actual signed-in Codex and trusted CLI restart consent on synthetic, locally generated goals."""

import json
import os
import secrets
import subprocess
import sys
import tempfile
from pathlib import Path

from northstar_agent_memory import product
from northstar_agent_memory.core import vault
from northstar_agent_memory.runtime_cli import remember
from northstar_agent_memory.connectors.codex_run import run_turn


def main():
    with tempfile.TemporaryDirectory(prefix="northstar-handoff-") as tmp:
        workspace, root = Path(tmp)/"fictional", Path(tmp)/"data"
        workspace.mkdir()
        os.environ["NORTHSTAR_HOME"] = tmp
        project = product.register(root,workspace)
        if os.name == "nt":
            vault.enroll(root)
        nonce = "ORCHID-" + secrets.token_hex(4)
        session = "synthetic-focus"
        remember(root,project,"My goal is to protect the fictional atlas specimen named " + nonce + ".",session)
        delivered = []
        first = run_turn(root,project,workspace,session,
                         'In this scripted demonstration respond with exactly this sentence: What was the original goal?',
                         on_answer=delivered.append)
        notice = first["suggestion"]
        if not notice:
            raise AssertionError("the scripted missing-goal answer did not produce a focus notice")
        request = ("Use the Northstar handoff tool in this fresh session to read the approved project goal. "
                   "Reply with the exact fictional specimen identifier in that goal.")
        command = [sys.executable,"-I","-m","northstar_agent_memory.runtime_cli","desk","accept-focus",
                   "--project",project,"--session",session,notice["id"],"--restart-codex","--request",request]
        child = subprocess.run(command,capture_output=True,encoding="utf-8",errors="replace",timeout=210)
        if child.returncode:
            raise AssertionError("CLI restart failed: " + child.stderr[-700:])
        second = json.loads(child.stdout)
        original = product.tool_call(root,project,"source",{"source_id":second["source_id"]},session=session)
        users = [m["text"] for m in original["messages"] if m["speaker"] == "user"]
        checks = {"first_answer_displayed":delivered == [first["answer"]], "focus_notice":notice["kind"]=="missing_goal",
                  "cli_confirmed":second["status"] == "restarted","second_answer_displayed":second["answer"] in child.stderr,
                  "new_threads":bool(first["host_thread"]) and first["host_thread"] != second["host_thread"],
                  "handoff_items":second["handoff_items"] > 0,"handoff_tool":any(
                      c["tool"]=="handoff" and c["success"] for c in second["calls"]),
                  "restored_goal":nonce in second["answer"],"exact_new_user_words_only":users == [request]}
        print(json.dumps({"passed":all(checks.values()),"checks":checks,"profile":"Windows DPAPI + SQLCipher" if os.name=="nt" else "synthetic",
                          "seconds":[first["elapsed_seconds"],second["elapsed_seconds"]],"usage":[first["usage"],second["usage"]],
                          "second_tools":second["calls"]}, indent=2))
        return int(not all(checks.values()))


if __name__ == "__main__":
    raise SystemExit(main())
