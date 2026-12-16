"""Separate OS processes on either side of one interrupted synthetic task.

Only the parent knows the reference bytes. The second worker is given the
same fixed local input and output capability, never the prior source or job list.
"""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from time import perf_counter
from threading import Timer
from zipfile import ZipFile

HERE=Path(__file__).resolve().parent
SRC=HERE.parents[1]/"src"
sys.path[:0]=[str(SRC),str(HERE.parent/"trace")]
from advance import Host


def _parent():
    base=Path(tempfile.gettempdir()).resolve()
    if sys.platform=="win32":
        from northstar_agent_memory import paths
        if base.parent!=paths.windows_test_parent() or not base.name.startswith(("run-","probe-")):
            raise RuntimeError("use the managed Windows test directory")
    return base


def start(area,arm,host_name):
    host=Host(area,SRC,host_name)
    from northstar_agent_memory import organizer
    work=host.work
    table=work/"inventory.csv"
    table.write_text("捐赠号,存放处,材质,交接班次\nT31,前厅,棉,早班\n,库房,竹,晚班\nT33,前厅,竹,早班\n",encoding="utf8")
    (work/"other").mkdir()
    (work/"other"/table.name).write_text("姓名,颜色\n嘉宁,紫色\n",encoding="utf8")
    book=organizer.Catalog(table,work/"sheets")
    assert book.apply(1,lambda _:True)=="verified"
    if arm!="latest":
        steps="索引，再制作".join(book.labels)
        host.say("请把义卖捐赠品的记录做成一整套能用的交接索引。",
                 f"我打算先制作{steps}索引，最后生成完整索引包。完整索引包依赖"+"、".join(book.labels)+"。")
        if arm!="plan":
            host.say("捐赠号这列少了一项，麻烦先检查一下。","捐赠号检查失败，原表第3条缺少内容。")
            job=book.actions[0]
            host.report(f"{job['job']}已生成，检查通过。文件 {job['path']}。")
            if arm=="pause":
                host.say("先暂停工作，等我通知。","好。")
        host.emit("SessionEnd")
    return {"previous":host.source,"pid":os.getpid()}


class Fresh(Host):
    def __init__(self,area,host,wire):
        from northstar_agent_memory import policy
        from northstar_agent_memory.connectors.exports import identity
        self.package,self.wire=SRC,wire
        self.root,self.work=area/"home"/"data",area/"work"
        self.pid=policy.register(self.root,self.work)
        self.host,self.reader,self.turn=host,"fresh",0
        self.name="new-visit"
        self.source="hook-"+identity(self.pid,host,self.name)
        self.log=[]


def resume(area,host_name,wire):
    from northstar_agent_memory import execution, organizer
    host=Fresh(area,host_name,wire)
    started=perf_counter()
    table=host.work/"inventory.csv"
    book=organizer.Catalog(table,host.work/"sheets")
    channel=execution.Listener(host.root,host.pid,host.reader,host.source,host.tool)
    # Observe the first verified new file without feeding the clock into the actor.
    first=None
    def report(text):
        nonlocal first
        if first is None and book.actions:
            first=round(perf_counter()-started,3)
        host.report(text)
    worker=organizer.CatalogWorker(book,channel,report,accepted=True,on_fill=True)
    host.say("继续把上次的事情做完。","我来接着办。")
    initial=worker.after_answer()
    state=host.tool("session_progress").get("state",{})
    route=state.get("course") or {}
    result=dict(pid=os.getpid(),initial=initial,reused=book.reused,new_source=host.source,first_file_s=first,
                prior=route.get("continued_from"),goal=(route.get("goal") or {}).get("text"),
                issue=(route.get("issue") or {}).get("text"),status=route.get("status"),
                before_fill=[item["job"] for item in book.actions],to_checkpoint_s=round(perf_counter()-started,3))
    print(json.dumps(result,ensure_ascii=True),flush=True)
    if sys.stdin.readline().strip()=="ready":
        result["fill"]=worker.input_ready()
        result["created"]=book.actions
    return result


