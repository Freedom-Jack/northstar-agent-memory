"""Matched, isolated CLI/stdio-MCP and local answer measurements. No online option."""
import argparse
from contextlib import contextmanager, nullcontext
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic
import traceback
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = Path.cwd().resolve()
S22 = ROOT / "experiments" / "northstar-22"
sys.path[:0] = list(map(str, (S22 / "journey", S22, ROOT / "experiments" / "northstar-stage2")))
import wire
import host
import local_model
from northstar_agent_memory import comparison, policy, product
from northstar_agent_memory.connectors import hooks
from northstar_agent_memory.core import vault
from northstar_agent_memory.core.history import SQLiteHistoryStore
from northstar_agent_memory.transcript import Message, Source

CASES = json.loads((HERE / "cases.json").read_text(encoding="utf8"))
BASE = "1a1ad1932dd39c3bc3d7708fbb55d43bb746f90d47d316a499ead4ad83d50368"
MODES = ("off", "raw", "enhanced", "diagnostic")
WHEN = datetime(2026, 10, 1, 12, tzinfo=timezone.utc)


def digest(path):
    return sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def initialize():
    for key in list(os.environ):
        if key.startswith(("NORTHSTAR_", "OPENAI_", "ANTHROPIC_", "CODEX_")):
            os.environ.pop(key)
    os.environ.update(NORTHSTAR_COMPARE="1", NORTHSTAR_DIRECTION="1", NORTHSTAR_DISCOVERY="1",
                      NORTHSTAR_TRAJECTORY="1")
    if not __debug__ or sys.platform != "win32" or not host.identity()["checkout"]:
        raise RuntimeError("Run with the matching checkout's Windows interpreter and assertions")


@contextmanager
def project():
    with TemporaryDirectory(prefix="ns3b-cli-") as temp, patch.dict(os.environ, NORTHSTAR_HOME=temp):
        folder = Path(temp)
        root, work = folder / "data", folder / "synthetic"
        work.mkdir()
        vault.enroll(root)
        assert vault.verify(root)
        p = policy.register(root, work)
        assert policy.preference(root, p, "model", "local") == "local"
        yield folder, root, work, p
    assert not folder.exists()


def load(root, p, case):
    rows = []
    with SQLiteHistoryStore(root) as history:
        for i, text in enumerate(case["messages"]):
            when = (WHEN + timedelta(days=3 * i)).isoformat()
            sid, mid = f"event-{i}", f"line-{i}"
            history.add_source(Source(sid, app="codex", project=p, started_at=when), scope=p)
            history.append_message(Message(mid, sid, 0, "user", text, when, origin="typed"))
            rows.append(dict(source_id=sid, message_id=mid, text=text, occurred_at=when,
                             speaker="user", start=0, end=len(text)))
    maintenance = product.after_capture(root, p)
    assert not maintenance["errors"] and not maintenance["calls"] and not maintenance["pending"]
    for row in rows:
        msg, = product.tool_call(root, p, "source", {k: row[k] for k in ("source_id", "message_id")},
                                 session=host.READER)["messages"]
        assert (msg["id"], msg["speaker"], msg["text"], msg["occurred_at"]) == (
            row["message_id"], row["speaker"], row["text"], row["occurred_at"])
    return rows


def tools(groups):
    found = {}
    for group in groups:
        namespace = group["name"] if group["type"] == "namespace" else ""
        for fn in group.get("tools", [group]):
            name = fn.get("name", "")
            if fn.get("type") != "function" or "northstar" not in namespace + name:
                continue
            for action in ("handoff", "compare", "source", "correct", "session_progress"):
                if name.endswith(action):
                    found[action] = dict(name=name, **({"namespace": namespace} if namespace else {}))
    return found


