"""Freeze one runtime's 06 synthetic MCP deliveries. See goals06 for developing samples.

Run in a fresh directory. Goal-bearing cases are scored on the first six
originals, control cases on wrong disclosures. Verify semantic roles manually.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
sys.path.insert(0,str(HERE.parent/"trace"))
import evaluate
import goals06


def run(source,output,*,default=False,jobs=2,cases=None):
    output.mkdir(parents=True,exist_ok=False)
    docs=json.loads(cases.read_bytes()) if cases else goals06.cases()
    for case in docs:
        if not case["name"].isalnum() or len(case["name"])>32:
            raise ValueError("invalid sample identifier")
        evaluate.locate(case)
    files=evaluate.manifest(source)
    evaluate.save(output/"manifest.json",dict(runtime=files,programs={p.name:sha256(p.read_bytes()).hexdigest()
                    for p in [Path(__file__),HERE/"goals06.py",HERE.parent/"trace"/"evaluate.py"]},
                    cases_file_sha256=sha256(cases.read_bytes()).hexdigest() if cases else None,
                    jobs=jobs,default_only=default))
    keys=sha256(json.dumps(docs,ensure_ascii=False,sort_keys=True).encode("utf8")).hexdigest()
    def capture(case):
        path=output/(case["name"]+".json")
        evaluate.capture(source,path,case,default)
        result=evaluate.measure(case,json.loads(path.read_bytes()))
        if not case["must"]:
            for a in result["arms"].values():
                a["all_refs"]=a["all_fragments"]=None
        return result
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        rows=list(pool.map(capture,docs))
    assert evaluate.manifest(source)==files
    evaluate.save(output/"measurements.json",dict(cases_sha256=keys,rows=rows))
    for a in rows[0]["arms"]:
        print(a,[(r["arms"][a]["refs"],r["arms"][a]["fragments"],len(r["arms"][a]["distractor_refs"]))
                 for r in rows])


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--src",type=Path,required=True)
    cli.add_argument("--out",type=Path,required=True)
    cli.add_argument("--default-only",action="store_true")
    cli.add_argument("--jobs",type=int,default=2)
    cli.add_argument("--cases",type=Path,help="A separate synthetic sample set with the same fields.")
    args=cli.parse_args()
    run(args.src.resolve(),args.out.resolve(),default=args.default_only,jobs=args.jobs,cases=args.cases)
