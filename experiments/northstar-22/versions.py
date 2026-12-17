"""Version-aware browser journey in a new isolated trial, no inference."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import tempfile

from playwright.sync_api import sync_playwright

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import trial

CHANGE = "周报定稿后重印很贵，我决定先确认清样再开印，因为要降低返工成本。"


def exercise(url, dest):
    result={"errors":[],"screens":{}}
    with sync_playwright() as runtime, runtime.chromium.launch(channel="msedge",headless=True) as browser:
        result["browser"]=browser.version
        page=browser.new_page(viewport=dict(width=1280,height=1000))
        page.set_default_timeout(12000)
        page.on("pageerror",lambda e:result["errors"].append(type(e).__name__))
        page.goto(url)
        button=lambda s:page.get_by_role("button",name=s,exact=True)
        output=page.locator("#result")
        dialog=page.get_by_role("dialog")
        entries=output.locator(".pair .entry")
        def screenshot(name):
            page.screenshot(path=dest/name,full_page=not dialog.is_visible())
            result["screens"][name]=hashlib.sha256((dest/name).read_bytes()).hexdigest()
        def compare():
            page.locator("#query").fill(trial.QUESTION)
            button("对照经历").click()
            entries.nth(1).wait_for()
            assert entries.count()==2
        def inspect():
            entries.filter(has_text="周报").get_by_role("button",name="查看依据",exact=True).click()
            dialog.wait_for()
        compare()
        result["before"]=output.inner_text()
        assert trial.EARLY in result["before"] and "用草稿试讲" in result["before"]
        screenshot("choices.png")
        inspect()
        result["source"]=dialog.inner_text()
        assert trial.EARLY in result["source"]
        page.once("dialog",lambda d:d.accept(CHANGE))
        button("更正").click()
        dialog.wait_for(state="hidden")
        page.locator("#topics button").first.wait_for()
        page.reload()
        compare()
        result["after"]=output.inner_text()
        assert CHANGE in result["after"] and trial.EARLY not in result["after"]
        inspect()
        button("看版本变化").click()
        versions=dialog.locator(".versions li")
        versions.nth(1).wait_for()
        result["versions"]=versions.all_inner_texts()
        assert len(result["versions"])==2 and trial.EARLY in result["versions"][0]
        assert CHANGE in result["versions"][1]
        screenshot("history.png")
        button("关闭").click()
        button("换个问题继续").click()
        assert page.locator("#query").evaluate("e=>document.activeElement===e")
        button("质疑这组对照").click()
        assert entries.count()==2 and not output.locator(".application").count()
        entries.filter(has_text="手工课件").get_by_role("button",name="找相关经历",exact=True).click()
        entries.nth(1).wait_for()
        result["reverse"]=output.inner_text()
        assert CHANGE in result["reverse"] and trial.EARLY not in result["reverse"]
        button("跳过").click()
        output.locator(".pair").wait_for(state="hidden")
        page.locator("#topics button").first.wait_for()
        result["controls"]=["correction","reopen","timeline","continue","challenge","reverse","skip"]
        assert not result["errors"]
    return result


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--screens",type=Path,required=True)
    ap.add_argument("--out",type=Path,required=True)
    args=ap.parse_args()
    if not __debug__ or sys.platform!="win32":
        raise RuntimeError("Windows and assertions required")
    args.screens.mkdir(parents=True,exist_ok=False)
    with tempfile.TemporaryDirectory() as tmp, trial.opened(Path(tmp)/"app") as url:
        result=exercise(url,args.screens)
    with args.out.open("x",encoding="utf8",newline="\n") as f:
        json.dump(result,f,ensure_ascii=False,indent=2)
        f.write("\n")
    print(result["controls"])
