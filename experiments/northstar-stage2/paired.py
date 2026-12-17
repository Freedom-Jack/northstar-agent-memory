"""Two matched questions, each condition in a fresh isolated Codex process. Default is offline."""
import argparse
from pathlib import Path
import json
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
sys.path.insert(0,str(HERE.parent / "northstar-next"))
from inference import ask, compact, digest, read, rows
from compare import FOCUS_PROMPT
from direction_eval import messages
from northstar_agent_memory import direction

SCHEMA = rows("id","goal","state","target","reason","step")
PROMPT = FOCUS_PROMPT + "\n在整个目标内选择一步。部分历史有自动整理的状态，只是线索，按原话核对。"


def cases():
    for case in read("threads.json"):
        if case["id"] not in {"f01","f02"}:
            continue
        prior = case["turns"]
        evidence = direction.report(messages(prior))["state"]
        goal = evidence["goal"]["text"]
        coverage = {k:v["stage"] for k,v in evidence["coverage"].items()}
        for mode,history in (
            ("ordinary",prior),
            ("brief",{"目标":goal,"最近进度":prior[1:]}),
            ("session",{"目标":goal,"近期对话":prior[1:],"话题状态":coverage,"当前限制":evidence["constraints"]}),
        ):
            assert len(compact(history)) <= 1200
            yield case["id"]+"-"+mode,[dict(id="1",history=history,request=case["request"],answer=case["answer"])]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live",action="store_true")
    parser.add_argument("--out",type=Path,default=HERE/"paired")
    a = parser.parse_args()
    results = []
    for name,packet in cases():
        path = a.out/(name+".json")
        if a.live and not path.exists():
            a.out.mkdir(exist_ok=True)
            with (a.out/(name+".attempt")).open("x",encoding="utf-8") as log:
                log.write(compact(packet)+"\n")
            ask(a.out,name,PROMPT,packet,SCHEMA)
        data = json.loads(path.read_text(encoding="utf-8"))
        assert data["input_hash"] == digest(dict(model="gpt-6-luna",effort="low",system=PROMPT,data=packet,schema=SCHEMA))
        result, = data["answer"]["rows"]
        assert result["id"] == "1"
        results.append(dict(input_chars=len(compact(packet[0]["history"])),name=name,**result))
    print(json.dumps(results,ensure_ascii=False,indent=2))


if __name__ == "__main__":
    main()
