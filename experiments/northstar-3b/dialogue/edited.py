"""Direct replay with an earlier ordinal but later authoritative goal revision."""
from pathlib import Path
import json
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/"northstar-22/dialogue"))
from study import direction_eval
from northstar_agent_memory import trajectory

results=[]
for goal,edit,when in [
    ("我的目标是制作声音节目。",1,"2026-07-10T00:00:00Z"),
    ("我的目标是练习书法。",2,"2026-12-10T00:00:00Z"),
    ("我的目标是练习书法。暂停练习。",2,"2026-12-10T00:00:00Z"),
    ("我的目标是制作声音节目。",2,"2026-07-10T00:00:00Z")]:
    rows=direction_eval.messages([["u",goal],["u","顺序调整一下，先练混音，再练采访，最后练剪辑。"],
                                  ["u","时间怎么写更清楚？"],["a","写上具体时分。"]])
    rows[0].update(version=edit,item_id="corrected",recorded_at=when)
    review=trajectory.report(rows)
    direction_eval.verify_refs(review,{r["id"]:r for r in rows})
    results.append(dict(rows=rows,review=review))
    print(goal,edit,review["state"]["status"],(review["suggestion"] or {}).get("target"))
with Path(sys.argv[1]).open("x",encoding="utf8",newline="\n") as f:
    json.dump(results,f,ensure_ascii=False,indent=1)
