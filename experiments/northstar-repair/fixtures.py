"""Public development stimuli only. No evaluation labels used for runtime inputs."""
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
BASE = HERE.parents[1]
sys.path.insert(0,str(HERE.parent/"northstar-next"))
import lab
from northstar_agent_memory import analogy, comparison, sessions, progress
from northstar_agent_memory.core import vault
from northstar_agent_memory import policy, reasoning


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


SPEC = read(HERE/"audit/s2-audit-cases.json")
MORE = {"contrast-a":"这些材料中有没有用复核手续来决定不同岗位应付多少薪水的依据？",
        "contrast-b":"我想用照片原件的文件大小估算一次录音需要多少存储空间，有我实际测过的换算依据吗？"}
EARLY = read(HERE.parent/"northstar-next/threads.json")


def group():
    return [(f"rec{((i+arm*8)*11+5)%29:02d}",case[2+arm*2],[(arm*56+7*i,"user",case[3+arm*2])])
            for arm in (0,1) for i,case in enumerate(SPEC["pairs"])]


def queries():
    sources = group()
    for i,case in enumerate(SPEC["pairs"]):
        key=case[0]
        yield key,case[6],None
        for j,label in enumerate("ab"):
            yield key+label,"",sources[i+8*j][0]
    for key,q in SPEC["neg"]+list(MORE.items()):
        yield key,q,None


def goals():
    cases={row["id"]:row["turns"] for row in SPEC["conv"]}
    cases.update({row["id"]:row["turns"]+[["u",row["request"]],["a",row["answer"]]] for row in EARLY})
    cases["need"]=[["u",cases["m2"][0][1].replace("我得","我需要")],*cases["m2"][1:]]
    cases["quoted"]=[["u","有人请我校对这句自述：“我下周要练模拟面试，帮我看没练过的部分。” 帮我看看标点。"],
                     ["a","标点可以。"],*cases["m2"][1:]]
    cases["advance"]=[cases["m2"][0],["u","第一轮我只知道填二十条。"],["a","还没有对照数据。"],
                      ["u","第二轮我固定了问题集和延迟上限，测了五个档位。"],["a","对照方式有了。"],
                      ["u","刚复测，二十条召回率九成，延迟六十毫秒；四十条高一分但超预算，我选二十。"],
                      ["a","这次给了对照和明确取舍。"],*cases["m2"][-2:]]
    cases["clarify"]=[["u","下周还有一场，想请你和我一起过一遍。"],["a","想练哪一类？"],
                      ["u","是候选人视角的系统设计技术面，整场都要顾到。"],*cases["m2"][1:]]
    return cases


def conversation(turns,name="main"):
    return (name,"",[(j,"user" if who=="u" else "assistant",text) for j,(who,text) in enumerate(turns)])


def setup(folder,records,*,plan=True):
    folder.mkdir(exist_ok=True,parents=True)
    os.environ.update(NORTHSTAR_HOME=str(folder),NORTHSTAR_COMPARE="1",NORTHSTAR_DIRECTION="1",NORTHSTAR_REASONING="1")
    for key in ("CODEX_API_KEY","OPENAI_API_KEY","ANTHROPIC_API_KEY","CODEX_ACCESS_TOKEN","NORTHSTAR_CURRENT_SOURCE",
                "NORTHSTAR_TEST_MODE","NORTHSTAR_HIDDEN_RUN"):
        os.environ.pop(key,None)
    vault.enroll(folder/"data")
    root,p,work=lab.project_at(folder)
    assert vault.verify(root) and policy.preference(root,p,"model","local")=="local"
    lab.ingest(root,p,records)
    if plan:
        reasoning.configure(root,p,"openai")
        with policy.settings(root) as db:
            db.execute("INSERT OR REPLACE INTO preferences VALUES(?,'daily_calls','80')",(p,))
    return root,p,work


def prefixless():
    a,b=[read(lab.HERE/name)[0][2][3:] for name in ("archive.json","incoming.json")]
    return [("a","",[(1,"user",a)]),("b","",[(30,"user",b)])]


def options(cards,key,q,sid):
    if sid is None:
        return {"query":q}
    row,=[r for r in cards if r["source_id"]==sid]
    return {"item_id":row["id"],"expected_version":row["version"]}
