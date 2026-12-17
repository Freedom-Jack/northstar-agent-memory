"""Windows encrypted synthetic reader. Default is offline replay, --local uses no model.

Choose --case knowledge, practice, requested or prefix. --check tests loopback HTTP on all
cases unless a case is given. --browser msedge includes real reader interaction.
No option in this script sends a request to a model provider.
"""
import argparse
from contextlib import contextmanager
from html import escape
from http.client import HTTPConnection
import json
from pathlib import Path
import sys
import tempfile
import threading
from unittest.mock import patch
from urllib.parse import urlsplit
import webbrowser

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fixtures as f
from measure import CodexExec, recorded
from northstar_agent_memory import reader_ui

READER = "trial"
MISSING = "没有与本次输入完全匹配的离线回执。可使用示例原句，或点「查找」核对原文。"
THREADS = {"practice": "m2", "requested": "m0"}
QUESTIONS = {"knowledge": f.SPEC["pairs"][2][6], "prefix": "给新同事第一天先讲全貌，还是先做小任务？",
             **{name: f.goals()[key][0][1] for name, key in THREADS.items()}}


def seed(folder, case, local):
    if case in THREADS:
        rows = [f.conversation(f.goals()[THREADS[case]])]
    else:
        rows = f.prefixless() if case == "prefix" else f.group()
    return f.setup(folder, rows, plan=not local)[:2]


def prompt(case, local):
    mode = "无模型 · 仅回看原文" if local else "严格离线回放 · 只接受与已录请求完全一致的输入"
    action = ("点「查找」，再点「查看依据」和「这段对话还有哪些空白？」"
              if case in THREADS else "点「对照经历」")
    if case == "requested" and not local:
        action += "，然后点「给我一项练习建议」"
    query = QUESTIONS[case]
    if local and case == "prefix":
        query = "真实开发 工作流 全局架构"
    return mode, action, query


@contextmanager
def open_reader(folder, case, local):
    root, project = seed(folder, case, local)
    mode, action, query = prompt(case, local)
    server, url = reader_ui.make_server(root, project, READER)
    # Label synthetic sessions visibly. The product assets, CSP, authorization,
    # JSON endpoints, exact requests, correction and consent paths are unchanged.
    handler = server.RequestHandlerClass
    original_send = handler.send
    banner = (f'<section class="interpretation" aria-label="试用说明"><strong>合成示例 · {mode}</strong>'
              f'<p>复制下方示例，{action}。本次不会联网调用模型。</p><p>{escape(query)}</p></section>')
    def send(self, code, content, kind):
        if kind.startswith("text/html"):
            content = content.replace(b'<form id="search">', banner.encode() + b'<form id="search">', 1)
        original_send(self, code, content, kind)
    handler.send = send
    log = {"replayed": 0, "unmatched": 0}
    def offline(port, request):
        if local:
            raise AssertionError("unexpected model invocation")
        try:
            result = recorded(port, request, live=False)
        except (AssertionError, ValueError, OSError, KeyError) as exc:
            log["unmatched"] += 1
            raise ValueError(MISSING) from exc
        assert result.from_record
        log["replayed"] += 1
        return result
    with server, patch.object(CodexExec, "complete", offline):
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield url, query, dict(mode=mode, vault=f.vault.verify(root), provider_calls=0, requests=log)
        finally:
            server.shutdown()
            thread.join(5)


def post(url, name, args, *, status=200):
    parts = urlsplit(url)
    assert parts.hostname == "127.0.0.1"
    http = HTTPConnection(parts.hostname, parts.port, timeout=30)
    try:
        http.request("POST", "/api", json.dumps(dict(name=name, args=args)).encode(),
                     {"Authorization": "Bearer " + parts.fragment, "Content-Type": "application/json"})
        response = http.getresponse()
        data = json.loads(response.read())
        assert response.status == status, (name, response.status, data)
        return data
    finally:
        http.close()


def check_http(url, query, case, local):
    if case in THREADS:
        matches = post(url, "recall", {"mode": "pull", "query": query})["items"]
        assert any(query in row["text"] for row in matches)
        args = {"source_id": "main"}
        report = post(url, "direction", args)
        state = report["state"]
        if local:
            assert not report["suggestion"] and state["status"] == "unconfirmed"
            return dict(clarification=state["clarification"], evidence=len(state["evidence"]))
        if case == "requested":
            assert not report["suggestion"] and report["practice_available"]
            args["practice"] = True
            report = post(url, "direction", args)
            state = report["state"]
        assert state["goal"]["text"] == query and state["coverage_basis"] == "suggested"
        assert "exercise" not in report["suggestion"]
        for reply in ("先不要", "好"):
            if reply == "好":
                report = post(url, "direction", args)
            answer = dict(args, offer_id=report["suggestion"]["id"], reply=reply)
            result = post(url, "respond", answer)
            assert bool(result["exercise"]) == (reply == "好")
            assert not post(url, "respond", dict(answer, reply="好"))["exercise"]
        return dict(goal=state["goal"]["text"], coverage={k: v["stage"] for k, v in state["coverage"].items()},
                    target=report["suggestion"]["target"], exercise=result["exercise"],
                    refused=True, replay_stopped=True)
    answer = post(url, "compare", {"query": query})
    rows = answer["hints"] if local else answer["items"]
    if local:
        assert answer["status"] == "source_only" and not answer["items"] and not answer["comparison"]
    else:
        assert answer["status"] == "compared" and answer["comparison"]["application"]
        bad = post(url, "compare", {"query": query + "离线不匹配检查"}, status=400)
        assert bad["error"] == MISSING
    assert len(rows) == 2
    if case == "prefix":
        assert all(row["attribution"] == "archived_user_turn" and row["stance"] == "unconfirmed" for row in rows)
    else:
        assert {row["text"] for row in rows} == {f.SPEC["pairs"][2][3], f.SPEC["pairs"][2][5]}
    for row in rows:
        data = post(url, "source", {"source_id": row["source_id"], "message_id": row["message_id"]})
        msg, = data["messages"]
        assert row["text"] == msg["text"][row["start"]:row["end"]]
    assert not post(url, "relations", {})["relations"]
    return dict(status=answer["status"], texts=[row["text"] for row in rows], comparison=answer["comparison"])


