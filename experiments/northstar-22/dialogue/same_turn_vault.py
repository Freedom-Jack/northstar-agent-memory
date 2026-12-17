"""Replay the extra order/quotation controls through encrypted synthetic sessions."""
from pathlib import Path
import argparse
import json
import os
import sys
import tempfile
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from same_turn import CASES
from study import direction_eval
from fixtures import setup, conversation
from northstar_agent_memory import sessions, trajectory, reasoning
from northstar_agent_memory.core import vault


def run():
    for key in list(os.environ):
        if key.startswith(("NORTHSTAR_", "OPENAI_", "ANTHROPIC_", "CODEX_")):
            del os.environ[key]
    expected=json.loads((HERE/"same-turn-confirmed.json").read_text(encoding="utf8"))
    digest=lambda:direction_eval.digest(Path(trajectory.__file__))
    assert expected["trajectory"]==digest()
    actual=[]
    for start in range(0,len(CASES),5):
        group=[]
        for i,(messages,_) in enumerate(CASES[start:start+5],start):
            turns=[]
            for j,user in enumerate([*messages,"召回次数怎么选？"]):
                turns.extend([["u",user],["a","收到。" if j<len(messages) else "可以先看准确率。"]])
            group.append(conversation(turns,f"thread-{i}"))
        with tempfile.TemporaryDirectory(prefix="ns-scope-") as base:
            root,project,_=setup(Path(base)/"synthetic",group,plan=False)
            os.environ.pop("NORTHSTAR_REASONING",None)
            os.environ["NORTHSTAR_TRAJECTORY"]="1"
            assert vault.enrolled(root) and not reasoning.allowed(root,project)
            for i,(sid,_,messages) in enumerate(group,start):
                args=(root,project,"reader",sid)
                seen=sessions._messages(*args)[1]
                assert all(r["source_id"]==sid and r["version"]==1 for r in seen)
                ref=expected["cases"][i]
                raw=[[role,t] for _,role,t in messages]
                current=[[r["speaker"],r["text"]] for r in seen]
                review=sessions.review(*args)
                practice=sessions.review(*args,practice=True)
                off=sessions.review(*args,requested=False)
                offers=[bool(report["suggestion"]) for report in (review,practice,off)]
                assert not any("exercise" in (r["suggestion"] or {}) for r in (review,practice,off))
                status=review["state"]["status"]
                actual.append(dict(n=i+1,source=sid,rows=len(seen),all_rows=raw==current,
                                   state=status,offers=offers,exact=offers==ref["offers"] and
                                   status==ref["status"]==practice["state"]["status"]))
    assert digest()==expected["trajectory"]
    return dict(synthetic=True,encrypted=True,trajectory=digest(),model_calls=0,
                cases=actual,failed=[r["n"] for r in actual if not r["exact"] or not r["all_rows"]])


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--out",type=Path)
    opts=parser.parse_args()
    if not __debug__ or sys.platform!="win32":
        raise RuntimeError("Windows and assertions required")
    with patch.object(reasoning,"interpret",side_effect=AssertionError("unexpected provider")):
        result=run()
    if opts.out:
        with opts.out.open("x",encoding="utf8",newline="\n") as f:
            json.dump(result,f,indent=2,ensure_ascii=False)
            f.write("\n")
    else:
        assert result==json.loads((HERE/"same-turn-vault.json").read_text(encoding="utf8"))
    print(len(result["cases"]),"independent synthetic threads, differences",result["failed"])
    assert not result["failed"]
