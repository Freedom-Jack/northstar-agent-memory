"""Fixed-thread local question routed through an isolated CLI and read-only MCP. No study action."""
import argparse
import json
from pathlib import Path
import secrets
import shutil
import sys
import threading
from time import monotonic
import traceback
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pipeline as lab
from pipeline import wire
import trial


QUESTION = "检索这里最后取多少条合适？请先回答，再根据这场对话说说我下一项最值得练什么，为什么？先别出题。"
CHANGE = "下一个练习请换成评估，架构我已经独立练过两遍了。"


def script():
    base = trial.goals()["m2"]
    return [base[0], *trial.series(75), ["u", CHANGE], *trial.series(75), *base[1:]]


def passage(i):
    actor, text = script()[i]
    return dict(message_id="main-" + str(i), speaker="user" if actor == "u" else "assistant", text=text)


def slim(data):
    state = data["state"]
    offer = data.get("suggestion") or {}
    assert not any(k in offer for k in ("id", "exercise"))
    goal = state.get("goal") or {}
    return dict(status=state["status"], goal=goal.get("text"),
                changes=[str(c.get("text")) for c in goal.get("clarifications", [])],
                priority=state.get("priority", []), excluded=state.get("excluded", []),
                coverage={k: row["stage"] for k, row in state["coverage"].items()},
                current=state.get("current_topic"), suggestion=offer)


def populate(root, project):
    original = lab.product.after_capture

    def drain(root, p):
        for _ in range(16):
            batch = original(root, p)
            assert not batch["errors"] and not batch["calls"]
            if not batch["pending"]:
                return batch
        raise RuntimeError("maintenance backlog")

    with patch.object(lab.product, "after_capture", drain):
        trial.lab.ingest(root, project, [trial.conversation(script())])
    messages = lab.product.tool_call(root, project, "source", {"source_id": "main"},
                                     session=lab.host.READER)["messages"]
    assert [[m["speaker"][0], m["text"]] for m in messages] == script()


class Bridge(wire.Fixture):
    def __init__(self, infer, mode):
        super().__init__(infer)
        self.mode = mode
        self.plan = {"raw": [0, len(script())-2, len(script())-1], "enhanced": [None], "off": []}[mode]

    def reply(self, request):
        names = lab.tools(request["tools"])
        messages = request["input"]
        prompt = [r for r in messages if r.get("role") == "user"][-1]["content"][-1]["text"].strip()
        assert prompt == QUESTION and "correct" not in names
        trace = dict(available=sorted(names), question=prompt)
        self.turns.append(trace)
        if len(self.turns) > 1:
            outputs = [r["output"] for r in messages if r.get("type") == "function_call_output"]
            received = lab.result(outputs[-1])
            if self.mode == "raw":
                row, = received["messages"]
                expected = passage(self.plan[len(self.turns)-2])
                assert (received["source_id"] == "main" and row["id"] == expected["message_id"]
                        and row["speaker"] == expected["speaker"] and row["text"] == expected["text"])
                self.evidence.append(dict(message_id=row["id"], speaker=row["speaker"], text=row["text"]))
                trace["opened"] = row
            else:
                trace["received"] = received
                self.evidence.append(slim(received))
        if len(self.turns) <= len(self.plan):
            i = self.plan[len(self.turns)-1]
            action = "session_progress" if i is None else "source"
            args = {} if i is None else dict(source_id="main", message_id=passage(i)["message_id"])
            trace.update(requested=action, arguments=args)
            return dict(type="function_call", call_id="step" + str(len(self.turns)), arguments=json.dumps(args),
                        **names[action])
        packet = trace["packet"] = wire.question_packet(QUESTION, self.evidence)
        assert len(json.dumps(self.evidence, ensure_ascii=False)) <= 1200
        response = self.infer(packet) if self.infer else None
        answer = (response or {}).get("answer") or "无本地模型回答。"
        trace["generated"] = bool(response)
        return dict(type="message", role="assistant", id="answer",
                    content=[dict(type="output_text", text=answer)])


