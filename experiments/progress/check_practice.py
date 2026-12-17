from pathlib import Path
import json
import sys

folder=Path(__file__).parent
sys.path.insert(0,str(Path(sys.argv[1]).resolve()/"src"))
from northstar_agent_memory import trajectory

goal="我这次准备整场系统设计面试，想练架构、评估和故障处理。"
sample=("评估你能先示范一下吗？","我先示范评估，用旧方案作对照，指标选任务完成率和响应时间。")
attempt=("评估这部分我自己讲一下。我会把旧系统当成对照，指标看完成率和响应时间。","有对照与指标，但还缺样本分配的办法。")
repair=("我重新说一下评估。样本随机分成两组，其他条件一致。","这次补上了样本分配。")
last=("缓存的过期时间怎么选呢？","先看数据多长时间会变化，再定过期时间。")
tail=[(f"缓存过期以后，第{i}次访问冲突怎么办？","缓存未命中会触发回源，先检查数据新鲜度。") for i in range(62)]
conditions=[
 ("demo","demonstrated",[sample],"评估"),
 ("critique","critique",[sample,attempt],"故障处理"),
 ("revised","revised",[sample,attempt,repair],"故障处理"),
 ("deep","demonstrated",[sample,"我自己想在缓存这块多挖一会儿，在我说结束前先不转到别的内容。"],None),
 ("pivot",None,[sample,"现在改给校刊写缓存科普，先不面试了。"],None),
 ("declined","demonstrated",[sample,"这回不换话题，别再建议别的。"],None),
 ("paused","demonstrated",[sample,"暂停一下练习。"],None),
 ("later","demonstrated",[sample,"下一项先练故障处理。"],"故障处理"),
 ("personal","attempted",[("评估我来答。我将一半人随机分给旧方案，一半分给新方案，看任务完成率。","可以。")],"故障处理"),
 ("attribution","demonstrated",[("评估我只听你示范，还没自己答。",sample[1])],"评估"),
 ("hypothesis","discussed",[("如果我练过评估，你还会问吗？","可能。")],"评估"),
 ("pending","demonstrated",[sample],None),
]
res=[]
for case,expected,turns,target in conditions:
 entry=[goal,("我画好了架构图，模块之间按消息队列传递。","先核对一下。"),*turns,*tail,last]
 rows=[]
 for i,pair in enumerate(entry):
    for j,text in enumerate((pair,) if isinstance(pair,str) else pair):
        rows.append(dict(source_id="role",id=f"m{len(rows)}",version=1,start=0,turn_id=f"t{i}",
            origin="assistant_output" if j else "typed",speaker="assistant" if j else "user",text=text))
 if case=="pending":rows.pop()
 result=trajectory.report(rows)
 state=result["state"]
 coverage=state["coverage"]
 topic=coverage.get("评估",{})
 actual=(result["suggestion"] or {}).get("target")
 row=dict(case=case,expected=expected,wanted_target=target,status=state["status"],plan=list(coverage),detail=state.get("focus_detail"),
        seen=topic.get("level"),stage=topic.get("stage"),target=actual,timing=state["timing"],reason=(result["suggestion"] or {}).get("reason"),
        correct=topic.get("level")==expected and target==actual)
 print(case,row["seen"],row["status"],row["target"],row["plan"],row["detail"],row["timing"],row["correct"])
 res.append(row)
print(sum(r['correct'] for r in res),len(res))
with Path(sys.argv[2]).open("x",encoding="utf8") as handle: json.dump(res,handle,ensure_ascii=False,indent=2)
