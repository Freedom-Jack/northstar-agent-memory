"""Replay local judgments from exact requests, without loading a model or reading a user store."""
from collections import Counter, defaultdict
import argparse
import hashlib
import json
from pathlib import Path
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from compare_run import material, analogy, read
from local_model import MODEL, REVISED, BINARY
import delivery
import judge

CPU = "5d91f747a77f5418ba825ec7f6b7a51c31fdbada720a51ad6ba3c3982525fbef"


def digest(request):
    body = json.dumps(request, ensure_ascii=False, sort_keys=True).encode()
    return hashlib.sha256(body).hexdigest()


def scores(name):
    product = name=="product"
    original = name in ("first","gpu")
    path = HERE / "generations" / (name+".jsonl")
    logs = [json.loads(line) for line in path.read_text(encoding="utf8").splitlines()]
    size = 109 if name=="dense-resumed" else 57
    corpus = HERE / "knowledge" / ("results-final.json" if product else "baseline.json")
    methods = ["fill"] if product or size==109 else ["hash","fill"]
    expected = [(case,method,orders[method]) for case,orders in material(corpus,size) for method in methods]
    if name=="first":
        expected = expected[:3]
    counts = defaultdict(Counter)
    seconds = []
    http = []
    usage = Counter()
    for row,(case,method,items) in zip(logs,expected,strict=True):
        assert row["method"]==method and row["case"]==case and len(items)==16
        assert row["window"]==[r["source_id"] for r in items]
        packet=analogy.packet(case["query"],items)
        raw=row["raw"]
        assert raw["weights"]==(MODEL if original else REVISED)
        assert raw["build"]==(CPU if name=="first" else BINARY)
        build = delivery.request if product else judge.request if original else judge.revised_request
        query = build(packet)
        assert query==raw["request"] and digest(query)==raw["digest"], (name,case["id"])
        parsed=json.loads(raw["output"]) if raw.get("stop")=="stop" else None
        if product:
            direct=delivery.discovery.align(case["query"],items)
            result=direct or dict(analogy.resolve(items,None,delivery.map_response(packet,parsed)),
                                  basis="local_model")
            result["items"]=[{k:v for k,v in r.items() if k not in ("id","scope","recorded_at")}
                             for r in result["items"]]
            http.append(row["seconds"])
        else:
            result=analogy.resolve(items,None,parsed if original else judge.project(packet,parsed))
        assert result==row["shown"], (name,case["id"],result["status"])
        ids = [r["source_id"] for r in result["items"]]
        if product:
            assert row["opened"]==ids
        assert row["exact"]==(sorted(case["want"])==sorted(ids))
        counts[method+" "+case["group"]].update(
            n=1, shown=int(bool(ids)), matched_pair=int(bool(ids) and row["exact"]),
            mismatched=int(bool(ids) and not row["exact"]), withheld=int(not ids),
            both_available=int(bool(case["want"]) and set(case["want"])<=set(row["window"])))
        seconds.append(raw["seconds"])
        usage.update({k:v for k,v in raw.get("usage",{}).items() if type(v) is int})
    def times(v):
        return dict(total=round(sum(v),3),median=round(median(v),3),max=max(v))
    return dict(rows=len(logs),sha256_lf=hashlib.sha256(path.read_bytes().replace(b"\r\n",b"\n")).hexdigest(),
                seconds=times(seconds),reader_seconds=times(http) if http else None,usage=usage,
                errors=sum("error" in v["raw"] for v in logs),counts=counts)


def summarize():
    groups={name:scores(name) for name in ("first","gpu","revised","dense-resumed","product")}
    host=read(HERE/"journey/local.json")["generations"]
    assert len(host)==4 and all(digest(r["request"])==r["digest"] for r in host)
    n=sum(row["rows"] for row in groups.values())+len(host)
    assert n==129 and n+1<=140
    return dict(sets=groups,host=len(host),recorded=n,interrupted_unconfirmed_max=1,
                attempted_upper_bound=n+1,local_budget=140,online=0)


def verify_repeats():
    assert read(HERE/"knowledge/admission-final.json")==read(HERE/"knowledge/admission-confirmed.json")
    for family,previous,current,field,ignore in [
            ("knowledge","results-final","confirmed","corpora",("ms","memory_bytes")),
            ("dialogue","delivery-verified","delivery-confirmed","cases",("seconds",))]:
        first=read(HERE/family/(previous+".json"))[field]
        last=read(HERE/family/(current+".json"))[field]
        assert first.keys()==last.keys()
        def strip(row):
            return {k:v for k,v in row.items() if k not in ignore}
        for key in first:
            assert strip(first[key])==strip(last[key]),key
        print(family,len(first),"repeated, measurements excluded")
    def load(name):
        path=HERE/"generations"/(name+".jsonl")
        for line in path.read_text(encoding="utf8").splitlines():
            row=json.loads(line)
            row.pop("seconds")
            yield row
    assert list(load("product"))==list(load("replay"))==list(load("confirmed"))
    print("All 22 exact replays match the product results, including opening the sources.")


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out",type=Path)
    a=ap.parse_args()
    if not __debug__:
        raise RuntimeError("assertions required")
    data=summarize()
    verify_repeats()
    if a.out:
        with a.out.open("x",encoding="utf8",newline="\n") as f:
            json.dump(data,f,ensure_ascii=False,indent=2)
            f.write("\n")
    else:
        assert data==read(HERE/"generation-counts.json")
    for name,row in data["sets"].items():
        print(name,row["rows"],row["seconds"],row["reader_seconds"],row["usage"],row["errors"])
    print("Verified",data["recorded"],"recorded local attempts including failures. No new requests.")
