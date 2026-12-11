"""Real-browser relationship history regression. Run in an isolated wheel + Playwright environment.

python -I historical_relations_browser.py --wheel WHEEL --browser msedge --out RECEIPT
The fixture uses ordinary capture, maintenance and review. Only its process clock is controlled.
"""

import argparse
from contextlib import ExitStack
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import tempfile
import threading
from unittest.mock import patch
from urllib.parse import urlsplit
from zipfile import ZipFile

from playwright.sync_api import sync_playwright


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def installed_package(wheel):
    import northstar_agent_memory as ns

    package_dir = Path(ns.__file__).resolve().parent
    with ZipFile(wheel) as archive:
        names = {name for name in archive.namelist() if name.startswith("northstar_agent_memory/") and not name.endswith("/")}
        actual = {f.relative_to(package_dir.parent).as_posix() for f in package_dir.rglob("*")
                  if f.is_file() and "__pycache__" not in f.parts}
        if names != actual or not all((package_dir.parent / n).read_bytes() == archive.read(n) for n in names):
            raise RuntimeError("Installed package differs from supplied wheel")
    return {"version": ns.__version__, "wheel_sha256": sha256(wheel.read_bytes()), "runtime_files_matched": len(names)}


def settled(page):
    # Wait for DOM work following fetch/json and one paint; date changes clear the old map before fetching.
    page.evaluate("() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")


def response_for(name):
    return lambda response: (response.url.endswith("/api") and response.request.method == "POST"
                             and response.request.post_data_json.get("name") == name)


def arrive(page, url):
    with page.expect_response(response_for("overview")) as pending:
        page.goto(url)
    pending.value.finished()
    settled(page)


def choose_date(page, value):
    field = page.get_by_label("查看此日期的历史状态")
    if field.input_value() == value:
        return
    with page.expect_response(response_for("overview")) as pending:
        field.fill(value)
    pending.value.finished()
    settled(page)


def click_and_wait(page, button, call):
    with page.expect_response(response_for(call)) as pending:
        button.click()
    pending.value.finished()
    settled(page)
    return pending.value


def api(page, url, name, **args):
    address = urlsplit(url)
    if address.hostname != "127.0.0.1" or not address.fragment:
        raise ValueError("expected isolated loopback reader")
    response = page.request.post(
        f"http://127.0.0.1:{address.port}/api", headers={"Authorization": "Bearer " + address.fragment},
        data={"name": name, "args": args},
    )
    return response.status, response.json()


def server(stack, root, project, session):
    from northstar_agent_memory.reader_ui import make_server
    reader, url = make_server(root, project, session)
    thread = threading.Thread(target=reader.serve_forever, daemon=True)
    thread.start()
    stack.callback(thread.join, 5)
    stack.callback(reader.server_close)
    stack.callback(reader.shutdown)
    return url


def create_fixture(stack, root, project):
    from northstar_agent_memory import product, runtime_cli
    from northstar_agent_memory.core import history, ids
    from northstar_agent_memory.maintenance import worker, store

    day = [1]
    for module in (history, ids, worker, store):
        stack.enter_context(patch.object(module, "utc_now", lambda: f"2024-01-{day[0]:02d}T12:00:00.000Z"))
    def note(date, topic, text):
        day[0] = date
        return runtime_cli.remember(root, project, f"# {topic}\n{text}", "owner")["source_id"]
    def candidates():
        return product.tool_call(root, project, "candidates", {}, session="owner")["relations"]
    def new_pair(date, topic, left, right):
        a = note(date, topic, left)
        b = note(date, topic, right)
        rows = product.tool_call(root, project, "overview", {}, session="owner")["topics"]
        section = next(t for t in rows if t["topic"] == topic)
        endpoints = {r["id"] for r in section["ideas"] if r["source_id"] in (a, b)}
        relation, = [r for r in candidates() if {r["left_id"], r["right_id"]} == endpoints]
        record = next(r for r in section["ideas"] if r["source_id"] == a)
        return relation["id"], a, record["id"]
    main_topic = "Lake Survey"
    a = note(1, main_topic, "I decided to compare two lake sites.")
    note(2, main_topic, "My goal is to compare rainfall in both lakes.")
    main, = candidates()
    day[0] = 3
    runtime_cli.decide(root, project, "owner", main["id"], True)
    rejected, _, edit_item = new_pair(4, "River Survey", "I decided to test river markers.", "My goal is to verify the river markers.")
    day[0] = 5
    runtime_cli.decide(root, project, "owner", rejected, False)
    pending, _, _ = new_pair(6, "Lichen Survey", "I decided to compare lichen samples.", "My goal is to verify the lichen samples.")
    return {"confirmed": main["id"], "rejected": rejected, "pending": pending, "allowed": a, "edit_item": edit_item}


