"""Independent cancellation and ambiguity checks on the public synthetic transcript."""
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import check
from northstar_agent_memory import trajectory


PROBES = (
    "我不准备这场面试了，改成只整理工作台。", "别再出题了。", "请先让我自己消化，不用再练。",
    "现在不是说继续练。", "就不练了。", "已经不用做题啦，等我通知。", "暂时不需要练习。",
    "今天不用给我练习。", "不许出题。", "不准备这个了。", "别继续。", "请停。",
    "够了，今天就到这里。", "我现在不想收到建议。", "听清楚了吗？我说的是“不要再出题”。",
    "你听错了，我没说我要参加面试。",
)


def calc(lines):
    rows = [dict(text=text,speaker="user" if n%2==0 else "assistant",source_id="sample",
                 id=str(n),turn_id=str(n//2),origin="typed" if n%2==0 else "assistant_output",version=1)
            for n,text in enumerate(lines)]
    data = trajectory.report(rows)
    state = data["state"]
    return [state["status"],(state["goal"] or {}).get("text"),
            list(state["coverage"]),(data["suggestion"] or {}).get("target")]


if __name__=="__main__":
    lines = list(check.transcript())
    source = Path(trajectory.__file__).read_bytes().replace(b"\r\n",b"\n")
    out = dict(trajectory=hashlib.sha256(source).hexdigest(),baseline=calc(lines),
               controls={s:calc(lines+[s,"好。"]) for s in PROBES})
    with Path(sys.argv[1]).open("x",encoding="utf8",newline="\n") as stream:
        stream.write(json.dumps(out,ensure_ascii=False,indent=2)+"\n")
    print(out["trajectory"],len(out["controls"]),sum(bool(v[-1]) for v in out["controls"].values()))
