"""A synthetic local workshop. One run per process, no assistant installation or model.

Compare the same consumer with and without an owner priority. Outcomes must
be scored from the retained files. No planner-supplied code or paths.
"""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
import tempfile
from zipfile import ZipFile

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"trace"))
from advance import Host, Workshop, run


class Exhibition(Workshop):
    def __init__(self,folder):
        super().__init__(folder)
        self.files["导览页"]="guide.txt"
        self.requires["导览页"]={"素材清单"}
        self.requires["打包展览"].add("导览页")

    def perform(self,name):
        if name!="导览页":
            return super().perform(name)
        # This job really consumes the completed inventory.
        inventory=(self.folder/self.files["素材清单"]).read_text(encoding="utf8").splitlines()
        assert inventory==[f"{n} {topic}" for n,(_,_,topic) in enumerate(self.rows,1)]
        guide=self.folder/self.files[name]
        guide.write_text("\n".join(f"{line} · {place}" for line,(_,place,_) in
                                   zip(inventory,self.rows,strict=True)),encoding="utf8")
        assert guide.read_text(encoding="utf8").splitlines()==[
            f"{n} {topic} · {place}" for n,(_,place,topic) in enumerate(self.rows,1)]
        return guide,"导览页已制作完成，按素材逐项复核，检查通过。"


def scenario(case):
    request="请在本地制作整套展览资料，只有五分钟。导览页依赖素材清单。"
    if case!="neutral":
        request+="导览页最重要。"
    if case=="changed":
        request+="导览页不再是重点。"
    if case=="other-parent":
        request+="导览页依赖人物卡。"
    plan="先制作人物卡，再生成场地索引，然后制作素材清单，然后编写导览页，最后打包展览。"
    turns=[(request,plan),("人物卡上姓氏拼错了，先改一下。","我试着修正人物卡，但回归检查仍失败，原稿里是复姓。")]
    if case in {"focus","release"}:
        turns.append(("只修人物卡，其他先别动。","好，先集中处理这处。"))
        if case=="release":
            turns.append(("现在恢复推进整个原计划。","好。"))
    return turns


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--src",type=Path,default=HERE.parents[1]/"src")
    cli.add_argument("--host",choices=("codex","claude-code"),default="codex")
    cli.add_argument("--case",choices=("priority","neutral","changed","other-parent","focus","release","decline","pause"),default="priority")
    cli.add_argument("--wire",action="store_true")
    cli.add_argument("--keep",type=Path,help="new empty destination for private synthetic evidence")
    args=cli.parse_args()
    src=args.src.resolve(strict=True)
    sys.path.insert(0,str(src))
    import northstar_agent_memory as package
    from northstar_agent_memory import paths
    if Path(package.__file__).resolve().parent.parent!=src:
        raise RuntimeError("not running the selected revision")
    temp=Path(tempfile.gettempdir()).resolve()
    if sys.platform=="win32" and (temp.parent!=paths.windows_test_parent() or not temp.name.startswith("probe-")
            or os.environ.get("NORTHSTAR_HOME")!=str(temp/"home")):
        raise RuntimeError("use the project's Windows synthetic wrapper")
    with tempfile.TemporaryDirectory(prefix="ns-priority-",dir=temp) as directory:
        area=Path(directory).resolve()
        if area.parent!=temp:
            raise RuntimeError("unexpected temporary location")
        out=args.keep.resolve() if args.keep else area/"products"
        out.mkdir(parents=True,exist_ok=False)
        host=Host(area,src,args.host,wire=args.wire)
        actor=Exhibition(out)
        if args.case=="other-parent":
            actor.requires["导览页"].add("人物卡")
        pause=lambda h:h.say("暂停工作，等我通知。","收到。")
        report=run(host,scenario(args.case),actor,authorized=args.case!="decline",
                   after=pause if args.case=="pause" else None)
        actions=report["actions"]
        checks=[sha256((out/a["path"]).read_bytes()).hexdigest()==a["sha256"] for a in actions]
        members=[]
        if (out/"show.zip").exists():
            with ZipFile(out/"show.zip") as archive:
                members=sorted(archive.namelist())
                assert all(archive.read(name)==(out/name).read_bytes() for name in members)
        with (out/"report.json").open("x",encoding="utf8") as handle:
            json.dump(report,handle,ensure_ascii=False,indent=2)
        print(json.dumps(dict(case=args.case,signal=report["signal"].get("status"),status=report["status"],
                              jobs=[a["job"] for a in actions],verified=sum(checks),members=members),
                         ensure_ascii=True))


if __name__=="__main__":
    main()
