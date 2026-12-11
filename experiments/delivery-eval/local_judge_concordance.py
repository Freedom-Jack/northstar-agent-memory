"""Compare the frozen local QA judge with the original exact-match scoring on all 48 existing D3 answers."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import random
import secrets
import socket
import subprocess
import sys
import tempfile
import time
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import local_judge_trial as trial


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=("freeze", "measure"))
    for name in ("assets", "wheel", "cache", "freeze", "result"):
        p.add_argument(name, type=Path)
    args = p.parse_args()
    here = Path(__file__).resolve().parent
    first = here / "evidence/local-judge-qwen4b-freeze.json"
    prior = json.loads(first.read_text())
    fixed = here / "evidence/NS-D3-candidate-03"
    inputs = {"answers": fixed/"answers.jsonl", "questions": here/"confirmation/questions.json",
              "targets": here/"confirmation/scoring.json", "deterministic_labels": fixed/"scores.json",
              "original_host": fixed/"answer_environment.json"}
    root = args.assets.resolve()
    gguf = root / "Qwen3-4B-Q4_K_M.gguf"
    archive = root / "llama-b13171-bin-win-vulkan-x64.zip"
    binary = root / "runtime/llama-server.exe"
    if (trial.sha(args.wheel), trial.sha(gguf), trial.sha(archive), trial.sha(binary), trial.sha(here/"local_judge_trial.py")) != (
        prior["wheel_sha256"], prior["weights_sha256"], prior["runtime_zip_sha256"], prior["server_sha256"], prior["driver_sha256"]):
        raise RuntimeError("candidate artifact differs from prior frozen calibration")
    with ZipFile(archive) as z:
        if any((root/"runtime"/n).read_bytes()!=z.read(n) for n in z.namelist() if n.lower().endswith((".dll",".exe"))):
            raise RuntimeError("native files changed")
    spec = {"type": "known-case concordance only; all 48 original signed-in D3 responses including repeats between arms",
            "driver_sha256": trial.sha(Path(__file__)), "original_calibration_freeze_sha256": trial.sha(first),
            "inputs": {k:trial.sha(v) for k,v in inputs.items()}, "judge": prior["judge_model"], "batch":trial.BATCH,
            "seed":trial.SEED, "input_rule":"question and exact target; generic QA rule; all D3 questions have a known target",
            "metric":"counts of agreement, true and false acceptance/rejection vs original exact-answer rule; no acceptance threshold or retuning",
            "limits":"12 shared questions and repeated short strings; no new answers and no extrapolation to public benchmark"}
    if args.stage == "freeze":
        trial.write_new(args.freeze,{**spec,"frozen_utc":datetime.now(timezone.utc).isoformat()})
        return
    saved = json.loads(args.freeze.read_text())
    if any(saved[k] != v for k,v in spec.items()) or args.result.exists():
        raise RuntimeError("different trial or final result exists")
    questions = {r["id"]:r["query"] for r in json.loads(inputs["questions"].read_text(encoding="utf-8"))}
    targets = json.loads(inputs["targets"].read_text(encoding="utf-8"))
    answers = [json.loads(s) for s in inputs["answers"].read_text(encoding="utf-8").splitlines()]
    pairs = {(r["id"],r["arm"]) for r in answers}
    if len(answers)!=48 or len(pairs)!=48 or len(questions)!=12 or set(targets)!=set(questions):
        raise RuntimeError("D3 cohort is incomplete")
    if {r["requested"] for r in answers} != {"gpt-6-astra"}:
        raise RuntimeError("unexpected answer provenance")
    args.cache.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(prefix="ns-qwen-concordance-") as t:
        folder=Path(t).resolve()
        with ZipFile(args.wheel) as z:
            z.extractall(folder/"wheel")
        sys.path.insert(0,str(folder/"wheel"))
        os.environ["NORTHSTAR_HOME"]=str(folder/"synthetic")
        from northstar_agent_memory.eval import judge as jd
        from northstar_agent_memory.eval.types import QAItem,Prediction
        if jd.prompt_hash(trial.BATCH)!=prior["release_prompt_hash"]:
            raise RuntimeError("calibrated prompt differs")
        with socket.socket() as listener:
            listener.bind(("127.0.0.1",0))
            port=listener.getsockname()[1]
        key=secrets.token_urlsafe(32)
        keyfile=folder/"key"
        keyfile.write_text(key+"\n",encoding="ascii")
        client=trial.LoopbackPort(args.cache,key,port,trial.sha(args.freeze))
        cmd=[str(binary),"--offline","--host","127.0.0.1","--no-webui","--alias",trial.MODEL,"--model",str(gguf),
             "--ctx-size",str(trial.CONTEXT),"--parallel","1","--threads","6","--device","Vulkan1","--n-gpu-layers","99",
             "--seed",str(trial.SEED),"--reasoning-budget","0","--port",str(port),"--api-key-file",str(keyfile)]
        env={k:os.environ[k] for k in ("SystemRoot","WINDIR","TEMP","TMP","LOCALAPPDATA","USERPROFILE","PATH") if k in os.environ}
        env.update(HF_HUB_OFFLINE="1",LLAMA_ARG_OFFLINE="1")
        start=time.monotonic()
        with (args.cache/"server.log").open("wb") as log:
            proc=subprocess.Popen(cmd,cwd=folder,env=env,stdout=log,stderr=log,creationflags=subprocess.CREATE_NO_WINDOW)
            try:
                for _ in range(240):
                    if proc.poll() is not None:
                        raise RuntimeError("private inference service stopped")
                    try:
                        if client.api("/health").get("status")=="ok":
                            break
                    except (TimeoutError,OSError):
                        pass
                    time.sleep(.5)
                else:
                    raise TimeoutError("local model load timed out")
                if trial.MODEL not in {r["id"] for r in client.api("/v1/models")["data"]}:
                    raise RuntimeError("different served model")
                judge=jd.QAJudge(client,"qwen",batch_size=trial.BATCH)
                random.Random(trial.SEED).shuffle(answers)
                pending=list(answers)
                labels={}
                while pending:
                    take=jd.pick_batch(pending,trial.BATCH,lambda r:r["id"])
                    batch=[pending[i] for i in take]
                    pending=[r for i,r in enumerate(pending) if i not in take]
                    pairs_for_judge=[]
                    for r in batch:
                        qid=r["id"]
                        item=QAItem(qid,"NS-D3",""+questions[qid],targets[qid]["answer"],"single-session-user",[])
                        proposal=Prediction(qid,"anonymous",r["text"],meta={"family":"openai"})
                        pairs_for_judge.append((item,proposal))
                    for row,judgment in zip(batch,judge.judge_many(pairs_for_judge),strict=True):
                        labels[row["id"],row["arm"]]=judgment.outcome=="correct"
            finally:
                if proc.poll() is None:proc.terminate()
                proc.wait(timeout=20)
    exact={(r["id"],r["arm"]):r["answer_correct"] for r in json.loads(inputs["deterministic_labels"].read_text())["results"]}
    if labels.keys()!=exact.keys() or labels.keys()!=pairs:
        raise RuntimeError("pairing error")
    counts=Counter((exact[k],v) for k,v in labels.items())
    data={"protocol_sha256":trial.sha(args.freeze),"checked":len(labels),"questions":len(questions),
          "agree":sum(exact[k]==v for k,v in labels.items()),"true_accept":counts[True,True],"false_accept":counts[False,True],
          "true_reject":counts[False,False],"false_reject":counts[True,False],"local_requests":len(client.cache),
          "external_requests":0,"new_answerer_calls":0,"final_test_items_read":0,"wall_seconds":round(time.monotonic()-start,3),
          "input_tokens":sum(r["usage"]["prompt_tokens"] for r in client.cache.values()),
          "output_tokens":sum(r["usage"]["completion_tokens"] for r in client.cache.values()),
          "scoring_ledger_sha256":trial.sha(client.ledger)}
    trial.write_new(args.result,data)
    print(json.dumps(data,indent=2))


if __name__=="__main__":
    main()
