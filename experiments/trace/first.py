"""Same synthetic speech through the old and new user-facing protocols."""
from pathlib import Path
import argparse
import json
import os
import sys
import tempfile
sys.path.insert(0,str(Path(__file__).resolve().parent))
from fixture import HERE,samples,setup,project

STORY=[
    ["请把社区口述展从素材一直做到整套可用的离线展览，在本地完成。","我打算先整理口述录音，再制作字幕卡，然后生成展览目录，最后打包离线展览。"],
    ["字幕卡上姓氏拼错了，先改一下。","修正了字幕卡的姓氏，还没和原稿复核。"],
    ["对照录音核对一下。","我已对照录音复核，字幕卡上的姓氏全部正确，检查通过。我还可以继续微调字幕卡的行间距。"],
]


def capture(area,src):
    root,pid,work,ids=setup(area,src,samples()+[dict(title="剪辑",turns=STORY)])
    from northstar_agent_memory import workspace,product,sessions
    q="拼版桌现在做的，符合一开始的构想吗？请分开看。"
    asks={"review":("recall",dict(mode="pull",query=q)),
          "plain":("recall",dict(mode="pull",query=q,plain=True)),
          "handoff":("handoff",dict(query=q))}
    out=project.feed.call(src,root,pid,asks)
    out["course"]=project.bound(src,root,pid,ids[-1])
    out["messages"]=sessions._snapshot(root,pid,"fresh",ids[-1])[1]
    out["visible"]=[r for g in workspace._read(root,pid,dict(),"fresh").values() for r in g["rows"]]
    out["rows"]=product._archive_rows(root,[pid],{},pid,"fresh")
    print("materials",len(out["review"]["items"]))
    print("snapshot",[(r["speaker"],r["text"][:20]) for r in out["messages"]])
    print("course",out["course"].get("suggestion"))
    return out


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("out",type=Path)
    cli.add_argument("--src",type=Path,default=HERE.parents[1]/"src")
    args=cli.parse_args()
    with tempfile.TemporaryDirectory(prefix="ns-trace-") as tmp:
        data=capture(Path(tmp).resolve(),args.src.resolve())
        with args.out.open("x",encoding="utf8") as f:
            json.dump(data,f,ensure_ascii=False,indent=2)
