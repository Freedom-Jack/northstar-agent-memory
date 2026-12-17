"""Run the normal reader on two disposable conversations, or your synthetic JSON."""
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
import project


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-browser",action="store_true")
    parser.add_argument("--input",type=Path,help="Synthetic conversations in demo.json format")
    flags = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="ns-session-") as tmp:
        area = Path(tmp).resolve()
        src = HERE.parents[1]/"src"
        root = project.setup(area,src)
        from northstar_agent_memory import reader_ui
        pid = project.feed.sample.register(root,area/"project")
        visits = json.loads(flags.input.read_bytes()) if flags.input else project.examples()
        ids = project.add(root,pid,area,visits)
        while True:
            server,url = reader_ui.make_server(root,pid,"reader")
            if os.getenv("NORTHSTAR_PROGRESS")!="0":
                url = url.replace("/#","/?progress=1#")
            with server:
                thread = Thread(target=server.serve_forever,daemon=True)
                thread.start()
                try:
                    print(url,flush=True)
                    if not flags.no_browser and reader_ui.has_display():
                        webbrowser.open(url)
                    print("临时项目 · h 加会话序号查绑定工具（例如 h1） · r 重开 · t 切换进展 · q 退出清理",flush=True)
                    while True:
                        cmd = input().strip().lower()
                        if cmd=="q":
                            return
                        if cmd=="t":
                            os.environ["NORTHSTAR_PROGRESS"] = "1" if os.getenv("NORTHSTAR_PROGRESS")=="0" else "0"
                            break
                        if cmd=="r":
                            break
                        if cmd.startswith("h") and (cmd[1:] or "1").isdigit():
                            n=int(cmd[1:] or "1")
                            if 1<=n<=len(ids):
                                print(json.dumps(project.bound(src,root,pid,ids[n-1]),ensure_ascii=False,indent=2),flush=True)
                finally:
                    server.shutdown()
                    thread.join()


if __name__=="__main__":
    try:
        main()
    except (KeyboardInterrupt,EOFError):
        pass