def run(wheel, browser):
    from northstar_agent_memory import policy, product
    from northstar_agent_memory.paths import data_root
    experiment = Path(__file__).resolve()
    protocol = experiment.with_name("historical-relations-protocol.md")
    receipt = {**installed_package(wheel), "platform": platform.platform(),
               "time_utc": datetime.now(timezone.utc).isoformat(), "synthetic_only": True,
               "driver_sha256": sha256(experiment.read_bytes()), "protocol_sha256": sha256(protocol.read_bytes()),
               "external_model_calls": 0, "controlled_utc_dates": True, "checks": {}}
    records = receipt["checks"]
    def check(key, actual, expected):
        records[key] = {"actual": actual, "expected": expected, "passed": actual == expected}
    def ids_of(page, url, kind, date=None):
        status, data = api(page, url, kind, **({"as_of": date} if date else {}))
        if status != 200:
            raise RuntimeError("unexpected read status " + str(status))
        return {row["id"] for row in data["relations"]}
    with tempfile.TemporaryDirectory(prefix="northstar-relations-") as tmp, ExitStack() as stack:
        base = Path(tmp)
        stack.enter_context(patch.dict(os.environ, {"NORTHSTAR_HOME": str(base/"profile"), "NORTHSTAR_TEST_MODE": "1"}))
        root = data_root()
        if not root.resolve().is_relative_to(base.resolve()):
            raise RuntimeError("profile escaped the synthetic directory")
        target = base / "lake research"
        target.mkdir()
        project = product.register(root, target)
        fixture = create_fixture(stack, root, project)
        policy.select_sources(root, project, [fixture["allowed"]], reader="single-source")
        owner = server(stack, root, project, "owner")
        limited = server(stack, root, project, "single-source")
        pw = stack.enter_context(sync_playwright())
        engine = stack.enter_context(pw.chromium.launch(channel=browser, headless=True))
        receipt["browser"] = {"channel": browser, "version": engine.version}
        page = engine.new_page(viewport={"width": 1100, "height": 800})
        limited_page = engine.new_page()
        page.set_default_timeout(6000)
        errors = []
        page.on("pageerror", lambda error: errors.append(type(error).__name__))
        arrive(page, owner)
        field = page.locator("#candidates")
        heading = page.get_by_role("heading", name="已确认联系")
        def topic():
            page.get_by_role("button", name="Lake Survey", exact=True).click()
        def text_button(text):
            return page.get_by_role("button", name=text, exact=True)
        left = "I decided to compare two lake sites."
        right = "My goal is to compare rainfall in both lakes."
        topic()
        check("current_confirmed_heading", heading.count(), 1)
        check("current_both_link_endpoints", [text_button(left).count(), text_button(right).count()], [1, 1])
        click_and_wait(page, text_button(left), "source")
        check("current_click_source_shows_correct_text", left in page.get_by_role("dialog").inner_text(), True)
        check("current_source_edit_enabled", page.get_by_role("dialog").get_by_role("button", name="更正", exact=True).is_visible(), True)
        page.locator("#close").click()
        click_and_wait(page, field, "candidates")
        check("current_pending_actions_enabled", [text_button(s).is_enabled() for s in ("确认联系", "忽略")], [True, True])

        date = "2024-01-01"
        choose_date(page, date)
        check("before_creation_relation_absent", not ids_of(page, owner, "relations", date), True)
        check("before_creation_pending_absent", not ids_of(page, owner, "candidates", date), True)
        check("before_creation_future_endpoint_absent", right not in page.locator("#result").inner_text(), True)
        for width in (1100, 600):
            page.set_viewport_size({"width": width, "height": 800})
            if field.is_visible():
                click_and_wait(page, field, "candidates")
                reason_leak = page.get_by_text("Shared subject across sources", exact=True).count()
                controls = sum(text_button(s).count() for s in ("确认联系", "忽略"))
            else:
                reason_leak = controls = 0
            check(f"precreation_browser_no_reason_or_write_actions_{width}px", [reason_leak, controls], [0, 0])
        page.set_viewport_size({"width": 1100, "height": 800})

        date = "2024-01-02"
        choose_date(page, date)
        check("before_confirmation_not_formal", fixture["confirmed"] not in ids_of(page, owner, "relations", date), True)
        check("before_confirmation_pending_only", ids_of(page, owner, "candidates", date) == {fixture["confirmed"]}, True)
        if field.is_visible():
            click_and_wait(page, field, "candidates")
        check("dated_review_has_no_mutation_buttons", sum(text_button(s).count() for s in ("确认联系", "忽略")), 0)

        date = "2024-01-03"
        choose_date(page, date)
        topic()
        check("after_confirmation_historical_heading", heading.count(), 1)
        check("after_confirmation_correct_both_link_endpoints", [text_button(left).count(), text_button(right).count()], [1, 1])
        check("after_confirmation_relation_api", ids_of(page, owner, "relations", date) == {fixture["confirmed"]}, True)
        check("after_confirmation_no_longer_pending", not ids_of(page, owner, "candidates", date), True)
        detail = text_button(left) if text_button(left).count() else text_button("查看依据").first
        click_and_wait(page, detail, "source")
        dialog = page.get_by_role("dialog")
        check("historical_source_authentic", any(word in dialog.inner_text() for word in (left, right)), True)
        check("historical_source_mutation_controls_absent", sum(dialog.get_by_role("button", name=s, exact=True).count() for s in ("更正", "撤回", "调整主题")), 0)
        page.locator("#close").click()
        check("before_dismissal_pending", ids_of(page, owner, "candidates", "2024-01-04") == {fixture["rejected"]}, True)
        check("after_dismissal_no_pending", not ids_of(page, owner, "candidates", "2024-01-05"), True)
        check("after_dismissal_never_formal", fixture["rejected"] not in ids_of(page, owner, "relations", "2024-01-05"), True)
        arrive(limited_page, limited)
        for limited_date in ("", "2024-01-03"):
            choose_date(limited_page, limited_date)
            check("scope_excludes_hidden_endpoint_" + (limited_date or "current"),
                  not ids_of(limited_page, limited, "relations", limited_date) and right not in limited_page.locator("#result").inner_text(), True)

        choose_date(page, "")
        check("return_to_current_restores_confirmed_and_review", heading.count() == 1 and field.is_visible(), True)
        held = []
        def delay_candidate(route):
            if route.request.post_data_json.get("name") == "candidates":
                held.append(route)
            else:
                route.continue_()
        page.route("**/api", delay_candidate)
        with page.expect_request(lambda req: req.url.endswith("/api") and req.post_data_json.get("name") == "candidates"):
            field.click()
        choose_date(page, "2024-01-03")
        if len(held) != 1:
            raise RuntimeError("candidate request was not delayed")
        with page.expect_response(response_for("candidates")) as late:
            held[0].continue_()
        late.value.finished()
        settled(page)
        page.unroute("**/api", delay_candidate)
        check("stale_live_response_cannot_override_dated_map", heading.count() == 1 and not text_button("确认联系").count(), True)

        # A dated request must be rejected even if a client has the live reader token.
        status, _ = api(page, owner, "decide", as_of="2024-01-06", relation_id=fixture["pending"], confirm=True)
        check("dated_decide_HTTP_refused", 400 <= status < 500, True)
        check("dated_decide_did_not_change_current_state", fixture["pending"] in ids_of(page, owner, "candidates"), True)
        status, _ = api(page, owner, "correct", as_of="2024-01-04", item_id=fixture["edit_item"],
                        action="replace", text="Synthetic rejected correction.", expected_version=1)
        check("dated_correction_HTTP_refused", 400 <= status < 500, True)
        _, current = api(page, owner, "overview")
        check("dated_correction_did_not_change_current_state", "Synthetic rejected correction." not in json.dumps(current), True)
        check("browser_uncaught_errors", errors, [])
    receipt["passed"] = sum(r["passed"] for r in records.values())
    receipt["total"] = len(records)
    return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheel", type=Path, required=True)
    parser.add_argument("--browser", default="msedge", choices=["msedge", "chrome", "chromium"])
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = run(args.wheel, args.browser)
    args.out.write_text(json.dumps(result, ensure_ascii=True, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"pass": result["passed"], "checks": result["total"],
                      "failed": [name for name, row in result["checks"].items() if not row["passed"]]}))
    raise SystemExit(int(result["passed"] != result["total"]))
