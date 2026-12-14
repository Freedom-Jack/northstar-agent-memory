"""Build verifiable, independent lookup sheets for a UTF-8 CSV inventory.

Explicit file capability only. No host, memory database or external command.
Values and headings are data. Neither affects authority or filesystem paths.
"""
import argparse
import csv
from hashlib import sha256
from html import escape
from io import BytesIO, StringIO
import json
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from . import execution


def _table(raw):
    rows=list(csv.reader(StringIO(raw.decode("utf-8-sig"),newline=""),strict=True))
    if len(rows)<2:
        raise ValueError("需要表头和至少一条记录。")
    labels=[s.strip() for s in rows[0]]
    if not all(labels) or len(set(labels))!=len(labels) or any(len(r)!=len(labels) for r in rows):
        raise ValueError("每列需要唯一的名称，每行列数要一致。")
    return labels,rows[1:]


def _sheet(title,records,column):
    """Index by one field; a gap blocks exactly that derived sheet."""
    groups={}
    gaps=[]
    for number,row in enumerate(records,2):
        key=row[column].strip()
        if not key:
            gaps.append(number)
        groups.setdefault(key,[]).append(number)
    if gaps:
        return None,gaps
    name=escape(title)
    out=['<!doctype html><html lang="zh-CN"><meta charset="utf-8">',
         '<meta name="viewport" content="width=device-width,initial-scale=1">',
         '<title>'+name+'</title><style>body{font:17px/1.6 system-ui;color:#183e38;max-width:50rem;'
         'margin:4vw auto;padding:1rem;overflow-wrap:anywhere}table{width:100%;border-collapse:collapse}'
         'th,td{padding:.55rem;text-align:left;border-bottom:1px solid #bed4ce}</style>',
         f'<h1>{name}</h1><p>{len(records)} 条记录 · {len(groups)} 组 · 表头计作第 1 条</p>',
         '<table><thead><tr><th>分组</th><th>数量</th><th>原表记录序号</th></tr></thead><tbody>']
    for key,positions in sorted(groups.items()):
        out.append(f'<tr><td>{escape(key)}</td><td>{len(positions)}</td><td>'+
                   '、'.join(map(str,positions))+'</td></tr>')
    return "\n".join(out+["</tbody></table></html>"]).encode(),[]


def _file(i,raw):
    return f"index-{i+1}-{sha256(raw).hexdigest()[:20]}.html"


def _bundle(files):
    stream=BytesIO()
    with ZipFile(stream,"w") as archive:
        for name,blob in files:
            archive.writestr(ZipInfo(name),blob,compress_type=ZIP_DEFLATED)
    with ZipFile(stream) as archive:
        if archive.testzip() is not None or any(archive.read(k)!=v for k,v in files):
            raise ValueError("归档校验失败。")
    return stream.getvalue()


def _valid(path,raw):
    if path.is_symlink() or path.resolve()!=path or not path.is_file():
        return False
    return path.read_bytes()==raw


class Catalog:
    def __init__(self,source,folder,*,only=()):
        self.source=Path(source).resolve(strict=True)
        self.root=Path(folder).absolute()
        if self.root.resolve()!=self.root or self.root.is_symlink():
            raise ValueError("请选择直接的输出目录。")
        self.raw=self.source.read_bytes()
        self.labels,self.records=_table(self.raw)
        if set(only)-set(self.labels):
            raise ValueError("未找到指定的列。")
        self.jobs=[execution.Job(label) for label in self.labels]
        self.package=len(self.jobs)
        self.jobs.append(execution.Job("完整索引包",frozenset(range(self.package))))
        self.allowed=({i for i,label in enumerate(self.labels) if label in only}
                      if only else set(range(len(self.jobs))))
        self.proof={}
        self.gaps={}
        self.actions=[]
        self.reused=[]

    def verified(self):
        if self.root.resolve()!=self.root or self.source.read_bytes()!=self.raw:
            raise ValueError("输入或目录已变化，请重新核对。")
        for path,data in self.proof.values():
            if not _valid(path,data):
                raise ValueError("已有输出发生变化，请换新目录重试。")
        return set(self.proof)

    def material(self,i):
        if i==self.package:
            files=[(self.proof[j][0].name,self.proof[j][1]) for j in range(i)]
            data=_bundle(files)
            return self.root/("indexes-"+sha256(data).hexdigest()[:20]+".zip"),data
        data,missing=_sheet(self.labels[i],self.records,i)
        if missing:
            self.gaps[i]=missing
            return None,None
        return self.root/_file(i,data),data

    def apply(self,i,check):
        if (i not in self.allowed or i in self.proof or i in self.gaps
                or not self.jobs[i].requires<=self.verified()):
            return "blocked"
        path,data=self.material(i)
        if data is None:
            return "missing"
        # Re-read the live inputs/dependencies and the veto at commit time.
        self.verified()
        if not check(i) or i not in self.allowed or not self.jobs[i].requires<=self.verified():
            return "held"
        self.root.mkdir(parents=True,exist_ok=True)
        reused=_valid(path,data)
        if not reused:
            with path.open("xb") as output:
                output.write(data)
        if not _valid(path,data):
            raise ValueError("写入后校验失败。")
        self.proof[i]=path,data
        (self.reused if reused else self.actions).append(dict(
            job=self.jobs[i].label,path=path.name,sha256=sha256(data).hexdigest()))
        return "verified"

    def run(self,requests=(),*,check=None):
        # Each CLI invocation explicitly grants this one input, output folder
        # and field set. Old output is only reusable after byte verification.
        def allowed(i):
            return ((check is None or check(i)) and execution.may_continue(requests)
                    and i in self.allowed)
        status="held"
        while execution.may_continue(requests):
            i=execution.next_action(self.jobs,self.verified(),self.allowed,failed=self.gaps)
            if i is None:
                status=("complete" if self.allowed<=self.verified() else "missing" if self.gaps else "off")
                break
            if self.apply(i,allowed) in {"held","blocked"}:
                break
        return dict(status=status,created=self.actions,reused=self.reused,
                    missing={self.labels[i]:rows for i,rows in self.gaps.items()},
                    plan=[j.label for i,j in enumerate(self.jobs) if i in self.allowed],
                    input_sha256=sha256(self.raw).hexdigest())


def main(argv=None):
    parser=argparse.ArgumentParser(prog="northstar organize",description=__doc__)
    parser.add_argument("--table",required=True,type=Path,help="local UTF-8 CSV with a unique header row")
    parser.add_argument("--out",required=True,type=Path,help="local output folder, existing files never overwritten")
    parser.add_argument("--only",action="append",default=[],help="allow only named column(s), no archive")
    parser.add_argument("--limit",action="append",default=[],help="additional owner restrictions in order, can veto work")
    args=parser.parse_args(argv)
    if not execution.may_continue(args.limit):
        print("已停下。请核对范围，可用 --only 明确指定要处理的列。")
        return 0
    try:
        value=Catalog(args.table,args.out,only=args.only).run(args.limit)
    except (OSError,ValueError,csv.Error) as exc:
        parser.error(str(exc))
    print(json.dumps(value,ensure_ascii=False,indent=2))
    if value["missing"]:
        print("这些记录还缺值，完整包尚未生成。补好原表后再次运行，会逐份核对并复用。")
    return 0
