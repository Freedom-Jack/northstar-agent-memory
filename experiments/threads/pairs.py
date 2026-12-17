"""Offline development comparison. Keep unaided retrieval separate from scripted choices."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import runpy
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import feed

baseline = runpy.run_path(str(HERE.parent/"revisit"/"measure.py"))
runtime, words = baseline["runtime"], baseline["words"]


def save(folder, name, data):
    (folder/(name+".json")).write_text(json.dumps(data, ensure_ascii=False, indent=2)+"\n", encoding="utf8")


def counts(rows, fields):
    return {key:[sum(r[key] is True for r in rows), len(rows)] for key in fields}


def originals(visits, receipts):
    return sorted(
        (dict(text=turn, source_id=receipt["source_id"], date=visit["date"], ordinal=i)
         for visit,receipt in zip(visits,receipts,strict=True)
         for i,turn in enumerate(visit["turns"]) if isinstance(turn,str)),
        key=lambda row:(row["date"], row["ordinal"]), reverse=True)


def lexical(turns, query):
    terms = words(query)
    ranked = sorted(turns, key=lambda r:len(terms & words(r["text"])), reverse=True)
    return [r for r in ranked if terms & words(r["text"])]


def decision(visit):
    text, = (s for s in visit["turns"] if isinstance(s,str) and "我决定" in s and "因为" in s)
    return text


def trace_pair(items, titles, visits, sources):
    return all(any(row.get("source_id")==sources[title] and decision(visits[title]) in row["text"]
                   and row.get("speaker","user")=="user" for row in items) for title in titles)


def retrieval(cases, visits, sources, turns, packet, closed):
    names = {sid:name for name,sid in sources.items()}
    excluded = [turn["text"] for v in visits.values() for turn in v["turns"] if isinstance(turn,dict)]
    rows = []
    for case in cases:
        for kind in ("near","far"):
            label = case["id"]+"-"+kind
            methods = dict(off=closed[label].get("items",[]),recent=turns,raw=lexical(turns,case[kind]),
                           pull=packet[label]["items"])
            row = dict(id=label,kind=kind,off_ok=closed[label].get("status")=="read_off" and not methods["off"],
                       assistant_absent=not any(text in str(packet[label]) for text in excluded))
            row["order"] = {method:[names.get(r.get("source_id")) for r in items[:6]]
                            for method,items in methods.items()}
            for method,items in methods.items():
                for n in (2,6):
                    row[method+str(n)] = trace_pair(items[:n],case["works"],visits,sources)
            rows.append(row)
    fields = ("off2","off6","recent2","recent6","raw2","raw6","pull2","pull6","off_ok","assistant_absent")
    return dict(rows=rows,totals={k:counts([r for r in rows if r["kind"]==k],fields) for k in ("near","far")})


def explore(cases, visits, sources, packet, call):
    home = packet["home"]["works"]
    by_title = {}
    for row in home:
        by_title.setdefault(row["title"], []).append(row)
    unique = {k:v[0] for k,v in by_title.items() if len(v)==1 and v[0].get("id")}
    entries = []
    for title,visit in visits.items():
        w = unique.get(title,{})
        entries.append(dict(title=title,entry=bool(w),summary=bool(w.get("summary")),
                     date=bool(w.get("date","").startswith(visit["date"])),sources=bool(w.get("sources")),
                     phases=bool(w.get("phases")),question=bool(w.get("question"))))
    auto = {k:[w["title"] for w in reply.get("pair",[])] for k,reply in packet.items() if k!="home"}
    requests = {}
    for case in cases:
        left,right = case["works"]
        if left in unique and right in unique:
            requests[case["id"]] = ("workspace",dict(query=case["far"],left=unique[left]["id"],right=unique[right]["id"]))
    selected = call("selected",requests) if requests else {}
    requests = {}
    checks = []
    for case in cases:
        key = case["id"]
        pair = selected.get(key,{}).get("pair",[])
        for n,title in enumerate(case["works"]):
            ref = key+str(n)
            visit = visits[title]
            work = pair[n] if n<len(pair) else {}
            rows = [r for r in work.get("rows",[]) if r.get("source_id")==sources[title]]
            text = next((r for r in rows if decision(visit) in r["text"] and r.get("speaker")=="user"
                         and r.get("attribution")=="user_stated" and r.get("status")=="active"),None)
            file = next((r for r in rows if r.get("kind")=="work" and r["text"]==visit["artifact"]["name"]),None)
            checks.append(dict(id=ref,title=title,ordered=work.get("title")==title,
                               stated=bool(text),artifact=bool(file)))
            for field,row in (("utterance",text),("file",file)):
                if row and row.get("message_id"):
                    args = dict(source_id=row["source_id"],message_id=row["message_id"])
                    if field=="file":
                        args.update(snapshot_offset=0)
                    requests[ref+field] = ("source",args)
    fetched = call("sources",requests) if requests else {}
    for check in checks:
        visit = visits[check["title"]]
        messages = fetched.get(check["id"]+"utterance",{}).get("messages",[])
        file = fetched.get(check["id"]+"file",{}).get("work",[])
        check["source_read"] = len(messages)==1 and messages[0]["speaker"]=="user" and messages[0]["text"]==decision(visit)
        chunk = file[0].get("snapshot",{}).get("chunk",{}) if len(file)==1 else {}
        check["snapshot_read"] = (chunk.get("next") is None and
            base64.b64decode(chunk.get("data",""),validate=True)==visit["artifact"]["content"].encode("utf8"))
        check["complete"] = all(check[k] for k in ("ordered","stated","artifact","source_read","snapshot_read"))
    pairs = [all(r["complete"] for r in checks[n:n+2]) for n in range(0,len(checks),2)]
    return dict(overview=counts(entries,("entry","summary","date","sources","phases","question")),entries=entries,
                automatic_pairs=auto,control_unpaired=not auto["control"],scripted=[sum(pairs),len(pairs)],checks=checks)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    parser.add_argument("--src",type=Path,default=HERE.parents[1]/"src")
    parser.add_argument("--old",action="store_true",help="Use the frozen 01 runtime without the workspace tool.")
    args = parser.parse_args()
    src = args.src.resolve(strict=True)
    sha = runtime(src)
    if args.old and sha!="6d3e93fa8ac7ea34cbc73d69ecea086b941bbc48a9b69ea64178235135d45dd0":
        raise ValueError("The baseline must be the frozen 01 runtime.")
    args.output.mkdir(parents=True,exist_ok=False)
    data = json.loads((HERE/"dense.json").read_bytes())
    questions = json.loads((HERE/"pairs.json").read_bytes())
    cases = questions["pairs"]
    inputs = {name:hashlib.sha256((HERE/name).read_bytes().replace(b"\r\n",b"\n")).hexdigest()
              for name in ("dense.json","pairs.json","pairs.py","PAIRS.md","feed.py")}
    report = dict(runtime=sha,inputs=inputs)
    start = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="northstar-pairs-") as directory:
        area = Path(directory).resolve()
        root = feed.setup(area,src)
        pid = feed.sample.register(root,area/"work")
        from northstar_agent_memory import policy,product
        def call(name,requests):
            reply = feed.call(src,root,pid,requests)
            save(args.output,name,reply)
            return reply
        receipts = feed.add(root,pid,area,data)
        visits = {v["title"]:v for v in data}
        sources = {v["title"]:r["source_id"] for v,r in zip(data,receipts,strict=True)}
        assert len(visits)==len(set(sources.values()))==20
        turns = originals(data,receipts)
        save(args.output,"input",dict(turns=turns,sources=sources))
        queries = {c["id"]+"-"+k:c[k] for c in cases for k in ("near","far")}
        queries["control"] = questions["control"]
        policy.set_control(root,pid,"read",False,session="closed")
        closed = {k:product.tool_call(root,pid,"recall",dict(query=q,mode="pull"),session="closed")
                  for k,q in queries.items()}
        save(args.output,"closed",closed)
        pulls = call("pull",{k:("recall",dict(query=q,mode="pull")) for k,q in queries.items()})
        report.update(retrieval(cases,visits,sources,turns,pulls,closed))
        print(report["totals"],flush=True)
        if not args.old:
            requests = {k:("workspace",dict(query=q)) for k,q in queries.items()}
            packet = call("exploration",dict(home=("workspace",{}),**requests))
            report["exploration"] = explore(cases,visits,sources,packet,call)
            print(report["exploration"]["overview"],report["exploration"]["scripted"],flush=True)
    if sha!=runtime(src):
        raise RuntimeError("Source changed during measurement. Keep the observations and rerun on a stable tree.")
    report["elapsed"] = round(time.monotonic()-start,2)
    save(args.output,"report",report)


if __name__=="__main__":
    main()
