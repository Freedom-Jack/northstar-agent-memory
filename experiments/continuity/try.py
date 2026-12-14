"""Ordinary reader, two unrelated projects of work and one live, editable preference.
All library files stay inside one new temporary directory. No agents or models.
"""
import argparse
import json
from pathlib import Path
import sys
import tempfile
import threading
import webbrowser

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE.parent/"trace"),str(HERE)]
import fixture
import goals06
from preferences import seed_preference


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--src",type=Path,default=HERE.parents[1]/"src")
    cli.add_argument("--file",type=Path,help="load your own synthetic list of visits")
    cli.add_argument("--sample",action="store_true",help="print the editable example as JSON, then exit")
    cli.add_argument("--empty",action="store_true",help="skip all seeds")
    cli.add_argument("--no-open",action="store_true",help="do not start a browser")
    cli.add_argument("--no-preference",action="store_true",help="skip only the owner preference")
    args=cli.parse_args()
    visits=goals06.cases()[1]["visits"]
    if args.sample:
        print(json.dumps(visits,ensure_ascii=False,indent=2))
        return
    if args.file:
        visits=json.loads(args.file.read_bytes())
    with tempfile.TemporaryDirectory(prefix="ns-continuity-") as tmp:
        root,pid,_,sources=fixture.setup(Path(tmp).resolve(),args.src.resolve(),[] if args.empty else visits)
        from northstar_agent_memory import policy,reader_ui
        reader="fresh"
        sample=None if args.empty or args.no_preference else seed_preference(root,pid,reader)
        server,url=reader_ui.make_server(root,pid,reader)
        with server:
            thread=threading.Thread(target=server.serve_forever)
            thread.start()
            try:
                print(url,flush=True)
                if not args.no_open:
                    print("这是全新的临时库。可在页面中追加合成发言。试问“我现在做的符合一开始的构想吗？”")
                    print("选择一项后追问“那为什么？”或“后来有更正吗？”。换话题可以直接说另一件工作的名字。")
                    if sample:
                        print("在读取权限中展开历史偏好与更正，试问“"+sample["query"]+"”。")
                    print("在此输入 restrict 暂停所有来源，without-pref 排除偏好来源，all 恢复，quit 结束并移除临时库。",flush=True)
                    if reader_ui.has_display():
                        webbrowser.open(url)
                for line in sys.stdin:
                    cmd=line.strip()
                    if cmd=="quit":
                        break
                    if cmd in {"restrict","all","without-pref"}:
                        visible={"restrict":[],"all":None,"without-pref":sources}[cmd]
                        policy.select_sources(root,pid,visible,reader=reader)
                        print(json.dumps(dict(command=cmd,done=True)),flush=True)
                    else:
                        print("可用 restrict、without-pref、all、quit。",flush=True)
            except KeyboardInterrupt:
                pass
            finally:
                server.shutdown()
                thread.join()


if __name__=="__main__":
    main()