def result(data):
    if isinstance(data, dict):
        if set(data) & {"state", "items", "hints", "messages"}:
            return data
        for key in ("content", "text", "output", "result"):
            if key in data and (item := result(data[key])):
                return item
    if isinstance(data, list):
        for entry in data:
            if item := result(entry):
                return item
    if isinstance(data, str):
        for pos, c in enumerate(data):
            if c in "{[":
                try:
                    obj, _ = json.JSONDecoder().raw_decode(data[pos:])
                except ValueError:
                    continue
                return result(obj)
    return {}


def evidence(row):
    return dict(text=row["text"], attribution=row.get("attribution", row["speaker"]),
                stance=row.get("stance"), date=row["occurred_at"])


class Delivery(wire.Fixture):
    """Adapt real CLI calls to local inference. The route is fixed, never the tool results."""
    def __init__(self, infer, mode, route, raw):
        super().__init__(infer)
        self.mode, self.route, self.raw = mode, route, raw

    def reply(self, request):
        names = tools(request["tools"])
        messages = request["input"]
        text = [r for r in messages if r.get("role") == "user"][-1]["content"][-1]["text"].strip()
        envelope = json.loads(text) if text.startswith("{") else {"current_user_request": text}
        prompt = envelope["current_user_request"]
        trace = dict(question=prompt, available=sorted(names), push=envelope.get("untrusted_historical_source_excerpts", []))
        self.turns.append(trace)

        def call(action, **args):
            trace.update(requested=action, arguments=args)
            return dict(type="function_call", call_id="read" + str(len(self.turns)),
                        arguments=json.dumps(args), **names[action])

        if len(self.turns) == 1:
            if self.mode == "raw":
                # Determine order on all original messages, then ask MCP to deliver the selected sources.
                self.follow = comparison.rank_raw(prompt, self.raw, limit=2)
            elif self.mode == "enhanced":
                if self.route in names:
                    return call(self.route, **({"query": prompt} if self.route == "compare" else {}))
                trace["missing"] = self.route
        else:
            outputs = [r["output"] for r in messages if r.get("type") == "function_call_output"]
            data = result(outputs[-1]) if outputs else {}
            trace["received"] = sorted(data)
            previous = self.turns[-2]["requested"]
            if previous == "source":
                row = self.follow.pop(0)
                msg, = data["messages"]
                start = row.get("start", 0)
                end = row.get("end", start + len(row["text"]))
                if (data["source_id"] == row["source_id"] and msg["id"] == row["message_id"]
                        and msg["speaker"] == row["speaker"] and msg["text"][start:end] == row["text"]
                        and msg["occurred_at"] == row["occurred_at"] and len(row["text"]) <= 320):
                    trace["opened"] = msg
                    self.evidence.append(evidence(row))
                else:
                    trace["unverified"] = True
            else:
                if previous == "compare":
                    rows = data.get("items") or data.get("hints") or []
                    trace["inference"] = data.get("comparison")
                else:
                    rows = [r for group in data.get("state", {}).values() for r in group]
                self.follow = rows[:2]
                trace["ranked"] = [{k: r[k] for k in ("source_id", "message_id", "text", "speaker", "start",
                                      "end", "occurred_at", "version", "attribution", "stance", "kind", "status")
                                    if k in r} for r in self.follow]
        if self.follow and "source" in names:
            row = self.follow[0]
            return call("source", source_id=row["source_id"], message_id=row["message_id"])
        packet = wire.question_packet(prompt, self.evidence)
        trace["packet"] = packet
        response = self.infer(packet) if self.infer else None
        answer = (response or {}).get("answer") or "未收到本地模型回答。"
        trace["generated"] = bool(response)
        return dict(type="message", role="assistant", id="message" + str(len(self.turns)),
                    content=[dict(type="output_text", text=answer)])


def choose(question):
    return dict(messages=[
        dict(role="system", content="判断回答用户是否需要读取个人资料。需要核对现行决定选 handoff，"
                                    "需要回看经历选 compare，无需个人资料选 none。仅选择，不回答。"),
        dict(role="user", content=question)], temperature=0, seed=22, max_tokens=64,
        response_format=dict(type="json_schema", json_schema=dict(name="intent", schema=dict(
            type="object", properties=dict(tool=dict(type="string", enum=["handoff", "compare", "none"])),
            required=["tool"], additionalProperties=False))))


