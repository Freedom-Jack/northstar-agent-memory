"""Score or recheck the audited candidate, from repository root. No network or user vault."""
import sys, subprocess, tempfile, json, hashlib, argparse
from pathlib import Path
p=Path(__file__).resolve().parent
def load(path): return json.loads(path.read_text(encoding="utf-8"))
def stable(value):
    if isinstance(value,list): return [stable(x) for x in value]
    if not isinstance(value,dict):return value
    return {k:stable(v) for k,v in value.items() if k not in {"id","item_id","recorded_at","scope","expires","goal_version","ms"}}
args=argparse.ArgumentParser()
args.add_argument("--rerun",action="store_true")
a=args.parse_args()
if not __debug__: raise RuntimeError("requires assertions")
cases=load(p/"s2-audit-cases.json")
if a.rerun:
    frozen=Path.cwd()/"experiments"/"northstar-stage2"/"manifest.json"
    assert cases["candidate"]==load(frozen)["runtime_sha256_lf"]
    subprocess.run([sys.executable,"-B","-I","-X","utf8",str(frozen.with_name("freeze.py"))],check=True)
    with tempfile.TemporaryDirectory(prefix="ns-recheck-") as folder:
        for suite in ("knowledge","focus"):
            tmp=Path(folder)/("s2-"+suite+".json")
            subprocess.run([sys.executable,"-B","-I","-X","utf8",str(p/"s2-audit.py"),suite,str(tmp)],
                            check=True,stdout=subprocess.DEVNULL)
            assert stable(load(tmp))==stable(load(p/tmp.name)),suite
        checks=json.loads(subprocess.check_output([sys.executable,"-B","-I","-X","utf8",str(p/"s2-variants.py")]))
        assert checks==load(p/"s2-variants.json")
    print("Frozen candidate matches all repeated diagnostic results (timings and temporary IDs excluded).")
k=load(p/"s2-knowledge.json")["results"]
d=load(p/"s2-focus.json")
v=load(p/"s2-variants.json")
assert len(k)==30 and len(d)==15
out={}
for group,idx in (("cross",range(1,7)),("literal",range(7,9))):
    keys=[f"k{i}" for i in idx]
    anchors=[key+a for key in keys for a in "ab"]
    def calc(ids,method):
        found={i:k[i][method] if method in k[i] else v["matched_baselines"][i][method] for i in ids}
        return dict(count=len(ids),returned=sum(bool(z) for z in found.values()),
                    any_hit=sum(bool(set(k[i]["want"])&set(z)) for i,z in found.items()),
                    all_hits=[i for i,z in found.items() if set(z)>=set(k[i]["want"])])
    out[group]={m:calc(keys,m) for m in ["pull","bm25","text_bm25","plain_rank","candidates","shown"]}
    out[group]["ideal_display"]=[key for key in keys if v["ideal_input"][key]["supplied_two"]=="compared"]
    out[group+"_anchors"]={m:calc(anchors,m) for m in ["bm25","candidates","shown"]}
out["unexpected_negative_display"]=[key for key,x in k.items() if key.startswith("n") and x["shown"]]
out["focus"]={}
for case in cases["conv"]:
    name=case["id"];a=d[name];st=a["explicit"]["state"]
    step=a["explicit"].get("suggestion")
    out["focus"][name]={"check":case["expect"],"status":st["status"],"goal":(st["goal"] or {}).get("text"),
                        "target":(step or {}).get("target"),"exercise":a.get("accepted",{}).get("exercise")}
out["flow"]={"offers":sum(bool(x["explicit"].get("suggestion")) for x in d.values()),
             "passive":sum(bool(x["passive"].get("suggestion")) for x in d.values()),
             "started":sum(bool(x.get("accepted",{}).get("exercise")) for x in d.values()),
             "stopped":sum(all(x.get(z,{}).get("status")=="stopped" and not x[z].get("exercise") for z in ["replay","declined","after_no"]) for x in d.values())}
print(json.dumps(out,ensure_ascii=False,indent=2))
