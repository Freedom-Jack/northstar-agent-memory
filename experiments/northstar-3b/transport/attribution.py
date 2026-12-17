"""Read-only reader checks around an adopted assistant suggestion. Disposable SQLCipher profile."""
import argparse
import json
from pathlib import Path
import sys
from time import monotonic
import traceback

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pipeline as lab
from northstar_agent_memory.transcript import Message, Source
from playwright.sync_api import sync_playwright

IDEA = "我建议修图时先记录亮度再调色，因为要区分两种变化的影响。"
YES = "好，我采纳你刚才的建议。"
REVOKE = "修图时先记录亮度再调色的决定我撤回了，新的顺序还没定。"


def append(root, p, index):
    text = [IDEA, YES, REVOKE][index]
    source = "lighting" if index < 2 else "later"
    speaker, origin = ("assistant", "assistant_output") if not index else ("user", "typed")
    when = (lab.WHEN + lab.timedelta(days=3*index)).isoformat()
    with lab.SQLiteHistoryStore(root) as history:
        if index != 1:
            history.add_source(Source(source, app="codex", project=p, started_at=when), scope=p)
        history.append_message(Message(f"m{index}", source, int(index == 1), speaker, text, when, origin=origin))
    result = lab.product.after_capture(root, p)
    assert not result["pending"] and not result["calls"] and not result["errors"]


def check(post):
    def public(rows):
        return [{k:r[k] for k in ("text", "speaker", "kind", "status", "attribution", "reason", "version",
                                  "message_id", "source_id", "change_evidence") if k in r} for r in rows]

    overview = post("overview")
    handoff = post("handoff")["state"]
    result = dict(map=public([r for t in overview["topics"] for k in ("ideas", "contextual", "passages", "questions")
                             for r in t[k]]), history=public([r for t in overview["topics"] for r in t["changes"]]),
                  handoff=public([r for group in handoff.values() for r in group]),
                  resume=public(post("recall", query="接着上次", mode="resume")["items"]))
    result["assertion"] = {key: any(r["text"] == IDEA for r in result[key]) for key in ("map", "handoff", "resume")}
    return result


def surface(url, report):
    with (sync_playwright() as runtime,
          runtime.chromium.launch(channel="msedge", headless=True,
            args=["--disable-background-networking", "--disable-sync", "--no-first-run"]) as browser):
        report.update(edge=browser.version, errors=[])
        page = browser.new_page(viewport={"width": 1280, "height": 960})
        page.route("**/*", lambda route: route.continue_() if route.request.url.startswith(url.split("#")[0])
                   else route.abort())
        page.set_default_timeout(12000)
        page.on("pageerror", lambda error: report["errors"].append(type(error).__name__))
        page.goto(url)
        page.get_by_role("button", name="对照经历", exact=True).wait_for()
        entry = page.locator("#result .entry").filter(has_text=IDEA)
        report["map"] = page.locator("#result").inner_text()
        if entry.count():
            entry.first.get_by_role("button", name="查看依据", exact=True).click()
            dialog = page.get_by_role("dialog")
            dialog.wait_for()
            basis = dialog.get_by_role("button", name="查看导致变更的原文", exact=True)
            if basis.count():
                basis.click()
                dialog.get_by_text(YES, exact=True).first.wait_for()
            report["detail"] = dialog.inner_text()
        page.close()


def run(report):
    lab.initialize()
    with lab.project() as (_, root, work, project), lab.host.reader(root, project) as (post, url):
        report["cipher"] = lab.vault.verify(root)
        for n, name in enumerate(("suggested", "adopted", "withdrawn")):
            append(root, project, n)
            report[name] = check(post)
            if n == 1:
                surface(url, report.setdefault("visible", {}))
        for name, sources in (("removed", ["lighting"]), ("restored", None)):
            lab.policy.select_sources(root, project, sources, reader=lab.host.READER)
            report[name] = check(post)
            if name == "removed":
                assert REVOKE not in str(report[name]) and "later" not in str(report[name])
                try:
                    post("source", source_id="later")
                except RuntimeError:
                    report["source_blocked"] = True
                else:
                    raise AssertionError("restricted source was readable")
        for sid, expected in (("lighting", [("assistant", IDEA), ("user", YES)]), ("later", [("user", REVOKE)])):
            assert [(r["speaker"], r["text"]) for r in post("source",source_id=sid)["messages"]] == expected
        report["verbatim"] = True
    report["cleaned"] = True


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("use a fresh path")
    start = monotonic()
    out = dict(candidate=lab.host.identity(), synthetic=True, online=0,
               inputs={k:lab.digest(lab.HERE / k) for k in ("attribution.md", "attribution.py")})
    try:
        run(out)
    except Exception as exc:
        out["failure"] = dict(error=type(exc).__name__, frames=[
            [Path(frame.filename).name, frame.lineno] for frame in traceback.extract_tb(exc.__traceback__)])
        raise
    finally:
        out.update(end=lab.host.identity(), seconds=round(monotonic()-start, 3))
        with args.out.open("x", encoding="utf8", newline="\n") as stream:
            json.dump(out, stream, indent=2, ensure_ascii=False)
            stream.write("\n")
        print({k:v["assertion"] for k,v in out.items() if isinstance(v,dict) and "assertion" in v})
        print(out.get("visible",{}))
