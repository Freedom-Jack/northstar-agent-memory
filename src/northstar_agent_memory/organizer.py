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
    def __init__(self,source,folder,*,only=(),alongside=False):
        self.source=Path(source).resolve(strict=True)
        self.root=Path(folder).absolute()
        if self.root.resolve()!=self.root or self.root.is_symlink():
            raise ValueError("请选择直接的输出目录。")
        self.raw=self.source.read_bytes()
        self.labels,self.records=_table(self.raw)
        if set(only)-set(self.labels):
            raise ValueError("未找到指定的列。")
        self.jobs=[execution.Job(label,aliases=(label+"索引",)) for label in self.labels]
        self.package=len(self.jobs)
        self.jobs.append(execution.Job("完整索引包",frozenset(range(self.package))))
        self.allowed=({i for i,label in enumerate(self.labels) if label in only}
                      if only else set(range(len(self.jobs))))
        self.ceiling=frozenset(self.allowed)
        self.alongside=alongside
        self.preserved=[]
        self.proof={}
        self.gaps={}
        self.actions=[]
        self.reused=[]

    def _read(self):
        if self.root.resolve()!=self.root or self.source.resolve()!=self.source or self.source.is_symlink():
            raise ValueError("输入路径或输出目录已变化，请重新核对。")
        return self.source.read_bytes()

    def _checked_files(self):
        for path,data in self.proof.values():
            if not _valid(path,data):
                raise ValueError("已有输出发生变化。保留原件，请另选目录或明确要求并排重建。")
        return set(self.proof)

    def verified(self):
        if self._read()!=self.raw:
            raise ValueError("输入已变化，请重新核对。")
        return self._checked_files()

    def accept_fill(self,i,check):
        """Accept just the missing cells of the pending column, never a new job.

        The producer owns the file. Its update is data, not a user command.
        Keep the old verified bytes and exact capability set in memory.
        """
        if i not in self.gaps or i not in self.allowed or i not in self.ceiling or not check():
            return False
        raw=self._read()
        labels,records=_table(raw)
        if labels!=self.labels or len(records)!=len(self.records):
            return False
        missing=set(self.gaps[i])
        for number,(before,after) in enumerate(zip(self.records,records,strict=True),2):
            for col,(old,new) in enumerate(zip(before,after,strict=True)):
                if col==i and number in missing:
                    if old.strip() or not new.strip():
                        return False
                elif new!=old:
                    return False
        for j in self._checked_files():
            if j==self.package or _sheet(labels[j],records,j)[0]!=self.proof[j][1]:
                return False
        if not check() or i not in self.allowed or self._read()!=raw:
            return False
        self._checked_files()
        self.raw,self.records=raw,records
        del self.gaps[i]
        return True

    def recover(self,course):
        """Recompute claimed sheets from this input. Never open a path from text."""
        claimed=[]
        mapped=set()
        for step in course["steps"]:
            index=execution._resolve(self.jobs,step["text"])
            if index is None or index in mapped:
                return False
            mapped.add(index)
            if step.get("status") in {"verified","reported"}:
                if index==self.package or index not in self.allowed or index not in self.ceiling:
                    return False
                expected,gaps=_sheet(self.labels[index],self.records,index)
                if gaps:
                    return False
                path=self.root/_file(index,expected)
                if not _valid(path,expected):
                    return False
                claimed.append((index,path,expected))
        if mapped!=set(range(len(self.jobs))) or self._read()!=self.raw:
            return False
        for index,path,data in claimed:
            self.proof[index]=path,data
            self.reused.append(dict(job=self.jobs[index].label,path=path.name,
                                    sha256=sha256(data).hexdigest()))
        return True

    def _destination(self,path,data):
        # A digest in a file name is a lookup key, not proof of its contents.
        # Never overwrite, move, rename or package a manually changed file.
        original=path
        for version in range(100):
            if not path.exists() and not path.is_symlink() or _valid(path,data):
                return path
            if path.name not in self.preserved:
                self.preserved.append(path.name)
            if not self.alongside:
                break
            path=original.with_name(f"{original.stem}-rebuilt-{version+1}{original.suffix}")
        return None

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
        if (i not in self.allowed or i not in self.ceiling or i in self.proof or i in self.gaps
                or not self.jobs[i].requires<=self.verified()):
            return "blocked"
        path,data=self.material(i)
        if data is None:
            return "missing"
        path=self._destination(path,data)
        if path is None:
            return "conflict"
        # Re-read the live inputs/dependencies and the veto at commit time.
        self.verified()
        if not check(i) or i not in self.allowed or not self.jobs[i].requires<=self.verified():
            return "held"
        self.root.mkdir(parents=True,exist_ok=True)
        reused=_valid(path,data)
        if not reused:
            try:
                with path.open("xb") as output:
                    output.write(data)
            except FileExistsError:
                self.preserved.append(path.name)
                return "conflict"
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
            result=self.apply(i,allowed)
            if result in {"held","blocked","conflict"}:
                status=result
                break
        return dict(status=status,created=self.actions,reused=self.reused,preserved=self.preserved,
                    missing={self.labels[i]:rows for i,rows in self.gaps.items()},
                    plan=[j.label for i,j in enumerate(self.jobs) if i in self.allowed],
                    input_sha256=sha256(self.raw).hexdigest())


