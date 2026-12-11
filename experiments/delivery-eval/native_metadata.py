"""Read only native session logs whose random thread IDs match this experiment's receipts."""
import argparse
import hashlib
import json
import os
import re
from datetime import date
from pathlib import Path


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--day",type=date.fromisoformat,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("receipts",type=Path,nargs="+")
    args = p.parse_args()
    targets = {}
    for receipt in args.receipts:
        data = json.loads(receipt.read_text(encoding="utf-8"))
        trials = data["trials"]
        entries = trials.items() if isinstance(trials,dict) else [(x["case"],x) for x in trials]
        for label,row in entries:
            if row.get("session_hash"):
                targets[row["session_hash"]] = {"receipt":receipt.name,"case":label}
    local = Path(os.environ.get("CODEX_HOME",Path.home()/".codex")) / "sessions" / args.day.strftime("%Y/%m/%d")
    observations = []
    for path in local.glob("*.jsonl"):
        match = re.search(r"([0-9a-f-]{36})\.jsonl$",path.name)
        token = hashlib.sha256(match[1].encode()).hexdigest() if match else ""
        if token not in targets:
            continue
        models,errors = set(),set()
        for line in path.open(encoding="utf-8"):
            row = json.loads(line)
            payload = row.get("payload",{})
            if row.get("type") == "turn_context" and re.fullmatch(r"[a-zA-Z0-9_.-]{1,80}",str(payload.get("model",""))):
                models.add(payload["model"])
            if payload.get("type") in ("function_call_output","custom_tool_call_output"):
                output = str(payload.get("output",""))
                errors.update(re.findall(r"tool call failed for `northstar/(recall|overview|source|focus|handoff)`",output))
        observations.append({**targets[token],"session_hash":token,"models_in_turn_context":sorted(models),
                             "northstar_tools_reporting_error":sorted(errors)})
    args.out.write_text(json.dumps({"matched":len(observations),"expected":len(targets),"sessions":observations},indent=2),
                        encoding="utf-8")


if __name__ == "__main__":
    main()
