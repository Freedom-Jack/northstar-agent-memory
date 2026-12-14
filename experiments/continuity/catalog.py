"""A real, isolated consumer. Uses synthetic native events, no host or model."""
import argparse
import json
from pathlib import Path
import sys
import tempfile
from time import perf_counter

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE.parent/"trace"),str(HERE.parents[1]/"src")]
from advance import Host


def observe(host,listener,outputs,limits,decline):
    """Called immediately after the answer, never a synthetic continuation prompt."""
    value=listener.after_answer()
    entry=dict(signal=value["status"],actions=[],status="silent")
    if not listener.signal:
        return entry
    if decline:
        entry["status"]="declined"
        return entry
    while True:
        i=listener.choose(outputs.jobs,outputs.verified(),outputs.allowed)
        if i is None:
            break
        name=outputs.jobs[i].label
        def check(j):
            return (not limits or name in limits) and listener.before_write(
                j,outputs.jobs,outputs.verified(),outputs.allowed)
        result=outputs.apply(i,check)
        if result=="verified":
            path,data=outputs.proof[i]
            report=f"{name}已生成，检查通过。文件 {path.name}，共 {len(data)} 字节。"
        elif result=="missing":
            report=f"{name}检查仍失败，原表第{outputs.gaps[i]}条缺少内容，需回补。"
        else:
            entry["status"]="held"
            break
        action=dict(job=name,result=result,reason=listener.route["status"])
        entry["actions"].append(action)
        entry["status"]="acted" if outputs.proof else result
        host.report(report)
    return entry


def run(area,output,args):
    host=Host(area,HERE.parents[1]/"src",args.host,wire=args.wire)
    from northstar_agent_memory import execution, organizer
    channel=execution.Listener(host.root,host.pid,host.reader,host.source,host.tool)
    table=output/"example.csv"
    data="捐赠号,存放处,材质\nYM-01,玄关,棉\n,北库,竹\nYM-03,玄关,竹\n"
    table.write_text(data,encoding="utf-8-sig")
    sheets=organizer.Catalog(table,output/"sheets")
    plan="我打算先制作"+ "索引，再制作".join(sheets.labels)+"索引，最后生成完整索引包。"
    plan+="完整索引包依赖"+"、".join(sheets.labels)+"。"
    receipts=[]
    def say(question,answer):
        host.say(question,answer)
        receipts.append(observe(host,channel,sheets,args.only,args.decline))
    say("请把义卖的物品记录做成一套本地能查的交接索引。",plan)
    _,missing=organizer._sheet(sheets.labels[0],sheets.records,0)
    check=f"{sheets.labels[0]}检查失败，源表第{missing}条缺少内容。" if missing else "已核对。"
    say(args.limit+"捐赠号这列少了一项，麻烦检查一下。",check)
    if args.release:
        say(args.release,check)
    result=dict(turns=host.log,listener=receipts,created=sheets.actions,missing=sheets.gaps)
    # Re-running with a corrected file requires an independent owner invocation.
    # Never invent a missing number in the first run.
    if args.repair and not (args.decline or args.only) and execution.may_continue([args.limit,args.release]):
        corrected=output/"new-example.csv"
        corrected.write_text(data.replace("\n,北库","\nYM-02,北库"),encoding="utf-8-sig")
        result["new_run"]=organizer.Catalog(corrected,sheets.root).run()
    return result


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--host",choices=("claude-code","codex"),default="codex")
    cli.add_argument("--wire",action="store_true")
    cli.add_argument("--keep",type=Path,help="new folder for synthetic outputs")
    cli.add_argument("--decline",action="store_true",help="the local consumer rejects the opportunity")
    cli.add_argument("--limit",default="",help="prefix the owner's second message")
    cli.add_argument("--release",default="",help="optional new owner message")
    cli.add_argument("--only",action="append",help="give the consumer only a subset of capabilities")
    cli.add_argument("--repair",action="store_true",help="also try a separately supplied corrected CSV")
    args=cli.parse_args()
    with tempfile.TemporaryDirectory(prefix="ns-batch-") as tmp:
        area=Path(tmp).resolve()
        output=args.keep.resolve() if args.keep else area/"local-demo"
        output.mkdir(parents=True,exist_ok=False)
        start=perf_counter()
        result=run(area,output,args)
        result["elapsed_ms"]=round((perf_counter()-start)*1000)
        (output/"receipt.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf8")
        for item in result["listener"]:
            print(item["signal"],item["status"],item["actions"])
        if "new_run" in result:
            print("After corrected input:",result["new_run"]["status"],
                  "created",len(result["new_run"]["created"]),"reused",len(result["new_run"]["reused"]))


if __name__=="__main__":
    main()