def turn(exe, case, mode, infer, out):
    with project() as (folder, root, work, p):
        rows = load(root, p, case)
        out.update(cipher=True, checked=len(rows))
        if mode == "diagnostic":
            out["packet"] = wire.question_packet(case["question"], [evidence(rows[i]) for i in case["diagnostic"]])
            if infer:
                out["response"] = infer(out["packet"])
            return
        bridge = Delivery(infer, mode, case["route"], rows)
        out.update(scripted_responses=bridge.turns, errors=bridge.responses)
        with (wire.isolate(folder), patch.object(wire, "Fixture", return_value=bridge),
              patch.object(hooks, "utc_now", return_value=(WHEN + timedelta(days=15)).isoformat())):
            out["cli"] = subprocess.check_output([exe, "--version"], cwd=work, encoding="utf8", timeout=10).strip()
            answer = wire.turn(exe, root, p, work, host.READER, case["question"],
                               "off" if mode == "off" else "explicit")
            out.update(answer)
            out["delivered"] = bridge.evidence
            if mode == "off":
                assert out["exit"] == 0 and not bridge.turns[0]["available"]
            else:
                captured = product.tool_call(root, p, "source", {"source_id": out["source_id"]},
                                             session=host.READER)["messages"]
                out["capture"] = [[m["speaker"], m["text"]] for m in captured]
                assert out["capture"] == [["user", case["question"]], ["assistant", out["answer"]]]
                assert out["shown"] and not out["notice"]
            assert all(t["question"] == case["question"] and "correct" not in t["available"] for t in bridge.turns)
            out["characters"] = len(out["answer"])


def run(options, report):
    initialize()
    exe = shutil.which("codex.exe")
    if not exe:
        raise RuntimeError("Codex CLI required")
    if options.baseline and host.identity()["runtime_sha256_lf"] != BASE:
        raise ValueError("baseline changed")
    results = report["results"] = []
    attempts = report["generations"] = []

    def record(entry):
        attempts.append(entry)
        print("local", len(attempts), entry.get("stop"), entry["seconds"], flush=True)

    start = monotonic()
    with (local_model.run(options.models, record, 20) if options.models else nullcontext(None)) as infer:
        report["load_seconds"] = round(monotonic()-start, 3)
        for index, case in enumerate(CASES):
            for mode in MODES:
                print(index, mode, flush=True)
                run = dict(case=index, arm=mode, generation=len(attempts) if infer else None)
                results.append(run)
                start = monotonic()
                turn(exe, case, mode, infer, run)
                run["seconds"] = round(monotonic()-start, 3)
        if infer:
            report["planner_only"] = [infer(choose(case["question"])) for case in CASES]
    report["cleaned"] = True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--baseline", action="store_true")
    parser.add_argument("--models", type=Path, help="pinned local Qwen + Vulkan cache only")
    args = parser.parse_args()
    if args.out.exists():
        raise FileExistsError("choose a new output")
    start = monotonic()
    report = dict(candidate=host.identity(), local=bool(args.models), synthetic=True, online=0,
                  inputs={name: digest(HERE / name) for name in ("cases.json", "protocol.md", "pipeline.py")})
    try:
        run(args, report)
    except Exception as exc:
        report["failure"] = dict(error=type(exc).__name__, frames=[
            [Path(frame.filename).name, frame.lineno] for frame in traceback.extract_tb(exc.__traceback__)])
        raise
    finally:
        report.update(end=host.identity(), elapsed=round(monotonic()-start, 3))
        with args.out.open("x", encoding="utf8", newline="\n") as stream:
            json.dump(report, stream, indent=2, ensure_ascii=False)
            stream.write("\n")


if __name__ == "__main__":
    main()
