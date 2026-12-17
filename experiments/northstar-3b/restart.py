"""Independent processes and encrypted copies. The data path is always generated here."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from time import perf_counter

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
for name in list(os.environ):
    if name.startswith(("NORTHSTAR_","ANTHROPIC_","OPENAI_","CODEX_")):
        os.environ.pop(name)
sys.path[:0]=[str(ROOT/"src"),str(ROOT/"experiments/northstar-repair")]
from fixtures import setup, lab, vault
from northstar_agent_memory import operations, policy, product, comparison
from northstar_agent_memory.forgetting import forget_source

CLAIM = "我决定巡展运单用纸质档案夹，因为需要盖章。"
CHANGE = "我撤回巡展运单用纸质档案夹的决定，其他安排不变。"
OTHER = "我决定巡展标牌用纸质底板，因为便于替换。"
ASK = "我决定用纸质档案夹了吗？"
OPTIONS = {f"NORTHSTAR_{name}":"1" for name in ("TRAJECTORY","DIRECTION","COMPARE","DISCOVERY")}


def inspect(root, p):
    assert vault.verify(root)
    packet = {}
    def call(name,**args):
        return lab.call(root,p,name,**args)
    for kind, result in [
            ("map",lab.active(call("overview"))),
            ("handoff",call("handoff")["state"]),
            ("resume",call("recall",mode="resume",query="继续上次")),
            ("pull",call("recall",query=ASK)),
            ("compare",call("compare",query=ASK)),
            ("pool",comparison.evidence_pool(root,p,{},"owner"))]:
        packet[kind]=dict(old=CLAIM in str(result), retained=OTHER in str(result), change=CHANGE in str(result))
        assert not packet[kind]["old"],kind
        if kind in ("map","handoff","resume"):
            assert packet[kind]["retained"],kind
    assert call("source",source_id="first")["messages"][0]["text"]==CLAIM
    return packet


def restarted(root,p):
    script="""import sys,json,os
from pathlib import Path
sys.path.insert(0,sys.argv[1])
import restart
root=Path(sys.argv[2])
os.environ.update(restart.OPTIONS,NORTHSTAR_HOME=str(root.parent))
assert Path(restart.product.__file__).resolve().is_relative_to(restart.ROOT/'src')
print(json.dumps(restart.inspect(root,sys.argv[3])))"""
    raw=subprocess.check_output([sys.executable,"-B","-I","-X","utf8","-c",script,str(HERE),str(root),p],
                                cwd=root.parent,encoding="utf8",timeout=90)
    return json.loads(raw)


def run():
    began=perf_counter()
    with tempfile.TemporaryDirectory(prefix="synthetic-reopen-") as name:
        base=Path(name)
        root,p,_=setup(base/"profile",[("first","运单",[(1,"user",CLAIM)]),
                                       ("parallel","标牌",[(2,"user",OTHER)])],plan=False)
        os.environ.pop("NORTHSTAR_REASONING",None)
        os.environ.update(OPTIONS)
        assert CLAIM in str(lab.call(root,p,"handoff"))
        operations.backup(root,base/"past")
        lab.ingest(root,p,[("second","变更",[(4300,"user",CHANGE)])])
        report=dict(active=inspect(root,p),restart=restarted(root,p))
        assert report["active"]==report["restart"]
        old=base/"isolated"/"data"
        report["stale_quarantined"]=operations.restore(base/"past",old,current=root)["quarantined"]
        assert report["stale_quarantined"] and lab.call(old,p,"handoff")["status"]=="read_off"
        operations.backup(root,base/"current")
        copy=base/"copy"/"data"
        assert not operations.restore(base/"current",copy,current=root)["quarantined"]
        report["rebuilt"]=operations.rebuild(copy)
        report["fresh_copy"]=restarted(copy,p)
        assert report["fresh_copy"]==report["active"]
        for reader_sources in (["first","parallel"],None):
            policy.select_sources(root,p,reader_sources,reader="owner")
            packet=restarted(root,p)
            report["denied" if reader_sources else "regranted"]=packet
            if reader_sources:
                assert not any(r["change"] for r in packet.values())
        forget_source(root,p,"second")
        report["forgotten"]=restarted(root,p)
        assert not any(r["change"] for r in report["forgotten"].values())
        assert product.after_capture(root,p)["processed"]==0
    return dict(report,synthetic=True,encrypted=True,cleaned=not base.exists(),
                seconds=round(perf_counter()-began,3))


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    response=run()
    with Path(sys.argv[1]).open("x",encoding="utf8",newline="\n") as stream:
        json.dump(response,stream,indent=2,ensure_ascii=False)
        stream.write("\n")
    print("restart, quarantine, rebuild, revocation, regrant and erasure", response["seconds"])
