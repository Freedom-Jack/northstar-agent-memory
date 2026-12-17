"""Real synthetic HTTP, pure reader JS selection and no browser timing claims."""
import json
from pathlib import Path
import shutil
import subprocess
import sys

import choice11
from choice11 import story


def check(url):
    node=shutil.which("node")
    if not node:
        raise RuntimeError("use an existing Node installation")
    call=choice11.client_for(url)
    initial=call("overview")
    base=call("recall",query=story.QUESTION,mode="pull")
    new=call("recall",query=story.QUESTION,mode="pull",check_editions=True)
    assert new["items"]==base["items"] and not new.get("workspace")
    script=(story.SRC/"northstar_agent_memory"/"ui"/"reader.js").read_text(encoding="utf8")
    functions=script[script.index("function indexMap("):script.index("function canUndo(")]
    check_js=r"""
const assert=require("node:assert/strict");
const [home,result]=JSON.parse(require("node:fs").readFileSync(0,"utf8"));
const map=indexMap(home), hits=result.items.filter(decision), checks=result.checked_editions;
const before=hits.some(row=>needsLinkedHistory(map,row));
assert(before);
const after=before && !checkedOnPage(map,hits,checks);
assert.equal(after,false);
assert(!checkedOnPage(map,hits,checks.slice(1)));
const selected=hits.find(r=>r.choice_part==="proposal");
const copy=indexMap(JSON.parse(JSON.stringify(home)));
copy.latest.set(selected.id,selected);
assert(!checkedOnPage(copy,hits,checks));
exactEdition(map,selected).text+=" (changed)";
assert(!checkedOnPage(map,hits,checks));
console.log(JSON.stringify({checks:checks.length,requires_overview_before:before,
    requires_overview_after:after,missing_fallback:true,edited_fallback:true,old_head_fallback:true}));
"""
    payload=json.dumps([initial,new],ensure_ascii=True)
    proc=subprocess.run([str(Path(node).resolve()),"-e",functions+check_js],input=payload,text=True,
                        encoding="utf8",stdout=subprocess.PIPE,timeout=20,check=True)
    return dict(json.loads(proc.stdout),same_items=True,
                overview_bytes=len(json.dumps(initial,ensure_ascii=False).encode()),
                check_bytes=len(json.dumps(new["checked_editions"],ensure_ascii=False).encode()))


if __name__=="__main__":
    if sys.argv[1:]!=["--check"]:
        raise SystemExit("use --check with the managed Windows synthetic wrapper")
    story.main(lambda area:choice11.inspect(area,check))
