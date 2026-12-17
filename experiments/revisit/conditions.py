"""Stricter post-hoc check of the unchanged packet logs. No new model calls."""
import argparse
import json
from pathlib import Path


def score(folder):
    cases = json.loads(Path(__file__).with_name("development.json").read_bytes())
    report = json.loads((folder/"report.json").read_bytes())
    fields = ("empty","plain","pull","push","resume")
    rows = []
    for case, saved in zip(cases,report["rows"],strict=True):
        assert case["slug"]==saved["id"]
        if not case["active"]:
            continue
        raw = json.loads((folder/(saved["id"]+".json")).read_bytes())
        primary = case["active"][0]
        row = {"id":saved["id"],"target":primary}
        for field in fields:
            values = saved["plain"] if field=="plain" else [r["text"] for r in raw[field]["items"]]
            row[field] = bool(values and primary in values[0])
        rows.append(row)
    return {"runtime":report["runtime"],"post_hoc":True,"totals":{
        field:[sum(r[field] for r in rows),len(rows)] for field in fields},"rows":rows}


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packets",nargs="+",type=Path)
    args = parser.parse_args()
    print(json.dumps([score(folder) for folder in args.packets],ensure_ascii=False,indent=2))
