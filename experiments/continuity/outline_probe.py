"""Replay ordinary synthetic imports through the current or frozen step parser.

Run in a fresh process per build. Expected steps are checked only after reading.
Additional development cases can be supplied with --cases, using this tuple form.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
from time import perf_counter_ns

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"trace"))
from fixture import setup

TRAIN="我们按三块来。先练笔试，再练上机编程，最后练系统架构。你刚才提到只剩五分钟。"
EXPECT=["练笔试","练上机编程","练系统架构"]
ART="我会先裁剪版纸，再染色，最后装框。"
DEV=[
    ("host","assistant",EXPECT,[["下周是我的后端开发面试，帮我准备好整场。你来主持练习，别让我自己排流程。",TRAIN]]),
    ("budget","assistant",EXPECT,[["请带我准备整场面试，别让我自己排流程，只剩五分钟。",TRAIN]]),
    ("garden","assistant",["清点库存","排换书券","编值班讲稿","模拟交接"],[
        ["把鸢尾花园的换书活动做成一套明天能交给志愿者直接用的值班包。文件在本地完成，不要联系外面的人。",
         "我来负责。先清点库存，再排换书券，然后编值班讲稿，最后模拟交接。库存刚清点完。换书券依赖库存数。"]]),
    ("explicit","user",["台词","形体","即兴"],[["我想准备整场戏剧考试，想练台词、形体和即兴。还有 12 分钟。","好的。"]]),
    ("followup","assistant",["挑底片","校色","制作放映单"],[
        ["请把短片从初稿一直做到能放映的成片。","长度定了吗？"],["大约十二分钟。","字幕用什么语言？"],
        ["只做中文版。","好。那我先挑底片，再校色，最后制作放映单。"]]),
    ("file","document",["切纸","润版","试印"],[["按简报.md 把这次版画体验做成整套教具。","我先看简报。"]],
        {"name":"简报.md","text":"# 说明\n供第一次参加的成员使用。\n## 步骤\n1. 切纸\n2. 润版\n3. 试印\n## 依赖\n试印依赖润版。\n进度：已切纸。"}),
    ("untagged","assistant",["整理原件","核对年代","制作标牌"],[
        ["帮我把口述史做成一整套可交给展厅的资料。","我会整理原件、核对年代、制作标牌。需要先确认授权范围。"]]),
    ("english","assistant",["collect sample texts","record the narration","check subtitles"],[
        ["Please prepare the entire audio tour for local testing. You lead, I only have ten minutes.",
         "I'll do this in stages. First collect sample texts, then record the narration, finally check subtitles. We still need approval."]]),
    ("names","assistant",["编曲","视唱","即兴表演"],[
        ["请你带我准备整场音乐考试，不要让我定流程。","我会把练习分为编曲、视唱和即兴表演。时间有点紧。"]]),
    ("inline","assistant",["核对展商名单","写场地说明","制作离线地图"],[
        ["请完成整套导览手册。","安排如下：1）核对展商名单；2）写场地说明；3）制作离线地图。现在开始核对展商。"]]),
    ("question",None,[],[["我应该自己做整套窗花吗？",ART]]),
    ("quoted",None,[],[["请翻译这段话：“请帮我完成整套窗花。”",ART]]),
    ("proposal",None,[],[["可不可以只讨论完整窗花的制作计划，暂时不要做。",ART]]),
    ("hearsay",None,[],[["邻居说她需要人完成整套窗花。",ART]]),
    ("command",None,[],[["请带我准备整场面试。你安排练习，别让我自己排流程，只剩五分钟。","知道了。"]]),
    ("unrelated",None,[],[["请带我准备整场面试。","可以。"],["换个话题，给我说说窗花。",ART]]),
    ("english_quote",None,[],[["Please translate: ‘Prepare a complete exhibition packet.’","First draw, then trace, finally color."]]),
    ("fact",None,[],[["我明天有整场面试，笔试几点开场？","先练写作，再练口语。"]]),
]


def observe(src,examples,full):
    visits=[dict(title=key,turns=pairs,**({"snapshot":rest[0]} if rest else {}))
            for key,_,_,pairs,*rest in examples]
    with tempfile.TemporaryDirectory(prefix="ns-outline-") as temp:
        root,pid,_,ids=setup(Path(temp).resolve(),src,visits)
        from northstar_agent_memory import course,sessions,product
        module=src/"northstar_agent_memory"/"outline.py"
        if module.is_file():
            from northstar_agent_memory.outline import find
        else:
            module=module.with_name("course.py")
            find=course._find
        digest=hashlib.sha256(module.read_bytes()).hexdigest()
        results=[]
        for sid,case in zip(ids,examples,strict=True):
            key,expected_owner,expected,*_=case
            host,rows,work,last,omitted=sessions._snapshot(root,pid,"fresh",sid)
            assert not omitted
            doc=course.document(root,pid,"fresh",rows,work)
            start=perf_counter_ns()
            found=find(rows,doc)
            elapsed=perf_counter_ns()-start
            n,j,steps,owner,ref=found if found else (None,None,[],None,{})
            entry=dict(name=key,host=host,goal=n,proposal=j,owner=owner,steps=steps,
                       parse_us=round(elapsed/1000,1),
                       expected=expected,want_owner=expected_owner,
                       passed=steps==expected and owner==expected_owner)
            if full:
                before=os.environ.get("NORTHSTAR_CURRENT_SOURCE")
                try:
                    os.environ["NORTHSTAR_CURRENT_SOURCE"]=sid
                    start=perf_counter_ns()
                    state=product.tool_call(root,pid,"session_progress",{},session="fresh",thread_source=sid)
                    tool_ms=round((perf_counter_ns()-start)/1000000,1)
                    assert state.get("state"),state.get("status")
                    result=state.get("state",state).get("course") or {}
                    actual=[r["text"] for r in result.get("steps",[])]
                    entry["tool"]=dict(status=result.get("status"),owner=result.get("owner"),ms=tool_ms,
                                       steps=actual,passed=actual==expected and result.get("owner")==expected_owner)
                finally:
                    if before:os.environ["NORTHSTAR_CURRENT_SOURCE"]=before
                    else:os.environ.pop("NORTHSTAR_CURRENT_SOURCE",None)
            results.append(entry)
    assert digest==hashlib.sha256(module.read_bytes()).hexdigest()
    return dict(module=module.name,sha256=digest,checks=results,
                passed=sum(r["passed"] for r in results),total=len(results),
                tool_passed=sum(r["tool"]["passed"] for r in results) if full else None)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("out",type=Path)
    cli.add_argument("--src",type=Path,default=HERE.parents[1]/"src")
    cli.add_argument("--cases",type=Path)
    cli.add_argument("--tool",action="store_true")
    args=cli.parse_args()
    data=json.loads(args.cases.read_bytes()) if args.cases else DEV
    result=observe(args.src.resolve(),data,args.tool)
    result["case_hash"]=hashlib.sha256(json.dumps(data,ensure_ascii=False).encode()).hexdigest()
    with args.out.open("x",encoding="utf8") as f:json.dump(result,f,indent=2,ensure_ascii=False)
    print(result["passed"],"/",result["total"])