class CatalogWorker:
    """One local executor, one bound answer, one possible input notification.

    The caller supplies an independent file capability and an observation
    sink. A saved receipt is descriptive. It cannot restart the worker.
    """

    def __init__(self,catalog,listener,report,*,accepted=False,on_fill=False):
        self.catalog=catalog
        self.listener=listener
        self.report=report
        self.accepted=accepted
        self.on_fill=on_fill
        self._waiting=None

    def after_answer(self):
        self._waiting=None
        value=self.listener.after_answer()
        entry=dict(signal=value["status"],actions=[],accepted=False,status="silent")
        if not self.listener.signal:
            if value.get("capability") in {"vault_enrollment_unavailable","macos_vault_required"}:
                entry["capability"]=value["capability"]
            return entry
        route=value["course"]
        entry.update(proposal=route["steps"][route["next"]]["text"],reason=route["status"],
                     expires=value["expires"],question=value["latest"]["question"]["message_id"])
        if not self.accepted:
            entry["status"]="declined"
            return entry
        if route.get("continued_from"):
            try:
                if not self.listener.still_live() or not self.catalog.recover(route):
                    return dict(entry,status="conflict",reason="上次的计划或已完成文件与本次材料不符，已保留原件。")
            except (ValueError,OSError,csv.Error):
                return dict(entry,status="held",reason="暂时无法核对上次的交付物。")
        entry["accepted"]=True
        return self._advance(entry)

    def _advance(self,entry):
        book=self.catalog
        live=self.listener
        def checked(i):
            return (self.accepted and i in book.allowed and live.before_write(
                i,book.jobs,book.verified(),book.allowed & book.ceiling))
        try:
            for _ in range(len(book.jobs)+1):
                verified=book.verified()
                if book.package in verified:
                    return dict(entry,status="complete")
                if not self.accepted:
                    return dict(entry,status="held")
                i=live.choose(book.jobs,verified,book.allowed & book.ceiling)
                if i is None:
                    return dict(entry,status="held")
                job=book.jobs[i].label
                result=book.apply(i,checked)
                fact=dict(job=job,result=result,reason=live.route["status"])
                entry["actions"].append(fact)
                if result=="missing":
                    rows=book.gaps[i]
                    self.report(f"{job}检查仍失败，原表第{rows}条缺少内容，需回补。")
                    point=dict(job=job,rows=list(rows),checked=[path.name for path,_ in book.proof.values()],
                               input_sha256=sha256(book.raw).hexdigest(),
                               resume="同一源表仅补入缺项后，先复核已有文件，再生成该列并检查依赖。")
                    if self.on_fill and live.route["status"]=="revisit" and live.still_live():
                        self._waiting=(live.signal,i,frozenset(book.allowed))
                    return dict(entry,status="missing",checkpoint=point,can_receive_fill=self._waiting is not None)
                if result!="verified":
                    return dict(entry,status=result)
                path,data=book.proof[i]
                fact.update(path=path.name,sha256=sha256(data).hexdigest())
                outcome="已补齐并生成" if fact["reason"]=="revisit" else "已生成"
                self.report(f"{job}{outcome}，检查通过。文件 {path.name}，共 {len(data)} 字节。")
        except (ValueError,OSError,csv.Error) as exc:
            return dict(entry,status="held",reason=str(exc))
        return dict(entry,status="held")

    def input_ready(self):
        """A file producer reports one change. It supplies no text or authority."""
        token,self._waiting=self._waiting,None
        entry=dict(status="held",actions=[],event="input_ready")
        if not token or not self.accepted or not self.on_fill:
            return dict(entry,reason="没有获准等候补齐的原执行者。")
        signal,i,original=token
        book=self.catalog
        live=self.listener

        def current():
            return (self.accepted and self.on_fill and signal is live.signal
                    and original==book.allowed and i in original and i in book.ceiling
                    and live.still_live())

        try:
            # Confirm the same outstanding action *before* accepting new data.
            if (not current() or live.choose(book.jobs,book._checked_files(),original)!=i
                    or live.route["status"]!="revisit"):
                return dict(entry,reason="原会话、执行范围或待办已变，需重新核对。")
            previous=sha256(book.raw).hexdigest()
            if not book.accept_fill(i,current):
                return dict(entry,reason="只接受原表待补位置的完整更新，未改变已核验文件。")
            entry.update(question=signal["latest"]["question"]["message_id"],
                         previous_input=previous,input_sha256=sha256(book.raw).hexdigest(),
                         retained=[dict(path=path.name,sha256=sha256(data).hexdigest())
                                   for path,data in book.proof.values()])
            return self._advance(entry)
        except (ValueError,OSError,csv.Error) as exc:
            return dict(entry,reason=str(exc))


def main(argv=None):
    parser=argparse.ArgumentParser(prog="northstar organize",description=__doc__)
    parser.add_argument("--table",required=True,type=Path,help="local UTF-8 CSV with a unique header row")
    parser.add_argument("--out",required=True,type=Path,help="local output folder, existing files never overwritten")
    parser.add_argument("--only",action="append",default=[],help="allow only named column(s), no archive")
    parser.add_argument("--limit",action="append",default=[],help="additional owner restrictions in order, can veto work")
    parser.add_argument("--alongside",action="store_true",help="keep edited output and create a separate verified version")
    args=parser.parse_args(argv)
    if not execution.may_continue(args.limit):
        print("已停下。请核对范围，可用 --only 明确指定要处理的列。")
        return 0
    try:
        value=Catalog(args.table,args.out,only=args.only,alongside=args.alongside).run(args.limit)
    except (OSError,ValueError,csv.Error) as exc:
        parser.error(str(exc))
    print(json.dumps(value,ensure_ascii=False,indent=2))
    if value["status"]=="conflict":
        print("已有文件内容与预期不符，已保留原件并停下。换新目录，或加 --alongside 并排重建。")
        return 2
    if value["preserved"]:
        print("手工改动已保留。只使用本次核验的版本生成完整包。")
    if value["missing"]:
        print("这些记录还缺值，完整包尚未生成。补好原表后再次运行，会逐份核对并复用。")
    return 0
