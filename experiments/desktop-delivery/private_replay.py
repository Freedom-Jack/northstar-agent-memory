"""Local development replay. The sole output is numerical source coverage and cutoff counts."""
import argparse
import io
import json
import os
from pathlib import Path
import tempfile
from zipfile import ZipFile

from northstar_agent_memory import policy, product
from northstar_agent_memory.core import vault
from northstar_agent_memory.core.history import SQLiteHistoryStore
from northstar_agent_memory.retrieval import rank
from northstar_agent_memory.transcript import Source, Message


def member(archive, suffix):
    matches = [n for n in archive.namelist() if n.endswith(suffix)]
    if len(matches) != 1:
        raise ValueError("missing or ambiguous input")
    return archive.read(matches[0])


def run(bundle):
    with ZipFile(bundle) as outer, ZipFile(io.BytesIO(member(outer,"Methodology_Testcase_2026-11-07.zip"))) as packet:
        turns = sorted((json.loads(line) for line in member(packet,"03_messages.jsonl").splitlines() if line),key=lambda row:row["index"])
        cases = json.loads(member(packet,"04_evaluation_cases.json"))["checkpoints"]
    results=[]
    with tempfile.TemporaryDirectory(prefix="northstar-private-dev-") as private:
        os.environ["NORTHSTAR_HOME"]=private
        root=Path(private)/"data"
        if os.name == "nt":
            vault.enroll(root)
        else:
            # Never use temporary-test exemptions for private transcripts.
            raise RuntimeError("this private replay needs the verified Windows vault")
        project=policy.register(root,Path(private))
        sid="private-development-replay"
        seen={}
        offset=0
        for case in cases:
            cutoff=case["replay_prefix_inclusive"]
            with SQLiteHistoryStore(root) as history:
                history.add_source(Source(sid,app="private-replay"),scope=project)
                while offset<len(turns) and turns[offset]["turn_id"]<=cutoff:
                    turn=turns[offset]
                    offset+=1
                    if not turn["content_available"] or not turn["content"]:
                        continue
                    mid=turn["turn_id"]
                    history.append_message(Message(mid,sid,offset,turn["role"],turn["content"],origin="typed" if turn["role"]=="user" else "assistant_output"))
                    seen[mid]=turn["content"]
            product.after_capture(root,project)
            prompt=case["evaluation_prompt"]
            selected=product.tool_call(root,project,"recall",{"query":prompt,"mode":"pull"})["items"]
            raw=rank(prompt,[{"message_id":mid,"text":body} for mid,body in seen.items()])[:8]
            state=product.tool_call(root,project,"recall",{"query":prompt,"mode":"resume"})["items"]
            # Read reference IDs only after all three retrieval operations.
            labels=set(case["source_evidence_turn_ids"])
            eligible=labels & set(seen)
            measurements={}
            for name,rows in (("product",selected),("raw",raw),("state",state)):
                ids={row["message_id"] for row in rows}
                if ids-set(seen):
                    raise AssertionError("retrieval crossed the replay boundary")
                measurements[name]={"hits":len(ids & eligible),"returned_turns":len(ids)}
            results.append({"case":case["id"],"visible_turns":len(seen),"eligible_references":len(eligible),
                            "outside_prefix":len(labels-set(seen)),"retrieval":measurements})
    return {"purpose":"previously authored private development probes","privacy":"SQLCipher, local rules, no external model, no transcript or prompt in receipt",
            "expected":"all returned IDs within prefix, report actual overlap without a semantic pass score",
            "missing_or_unavailable_bodies":sum(not row["content_available"] for row in turns),"cases":results}


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("bundle",type=Path)
    cli.add_argument("--out",required=True,type=Path)
    args=cli.parse_args()
    receipt=run(args.bundle)
    args.out.write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8")
    print("Replay completed:",len(receipt["cases"]),"checkpoints. Numerical receipt only.")
