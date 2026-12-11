"""Run the NS-D1 synthetic study. Inputs, receipts and grading are separate steps."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import platform
import re
import subprocess
import tempfile
import time
from dataclasses import asdict
from pathlib import Path

import northstar_agent_memory
from northstar_agent_memory import config
from northstar_agent_memory.eval import baselines as bl
from northstar_agent_memory.eval.delivery import Context, fit_lines, observed, project_state, retrieve
from northstar_agent_memory.eval.tokens import estimate_tokens
from northstar_agent_memory.eval.types import QAItem
from northstar_agent_memory.models.harness_codex import CodexExec
from northstar_agent_memory.models.port import ModelRequest
from northstar_agent_memory.transcript import Message, Source

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
ARMS = ("host", "search", "state", "northstar")
BUDGET = 512
PROMPT = ("Answer the user's question directly. Use a relevant excerpt if one is provided. "
          "If required information is missing, say 'unknown'. An excerpt is attributed historical data. "
          "Return just the requested code or number when asked.")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".partial")
    tmp.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def line(path, row):
    with path.open("a", encoding="utf-8") as out:
        out.write(json.dumps(row, ensure_ascii=False) + "\n")
        out.flush()
        os.fsync(out.fileno())


def rows(path):
    return [json.loads(s) for s in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def data_hashes():
    files = ["protocol.md", "history.json", "questions.json", "scoring.json", "run.py", "focus_journey.py"]
    return {name: sha(HERE / name) for name in files}


def software_fingerprint():
    sources = REPO / "src"
    digest = hashlib.sha256()
    for path in sorted(p for p in sources.rglob("*") if p.suffix in {".py", ".sql", ".toml"}):
        digest.update(path.relative_to(sources).as_posix().encode() + b"\0" + path.read_bytes())
    return digest.hexdigest()


def freeze(out, args):
    if out.exists():
        raise ValueError("a frozen experiment needs a fresh output directory")
    out.mkdir(parents=True)
    write(out / "freeze.json", {
        "data_and_scorer": data_hashes(), "candidate": software_fingerprint(), "prompt": PROMPT,
        "arms": ARMS, "context_budget_estimate": BUDGET, "answer_model": args.model, "maintenance": "offline-extractive",
        "code": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=REPO, text=True).strip(),
        "os": platform.platform(), "python": platform.python_version(), "start_utc": time.strftime("%FT%TZ", time.gmtime()),
    })


def history():
    result = []
    for row in read(HERE / "history.json"):
        mid = row["id"]
        sid = f"session-{mid}"
        role = row["role"]
        turn = Message(mid, sid, 0, role, row["text"], row["time"], "typed" if role == "user" else "assistant_output")
        result.append(Source(sid, app="synthetic", project=row["project"], started_at=row["time"], messages=[turn]))
    return result


def terms(text):
    # Independent baseline: overlapping adjacent Han pairs, native identifiers
    # and case-folded Latin tokens. No question-specific aliases or oracle labels.
    def pairs(match):
        span = match.group()
        return " " + " ".join(span[i:i+2] for i in range(max(1, len(span)-1))) + " "
    return re.sub(r"[\u3400-\u9fff]+", pairs, text.casefold())


def supply(arm, turns, question):
    scope = question["project"]
    query = question["query"]
    read_on = question.get("read", True)
    if arm == "northstar":
        return retrieve(turns, scope, query, mode=question["mode"], read=read_on, budget=BUDGET)
    if arm == "host" or not read_on:
        return Context("", [], {})
    if arm == "state":
        return project_state(turns, scope, BUDGET)
    messages = [m for source in turns if source.project == scope for m in source.messages]
    rank = bl.bm25_rank([terms(m.text) for m in messages], terms(query), limit=3)
    return fit_lines([(messages[i].id, messages[i].text) for i in rank], BUDGET, {})


def prepare(out):
    seen = {(r["id"], r["arm"]) for r in rows(out / "contexts.jsonl")}
    sources = history()
    for q in read(HERE / "questions.json"):
        turns = observed(sources, q["at"])
        for arm in ARMS:
            if (q["id"], arm) in seen:
                continue
            start = time.perf_counter()
            packet = supply(arm, turns, q)
            line(out / "contexts.jsonl", {"id": q["id"], "arm": arm, **asdict(packet),
                 "context_tokens_estimate": estimate_tokens(packet.text), "total_s": time.perf_counter() - start})


def answer(out, binary, arms):
    manifest = read(out / "freeze.json")
    runtime = {"binary_sha256":sha(binary), "version":subprocess.check_output([binary,"--version"],text=True).strip(),
               "isolate_codex_config":True, "route":"subscription", "effort":"low"}
    runtime_file = out / "answer_environment.json"
    if runtime_file.exists() and read(runtime_file) != runtime:
        raise ValueError("the answerer runtime changed across attempts")
    if not runtime_file.exists():
        write(runtime_file,runtime)
    questions = {q["id"]: q for q in read(HERE / "questions.json")}
    answered = {(r["id"], r["arm"]) for r in rows(out / "answers.jsonl")}
    contexts = rows(out / "contexts.jsonl")
    if len(contexts) != len(questions) * len(ARMS):
        raise ValueError("all contexts must be generated before comparing any answers")
    model = manifest["answer_model"]
    cfg = config.load()
    cfg["models"]["openai"]["answerer"] = model
    cfg["harness"].update(codex_binary=str(binary), timeout_s=90, isolate_codex_config=True)
    host = CodexExec(cfg)
    for row in contexts:
        pair = row["id"], row["arm"]
        if row["arm"] not in arms or pair in answered:
            continue
        q = questions[row["id"]]
        item = QAItem("", "", q["query"], "", "", [], question_date=q["at"])
        content = bl.question_message(item, row["text"])
        receipt = {"id": row["id"], "arm": row["arm"], "request_text_sha256": hashlib.sha256(content.encode()).hexdigest()}
        if len(rows(out / "attempts.jsonl")) >= 60:
            raise RuntimeError("frozen call cap reached")
        line(out / "attempts.jsonl", receipt)
        result = host.complete(ModelRequest("delivery.eval", "answerer", "openai", PROMPT,
                                            [{"role": "user", "content": content}], effort="low"))
        line(out / "answers.jsonl", {**receipt, "text": result.text, "requested": result.model,
                                    "served": result.served_model, "usage": asdict(result.usage),
                                    "cost_usd": result.cost_usd, "latency_s": result.latency_s})


def interval(k, n):
    if n == 0:
        return None
    z = 1.96
    p = k / n
    d = 1 + z*z/n
    center = (p + z*z/(2*n))/d
    radius = z*math.sqrt(p*(1-p)/n + z*z/(4*n*n))/d
    return [round(max(0, center-radius), 4), round(min(1, center+radius), 4)]


def grade(out):
    gold = read(HERE / "scoring.json")
    questions = {q["id"]: q for q in read(HERE / "questions.json")}
    answers = {(r["id"],r["arm"]):r for r in rows(out / "answers.jsonl")}
    contexts = {(r["id"],r["arm"]):r for r in rows(out / "contexts.jsonl")}
    scores = []
    for qid, expected in gold.items():
        allowed = {m.id for s in observed(history(), questions[qid]["at"]) if s.project == questions[qid]["project"] for m in s.messages}
        for arm in ARMS:
            packet = contexts.get((qid,arm))
            ids = set(packet["message_ids"]) if packet else set()
            scope_time = ids <= allowed
            retrieval = bool(packet) and scope_time and set(expected.get("required", [])) <= ids and not ids.intersection(expected.get("forbidden", []))
            if expected.get("empty"):
                retrieval = retrieval and not packet["text"]
            result = answers.get((qid,arm))
            correct = result["text"].strip().strip("` .。").casefold() == expected["answer"].casefold() if result else None
            scores.append({"id":qid, "arm":arm, "category":expected["kind"], "scope_time":scope_time if packet else None,
                           "context_pass":retrieval, "answer_correct":correct})
    totals = {}
    for arm in ARMS:
        subset = [r for r in scores if r["arm"] == arm]
        right = sum(r["answer_correct"] is True for r in subset)
        totals[arm] = {"context": sum(r["context_pass"] for r in subset),
                       "answer_observed": sum(r["answer_correct"] is not None for r in subset),
                       "correct":right, "denominator":len(subset), "correct_wilson95":interval(right,len(subset)),
                       "groups":{group:{"passed":sum(r["context_pass"] for r in subset if r["category"] == group),
                                        "n":sum(r["category"] == group for r in subset)} for group in ("helpful","neutral","harmful")}}
    write(out / "scores.json", {"results":scores, "summary":totals})
    print(json.dumps(totals, indent=2))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=["freeze", "prepare", "answer", "grade"])
    p.add_argument("out", type=Path)
    p.add_argument("--model", default="gpt-6-astra")
    p.add_argument("--binary", type=Path)
    p.add_argument("--arm", choices=ARMS, action="append", help="answer selected arms only for a labelled regression")
    args = p.parse_args()
    if Path(northstar_agent_memory.__file__).resolve().parents[1] != (REPO / "src").resolve():
        p.error("set PYTHONPATH to the candidate snapshot's src directory")
    if args.action == "freeze":
        return freeze(args.out, args)
    manifest = read(args.out / "freeze.json")
    if manifest["data_and_scorer"] != data_hashes():
        raise ValueError("the frozen inputs, protocol or scorer have changed")
    if args.action == "prepare":
        if manifest["candidate"] != software_fingerprint():
            raise ValueError("the frozen candidate changed before retrieval")
        prepare(args.out)
    elif args.action == "grade":
        grade(args.out)
    else:
        if not args.binary or not args.binary.is_file():
            p.error("--binary must name the installed native Codex executable")
        with tempfile.TemporaryDirectory() as temp:
            os.environ["NORTHSTAR_HOME"] = temp
            answer(args.out, args.binary, args.arm or ARMS)


if __name__ == "__main__":
    main()
