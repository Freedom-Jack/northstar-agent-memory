"""Exercise the f16 reader twice with actual Edge clicks and a correction through the reader API."""
import argparse
import hashlib
from pathlib import Path
import sys
from unittest.mock import patch
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import feedback
sys.path.insert(0, str(HERE.parents[1] / "northstar-stage2"))
import host


def exercise(turns, url, screens):
    endpoint, secret = url.split("#")
    assert endpoint.startswith("http://127.0.0.1:")
    replacement = "验收结果通过，十人里有八人读对。"
    result = dict(case="f16", synthetic=True, encrypted=True, model_calls=0, errors=[],
                  correction="reader HTTP API between two UI reviews", views=[], screens={})
    with sync_playwright() as runtime, runtime.chromium.launch(channel="msedge", headless=True) as browser:
        result["edge"] = browser.version
        page = browser.new_page(viewport={"width":1280, "height":1220})
        page.set_default_timeout(25000)
        page.on("pageerror", lambda e:result["errors"].append(type(e).__name__))
        def button(text):
            return page.get_by_role("button",name=text,exact=True)

        def call(name):
            return page.expect_response(lambda r:r.url==endpoint+"api" and
                                        r.request.post_data_json.get("name")==name)

        def show(version, expected):
            page.locator("#topics button").first.wait_for()
            assert "#" not in page.url and secret not in page.locator("body").inner_text()
            page.locator("#query").fill("购票页面")
            button("查找").click()
            page.get_by_text("查找结果",exact=True).wait_for()
            row = page.locator("#result .entry").filter(has_text="购票页面").first
            row.get_by_role("button",name="查看依据",exact=True).click()
            dialog = page.get_by_role("dialog")
            with call("direction") as review:
                button("这段对话还有哪些空白？").click()
            assert review.value.ok
            topic = review.value.json()["state"]["coverage"]["排版"]
            ref = topic["best"]["result"]
            assert ref["speaker"]=="assistant" and ref["version"]==version
            panel = dialog.locator(".interpretation")
            item = panel.locator(".progress li").filter(has_text="排版")
            item.get_by_text("查看进度依据",exact=True).click()
            spans = {}
            for label, body, author, edition in (
                    ("本人发言",turns[1][1],"用户",1),
                    ("回看结果",expected,"助手" if version==1 else "本人更正 · 原发言来自助手",version),
                    ("最近结果",turns[6][1],"助手",1)):
                block = item.locator(".evidence").filter(has=button(label))
                assert not block.locator("p").count()
                with call("direction_evidence") as opened:
                    button(label).click()
                assert opened.value.ok and opened.value.json()["text"]==body
                assert block.locator("p").inner_text()==body
                attribution = block.locator("small").inner_text()
                assert attribution.startswith(author+" · ") and attribution.endswith("版本 "+str(edition))
                spans[label] = dict(text=body, label=attribution)
            assert dialog.evaluate("e=>e.scrollWidth<=e.clientWidth")
            if version==2:
                assert turns[2][1] not in panel.inner_text()
            item.evaluate("e=>e.scrollIntoView({block:'center'})")
            image = screens/f"feedback-v{version}.png"
            assert secret not in page.locator("body").inner_text()
            page.screenshot(path=image)
            result["screens"][image.name] = hashlib.sha256(image.read_bytes()).hexdigest()
            result["views"].append(dict(version=version, feedback=spans))
            button("关闭").click()
            dialog.wait_for(state="hidden")
            return ref["item_id"]

        page.goto(url)
        original = show(1,turns[2][1])
        response = page.request.post(endpoint+"api",headers={"Authorization":"Bearer "+secret},
                                     data=dict(name="correct",args=dict(item_id=original,action="replace",
                                                                        expected_version=1,text=replacement)))
        assert response.ok
        page.reload()
        assert show(2,replacement)==original
        assert not result["errors"]
    return result


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--screens",required=True,type=Path)
    parser.add_argument("--out",required=True,type=Path)
    options = parser.parse_args()
    if not __debug__ or sys.platform!="win32" or options.out.exists():
        parser.error("requires Windows, assertions and a fresh output path")
    options.screens.mkdir(parents=True, exist_ok=True)
    if any(options.screens.glob("feedback-v*.png")):
        parser.error("select an unused screenshot location")
    before = host.identity()
    assert before["checkout"]
    # Reuse only the experiment's temporary vault and loopback server lifecycle.
    with patch.object(feedback,"check",lambda root,p,turns,url:exercise(turns,url,options.screens)):
        report = feedback.run()
    assert before==host.identity()
    report.update(candidate=before,script=feedback.direction_eval.digest(HERE/"feedback_ui.py"))
    feedback.save(report,options.out)
    print(before["runtime_sha256_lf"],report["edge"],"two UI visits, six opened spans verified")
