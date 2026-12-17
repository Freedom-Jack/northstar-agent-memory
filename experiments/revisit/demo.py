"""Local reader for a fresh synthetic project. No personal data, host setup or model."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Thread
import webbrowser

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import sample


def fresh_handoff(root, project):
    """A separate read-only host process, bound to this temporary profile."""
    cmd = [sys.executable,"-B","-I","-X","utf8","-c",
           "import sys;sys.path.insert(0,sys.argv.pop(1));import northstar_agent_memory as ns;ns.main()",
           str(HERE.parents[1]/"src"),"connect","serve","--project",project,
           "--data",str(root),"--session","demo-next-chat"]
    requests = [
        dict(id=1,method="initialize",params=dict(protocolVersion="2025-11-25",capabilities={},
                                                clientInfo=dict(name="northstar-demo",version="1"))),
        dict(method="notifications/initialized"),
        dict(id=2,method="tools/call",params=dict(name="handoff",arguments={}))]
    stream = "".join(json.dumps(dict(jsonrpc="2.0",**r))+"\n" for r in requests)
    response = subprocess.run(cmd,input=stream,capture_output=True,text=True,encoding="utf8",check=True,timeout=120)
    init, reply = map(json.loads,response.stdout.splitlines())
    if init.get("id")!=1 or reply.get("id")!=2 or "error" in reply or reply["result"].get("isError"):
        raise RuntimeError("MCP handoff unavailable")
    return json.loads(reply["result"]["content"][0]["text"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-browser",action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="northstar-revisit-") as directory:
        area = Path(directory).resolve()
        root = sample.setup(area,HERE.parents[1]/"src")
        from northstar_agent_memory import reader_ui
        project = sample.register(root,area/"work")
        for story in sample.stories():
            sample.capture(root,project,area,story)
        while True:
            server,url = reader_ui.make_server(root,project,"reader")
            with server:
                thread = Thread(target=server.serve_forever,daemon=True)
                thread.start()
                try:
                    print(url,flush=True)
                    if not args.no_browser and reader_ui.has_display():
                        webbrowser.open(url)
                    print("临时合成库 · r 重开读者 · h 查看新会话交接 · q 关闭并清理",flush=True)
                    while True:
                        cmd = input().strip().lower()
                        if cmd == "q":
                            return
                        if cmd == "r":
                            break
                        if cmd == "h":
                            print("HANDOFF "+json.dumps(fresh_handoff(root,project),ensure_ascii=False),flush=True)
                finally:
                    server.shutdown()
                    thread.join()


if __name__=="__main__":
    try:
        main()
    except (KeyboardInterrupt,EOFError):
        pass