def browser_check(browser, url, query, case, local, checked, screens):
    page = browser.new_page()
    page.set_default_timeout(20000)
    errors = []
    page.on("pageerror", lambda error: errors.append(type(error).__name__))
    def button(title):
        return page.get_by_role("button", name=title, exact=True)
    dialog = page.get_by_role("dialog")
    def capture(width):
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        if screens:
            path = screens / f"{case}-{width}.png"
            if path.exists():
                raise FileExistsError(path)
            page.screenshot(path=path, full_page=case not in THREADS)
    try:
        for width in (1280, 360):
            page.set_viewport_size(dict(width=width, height=900))
            page.goto(url)
            button("对照经历").wait_for()
            assert query in page.locator('[aria-label="试用说明"]').inner_text()
            page.locator("#query").fill(query)
            if case in THREADS:
                button("查找").click()
                page.locator("#result .entry").filter(has_text=query).get_by_role("button", name="查看依据").click()
                button("这段对话还有哪些空白？").click()
                evidence = dialog.locator(".interpretation")
                if local:
                    evidence.get_by_text(checked["clarification"], exact=True).wait_for()
                    assert not button("好，开始吧").count()
                    evidence.get_by_text("回看本人发言").click()
                    button("发言 1").click()
                    evidence.get_by_text(query, exact=True).wait_for()
                else:
                    if case == "requested":
                        button("给我一项练习建议").wait_for()
                        assert not button("好，开始吧").count()
                        button("给我一项练习建议").click()
                    button("好，开始吧").wait_for()
                    evidence.get_by_text(query, exact=True).wait_for()
                    assert checked["exercise"] not in dialog.inner_text()
                    evidence.get_by_text("查看进度依据", exact=True).first.click()
                    button("本人发言").first.click()
                    evidence.locator(".evidence p").first.wait_for()
                    button("先不要" if width == 1280 else "好，开始吧").click()
                    evidence.get_by_text("已跳过。" if width == 1280 else checked["exercise"], exact=True).wait_for()
                    assert not button("好，开始吧").count()
                assert dialog.evaluate("node => node.scrollWidth <= node.clientWidth")
                capture(width)
                button("关闭").click()
                continue
            button("对照经历").click()
            rows = page.locator("#result .entry")
            for text in checked["texts"]:
                rows.filter(has_text=text).get_by_role("button", name="查看依据").click()
                dialog.get_by_text(text, exact=True).wait_for()
                if case == "prefix":
                    assert "立场未确认" in dialog.inner_text() and not button("更正").count()
                button("关闭").click()
            assert rows.count() == 2
            if case == "prefix":
                assert page.locator("#result").inner_text().count("立场未确认") == 2
            if local:
                assert not page.locator(".pair").count() and "原文线索" == page.locator("#title").inner_text()
            else:
                for key in ("detail", "application", "boundary"):
                    page.locator("#result").get_by_text(checked["comparison"][key], exact=True).wait_for()
            capture(width)
            if not local:
                button("质疑这组对照").click()
                assert rows.count() == 2 and not page.locator(".application").count()
                page.locator("#query").fill(query + "离线不匹配检查")
                button("对照经历").click()
                page.locator("#status").filter(has_text=MISSING).wait_for()
                assert not rows.count()
        assert not errors
        return {"engine": "msedge", "version": browser.version, "widths": [1280, 360],
                "page_errors": errors, "visible_sources": True}
    finally:
        page.close()


def run(args, browser=None):
    checking = args.check or browser is not None
    cases = [args.case] if args.case else list(QUESTIONS) if checking else ["knowledge"]
    report = {}
    with tempfile.TemporaryDirectory(prefix="northstar-repair-trial-") as temp:
        for case in cases:
            with open_reader(Path(temp) / case, case, args.local) as (url, query, current):
                if not checking:
                    print(current["mode"], "· 加密临时库，Ctrl+C 退出并清理。", flush=True)
                    print(url, flush=True)
                    webbrowser.open(url)
                    try:
                        stopped = threading.Event()
                        while not stopped.wait(1):
                            pass
                    except KeyboardInterrupt:
                        pass
                    return
                current["http"] = check_http(url, query, case, args.local)
                if browser:
                    current["browser"] = browser_check(browser, url, query, case, args.local, current["http"], args.screens)
                report[case] = current
    assert not Path(temp).exists()
    report["temporary_profile_removed"] = True
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--replay", action="store_true", help="strict offline replay (default)")
    mode.add_argument("--local", action="store_true", help="no model, no receipts")
    parser.add_argument("--case", choices=QUESTIONS)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--browser", choices=["msedge"])
    parser.add_argument("--screens", type=Path)
    options = parser.parse_args()
    if sys.platform != "win32" or not __debug__ or (options.screens and not options.browser):
        parser.error("requires Windows and assertions, --screens requires --browser")
    if options.browser:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p, p.chromium.launch(channel=options.browser, headless=True) as engine:
            run(options, engine)
    else:
        run(options)
