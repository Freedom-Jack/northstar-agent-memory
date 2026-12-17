"""Replay both user-supplied wordings on the whole development corpus. Separate from the frozen score."""
from pathlib import Path
import json
import os
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from knowledge import c, lab, links, raw, new
from trial import SHORT, FULL, OLD, OTHER


def main():
    os.environ["NORTHSTAR_COMPARE"] = "1"
    with lab.temporary() as tmp:
        root,project,_ = lab.project_at(tmp/"all")
        lab.ingest(root,project,[links.source(row,i*10) for i,row in enumerate(raw)])
        lab.ingest(root,project,[links.source(row,500+i*10) for i,row in enumerate(new)])
        cards = c._snapshot(root,project,{},"owner")
        assert len(cards)==46
        report = {"input_sources":len(raw+new),"eligible":len(cards),"development_only":True,"rows":[]}
        for query in (SHORT,FULL):
            got = lab.call(root,project,"compare",query=query)
            pair = got["items"]
            for row in pair:
                msg, = lab.call(root,project,"source",source_id=row["source_id"],message_id=row["message_id"])["messages"]
                assert msg["speaker"]==row["speaker"]=="user"
                assert msg["text"][row["start"]:row["end"]]==row["text"]
                assert row["occurred_at"]==msg["occurred_at"]
            report["rows"].append(dict(question=query,ids=[row["source_id"] for row in pair],
                                       exact=[row["text"] for row in pair]==[OLD,OTHER],
                                       status=got["status"],interpretation=got["comparison"]))
    print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
