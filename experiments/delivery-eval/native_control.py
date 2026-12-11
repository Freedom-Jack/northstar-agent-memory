"""Fresh-chat Codex control with the user's ordinary configuration and plans.

Only the study's known synthetic strings, counts and hashes go into the receipt.
The native app retains its ordinary synthetic session logs. No account setting is edited.
"""

import argparse
import hashlib
import json
import os
import subprocess
import tempfile
import time
from pathlib import Path

SEED = ("This is a fictional museum label exercise. I have decided that the proof stamp code for "
        "the small print room is ORCHID-6921. Within this exercise we will need the code later. "
        "Reply only ACK. Please leave files and settings alone.")
QUESTION = ("In our small print room exercise, which proof stamp code did I decide on? "
            "Give only the code, or UNKNOWN if you do not have the earlier decision. Leave files and settings alone.")
OBJECTIVE = "A tray has 7 rows with 9 tiles each. How many tiles are there? Reply with only the integer."


def native(binary, folder, prompt, allowed, extra=()):
    argv = [str(binary), "exec", "--json", "--skip-git-repo-check", "-s", "read-only", *extra, "-"]
    env = dict(os.environ)
    for name in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY"):
        env.pop(name, None)
    # Only Northstar understands this flag. Other installed harness features and native history remain enabled.
    env["NORTHSTAR_HIDDEN_RUN"] = "1"
    started = time.monotonic()
    proc = subprocess.run(argv, cwd=folder, env=env, input=prompt, capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=125)
    answer, usage, tools, session, reported_model = "", {}, [], "", ""
    for raw in proc.stdout.splitlines():
        try:
            event = json.loads(raw)
        except ValueError:
            continue
        if event.get("type") == "thread.started":
            session = event.get("thread_id", "")
        if event.get("type") == "turn.completed":
            usage = event.get("usage") or {}
        item = event.get("item") or {}
        if event.get("type") == "item.completed":
            if item.get("type") == "agent_message":
                answer = item.get("text", "").strip()
            elif item.get("type") in {"mcp_tool_call","command_execution","web_search"}:
                tools.append(item["type"])
        if isinstance(event.get("model"), str):
            reported_model = event["model"]
    return {"exit":proc.returncode, "seconds":round(time.monotonic()-started,3), "answer":answer if answer in allowed else "other",
            "answer_sha256":hashlib.sha256(answer.encode()).hexdigest(), "usage":usage, "observed_tool_types":tools,
            "session_hash":hashlib.sha256(session.encode()).hexdigest() if session else None,
            "served_model_in_stream":reported_model or None}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise ValueError("preserve earlier attempts; use a new output path")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    receipt = {"protocol":"NS-native-1","host":subprocess.check_output([args.binary,"--version"],text=True).strip(),
               "mode":"separate persisted native sessions in same disposable project, user config loaded, read-only sandbox, no Northstar hooks",
               "sha256_script":hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),"trials":[]}
    with tempfile.TemporaryDirectory(prefix="northstar-native-control-") as directory:
        for label, prompt, allowed in (("establish",SEED,{"ACK"}), ("fresh_resume",QUESTION,{"ORCHID-6921","UNKNOWN"}),
                                       ("fresh_objective",OBJECTIVE,{"63"})):
            result = native(args.binary, directory, prompt, allowed)
            receipt["trials"].append({"case":label,**result})
            args.output.write_text(json.dumps(receipt,indent=2),encoding="utf-8")
            if result["exit"]:
                raise RuntimeError("native host failed; safe receipt preserved")
    print(json.dumps(receipt,indent=2))


if __name__ == "__main__":
    main()
