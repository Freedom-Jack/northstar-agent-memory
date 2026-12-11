"""Replay known frozen cases on the current checkout and compare exact answerer inputs."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path

from northstar_agent_memory.eval.delivery import observed


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("snapshot",type=Path)
    p.add_argument("original_receipts",type=Path)
    p.add_argument("output",type=Path)
    args = p.parse_args()
    script = args.snapshot/"experiments/delivery-eval/run.py"
    spec = importlib.util.spec_from_file_location("frozen_delivery_driver",script)
    driver = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(driver)
    history = driver.history()
    original = {r["id"]:r for r in driver.rows(args.original_receipts/"contexts.jsonl") if r["arm"]=="northstar"}
    messages = []
    for q in driver.read(script.parent/"questions.json"):
        result = driver.supply("northstar",observed(history,q["at"]),q)
        old = original[q["id"]]
        messages.append({"id":q["id"],"same_message_ids":result.message_ids == old["message_ids"],
                         "same_context":result.text == old["text"],"context_sha256":hashlib.sha256(result.text.encode()).hexdigest()})
    import northstar_agent_memory
    driver.REPO = Path(northstar_agent_memory.__file__).resolve().parents[2]
    result = {"current_source_digest":driver.software_fingerprint(),
              "original_freeze":driver.read(args.original_receipts/"freeze.json")["candidate"],"cases":messages}
    args.output.write_text(json.dumps(result,indent=2),encoding="utf-8")
    print(sum(r["same_context"] and r["same_message_ids"] for r in messages),"/",len(messages))


if __name__ == "__main__":
    main()
