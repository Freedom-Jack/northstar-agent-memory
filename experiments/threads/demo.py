"""A new disposable local project in the ordinary reader. No scoring imports."""
import argparse
import json
import os
from pathlib import Path
import sys
import tempfile
from threading import Thread
import webbrowser

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import feed


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--no-browser",action="store_true")
    args.add_argument("--empty",action="store_true",help="Start with no records")
    flags = args.parse_args()
    with tempfile.TemporaryDirectory(prefix="northstar-threads-") as tmp:
        area = Path(tmp).resolve()
        package = HERE.parents[1]/"src"
        root = feed.setup(area,package)
        from northstar_agent_memory import reader_ui
        pid = feed.sample.register(root,area/"work")
        if not flags.empty:
            visits = json.loads((HERE/"demo.json").read_bytes())+json.loads((HERE/"dense.json").read_bytes())
            print("正在整理临时项目中的合成发言与工作快照…",flush=True)
            feed.add(root,pid,area,visits)
        while True:
            server,url = reader_ui.make_server(root,pid,"reader")
            with server:
                thread = Thread(target=server.serve_forever,daemon=True)
                thread.start()
                try:
                    print(url,flush=True)
                    if not flags.no_browser and reader_ui.has_display():
                        webbrowser.open(url)
                    print("临时项目 · r 重开 · h 问新会话 · t 切换工作视图 · q 退出并清理",flush=True)
                    while True:
                        cmd = input().strip().lower()
                        if cmd=="q":
                            return
                        if cmd=="t":
                            os.environ["NORTHSTAR_WORKSPACE"] = "0" if os.environ["NORTHSTAR_WORKSPACE"]=="1" else "1"
                            break
                        if cmd=="r":
                            break
                        if cmd=="h":
                            print("输入要核对的问题并回车。",flush=True)
                            query = input().strip()
                            if query:
                                result = feed.call(package,root,pid,{"recall":("recall",dict(mode="pull",query=query))})
                                print(json.dumps(result,ensure_ascii=False,indent=2),flush=True)
                finally:
                    server.shutdown()
                    thread.join()


if __name__=="__main__":
    try:
        main()
    except (KeyboardInterrupt,EOFError):
        pass
