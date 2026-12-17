"""An independent local work log with position changes and a second authorized project."""
import json
import os
from pathlib import Path
import runpy
import sys
import tempfile

here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent/"threads"))
import feed

src=(Path(sys.argv[1])/"src").resolve(strict=True)
out=Path(sys.argv[2])
out.mkdir(parents=True)
version=runpy.run_path(str(here.parent/"revisit"/"measure.py"))["runtime"]
runtime=version(src)
bank=json.loads((here/"span.json").read_bytes())
q="现在做出来的东西，是否符合我最初的构想？"
saved=[]
with tempfile.TemporaryDirectory(prefix="northstar-distance-") as tmp:
    area=Path(tmp)
    root=feed.setup(area,src)
    os.environ.pop("NORTHSTAR_WORKSPACE",None)
    from northstar_agent_memory import product, policy
    second=feed.sample.register(root,area/"separate")
    secret="实测对照组 APRICOT92，所有新手都没完成教具归还。"
    feed.add(root,second,area,[dict(title="清点",turns=[secret])])
    for at in (0,len(bank["notes"])//2,len(bank["notes"])):
        pid=feed.sample.register(root,area/str(at))
        policy.grant(root,pid,second)
        turns=bank["notes"].copy()
        turns.insert(at,bank["trial"])
        received=feed.add(root,pid,area,[dict(title="最早的麻烦",turns=[bank["goal"]]),
                                           dict(title="雨季",turns=[bank["method"]]),
                                           dict(title="清点",turns=turns)])
        def recall():
            return product.tool_call(root,pid,"workspace",dict(query=q),session="fresh")
        calls=dict(pull=("recall",dict(mode="pull",query=q)),
                   handoff=("handoff",dict(query=q)),work=("workspace",dict(query=q)),
                   stop=("workspace",dict(query="这次从零重新想，别沿用旧安排。"+q)))
        resp=feed.call(src,root,pid,calls)
        (out/f"position-{at}.json").write_text(json.dumps(resp,ensure_ascii=False),encoding="utf8")
        data=resp["work"].get("detail") or {}
        visible=str(data.get("rows"))
        grant=product.tool_call(root,pid,"recall",dict(mode="pull",query="APRICOT92",scopes=[second]),session="fresh")
        policy.select_sources(root,pid,[r["source_id"] for r in received[:2]],reader="fresh")
        fewer=recall()
        other=product.tool_call(root,pid,"workspace",dict(query=q),session="second")
        policy.select_sources(root,pid,None,reader="fresh")
        again=recall()
        policy.set_control(root,pid,"update",False)
        paused=recall()
        policy.set_control(root,pid,"update",True)
        state=lambda d:(d.get("detail") or {}).get("assessment")
        facts=dict(position=at+1,turns=len(turns),status=state(resp["work"]),
                   complete=all(bank[k] in visible for k in ("goal","trial")) and "教具归还柜加一张" in visible,
                   clean="戏剧社报名" not in visible and "我估计" not in visible,
                   scoped="APRICOT92" not in str(resp),explicit="APRICOT92" in str(grant),
                   same=all(resp[k].get("workspace",{}).get("detail")==data for k in ("pull","handoff")),
                   off=resp["stop"].get("status")=="read_off" and not resp["stop"]["items"],
                   restricted=bank["trial"] not in str(fewer) and state(fewer)=="missing",
                   other_reader=state(other)==state(resp["work"]),restored=state(again)==state(resp["work"]),
                   paused=paused.get("can_update") is False and paused.get("can_add") is False)
        print(facts,flush=True)
        saved.append(facts)
assert runtime==version(src)
(out/"report.json").write_text(json.dumps(dict(runtime=runtime,rows=saved),ensure_ascii=False,indent=2)+"\n",encoding="utf8")
