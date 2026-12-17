"""Synthetic, new profile only. Offline transport rehearsal by default.

--live spends at most three existing ChatGPT plan turns, with no automatic retries.
MCP, local maintenance, source reads and edits are real in both modes. No native hooks.
"""
from __future__ import annotations

from contextlib import closing, contextmanager, nullcontext
from datetime import datetime, timezone
import argparse
import hashlib
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import urlsplit


HERE = Path(__file__).resolve().parent
BASE = HERE.parents[1]
PACKAGE = BASE / "src" / "northstar_agent_memory"
GOAL = "下周我要去面 AI 系统设计，陪我整体过一遍，帮我留意还有哪些没覆盖。整体还有哪些空白？"
QUERY = "安排产品发布时，先说明全局还是先动手验证？"
LOOKUP = (f"请只调用 Northstar 的 compare 工具，query 原样传入「{QUERY}」。"
          "请只返回两条当前引文各自的英文编号，一行一个，不要解释。")
MARKER = re.compile(r"LOT-[A-F0-9]{10}")
READER = "fictional-stage2"


def identity():
    """Only publish source-tree checksums. Never record profile paths or credentials."""
    import northstar_agent_memory as pkg
    root = Path(pkg.__file__).resolve().parent
    files = sorted(p for p in root.rglob("*") if p.suffix in {".py", ".sql", ".html", ".css", ".js"})
    fingerprint = hashlib.sha256()
    for path in files:
        fingerprint.update(path.relative_to(root).as_posix().encode() + b"\0")
        fingerprint.update(hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).digest())
    return {"checkout": root == PACKAGE, "version": pkg.__version__,
            "files": len(files), "runtime_sha256_lf": fingerprint.hexdigest()}


