"""A disposable reader, synthetic local host and a fresh stdio tool client. No account."""
import argparse
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import webbrowser

sys.path.insert(0,str(Path(__file__).resolve().parent))
import fixture
from fixture import HERE,event


def main():
    cli=argparse.ArgumentParser()
    cli.add_argument("--no-open",action="store_true")
    args=cli.parse_args()
    with tempfile.TemporaryDirectory(prefix="ns-read-") as tmp:
        src=HERE.parents[1]/"src"
        root,pid,work,sources=fixture.setup(Path(tmp).resolve(),src)
        from northstar_agent_memory import policy,read_access,reader_ui
        from northstar_agent_memory.connectors import hooks
        binding=root,pid,work,"codex","fresh"
        local=root,pid,"fresh"
        conversation="dye"
        turn=0
        def native(kind,text=""):
            return event(binding,conversation,turn,text,kind)
        native("UserPromptSubmit","今天只讨论工坊的材料。")
        native("Stop","好的。")
        def status():
            return read_access.status(*local,local=True)
        server,url=reader_ui.make_server(*local)
        with server:
            thread=threading.Thread(target=server.serve_forever)
            thread.start()
            try:
                print(url,flush=True)
                if not args.no_open:
                    print("在本页点「读取权限」。命令行也可直接输入一句话，stop 结束该轮。")
                    print("deny 本轮不读 · session 本会话不读 · ask 原话查找 · tools 新进程读取 · end 结束会话")
                    print("resume 恢复当前会话 · restrict 限制来源 · all 恢复来源 · quit 关闭临时库",flush=True)
                    if reader_ui.has_display():
                        webbrowser.open(url)
                for line in sys.stdin:
                    cmd=line.strip()
                    if cmd=="quit":
                        break
                    info={}
                    sid="hook-"+hooks.identity(pid,binding[3],conversation)
                    if cmd=="tools":
                        os.environ["NORTHSTAR_CURRENT_SOURCE"]=sid
                        calls=dict(status=("read_status",{}),recall=("recall",{"query":"蜡染工坊的印章当时用什么？"}))
                        if status()["sources"]!="none":
                            calls["source"]=("source",{"source_id":sources[0]})
                        info=fixture.project.feed.call(src,root,pid,calls)
                        if "source" not in calls:
                            info["source"]={"skipped":"本绑定没有获准的来源。"}
                    elif cmd in ("restrict","all"):
                        policy.select_sources(root,pid,[] if cmd=="restrict" else None,reader="fresh")
                    elif cmd=="resume":
                        now=status()
                        row=next((t for t in now["targets"] if t["id"]==sid),None)
                        if row:
                            read_access.control(*local,target=sid,action="resume",
                                expected_revision=now["revision"],checkpoint=row["checkpoint"])
                    elif cmd=="stop":
                        info=native("Stop","收到。")
                    elif cmd=="end":
                        info=native("SessionEnd")
                        conversation+="x"
                    elif cmd and cmd!="status":
                        turn+=1
                        text={"deny":"这次不要读我过去的内容。只看刚画的图。",
                              "session":"整场对话都不使用记忆。",
                              "ask":"请查一下蜡染工坊印章原来的决定。"}.get(cmd,cmd)
                        info=native("UserPromptSubmit",text)
                    print(json.dumps({**status(),"result":info},ensure_ascii=False),flush=True)
            except KeyboardInterrupt:
                pass
            finally:
                server.shutdown()
                thread.join()


if __name__=="__main__":
    main()
