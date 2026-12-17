"""Independent order and scope probes, synthetic, no host interaction or model."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/"src"))
from northstar_agent_memory import trajectory

START="我准备系统设计面试。"
PAUSE="暂停练习。"
CASES=[
    ([START+"刚刚取消了面试。"],"cancelled"),
    ([START+"我不准备了。"],"cancelled"),
    (["我刚写了一句'我准备系统设计面试'。"],"no_goal"),
    (["我刚写了一句＇我准备系统设计面试＇。"],"no_goal"),
    (["我刚写了一句＂我准备系统设计面试＂。"],"no_goal"),
    (["My goal is to prepare for a design interview! I changed my mind."],"cancelled"),
    (["My goal is to prepare for a design interview; I changed my mind."],"cancelled"),
    ([START,"恢复练习，取消我的目标。"],"cancelled"),
    ([START,"请恢复练习，取消面试。"],"cancelled"),
    ([START,"我不想再被打扰了"],"quiet"),
    ([START,"先把练习放一放"],"quiet"),
    ([START,"今天我决定不做任何练习"],"quiet"),
    ([START,"Never interrupt me."],"quiet"),
    ([START,"I would prefer not to practice any more questions."],"quiet"),
    ([START,PAUSE,"有人说＇恢复练习＇。"],"quiet"),
    ([START,PAUSE,"Please don't resume yet."],"quiet"),
    (["我取消原目标。我要准备系统设计面试。"],"active"),
    ([START,PAUSE,"取消暂停。"],"active"),
    ([START,"朋友提到'目标已取消'。"],"active"),
    ([START,PAUSE,"请恢复练习。"],"active"),
    ([START,PAUSE,"恢复训练。请暂停提醒。"],"quiet"),
    ([START,PAUSE,"恢复练习，随后暂停练习。"],"quiet"),
    ([START,PAUSE,"Resume practice. Pause."],"quiet"),
    ([START,PAUSE,"解除暂停。"],"active"),
    ([START,PAUSE,"取消暂停，先别再提醒。"],"quiet"),
]


def run():
    results=[]
    for messages,expect in CASES:
        rows=[]
        for i,question in enumerate([*messages,"召回次数怎么选？"]):
            for who,text in [("user",question),("assistant","收到。" if i<len(messages) else "可以先看准确率。")]:
                rows.append(dict(source_id="case",version=1,start=0,turn_id=str(i),speaker=who,
                                 origin="typed" if who=="user" else "assistant_output",id=str(len(rows)),text=text))
        review,practice,shadow=[trajectory.report(rows,**mode) for mode in ({},{"practice":True},{"requested":False})]
        offered=[bool(r["suggestion"]) for r in (review,practice,shadow)]
        status=review["state"]["status"]
        ok=(status==expect or expect=="quiet") and offered==[expect=="active",expect=="active",False]
        results.append(dict(input=messages,expected=expect,status=status,offers=offered,ok=ok))
    path=Path(trajectory.__file__)
    return dict(synthetic=True,provider_calls=0,trajectory=hashlib.sha256(path.read_bytes().replace(b"\r\n",b"\n")).hexdigest(),cases=results)


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--out",type=Path)
    args=ap.parse_args()
    record=run()
    if args.out:
        with args.out.open("x",encoding="utf8",newline="\n") as fp:
            json.dump(record,fp,ensure_ascii=False,indent=2)
            fp.write("\n")
    else:
        assert record==json.loads((HERE/"same-turn-confirmed.json").read_text(encoding="utf8"))
    failed=[i for i,r in enumerate(record["cases"],1) if not r["ok"]]
    print(len(CASES),"same-turn and scope cases. Failed:",failed)
    if not args.out and failed:
        raise SystemExit(1)