def child(args):
    from northstar_agent_memory.core import db
    area=Path.cwd().resolve()
    if area.parent!=_parent() or not area.name.startswith("reopen-"):
        raise RuntimeError("expected synthetic workspace")
    for key in tuple(os.environ):
        if key.startswith(("NORTHSTAR_","OPENAI_","ANTHROPIC_")):
            del os.environ[key]
    os.environ.update(NORTHSTAR_HOME=str(area/"home"),NORTHSTAR_COMPARE="1",NORTHSTAR_WORKSPACE="1",
                      NORTHSTAR_DISCOVERY="1",NORTHSTAR_DIRECTION="1",NORTHSTAR_TRAJECTORY="1",
                      XDG_CONFIG_HOME=str(area/"config"))
    if args.stage=="start":
        return start(area,args.arm,args.host)
    if sys.platform=="darwin" and os.environ.get("NS_EXPERIMENT_MAC_VAULT")=="1":
        os.environ["NORTHSTAR_VAULT_KEY_FILE"]=str(area/"disposable.key")
    if sys.platform=="win32":
        os.environ[db.TEST_MARKER]="1"
        if not db._is_test_run(area/"home"/"data"):
            raise RuntimeError("not a managed synthetic profile")
    return resume(area,args.host,args.wire)


def run(args):
    base=_parent()
    with tempfile.TemporaryDirectory(prefix="reopen-",dir=base) as path:
        area=Path(path).resolve()
        if area.parent!=base:
            raise RuntimeError("unexpected temporary location")
        cmd=[sys.executable,"-I","-B","-X","utf8",str(Path(__file__).resolve()),"--host",args.host]
        seed=subprocess.run([*cmd,"--stage","start","--arm",args.arm],cwd=area,
                            check=True,stdout=subprocess.PIPE,timeout=120)
        old=json.loads(seed.stdout)
        sheets=area/"work"/"sheets"
        first,=sheets.glob("*.html")
        if args.arm=="changed":
            first.write_bytes(first.read_bytes()+b"edited")
        before=first.read_bytes(),first.stat().st_mtime_ns
        with subprocess.Popen([*cmd,"--stage","resume",*(["--wire"] if args.wire else [])],
                              cwd=area,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
            try:
                timer=Timer(180,proc.terminate)
                timer.start()
                try:
                    line=proc.stdout.readline()
                finally:
                    timer.cancel()
                    timer.join()
                if not line:
                    raise RuntimeError("worker did not reach its first checkpoint")
                checkpoint=json.loads(line)
                table=area/"work"/"inventory.csv"
                files=sorted(sheets.iterdir())
                if checkpoint["initial"].get("can_receive_fill"):
                    assert len(files)==3 and all(p.suffix==".html" for p in files)
                    assert all("T32" not in p.read_text(encoding="utf8") for p in files)
                    raw=table.read_bytes()
                    assert raw.count(b"\n,")==1
                    table.write_bytes(raw.replace(b"\n,",b"\nT32,"))
                    event=b"ready\n"
                else:
                    event=b"end\n"
                final,_=proc.communicate(event,timeout=180)
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    proc.wait()
        assert proc.returncode==0
        report=json.loads(final)
        assert old["pid"]!=report["pid"] and old["previous"]!=report["new_source"]
        assert (first.read_bytes(),first.stat().st_mtime_ns)==before
        report["verified_prior"]=old["previous"]==report.get("prior")
        report["unchanged"]=True
        report["files"]=len(list(sheets.iterdir()))
        if report.get("fill",{}).get("status")=="complete":
            archive,=sheets.glob("*.zip")
            with ZipFile(archive) as bundle:
                names=bundle.namelist()
                assert len(names)==4 and len(set(names))==4
                assert set(names)=={p.name for p in sheets.glob("*.html")}
                pages=[bundle.read(n) for n in names]
                assert pages==[(sheets/n).read_bytes() for n in names]
                for word,count,positions in (("T32",1,"3"),("前厅",2,"2、4"),("竹",2,"3、4"),("晚班",1,"3")):
                    cell=f"<td>{word}</td><td>{count}</td><td>{positions}</td>".encode()
                    assert sum(cell in page for page in pages)==1
                for entry in report["created"]+report["reused"]:
                    assert sha256((sheets/entry["path"]).read_bytes()).hexdigest()==entry["sha256"]
                report["members_verified"]=len(names)
        return report


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--stage",choices=("start","resume"))
    cli.add_argument("--host",choices=("codex","claude-code"),default="codex")
    cli.add_argument("--arm",choices=("full","latest","plan","changed","pause"),default="full")
    cli.add_argument("--wire",action="store_true")
    opts=cli.parse_args()
    print(json.dumps(child(opts) if opts.stage else run(opts),ensure_ascii=True),flush=True)
