"""Open the ordinary reader over a new, temporary library."""
import argparse
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import webbrowser
sys.path.insert(0,str(Path(__file__).resolve().parent))
from fixture import HERE,samples,setup


def main():
    cli=argparse.ArgumentParser()
    cli.add_argument("--empty",action="store_true")
    cli.add_argument("--off",action="store_true",help="use the previous work view")
    cli.add_argument("--all",action="store_true",help="include synthetic exercise and project conversations")
    cli.add_argument("--no-open",action="store_true")
    cli.add_argument("--file",type=Path,help="your synthetic visits in the demo.json format")
    cli.add_argument("--src",type=Path,default=HERE.parents[1]/"src")
    args=cli.parse_args()
    data=[] if args.empty else json.loads(args.file.read_bytes()) if args.file else samples()
    if args.all:
        from course import visits
        data.extend(visits())
    with tempfile.TemporaryDirectory(prefix="ns-trace-") as tmp:
        root,pid,work,ids=setup(Path(tmp).resolve(),args.src.resolve(),data)
        if args.off:
            os.environ["NORTHSTAR_TRACE"]="0"
        from northstar_agent_memory import policy,reader_ui
        server,url=reader_ui.make_server(root,pid,"fresh")
        with server:
            thread=threading.Thread(target=server.serve_forever)
            thread.start()
            try:
                print(url,flush=True)
                if not args.no_open:
                    print("在工作全貌里提问或添加合成发言。restrict 限制来源，all 恢复，quit 退出。",flush=True)
                    if reader_ui.has_display():
                        webbrowser.open(url)
                for line in sys.stdin:
                    cmd=line.strip()
                    if cmd=="quit":
                        break
                    if cmd in ("restrict","all"):
                        policy.select_sources(root,pid,[] if cmd=="restrict" else None,reader="fresh")
                    print(json.dumps({"command":cmd,"done":True}),flush=True)
            except KeyboardInterrupt:
                pass
            finally:
                server.shutdown()
                thread.join()


if __name__=="__main__":
    main()
