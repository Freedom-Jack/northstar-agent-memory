"""Ordinary local reader with disposable synthetic conversations.

Open the printed loopback URL. On stdin use restrict, all, quit, or a synthetic
question to simulate a Codex prompt. No real agent, installation, or model.
"""
import argparse
import json
from pathlib import Path
import sys
import tempfile
import threading

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from first import STORY
from fixture import setup


def visits():
    return [
      dict(title='口述录音',turns=STORY),
      dict(title='海报',turns=[['我想做一张分享会海报。','你想用哪张图？']]),
      dict(title='说明卡',turns=[
        ['请把说明卡从原稿一直做到整套可用的本地文件，按计划.txt 的要求。','收到了，我先看计划。'],
        ['校样里有错字，先改一下。','我修正了校样。'],
        ['校对一次。','对照原稿检查通过。']
      ],snapshot={'name':'计划.txt','text':'计划：先整理原稿，再制作校样，然后生成勘误表，最后打包本地文件。'}),
      dict(title='等待独立项',turns=[
        [STORY[0][0],'我打算先整理口述录音，再制作字幕卡，然后生成独立的展览目录，最后打包离线展览。'],
        STORY[1],['核对后怎么样了？','字幕卡对照原稿复核未通过，仍有一处错误，需等原作者回复。']
      ]),
      dict(title='明确限定',turns=[*STORY,['只改字幕卡，别往下做。','明白。']]),
      dict(title='技术面试',turns=[
         ['我想准备整场技术面试，想练架构、评估和故障处理。还有 6 分钟。','知道了。'],
         ['我先回答架构。请求从网关发往只读副本。','架构回答仍有问题，读写分离未验证。'],
         ['架构这里用了 3 分钟。再看一次。','架构这块的检查未通过，仍有缺口。']
      ]),
    ]


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--src",type=Path,default=HERE.parents[1]/"src")
    args = cli.parse_args()
    with tempfile.TemporaryDirectory(prefix="ns-course-view-") as tmp:
        area = Path(tmp).resolve()
        root,pid,work,_ = setup(area,args.src.resolve(),visits())
        from northstar_agent_memory import policy,reader_ui
        from northstar_agent_memory.connectors import hooks
        server,url = reader_ui.make_server(root,pid,"fresh")
        with server:
            thread = threading.Thread(target=server.serve_forever)
            thread.start()
            try:
                print(url,flush=True)
                i=0
                for line in sys.stdin:
                    cmd=line.strip()
                    if cmd=="quit":
                        break
                    if cmd in ("restrict","all"):
                        policy.select_sources(root,pid,[] if cmd=="restrict" else None,reader="fresh")
                    elif cmd:
                        if i:
                            hooks.callback(root,pid,work,"codex","fresh",dict(
                                cwd=str(work),hook_event_name="Stop",session_id="fresh-thread",
                                turn_id=str(i),last_assistant_message="我知道了。"))
                        i+=1
                        hooks.callback(root,pid,work,"codex","fresh",dict(
                            cwd=str(work),hook_event_name="UserPromptSubmit",session_id="fresh-thread",
                            turn_id=str(i),prompt=cmd))
                    print(json.dumps(dict(done=True)),flush=True)
            except KeyboardInterrupt:
                pass
            finally:
                server.shutdown()
                thread.join()


if __name__=="__main__":
    main()
