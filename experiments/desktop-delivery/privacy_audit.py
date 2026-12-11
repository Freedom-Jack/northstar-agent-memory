"""Check candidate Git text for long literal fragments of the private handoff. Never print source text."""
import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import subprocess
from zipfile import ZipFile


def audit(root,bundle,archives=()):
    original_hashes=set()
    with ZipFile(bundle) as packet:
        evidence=[]
        for name in packet.namelist():
            if "/sources/" not in name or name.endswith("/"):
                continue
            raw=packet.read(name)
            original_hashes.add(sha256(raw).digest())
            if name.endswith((".txt",".md")):
                evidence.append(raw.decode("utf-8-sig"))
            if "Methodology_Testcase" in name and name.endswith(".zip"):
                with ZipFile(BytesIO(raw)) as inner:
                    original_hashes.update(sha256(inner.read(n)).digest() for n in inner.namelist() if not n.endswith("/"))
                    rows=next(s for s in inner.namelist() if s.endswith("03_messages.jsonl"))
                    evidence.extend(json.loads(line)["content"] for line in inner.read(rows).splitlines() if line)
    samples=set()
    for value in evidence:
        normalized=" ".join((value or "").split())
        samples.update(normalized[i:i+128] for i in range(0,len(normalized)-127,64))
    names=subprocess.check_output(["git","ls-files","-m","-o","--exclude-standard","-z"],cwd=root)
    candidates=[root/n.decode("utf-8") for n in names.split(b"\0") if n]
    hits=[]
    scanned=0
    for path in candidates:
        if not path.is_file():
            continue
        if path.suffix.lower() in {".zip",".db",".sqlite"}:
            hits.append(path.relative_to(root).as_posix())
            continue
        try:
            material=" ".join(path.read_text(encoding="utf-8").split())
        except UnicodeDecodeError:
            continue
        scanned+=1
        if any(sample in material for sample in samples):
            hits.append(path.relative_to(root).as_posix())
    package_counts={}
    def inspect_entry(path, raw):
        if sha256(raw).digest() in original_hashes:
            hits.append(path)
        if path.endswith(".whl"):
            with ZipFile(BytesIO(raw)) as wheel:
                return sum(inspect_entry(path+"!"+n,wheel.read(n)) for n in wheel.namelist() if not n.endswith("/"))
        if path.endswith((".zip",".db",".sqlite",".sqlite3")):
            hits.append(path)
            return 0
        try:
            material=" ".join(raw.decode("utf-8-sig").split())
        except UnicodeDecodeError:
            return 0
        if any(sample in material for sample in samples):
            hits.append(path)
        return 1
    for path in archives:
        with ZipFile(path) as archive:
            package_counts[path.name]=sum(inspect_entry(path.name+"!"+n,archive.read(n))
                                          for n in archive.namelist() if not n.endswith("/"))
    return {"text_files":scanned,"archive_text_files":package_counts,"original_file_hashes":len(original_hashes),
            "sampled_private_fragments":len(samples),"fragment_length":128,
            "stride":64,"flagged_paths":sorted(set(hits)),
            "scope":"modified and nonignored new working-tree files plus any named release archives"}


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("bundle",type=Path)
    parser.add_argument("--archive",action="append",type=Path,default=[])
    args=parser.parse_args()
    result=audit(Path.cwd(),args.bundle,args.archive)
    print(json.dumps(result,indent=2))
    raise SystemExit(bool(result["flagged_paths"]))
