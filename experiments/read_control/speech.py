"""Development speech checks; a text classification is never a permission."""
import argparse
import json
from pathlib import Path
import sys

here=Path(__file__).resolve().parent
cli=argparse.ArgumentParser()
cli.add_argument("output",type=Path)
cli.add_argument("--src",type=Path,default=here.parents[1]/"src")
args=cli.parse_args()
sys.path.insert(0,str(args.src.resolve(strict=True)))
from northstar_agent_memory import memory_intent as intent


def predict(text):
    if hasattr(intent,"directive"):
        return intent.directive(text) or "none"
    if not intent.skip_memory(text):
        return "none"
    return "session" if intent.session_wide(text) else "turn"


data=json.loads((here/"speech.json").read_bytes())
for group,rows in data.items():
    for r in rows:
        r["actual"]=predict(r["text"])
        r["ok"]=r["expected"]==r["actual"]
        if not r["ok"] and hasattr(intent,"directive"):
            print(group,r)
    print(group,sum(x["ok"] for x in rows),"/",len(rows))
with args.output.open("x",encoding="utf8") as f:
    json.dump(data,f,ensure_ascii=False,indent=2)
