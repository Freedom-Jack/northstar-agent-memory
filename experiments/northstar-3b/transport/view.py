"""Loopback Edge reader, SQLCipher, real stdio MCP. Only public synthetic input."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from time import monotonic
import traceback
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pipeline as lab
import trial
from northstar_agent_memory import product, sessions
from playwright.sync_api import sync_playwright

REPLY = "好，就按你提的开始吧。"
CHANGE = "下一个练习请换成评估，架构我已经独立练过两遍了。"
EDIT = "周报印完就没法改了，我决定先检查清样再印刷，因为要降低返工成本。"
ORIGINAL, _, WITHDRAW, _ = lab.CASES[0]["messages"]


def script():
    base = trial.goals()["m2"]
    return [base[0], *trial.series(75), ["u", CHANGE], *trial.series(75), *base[1:]]


def mcp(root, project, work, source):
    req = [
        {"id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
        {"method": "notifications/initialized"},
        {"id": 2, "method": "tools/list"},
        {"id": 3, "method": "tools/call", "params": {"name": "session_progress", "arguments": {}}},
    ]
    with lab.wire.isolate(work.parent):
        env = os.environ.copy()
        if source:
            env["NORTHSTAR_CURRENT_SOURCE"] = source
        run = subprocess.run([sys.executable, "-B", "-I", "-m", "northstar_agent_memory.connectors", "serve",
                              "--data", str(root), "--project", project, "--session", lab.host.READER],
                             cwd=work, env=env, timeout=45, capture_output=True, text=True, encoding="utf8",
                             input="".join(json.dumps({"jsonrpc": "2.0", **e}) + "\n" for e in req), check=True)
    messages = [json.loads(line) for line in run.stdout.splitlines()]
    advertised = [t["name"] for t in messages[1]["result"]["tools"]]
    data = messages[2]
    response = data.get("result", {})
    output = dict(tools=advertised, error=data.get("error"), rejected=bool(response.get("isError")))
    if response and not response.get("isError"):
        output["received"] = json.loads(response["content"][0]["text"])
    return output


def populate(root, project, out):
    lab.load(root, project, lab.CASES[0])
    transcript = script()
    original = product.after_capture
    out["batches"] = []

    def drain(root, p):
        for _ in range(20):
            batch = original(root, p)
            assert not batch["errors"] and not batch["calls"]
            out["batches"].append([batch["processed"], batch["pending"]])
            if not batch["pending"]:
                return batch
        raise RuntimeError("maintenance backlog")

    with patch.object(product, "after_capture", drain):
        trial.lab.ingest(root, project, [("print", "印刷", [(1, "user", trial.EARLY)]),
                                         ("class", "教案", [(4321, "user", trial.LATE)]),
                                         trial.conversation(transcript)])
    args = root, project, lab.host.READER, "main"
    rows = sessions._messages(*args)[1]
    assert [[r["speaker"][0], r["text"]] for r in rows] == transcript
    out["transcript"] = dict(opening=transcript[0][1], rows=len(rows), changed=transcript[151][1],
                             last=transcript[-2:], exact=True)
    for label, text in (("spoken", REPLY), ("button", "好")):
        offer = sessions.review(*args)["suggestion"]
        result = {"offer": {k: v for k, v in (offer or {}).items() if k in ("target", "reason", "action")}}
        if offer:
            result["first"] = sessions.respond(*args, offer["id"], text)
            result["again"] = sessions.respond(*args, offer["id"], "好")
        out[label] = result


def inspect_map(page, out, shot):
    current = page.locator("#result")
    dialog = page.get_by_role("dialog")
    out["pages"] = []
    topics = page.locator("#topics button")
    for i in range(topics.count()):
        with page.expect_response(lambda r: r.url.endswith("/api") and
                                  json.loads(r.request.post_data).get("name") == "overview"):
            topics.nth(i).click()
        topics.first.wait_for()
        topic = page.locator("#title").inner_text()
        entries = current.locator(".entry").filter(has_text=ORIGINAL)
        out["pages"].append(dict(title=topic, original_count=entries.count()))
        if entries.count():
            one = entries.first
            out["category"] = one.evaluate("el => {while(el){if(el.nodeName==='H2')return el.innerText;"
                                           "el=el.previousElementSibling||el.parentElement}return ''}")
            shot("map")
            one.get_by_role("button", name="查看依据", exact=True).click()
            dialog.wait_for()
            reason = dialog.get_by_role("button", name="查看导致变更的原文", exact=True)
            if reason.count():
                reason.click()
                dialog.get_by_text(WITHDRAW, exact=True).first.wait_for()
            out["source_and_change"] = dialog.inner_text()[:1200]
            shot("change")
            dialog.get_by_role("button", name="关闭", exact=True).click()
            break


def browse(page, url, dest, width, out, goal):
    button = lambda s: page.get_by_role("button", name=s, exact=True)
    query = page.locator("#query")
    result = page.locator("#result")
    dialog = page.get_by_role("dialog")
    entries = result.locator(".entry")
    draft = "我想起改起来很贵的步骤，得先想想它前面能检查什么。"
    out.update(errors=[], screens={}, draft_sent=False)

    def inspect(req):
        if draft in (req.post_data or ""):
            out["draft_sent"] = True

    def shot(name):
        path = dest / f"{name}-{width}.png"
        fits = page.evaluate("document.documentElement.scrollWidth<=window.innerWidth")
        if dialog.is_visible():
            fits &= dialog.evaluate("node=>node.scrollWidth<=node.clientWidth")
        page.screenshot(path=path, full_page=not dialog.is_visible())
        out["screens"][path.name] = dict(fits=fits, sha256=lab.sha256(path.read_bytes()).hexdigest())

    page.set_default_timeout(18000)
    page.on("request", inspect)
    page.on("pageerror", lambda exc: out["errors"].append(type(exc).__name__))
    page.goto(url)
    button("对照经历").wait_for()
    if width == 1280:
        inspect_map(page, out.setdefault("map", {}), shot)
    query.fill(trial.QUESTION)
    if width == 1280:
        button("先自己想想").click()
        page.get_by_label("临时回想草稿").fill(draft)
        out["empty"] = entries.count() == 0
        shot("recall")
        button("展开原话与依据").click()
        result.get_by_text("对照刚才的回想", exact=True).click()
        result.get_by_text(draft, exact=True).wait_for()
    else:
        button("对照经历").click()
    entries.nth(1).wait_for()
    out["comparison"] = result.inner_text()[:2200]
    out["displayed"] = [entry.evaluate("el=>{const b=el.getBoundingClientRect();return [b.top,b.bottom,"
                                       "b.top>=0 && b.bottom<=window.innerHeight]}") for entry in entries.all()]
    shot("pair")
    out["opened"] = []
    for i in range(2):
        entries.nth(i).get_by_role("button", name="查看依据", exact=True).click()
        dialog.wait_for()
        out["opened"].append(dialog.inner_text()[:900])
        button("关闭").click()
    if button("质疑这组对照").count():
        button("质疑这组对照").click()
        out["disputed"] = entries.count() == 2 and not result.locator(".application").count()
    if width == 1280:
        entries.filter(has_text=trial.EARLY).get_by_role("button", name="查看依据", exact=True).click()
        page.once("dialog", lambda d: d.accept(EDIT))
        button("更正").click()
        dialog.wait_for(state="hidden")
        page.locator("#topics button").first.wait_for()
        page.reload()
        button("对照经历").wait_for()
        query.fill(trial.QUESTION)
        button("对照经历").click()
        entries.filter(has_text=EDIT).get_by_role("button", name="查看依据", exact=True).click()
        button("看版本变化").click()
        versions = dialog.locator(".versions li")
        versions.nth(1).wait_for()
        out["history"] = versions.all_inner_texts()
        shot("versions")
        button("关闭").click()
    if button("找相关经历").count():
        button("找相关经历").first.click()
        entries.first.wait_for()
        out["reverse"] = result.inner_text()[:1200]
    if button("跳过").count():
        button("跳过").click()
        result.locator(".pair").wait_for(state="hidden")
        page.locator("#topics button").first.wait_for()
        out["skip"] = True

    def review():
        query.fill("系统设计面试")
        button("查找").click()
        page.locator("#title").get_by_text("查找结果", exact=True).wait_for()
        entries.filter(has_text=goal).first.get_by_role("button", name="查看依据", exact=True).click()
        button("这段对话还有哪些空白？").click()
        dialog.get_by_text("本次会话", exact=True).wait_for()
        if button("给我一项练习建议").count():
            button("给我一项练习建议").click()
            button("好，开始吧").wait_for()
        return dialog.locator(".interpretation")

    panel = review()
    out["review"] = panel.inner_text()[:1800]
    shot("review")
    summary = panel.get_by_text("查看进度依据", exact=True)
    if summary.count():
        summary.first.click()
        current = panel.locator("details").filter(has=page.get_by_text("查看进度依据", exact=True)).first
        current.get_by_role("button", name="本人发言", exact=True).first.click()
        out["progress_source"] = current.locator(".evidence p").first.inner_text()
        summary.first.click()
    if button("好，开始吧").count():
        accept = width == 360
        button("好，开始吧" if accept else "先不要").click()
        panel.locator(".next p").first.wait_for()
        out["reply"] = panel.locator(".next").inner_text()
        shot("accepted" if accept else "declined")
    button("关闭").click()
    page.reload()
    button("对照经历").wait_for()
    panel = review()
    out["after_reload"] = panel.inner_text()[:1800]
    if width == 1280:
        text = dialog.get_by_label("回复这项建议")
        out["spoken_enabled"] = bool(text.count())
        if text.count():
            text.fill(REPLY)
            button("发送回复").click()
            panel.locator(".next p").first.wait_for()
            out["spoken_reply"] = panel.locator(".next").inner_text()
            shot("spoken")
    button("关闭").click()
    page.locator("#topics button").first.wait_for()


def run(screens, out):
    lab.initialize()
    screens.mkdir(parents=True, exist_ok=False)
    with lab.project() as (folder, root, work, project):
        populate(root, project, out)
        out["cipher"] = lab.vault.verify(root)
        for mode, source in (("bound", "main"), ("unbound", None)):
            isolated = folder / mode / "synthetic"
            isolated.mkdir(parents=True)
            out[mode] = mcp(root, project, isolated, source)
        with lab.host.reader(root, project) as (post, url):
            overview = post("overview")
            out["checked_map"] = dict(current=any(r["text"] == ORIGINAL for r in trial.lab.active(overview)),
                                      historical=any(r["text"] == ORIGINAL for t in overview["topics"] for r in t["changes"]))
            with (sync_playwright() as runtime,
                  runtime.chromium.launch(channel="msedge", headless=True,
                      args=["--disable-background-networking", "--disable-sync", "--no-first-run"]) as browser):
                out["browser"] = browser.version
                for width in (1280, 360):
                    page = browser.new_page(viewport=dict(width=width, height=960))
                    page.route("**/*", lambda route: route.continue_() if route.request.url.startswith(
                        url.split("#")[0]) else route.abort())
                    try:
                        browse(page, url, screens, width, out.setdefault(str(width), {}), script()[0][1])
                    except Exception:
                        path = screens / f"failed-{width}.png"
                        page.screenshot(path=path)
                        raise
                    finally:
                        page.close()
    out["cleaned"] = not folder.exists()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--screens", required=True, type=Path)
    options = parser.parse_args()
    if options.out.exists():
        parser.error("choose a new result")
    start = monotonic()
    report = dict(candidate=lab.host.identity(), synthetic=True, online=0,
                  scripts={name: lab.digest(lab.HERE / name) for name in ("pipeline.py", "view.py")})
    try:
        run(options.screens, report)
    except Exception as err:
        report["failure"] = {"error": type(err).__name__, "frames": [
            [Path(f.filename).name, f.lineno] for f in traceback.extract_tb(err.__traceback__)]}
        raise
    finally:
        report.update(end=lab.host.identity(), seconds=round(monotonic()-start, 3))
        with options.out.open("x", encoding="utf8", newline="\n") as stream:
            json.dump(report, stream, indent=2, ensure_ascii=False)
            stream.write("\n")
