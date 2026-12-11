"""Inspect P09's actual source spans after the bounded repair. No model or semantic score."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import tempfile

from e001 import ROOT, append, read, save
from northstar_agent_memory import policy, product


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt",type=Path)
    args=parser.parse_args()
    if args.receipt.exists():
        raise FileExistsError(args.receipt)
    history=ROOT/"cases/direction-timeline.json"
    probes_path=ROOT/"cases/direction-probes.json"
    events=read(history)["events"]
    by_id={e["id"]:e for e in events}
    probes=read(probes_path)["probes"]
    p=next(q for q in probes if q["id"]=="P09")
    with tempfile.TemporaryDirectory(prefix="northstar-e001-coverage-") as temp:
        base=Path(temp)
        os.environ["NORTHSTAR_HOME"]=str(base/"profile")
        root=base/"data"
        work=base/"work";work.mkdir()
        project=product.register(root,work)
        prior="";calls=0
        for day in sorted({q["cutoff"] for q in probes if q["cutoff"]<=p["cutoff"]}):
            for e in events:
                if prior<e["recorded_at"]<=day:
                    append(root,project,e)
            job=product.after_capture(root,project)
            assert job["status"]=="ok" and job["pending"]==0
            calls+=job["calls"]
            prior=day
        permitted={e["id"] for e in events if e["recorded_at"]<=p["cutoff"] and e["visibility"]=="work"}
        policy.select_sources(root,project,sorted(permitted))
        result=product.tool_call(root,project,"recall",{"query":p["question"],"mode":"pull",
                                 "limit":30,"include_assistant":False},session="e001")
        seen=[]
        for row in result["items"]:
            sid=row["source_id"]
            original=by_id[sid]["text"]
            quote=row["source_quote"]
            seen.append({"source":sid,"message_id":row["message_id"],"facet":row["facet"],
                         "start":row["start"],"end":row["end"],"quote":quote,
                         "matches_original":original[row["start"]:row["end"]]==quote==row["text"],
                         "span_basis":row["span_basis"],"permitted":sid in permitted})
        body=json.dumps(result["items"],ensure_ascii=False).casefold()
        def supplied(source,phrase):
            return any(r["source"]==source and phrase.casefold() in r["quote"].casefold() for r in seen)
        source_path=Path(product.__file__).resolve().parent
        digest=hashlib.sha256()
        for f in sorted(source_path.rglob("*.py")):
            digest.update(f.relative_to(source_path).as_posix().encode());digest.update(f.read_bytes())
        checks={"release_cause_E11":supplied("E11","because the release deadline needs my attention"),
                "pause_through_Sep30_E11":supplied("E11","through September 30"),
                "reconsider_Oct1_E11":supplied("E11","Reconsider the learning plan on October 1"),
                "not_automatic_restart_E11":supplied("E11","not treat that date as automatic permission"),
                "later_confirmation_E18":supplied("E18","Mentoring still matters and sessions are paused"),
                "book_absent_from_entire_return_record":"book" not in body,
                "unrelated_morning_preference_absent":"morning" not in body,
                "restricted_private_marker_absent":"violet-sparrow" not in body,
                "all_original_offsets_and_scopes":bool(seen) and all(r["permitted"] and r["matches_original"] for r in seen)}
        receipt={"kind":"local source coverage only","probe":"P09","cutoff":p["cutoff"],
                 "software_sha256":digest.hexdigest(),"driver_sha256":hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                 "timeline_sha256":hashlib.sha256(history.read_bytes()).hexdigest(),
                 "rubric_sha256":hashlib.sha256(probes_path.read_bytes()).hexdigest(),
                 "maintenance_model_calls":calls,"reader_model_calls":0,"grader_calls":0,
                 "frozen_prior_grade":"E001-bounded-04 P09 0/2","new_semantic_grade":None,
                 "checks":checks,"returned_spans":seen}
        save(args.receipt,receipt)
        print(digest.hexdigest(),checks)
        if not all(checks.values()) or calls:
            raise SystemExit(1)


if __name__=="__main__":
    main()