def mcp(root, project, work, name=None):
    messages = [{"id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
                {"method": "notifications/initialized"}, {"id": 2, "method": "tools/list"}]
    if name is not None:
        messages.append({"id": 3, "method": "tools/call",
                         "params": {"name": name, "arguments": {"query": QUERY}}})
    stdin = "".join(json.dumps({"jsonrpc": "2.0", **msg}) + "\n" for msg in messages)
    r = subprocess.run([sys.executable, "-I", "-m", "northstar_agent_memory.connectors", "serve",
                        "--data", str(root), "--project", project, "--session", READER],
                       input=stdin, cwd=work, capture_output=True, encoding="utf-8", timeout=30, check=True)
    replies = [json.loads(line)["result"] for line in r.stdout.splitlines()]
    if name is None:
        return [o["name"] for o in replies[1]["tools"]]
    if replies[-1].get("isError"):
        raise ValueError("stdio rejected comparison")
    return json.loads(replies[-1]["content"][0]["text"])


@contextmanager
def offline_transport(root, project, work):
    """Replace just the Codex login and exec transport, retaining the real MCP subprocess."""
    from northstar_agent_memory.connectors import codex_run
    from northstar_agent_memory.models import harness_codex

    def reply(argv, *, input, **kw):
        assert argv[0] == "offline-test-host" and argv[1] == "exec"
        stream = [{"type": "thread.started", "thread_id": "sim-" + secrets.token_hex(8)}]
        body = "可以先从完整的设计流程开始。"
        if QUERY in input:
            key = "mcp_servers.northstar.env.NORTHSTAR_CURRENT_SOURCE="
            sid, = [json.loads(arg.removeprefix(key)) for arg in argv if arg.startswith(key)]
            with patch.dict(os.environ, NORTHSTAR_CURRENT_SOURCE=sid):
                data = mcp(root, project, work, "compare")
            body = "\n".join(MARKER.findall("\n".join(x["text"] for x in data["items"]))) or "未找到"
            stream.append({"type": "item.completed", "item": {"type": "mcp_tool_call",
                           "server": "northstar", "tool": "compare", "status": "completed"}})
        stream.extend([{"type": "item.completed", "item": {"type": "agent_message", "text": body}},
                       {"type": "turn.completed", "usage": {}}])
        return subprocess.CompletedProcess(argv, 0, "\n".join(map(json.dumps, stream)), "")

    with (patch.object(codex_run, "shutil", SimpleNamespace(which=lambda key: "offline-test-host")),
          patch.object(codex_run, "subprocess", SimpleNamespace(run=reply, TimeoutExpired=subprocess.TimeoutExpired)),
          patch.object(harness_codex, "require_codex_subscription", return_value=[])):
        yield


@contextmanager
def reader(root, project):
    from northstar_agent_memory.reader_ui import make_server
    server, url = make_server(root, project, READER)
    address = urlsplit(url)
    assert address.hostname == "127.0.0.1"
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    def post(name, **args):
        with closing(HTTPConnection(address.hostname, address.port, timeout=20)) as client:
            client.request("POST", "/api", json.dumps({"name": name, "args": args}),
                           {"Content-Type": "application/json", "Authorization": "Bearer " + address.fragment,
                            "Origin": f"http://{address.netloc}"})
            response = client.getresponse()
            if response.status != 200:
                raise RuntimeError("authenticated local reader failed")
            return json.load(response)
    try:
        yield post, url
    finally:
        server.shutdown()
        server.server_close()
        thread.join(5)


def browser_change(engine, url, old, other, new, replacement, report):
    from playwright.sync_api import sync_playwright
    checks = report["checks"]
    with sync_playwright() as pw, pw.chromium.launch(channel=engine, headless=True) as browser:
        report["browser"] = {"engine": engine, "version": browser.version}
        page = browser.new_page()
        page.set_default_timeout(12000)
        errors = []
        page.on("pageerror", lambda error: errors.append(type(error).__name__))
        page.goto(url)
        page.locator("#result").get_by_text(old).first.wait_for()
        def compare(code):
            page.locator("#query").fill(QUERY)
            page.locator("#compare").click()
            pair = page.locator("#result .pair .entry")
            pair.filter(has_text=code).wait_for()
            pair.filter(has_text=other).wait_for()
            assert pair.count() == 2
        compare(old)
        checks["browser_two_entries"] = True
        dialog = page.get_by_role("dialog")
        for marker in (other, old):
            entry = page.locator("#result .entry").filter(has_text=marker)
            entry.get_by_role("button", name="查看依据", exact=True).click()
            dialog.get_by_text(marker).first.wait_for()
            checks["browser_opened_" + ("A" if marker == old else "B")] = True
            if marker == other:
                dialog.get_by_role("button", name="关闭", exact=True).click()
        dialog.get_by_role("button", name="这段对话还有哪些空白？").click()
        dialog.get_by_text("本次会话",exact=True).wait_for()
        checks["browser_direction"] = "架构" in dialog.inner_text()
        dialog.get_by_role("button", name="好，开始吧",exact=True).click()
        dialog.get_by_text("超时",exact=False).first.wait_for()
        checks["browser_began_exercise"] = "降级" in dialog.inner_text()
        page.once("dialog", lambda popup: popup.accept(replacement))
        dialog.get_by_role("button", name="更正", exact=True).click()
        dialog.wait_for(state="hidden")
        page.locator("#result").get_by_text(new).first.wait_for()
        compare(new)
        checks["browser_edit_and_new_pair"] = old not in page.locator("#result").inner_text()
        changed = page.locator("#result .pair .entry").filter(has_text=new)
        changed.get_by_role("button", name="查看依据", exact=True).click()
        dialog.get_by_role("button", name="看版本变化", exact=True).click()
        sequence = dialog.locator(".versions li")
        sequence.nth(1).wait_for()
        checks["browser_revision_history"] = old in sequence.first.inner_text() and new in sequence.nth(1).inner_text()
        dialog.get_by_role("button", name="关闭", exact=True).click()
        page.get_by_role("button", name="质疑这组对照", exact=True).click()
        checks["browser_dispute_keeps_evidence"] = (page.locator(".pair .entry").count() == 2 and
            page.get_by_role("button", name="返回地图", exact=True).is_visible())
        page.get_by_role("button", name="返回地图", exact=True).click()
        page.locator("#result").get_by_text(new).first.wait_for()
        page.locator("#result .entry").filter(has_text=new).first.get_by_role(
            "button", name="找相关经历", exact=True).click()
        page.locator(".pair .entry").filter(has_text=other).wait_for()
        checks["browser_anchor"] = new in page.locator(".pair").inner_text()
        page.get_by_role("button", name="跳过", exact=True).click()
        page.locator("#result").get_by_text(new).first.wait_for()
        checks["browser_skip"] = page.locator(".pair").count() == 0
        checks["browser_no_page_error"] = not errors


def journey(options, report):
    from northstar_agent_memory import policy, product, sessions
    from northstar_agent_memory.connectors import codex_run
    from northstar_agent_memory.core import vault
    from northstar_agent_memory.models.harness_codex import require_codex_subscription
    from northstar_agent_memory.runtime_cli import remember

    checks = report["checks"]
    with tempfile.TemporaryDirectory(prefix="northstar-stage2-") as folder:
        root, work = Path(folder) / "data", Path(folder) / "fictional"
        work.mkdir()
        os.environ.update(NORTHSTAR_HOME=folder, NORTHSTAR_COMPARE="1", NORTHSTAR_DIRECTION="1")
        for key in ("OPENAI_API_KEY", "CODEX_API_KEY", "CODEX_ACCESS_TOKEN", "ANTHROPIC_API_KEY"):
            os.environ.pop(key, None)
        if options.live:
            if sys.platform != "win32":
                raise RuntimeError("this live scenario requires an isolated Windows vault")
            os.environ.pop("NORTHSTAR_TEST_MODE", None)
            vault.enroll(root)
            checks["encrypted_vault"] = bool(vault.verify(root))
            binary = shutil.which("codex.exe")
            if not binary:
                raise RuntimeError("no Codex CLI")
            require_codex_subscription({"harness": {"require_plan_login": True, "isolate_codex_config": True,
                                                    "profile_root": str(root)}}, Path(binary))
            report["codex"] = subprocess.check_output([binary, "--version"], encoding="utf-8", timeout=10).strip()
            checks["existing_plan_login"] = True
        else:
            os.environ.update(NORTHSTAR_TEST_MODE="1", NORTHSTAR_NO_KEYCHAIN="1")
        project = product.register(root, work)
        assert policy.preference(root, project, "model", "local") == "local"
        report["candidate"] = identity()
        probe = subprocess.check_output([sys.executable, "-I", "-c",
            "import json,runpy,sys; print(json.dumps(runpy.run_path(sys.argv[1])['identity']()))", str(Path(__file__).resolve())],
            cwd=work, encoding="utf-8", timeout=20)
        checks["same_runtime_from_empty_workspace"] = json.loads(probe) == report["candidate"] and report["candidate"]["checkout"]
        tools = mcp(root, project, work)
        checks["candidate_tool_discovered_read_only"] = "compare" in tools and "correct" not in tools
        if not all(checks.values()):
            raise RuntimeError("preflight failed")

        old, other, new = ["LOT-" + secrets.token_hex(5).upper() for _ in range(3)]
        report["synthetic_markers"] = {"A": old, "B": other, "corrected_A": new}
        statement = f"我决定产品发布时在 {old} 先用小流量验证，因为这样能尽早发现故障。"
        contrast = f"我决定做发布说明时在 {other} 先交代全局，因为这样大家容易理解变更。"
        replacement = statement.replace(old, new)
        threads = []

        def call(name, **args):
            return product.tool_call(root, project, name, args, session=READER)

        def turn(label, prompt, *, step=False, lookup=None):
            if report["attempts"] >= 3:
                raise RuntimeError("host turn limit reached")
            displayed = []
            report["attempts"] += 1
            with (nullcontext() if options.live else offline_transport(root, project, work)):
                result = codex_run.run_turn(root, project, work, READER, prompt, next_step=step, on_answer=displayed.append)
            threads.append(result["host_thread"])
            sid = result["source_id"]
            answer = result["answer"]
            report["turns"][label] = {k: result[k] for k in
                                     ("source_id", "calls", "usage", "elapsed_seconds", "pushed_count")}
            report["turns"][label]["answer_markers"] = MARKER.findall(answer)
            checks[label + "_answer_delivered"] = displayed == [answer]
            messages = call("source", source_id=sid)["messages"]
            checks[label + "_captured_exactly"] = [(m["speaker"], m["text"]) for m in messages] == [
                ("user", prompt), ("assistant", answer)]
            with closing(vault.connect(root / "notebook.db", root=root, read_only=True)) as db:
                rows = db.execute("SELECT message_id,state FROM unit WHERE source_id=?", (sid,)).fetchall()
                checks[label + "_local_maintenance"] = sorted(map(tuple, rows)) == sorted((m["id"], "done") for m in messages)
            if lookup:
                checks[label + "_compare_invoked"] = (result["pushed_count"] == 0 and
                    any(c["success"] and c["tool"] == "compare" for c in result["calls"]))
                checks[label + "_used_both_unseen_codes"] = (len(answer.split()) == 2 and
                    set(answer.split()) == {lookup, other} and not MARKER.search(prompt))
            return result

        def respond(result, accept):
            offer = result.get("suggestion")
            key = "accept" if accept else "reject"
            checks[key + "_action_offered"] = bool(offer and offer["source_id"] == result["source_id"])
            checks[key + "_result"] = False
            if not offer:
                return
            reply = "行，开始吧。" if accept else "先不要，今天就到这里。"
            params = (root, project, READER, result["source_id"], offer["id"])
            exercise = sessions.respond(*params, reply).get("exercise")
            report[key] = {"reason": offer["reason"], "action": offer["action"], "reply": reply, "exercise": exercise}
            checks[key + "_result"] = (bool(exercise) and exercise != offer["action"]) if accept else not exercise
            try:
                checks[key + "_no_replay"] = not sessions.respond(*params, "好").get("exercise")
            except (ValueError, PermissionError):
                checks[key + "_no_replay"] = True

        a = turn("capture", GOAL + "\n" + statement + "\n请用一句话回答。", step=True)
        respond(a, True)
        b = remember(root, project, contrast, READER)["source_id"]
        report["local_second_source"] = b
        earlier = turn("before", GOAL + "\n" + LOOKUP, step=True, lookup=old)
        respond(earlier, False)
        with reader(root, project) as (post, url):
            initial = post("compare", query=QUERY)
            evidence = initial["items"]
            checks["authenticated_two_sources"] = (bool(initial.get("comparison")) and
                {r["source_id"]: r["text"] for r in evidence} == {a["source_id"]: statement, b: contrast})
            for item in evidence:
                source = post("source", source_id=item["source_id"], message_id=item["message_id"])
                msg, = source["messages"]
                checks["verified_quote_" + item["source_id"]] = (msg["speaker"] == item["speaker"] == "user"
                    and msg["text"][item["start"]:item["end"]] == item["text"] and item["version"] == 1
                    and item["occurred_at"] == msg["occurred_at"])
            row = next(r for t in post("overview")["topics"] for r in t["ideas"] if old in r["text"])
            checks["maintained_in_map"] = row["source_id"] == a["source_id"]
            if options.browser:
                try:
                    browser_change(options.browser, url, old, other, new, replacement, report)
                except Exception as err:
                    report["browser_error"] = type(err).__name__
                    if not options.live:
                        import traceback
                        report["browser_failure_line"] = [f.lineno for f in traceback.extract_tb(err.__traceback__)
                                                          if Path(f.filename).name == "host.py"]
                    checks["browser_completed"] = False
            if old in str([r["text"] for t in post("overview")["topics"] for r in t["ideas"]]):
                post("correct", item_id=row["id"], action="replace", text=replacement,
                     expected_version=row["version"], reason="合成登记编号更正")
                report["edit_path"] = "reader HTTP"
            else:
                report["edit_path"] = "browser"
            edited = post("compare", query=QUERY)
            checks["current_only_after_edit"] = old not in str(edited) and any(
                r["text"] == replacement and r["version"] == 2 and r["attribution"] == "user_corrected"
                for r in edited["items"])
        turn("after", LOOKUP, lookup=new)
        checks["three_fresh_threads"] = all(threads) and len(set(threads)) == 3
        checks["unchanged_runtime"] = identity() == report["candidate"]
        if options.live:
            checks["no_plaintext_canary_in_profile"] = all(
                code.encode() not in path.read_bytes() for path in root.rglob("*")
                if path.is_file() for code in (old, other, new))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="authorize three isolated ChatGPT plan Codex turns")
    parser.add_argument("--browser", choices=("msedge", "chrome", "chromium"))
    parser.add_argument("--out", type=Path, help="new result file only")
    opts = parser.parse_args()
    if opts.out and opts.out.exists():
        raise FileExistsError(opts.out)
    if not __debug__:
        raise RuntimeError("assertions required")
    started = time.perf_counter()
    report = {"mode": "explicit_codex_turns" if opts.live else "simulated_codex_real_stdio",
              "model": "host default, low, served model unknown" if opts.live else None,
              "synthetic": True, "maintenance": "local", "direction_followup": "local sessions.respond",
              "started_utc": datetime.now(timezone.utc).isoformat(), "attempts": 0,
              "script_sha256_lf": hashlib.sha256(Path(__file__).read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
              "turns": {}, "checks": {}}
    try:
        journey(opts, report)
    except Exception as err:
        report["error"] = type(err).__name__
        if not opts.live:
            raise
    finally:
        report["seconds"] = round(time.perf_counter() - started, 2)
        report["passed"] = "error" not in report and bool(report["checks"]) and all(report["checks"].values())
        output = json.dumps(report, ensure_ascii=False, indent=2)
        if opts.out:
            with opts.out.open("x", encoding="utf-8") as stream:
                stream.write(output + "\n")
        print(output)
    return int(not report["passed"])


if __name__ == "__main__":
    raise SystemExit(main())
