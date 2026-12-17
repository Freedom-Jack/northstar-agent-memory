"""An independent read-only ranking baseline on whole synthetic user turns."""
from argparse import ArgumentParser
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
for key in list(os.environ):
    if key.startswith(("NORTHSTAR_","OPENAI_","ANTHROPIC_","CODEX_")):
        os.environ.pop(key)
sys.path[:0] = [str(HERE),str(ROOT/"src"),str(ROOT/"experiments/northstar-22")]
from cases import PAIRS, NEGATIVE, sources
from trial import EARLY, LATE, QUESTION, conversation, goals, series
from northstar_agent_memory import comparison
from count import measure


def compare(records, questions, reverse=False):
    rows = [dict(source_id=sid,id=f"{sid}-{i}",occurred_at=t,text=body)
            for sid, _, turns in records for i,(t,role,body) in enumerate(turns) if role == "user"]
    assert max(len(row["text"]) for row in rows) <= 320
    out = []
    for q, want, anchor in questions:
        available = [row for row in rows if row["source_id"] != anchor]
        ranked = comparison.rank_raw(q, available, 16)
        recent = sorted(available,key=lambda row:row["occurred_at"],reverse=True)[:16]
        out.append(dict(q=q, want=want, anchor=anchor, bm25=[r["source_id"] for r in ranked],
                        latest=[r["source_id"] for r in recent], ordered=[r["id"] for r in ranked],
                        chronological=[r["id"] for r in recent]))
    return out


def run():
    asks, reverse = [], []
    for i, (a,b,q,_) in enumerate(PAIRS):
        left,right = f"note-{i}", f"note-{i+len(PAIRS)}"
        asks.append((q,[left,right],None))
        reverse.extend([(a.split("” ")[-1],[right],left), (b,[left],right)])
    out = dict(dev=compare(sources(), asks), reverse=compare(sources(), reverse),
               negative=compare(sources(),[(q,[],None) for q in NEGATIVE]), phrasing=[])
    opening = goals()["m2"]
    for late in [LATE,LATE.replace("因为要降低返工成本","免得做完了才发现得从头再来")]:
        records = [("print","印刷",[(1,"user",EARLY)]),("class","教案",[(4321,"user",late)]),
                   conversation(opening[:1]+series(150)+opening[1:])]
        asks = [QUESTION, "新课怕白做一大堆，先给几个人讲一遍再打磨，还是开讲前把每一页都检查好？"]
        out["phrasing"].extend(compare(records, [(q,["print","class"],None) for q in asks]))
    for name, rows in out.items():
        for method in ("bm25","latest"):
            print(name, method, measure(rows, method))
    return out


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path)
    args = p.parse_args()
    result = run()
    if args.out:
        with args.out.open("x",encoding="utf8",newline="\n") as f:
            json.dump(result,f,ensure_ascii=False,indent=2)
            f.write("\n")
    else:
        assert result == json.loads((HERE/"raw.json").read_text(encoding="utf8"))
