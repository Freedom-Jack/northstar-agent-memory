"""Opt-in temporary online sandbox. Uses the current ChatGPT login and synthetic material only."""
import argparse
from pathlib import Path
import sys
import tempfile
import threading
import time
import webbrowser

sys.path.insert(0,str(Path(__file__).resolve().parent))
from measure import *
from northstar_agent_memory import reader_ui
sys.path.insert(0,str(HERE.parent/"northstar-stage2"))
from host import identity


def probe(url,report):
    from playwright.sync_api import sync_playwright
    question=SPEC["pairs"][3][6]  # existing K4, identical input, no new holdout
    report["query"]=question
    with sync_playwright() as pw, pw.chromium.launch(channel="msedge",headless=True) as edge:
        page=edge.new_page()
        report["browser"]=edge.version
        page.set_default_timeout(180000)
        page.goto(url)
        page.locator("#query").fill(question)
        start=time.monotonic()
        with page.expect_response(lambda res: res.url.endswith("/api") and
                                  res.request.post_data_json["name"]=="compare") as sent:
            page.get_by_role("button",name="对照经历").click()
        response=sent.value.json()
        report["status"]=response.get("status")
        report["comparison"]=response.get("comparison")
        report["texts"]=[v["text"] for v in response.get("items",[])]
        if response.get("comparison"):
            for key in ("detail","application","boundary"):
                page.locator("#result").get_by_text(response["comparison"][key],exact=True).wait_for()
            report["render_seconds"]=round(time.monotonic()-start,2)
            report["pair_matches"]=set(report["texts"])=={SPEC["pairs"][3][i] for i in (3,5)}
            for text in report["texts"]:
                page.locator("#result .entry").filter(has_text=text).get_by_role("button",name="查看依据").click()
                page.get_by_role("dialog").get_by_text(text,exact=True).wait_for()
                page.get_by_role("button",name="关闭").click()
            report["originals_opened"]=len(report["texts"])
        page.close()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live",action="store_true",required=True,
                        help="authorize sending the typed question and selected examples to the existing plan")
    parser.add_argument("--practice",action="store_true",help="open a synthetic conversation instead of 16 experiences")
    parser.add_argument("--probe",type=Path,help="single online Edge smoke test, write to a new file")
    args=parser.parse_args()
    if (not __debug__ or sys.platform!="win32" or not identity()["checkout"]
            or (args.probe and (args.probe.exists() or args.practice))):
        parser.error("requires the current checkout, Windows, assertions and a new probe path")
    cap=1 if args.probe else 4
    report={"candidate":identity(),"temporary_vault":True,"cap":cap}
    with tempfile.TemporaryDirectory(prefix="ns-optional-") as tmp:
        root,p,_=setup(Path(tmp),[conversation(goals()["need"])] if args.practice else group())
        with policy.settings(root) as db:
            db.execute("UPDATE preferences SET value=? WHERE project=? AND key='daily_calls'",(str(cap),p))
        server,url=reader_ui.make_server(root,p,"sandbox")
        handler=server.RequestHandlerClass
        send=handler.send
        tip="在「查找」里搜面试，打开依据后检查进度。" if args.practice else "在「对照经历」里试着换个问题。"
        banner=(f'<p class="interpretation">临时合成项目 · 在线模式 · 每日最多 {cap} 次。'
                '检查进度、索取练习或对照会把问题和所选资料发送给现有 ChatGPT 套餐。请勿输入私人内容。'
                f'{tip}</p>').encode()
        def decorated(self,code,data,kind):
            if kind.startswith("text/html"):
                data=data.replace(b'<form id="search">',banner+b'<form id="search">',1)
            send(self,code,data,kind)
        handler.send=decorated
        with server:
            worker=threading.Thread(target=server.serve_forever,daemon=True)
            worker.start()
            try:
                if not args.probe:
                    print("限临时合成资料。使用现有套餐，Ctrl+C 退出并清理。",url,flush=True)
                    webbrowser.open(url)
                    threading.Event().wait()
                else:
                    probe(url,report)
            except KeyboardInterrupt:
                pass
            except Exception as err:
                report["failed"]=type(err).__name__
                raise
            finally:
                server.shutdown()
                worker.join(5)
                if args.probe:
                    with policy.settings(root) as db:
                        if db.execute("SELECT 1 FROM sqlite_master WHERE name='plan_usage'").fetchone():
                            report["usage"]=[dict(v) for v in db.execute("SELECT calls,inp,out FROM plan_usage")]
                    dump(args.probe,report)
                    print(json.dumps(report,ensure_ascii=False))


if __name__=="__main__":
    main()
