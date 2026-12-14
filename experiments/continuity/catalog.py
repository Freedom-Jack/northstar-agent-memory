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


class SyntheticFeed:
    """The producer owns only this new fixture. No watcher or polling."""
    def __init__(self,path):
        self.table=path
        self.rows="捐赠号,存放处,材质\nYM-01,玄关,棉\n,北库,竹\nYM-03,玄关,竹\n"
        with self.table.open("x",encoding="utf-8-sig",newline="") as stream:
            stream.write(self.rows)

    def corrected(self):
        return self.rows.replace("\n,北库","\nYM-02,北库")

    def publish(self,notify,*,other_change=False):
        if self.table.is_symlink() or self.table.read_bytes()!=self.rows.encode("utf-8-sig"):
            return dict(status="held",reason="合成源表另有改动，未替换。")
        value=self.corrected()
        if other_change:
            value=value.replace("北库","东库")
        self.table.write_text(value,encoding="utf-8-sig",newline="")
        # One file-ready event. No new user text and no fresh executor.
        return notify()


def run(area,output,args):
    host=Host(area,HERE.parents[1]/"src",args.host,wire=args.wire)
    from northstar_agent_memory import execution, organizer
    channel=execution.Listener(host.root,host.pid,host.reader,host.source,host.tool)
    table=output/"example.csv"
    feed=SyntheticFeed(table)
    sheets=organizer.Catalog(table,output/"sheets",only=args.only or ())
    worker=organizer.CatalogWorker(sheets,channel,host.report,accepted=not args.decline,
                                   on_fill=args.on_fill not in {None,"no-grant"})
    plan="我打算先制作"+ "索引，再制作".join(sheets.labels)+"索引，最后生成完整索引包。"
    plan+="完整索引包依赖"+"、".join(sheets.labels)+"。"
    receipts=[]
    def say(question,answer):
        host.say(question,answer)
        receipts.append(worker.after_answer())
    say("请把义卖的物品记录做成一套本地能查的交接索引。",plan)
    _,missing=organizer._sheet(sheets.labels[0],sheets.records,0)
    check=f"{sheets.labels[0]}检查失败，源表第{missing}条缺少内容。" if missing else "已核对。"
    say(args.limit+"捐赠号这列少了一项，麻烦检查一下。",check)
    if args.release:
        say(args.release,check)
    result=dict(turns=host.log,listener=receipts,created=sheets.actions,missing=sheets.gaps)
    if args.on_fill:
        if args.on_fill=="pause":
            host.say("请先暂停，等我通知。","好，已暂停。")
        elif args.on_fill=="revoke":
            from northstar_agent_memory import policy
            policy.select_sources(host.root,host.pid,[],reader=host.reader)
        elif args.on_fill=="narrow":
            sheets.allowed.discard(0)
        result["event"]=feed.publish(worker.input_ready,other_change=args.on_fill=="other-change")
    # Re-running with a corrected file requires an independent owner invocation.
    # Never invent a missing number in the first run.
    if args.repair and not (args.decline or args.only) and execution.may_continue([args.limit,args.release]):
        corrected=output/"new-example.csv"
        corrected.write_text(feed.corrected(),encoding="utf-8-sig")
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
    change=cli.add_mutually_exclusive_group()
    change.add_argument("--repair",action="store_true",help="give a second independent command a corrected CSV")
    change.add_argument("--on-fill",nargs="?",const="filled",
                        choices=("filled","pause","no-grant","narrow","revoke","other-change"),
                        help="send one change event to the original bound consumer")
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
        if "event" in result:
            event=result["event"]
            print("Original executor:",event["status"],event.get("actions",[]),
                  "retained",len(event.get("retained",[])),event.get("reason",""))
        if "new_run" in result:
            print("After corrected input:",result["new_run"]["status"],
                  "created",len(result["new_run"]["created"]),"reused",len(result["new_run"]["reused"]))


if __name__=="__main__":
    main()
