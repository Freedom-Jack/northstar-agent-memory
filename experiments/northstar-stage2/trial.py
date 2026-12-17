"""Windows-only, temporary encrypted example. No private imports or model calls.

Run without arguments to open the real reader. --check verifies locally and exits.
--browser msedge includes headless browser checks against the same loopback server.
"""
import argparse
import json
import os
from pathlib import Path
import sys
import tempfile
import threading

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "northstar-next"))
import lab
from northstar_agent_memory import policy, reader_ui, sessions
from northstar_agent_memory.core import vault


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


OLD = read(lab.HERE / "archive.json")[0][2]
OTHER = read(lab.HERE / "incoming.json")[0][2]
SHORT = "给新同事第一天先讲全貌，还是先做小任务？"
FULL = read(HERE / "review/northstar-review-probe.json")["later"]["cases"][1]["question"]
GOAL = "下周我要去面 AI 系统设计，陪我整体过一遍，帮我留意还有哪些没覆盖。"
TOPIC = "面试练习"
READER = "trial"


def seed(folder):
    os.environ.update(NORTHSTAR_HOME=str(folder), NORTHSTAR_COMPARE="1", NORTHSTAR_DIRECTION="1")
    os.environ.pop("NORTHSTAR_TEST_MODE", None)
    root = folder / "data"
    vault.enroll(root)
    root, project, _ = lab.project_at(folder)
    case = next(c for c in read(lab.HERE / "threads.json") if c["id"] == "f02")
    history = [["u", GOAL], ["u", "我决定用检索题模拟一次回答。"], *case["turns"][1:],
               ["u", case["request"]], ["a", case["answer"]]]
    turns = [(60+i, "user" if role == "u" else "assistant", text) for i, (role, text) in enumerate(history)]
    lab.ingest(root, project, [("build", "两种顺序", [(0, "user", OLD)]),
                               ("explain", "两种顺序", [(30, "user", OTHER)]),
                               ("practice", TOPIC, turns)])
    return root, project


def check(root, project):
    def tool(name, **args):
        return lab.call(root, project, name, READER, **args)
    assert policy.preference(root, project, "model", "local") == "local"
    assert not tool("relations")["relations"]
    for query in (SHORT, FULL):
        result = tool("compare", query=query)
        assert [row["text"] for row in result["items"]] == [OLD, OTHER]
        for item in result["items"]:
            ref = tool("source", source_id=item["source_id"], message_id=item["message_id"])
            msg, = ref["messages"]
            assert msg["text"][item["start"]:item["end"]] == item["text"]
        assert result["comparison"]["status"] == "hypothesis"
    args = (root, project, READER, "practice")
    state = sessions.review(*args)
    assert state["state"]["goal"]["text"] == GOAL and state["state"]["coverage_basis"] == "suggested"
    started = sessions.respond(*args, state["suggestion"]["id"], "行，开始吧。")
    assert "降级" in started["exercise"]
    rejected = sessions.review(*args)["suggestion"]["id"]
    assert not sessions.respond(*args, rejected, "先不要")["exercise"]
    assert not sessions.respond(*args, rejected, "好")["exercise"]
    return {"vault":vault.verify(root), "model_calls":0, "questions":[SHORT,FULL],
            "verified_pair":[OLD,OTHER], "inference":result["comparison"], "goal":GOAL,
            "started":started["exercise"], "refusal_and_replay_stopped":True}


def browser_check(root, project, engine):
    from playwright.sync_api import sync_playwright

    server, url = reader_ui.make_server(root, project, READER)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with sync_playwright() as p, p.chromium.launch(channel=engine, headless=True) as browser:
            page = browser.new_page()
            page.set_default_timeout(15000)
            errors = []
            page.on("pageerror", lambda error: errors.append(type(error).__name__))
            page.goto(url)
            def button(title):
                return page.get_by_role("button", name=title, exact=True)
            dialog = page.get_by_role("dialog")
            for query, width in ((FULL, 1280), (SHORT, 360)):
                page.set_viewport_size({"width":width,"height":820})
                page.locator("#query").fill(query)
                page.locator("#compare").click()
                pair = page.locator(".pair .entry")
                for text in (OLD, OTHER):
                    pair.filter(has_text=text).get_by_role("button", name="查看依据").click()
                    dialog.get_by_text(text, exact=True).wait_for()
                    button("关闭").click()
                assert pair.count() == 2
                assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            button(TOPIC).click()
            page.locator("#result .entry").filter(has_text="模拟一次回答").get_by_role("button", name="查看依据").click()
            button("这段对话还有哪些空白？").click()
            dialog.get_by_text(GOAL, exact=True).wait_for()
            button("好，开始吧").click()
            dialog.get_by_text("降级").wait_for()
            button("关闭").click()
            # Another client changes an endpoint while the original map is open.
            button("两种顺序").click()
            page.locator("#result").get_by_text(OLD, exact=True).wait_for()
            item = next(row for row in lab.active(lab.call(root, project, "overview")) if row["text"] == OLD)
            def replace(text, version):
                lab.call(root, project, "correct", item_id=item["id"], action="replace",
                         expected_version=version, text=text)
            changed = "我决定先写验收清单，便于明确责任。"
            replace(changed, 1)
            button("候选联系").click()
            button(changed).wait_for()
            assert OLD not in page.locator("#result").inner_text()
            # The approval refers to v2. The v3 change must make it unusable.
            replace("我决定交接时先检查合规。", 2)
            button("确认联系").click()
            button("确认联系").wait_for(state="detached")
            assert page.locator("#status").inner_text()
            assert changed not in page.locator("#result").inner_text()
            assert not lab.call(root, project, "relations")["relations"]
            assert not button("确认联系").count() and not errors
            return {"engine":engine, "version":browser.version, "widths":[1280,360],
                    "two_sources_opened":True, "exercise_opened":True,
                    "external_edit_visible":True, "stale_approval_blocked":True}
    finally:
        server.shutdown()
        server.server_close()
        thread.join(5)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--browser", choices=["msedge"])
    args = parser.parse_args()
    if sys.platform != "win32" or not __debug__:
        parser.error("requires Windows user vault and Python assertions")
    with tempfile.TemporaryDirectory(prefix="northstar-trial-") as temp:
        project = seed(Path(temp))
        if not (args.check or args.browser):
            print("仅供试用，均为合成资料。按 Ctrl+C 关闭并清理临时库。")
            print(f"输入「{SHORT}」并点「对照经历」。")
            print(f"打开「{TOPIC}」→「查看依据」→「这段对话还有哪些空白？」。")
            reader_ui.serve(*project, READER)
            return
        report = check(*project)
        if args.browser:
            report["browser"] = browser_check(*project, args.browser)
    report["temporary_profile_removed"] = not Path(temp).exists()
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
