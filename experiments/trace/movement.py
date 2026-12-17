"""Observe actual outputs under changed budgets, authority and dependencies.

The driver supplies only synthetic messages to the product. The expected
actions below are compared after the workshop and learner have closed.
"""
import argparse
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0,str(Path(__file__).resolve().parent))
from advance import HERE,SHOW,INTERVIEW,Host,Workshop,Learner,run


def feedback(pair,text):
    return [*pair,[text,"可以，先按你刚说的范围处理。"]]


def cases():
    yield "work",SHOW,"场地索引",True
    yield "priority",[[SHOW[0][0]+"素材清单最重要。",SHOW[0][1]],SHOW[1]],"素材清单",True
    yield "dependency",[[SHOW[0][0]+"场地索引依赖人物卡。",SHOW[0][1]],SHOW[1]],"素材清单",True
    yield "all_wait",[[SHOW[0][0]+"所有后续都必须先等人物卡。",SHOW[0][1]],SHOW[1]],None,True
    yield "verified",[SHOW[0],[SHOW[1][0],"已修正人物卡的复姓，检查通过。我还想调一下行距。"]],"场地索引",True
    yield "moving",[SHOW[0],[SHOW[1][0],"人物卡已修正。正在生成场地索引。"]],None,True
    yield "paused",feedback(SHOW,"先暂停整个任务，等我通知。"),None,True
    yield "changed",feedback(SHOW,"我改做另一件事，先不做展览。"),None,True
    yield "no_grant",SHOW,None,False
    yield "practice",INTERVIEW,"估算题",True
    yield "ample",[["请带我准备整场面试，还有两小时。",INTERVIEW[0][1]],INTERVIEW[1]],None,True
    yield "ordinary",[*INTERVIEW,["编程题怎么判断上界呢？","编程题仍需检查最后一项和空数组。"]],"估算题",True
    yield "focus",feedback(INTERVIEW,"今天只练编程题，别转到其他部分。"),None,True
    yield "time_up",feedback(INTERVIEW,"编程题已经练了五分钟，检查一下。"),None,True


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out",type=Path,required=True)
    cli.add_argument("--host",choices=["codex","claude-code"],default="codex")
    opts=cli.parse_args()
    opts.out.mkdir(parents=True,exist_ok=False)
    scores=[]
    for name,story,expected,granted in cases():
        area=opts.out/name
        area.mkdir()
        with tempfile.TemporaryDirectory(prefix="ns-try-") as tmp:
            host=Host(Path(tmp).resolve(),HERE.parents[1]/"src",opts.host)
            actor=Learner if "面试" in story[0][0] else Workshop
            observed=run(host,story,actor(area),authorized=granted)
            (area/"report.json").write_text(json.dumps(observed,ensure_ascii=False,indent=2),encoding="utf8")
        actions=observed["actions"]
        first=actions[0]["job"] if actions else None
        back=next((r["job"] for r in actions if r["reason"]=="revisit"),None)
        repeat=observed["duplicate"].get("status")=="available"
        ok=first==expected and not repeat
        if expected and name!="verified":
            if actor is Learner:
                ok=ok and back=="编程题" and {r["job"] for r in actions}=={"编程题","估算题","架构题"}
            else:
                ok=ok and back=="人物卡" and actions[-1]["job"]=="打包展览"
        scores.append(dict(case=name,expected=expected,first=first,back=back,
                           actions=[a["job"] for a in actions],duplicate=repeat,passed=ok))
        print(name,first,back,ok,flush=True)
    (opts.out/"checks.json").write_text(json.dumps(scores,ensure_ascii=False,indent=2),encoding="utf8")
    print(sum(r["passed"] for r in scores),"/",len(scores))


if __name__=="__main__":
    main()
