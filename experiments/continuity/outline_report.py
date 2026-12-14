"""Summarize two saved import runs and two corresponding synthetic callback runs."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from statistics import median


def read(path):
    return json.loads(path.read_bytes())


def write(path,value):
    with path.open("x",encoding="utf8") as f:
        json.dump(value,f,indent=2,ensure_ascii=False)


def fingerprint(path):
    return sha256(path.read_bytes()).hexdigest()


def outline(root):
    def metrics(checks):
        return dict(rows=len(checks),matched=sum(c["passed"] for c in checks),
                    tool_matched=sum(c["tool"]["passed"] for c in checks),
                    median_parse_us=round(median(c["parse_us"] for c in checks),1),
                    median_tool_ms=round(median(c["tool"]["ms"] for c in checks),1))
    prior=read(root/"score05.json")
    current=read(root/"score06.json")
    assert prior["case_hash"]==current["case_hash"]
    rows=[]
    for a,b in zip(prior["checks"],current["checks"],strict=True):
        common={k:b[k] for k in ("name","host","want_owner","expected")}
        assert all(a[key]==val for key,val in common.items())
        item=dict(common)
        for version,run in (("05",a),("06",b)):
            item[version]={k:v for k,v in run.items() if k not in common}
        rows.append(item)
    return dict(case_hash=current["case_hash"],versions={"05":prior["sha256"],"06":current["sha256"]},
                totals={"05":metrics(prior["checks"]),"06":metrics(current["checks"])},rows=rows)


def packet_size(data):
    return len(json.dumps(data,ensure_ascii=False,separators=(",",":")).encode("utf8"))


def turns(root):
    manifest=root/"manifest.json"
    result=dict(manifest=fingerprint(manifest),totals={},versions={},rows=[])
    for index,spec in enumerate(read(manifest),1):
        result["rows"].append(dict(index=index,key=spec["key"],host=spec["host"],plan=spec["plan"],
                                   request_count=len(spec["turns"]),target=spec["next_step"],back=spec["back"]))
    for version,name in (("05","recovered"),("06","candidate")):
        folder=root/name
        data=read(folder/"results.json")
        assert data["stable"] and read(folder/"begin.json")["manifest"]==result["manifest"]
        result["versions"][version]=data["versions"]
        timings=[]
        progress_bytes=[]
        signal_bytes=[]
        for outer,row in zip(result["rows"],data["rows"],strict=True):
            assert outer["key"]==row["key"] and outer["target"]==row["expected"]
            record=folder/("case-%02d.json"%outer["index"])
            observed=read(record)
            timing=[e["elapsed_ms"] for e in observed["events"]]
            timings.extend(timing)
            p=packet_size(observed["progress"])
            n=packet_size(observed["signal"])
            progress_bytes.append(p)
            signal_bytes.append(n)
            summary={k:v for k,v in row.items() if k not in {"host","key","expected"}}
            summary.update(record_sha256=fingerprint(record),callback_pair_ms=timing,progress_bytes=p,next_bytes=n)
            outer[version]=summary
        positive=[r for r in data["rows"] if r["expected"]]
        expected_quiet=[r for r in data["rows"] if not r["expected"]]
        result["totals"][version]=dict(data["counts"],n=len(data["rows"]),want_next=len(positive),
            right_next=sum(r["signal_ok"] for r in positive),want_quiet=len(expected_quiet),
            right_quiet=sum(r["signal_ok"] for r in expected_quiet),prompts=len(timings),
            mcp_calls=len(data["rows"])*4,median_callback_pair_ms=round(median(timings),1),
            median_progress_bytes=median(progress_bytes),median_next_bytes=median(signal_bytes),
            total_next_bytes=sum(signal_bytes))
    return result


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("out",type=Path)
    args=parser.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    for name,fn in (("outline",outline),("turns",turns)):
        summary=fn(args.root)
        write(args.out/(name+"_comparison.json"),summary)
        print(name,summary["totals"])
