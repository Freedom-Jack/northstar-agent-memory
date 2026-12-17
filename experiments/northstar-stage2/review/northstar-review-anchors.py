"""Development-only sensitivity check using fixed phase-one tags, no model call.
Run with the same directory as northstar-review-probe.py, from the repo root.
Compare the first 2 candidates for opposite directions and under more distractors."""
import sys, json, runpy
from pathlib import Path
core=runpy.run_path(str(Path(__file__).with_name("northstar-review-probe.py")))
read, links, exp=core["read"],core["links"],core["exp"]
tags=links.tags_from(exp/"first")
cards=read("baseline/links.json")["cards"]
incoming=read("incoming.json")
for q,t,b in incoming: cards[q]={"topic":t,"text":b}
gold={q:target for q,_,target,_,_ in read("links.gold.json")}
methods={"raw":(False,None),"history":(False,{k:v if k.startswith("s") else dict(idea="",keys="") for k,v in tags.items()}),
         "both":(False,tags),"both_grouped":(True,tags)}
def find(seed,name):
    grp,keys=methods[name]
    c=cards[seed]
    query=(seed,c["topic"],c["text"])
    if name=="history": keys={**tags,seed:dict(idea="",keys="")}
    return links.retrieve(query,{k:v for k,v in cards.items() if k!=seed},grp,keys)
out={}
for name in methods:
    pos=[q for q in gold if gold[q]]
    allrows={q:find(q,name) for q in gold}
    ok=[q for q in pos if set(allrows[q]).intersection(gold[q])]
    forward,back=[],[]
    for label,(a,b),question in core["pairs"][1:]:
        if a in allrows[b]: forward.append(label)
        if b in find(a,name): back.append(label)
    out[name]={"hits_of_14":len(ok),"miss":[q for q in pos if q not in ok],
               "q_to_s_of_6":forward,"s_to_q_of_6":back,
               "q01_to_s01":allrows["q01"],"s01_to_q01":find("s01",name),
               "per_pair":[[a,b,find(a,name),find(b,name)] for _,(a,b),q in core["pairs"][1:]]}

# Post-hoc idea after seeing the preceding two diagnostics. No scoring labels are used in choose().
# Keep two slots. Choose the best raw passage for the new question, then seek one precedent
# based on the passage alone. No new model, human in the loop or extra query tags.
def choose(ask,mode):
    raw=links.retrieve(["later","",ask],cards)
    if mode=="raw" or not raw: return raw
    return raw[:1]+find(raw[0],mode)[:1]
followup={}
for mode in ["raw","history","both","both_grouped"]:
    picks={q:choose(ask,mode) for q,g,ask in core["pairs"]}
    hits={q:len(set(g)&set(picks[q])) for q,g,ask in core["pairs"]}
    followup[mode]={"both":sum(v==2 for q,v in hits.items() if q!="p0"),
                    "any":sum(v>0 for q,v in hits.items() if q!="p0"),
                    "picks":picks,"hits":hits}
out["post_hoc_two_pass"]=followup

print(json.dumps(out,ensure_ascii=False,indent=2))