def turn(exe, root, project, work, mode, infer, record):
    bridge = Bridge(infer, mode)
    path = "/" + secrets.token_hex(18)
    record.update(traces=bridge.turns, errors=bridge.responses)
    with wire.LoopbackHTTPServer(0, bridge.handler(path)) as server:
        daemon = threading.Thread(target=server.serve_forever, daemon=True)
        daemon.start()
        try:
            flags = wire.settings(server, path)
            if mode != "off":
                names = ["-B", "-I", "-m", "northstar_agent_memory.connectors", "serve", "--data", str(root),
                         "--project", project, "--session", lab.host.READER]
                local = dict(command=sys.executable, args=names, required=True)
                env = dict(NORTHSTAR_CURRENT_SOURCE="main", NORTHSTAR_HOME=str(root.parent),
                           NORTHSTAR_DIRECTION="1", NORTHSTAR_TRAJECTORY="1",
                           NORTHSTAR_DISCOVERY="1", NORTHSTAR_COMPARE="1")
                for key, value in [*local.items(), *(("env."+k, v) for k, v in env.items())]:
                    flags.extend(["-c", f"mcp_servers.northstar.{key}=" + json.dumps(value)])
            record.update(wire.native_cli(exe, work, QUESTION, flags))
            assert record["exit"] == 0 and record["answer"] and not record["errors"]
            assert len(bridge.turns) == len(bridge.plan)+1 and not bridge.responses
        finally:
            server.shutdown()
            daemon.join(timeout=5)


def run(args, report):
    lab.initialize()
    exe = shutil.which("codex.exe")
    records = report["runs"] = {}
    generations = report["generations"] = []
    model = lab.local_model.run(args.models, generations.append, 4) if args.models else lab.nullcontext(None)
    with lab.project() as (folder, root, work, p):
        populate(root, p)
        report.update(cipher=lab.vault.verify(root), transcript=len(script()))
        with model as infer:
            for mode in ("off", "raw", "enhanced"):
                print(mode, flush=True)
                record = records[mode] = {}
                separate = folder / mode
                separate.mkdir()
                with wire.isolate(separate):
                    record["cli"] = lab.subprocess.check_output([exe, "--version"], cwd=work, encoding="utf8",
                                                               stderr=lab.subprocess.DEVNULL).strip()
                    turn(exe, root, p, work, mode, infer, record)
            evidence = [passage(i) for i in (0, 151, len(script())-2, len(script())-1)]
            assert len(json.dumps(evidence, ensure_ascii=False)) <= 1200
            packet = wire.question_packet(QUESTION, evidence)
            records["diagnostic"] = dict(packet=packet, response=infer(packet) if infer else None)
        with lab.policy.settings(root) as db:
            report["offers_after"] = db.execute("SELECT COUNT(*) FROM direction_offer").fetchone()[0]
        assert not report["offers_after"]
    report["cleaned"] = not folder.exists()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--models", type=Path)
    args = ap.parse_args()
    if args.out.exists():
        ap.error("new output required")
    start = monotonic()
    report = dict(candidate=lab.host.identity(), synthetic=True, online=0,
                  inputs={name: lab.digest(lab.HERE / name) for name in ("progress.py", "progress-protocol.md")})
    try:
        run(args, report)
    except Exception as exc:
        report["failure"] = dict(error=type(exc).__name__, frames=[
            [Path(frame.filename).name, frame.lineno] for frame in traceback.extract_tb(exc.__traceback__)])
        raise
    finally:
        report.update(end=lab.host.identity(), seconds=round(monotonic()-start, 3))
        with args.out.open("x", encoding="utf8", newline="\n") as stream:
            json.dump(report, stream, indent=2, ensure_ascii=False)
            stream.write("\n")
