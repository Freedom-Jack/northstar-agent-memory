"""One synthetic longitudinal retrieval probe. See chronology10.md for the fixed rubric."""
from pathlib import Path
import json
import os
import sys
import tempfile

HERE=Path(__file__).resolve().parent
SRC=HERE.parents[1]/"src"
QUESTION="霜桥义卖的编号牌当时为什么这样选，现场出了什么问题，现在用什么？"
SUGGEST="我建议霜桥义卖的编号牌用纸签。"
WHY="现场缺一张时可以当场手写补做。"
YES="好，就按你说的，霜桥义卖编号牌用纸签。"
ISSUE="霜桥义卖那天遇雨，三件捐赠品上的字糊成一片。"
NOW="我决定把霜桥义卖的编号牌改为刻号木牌。"
VISITS=[
    dict(title="春季筹备",date="2026-03-02",turns=[
        "我的目标是让霜桥义卖的志愿者交班时能认对每件捐赠品。",
        dict(role="assistant",text=SUGGEST+WHY+"我建议霜桥义卖的海报底色用浅蓝色。"),YES]),
    dict(title="春季展览",date="2026-03-19",turns=[
        "我决定霜桥展览的编号牌用布条。","霜桥展览现场换班顺利，编号牌没有出现问题。"]),
    dict(title="雨后换牌",date="2026-04-13",turns=[
        ISSUE,"我撤回霜桥义卖编号牌用纸签的决定。",NOW]),
]
REQUIRED={
    "proposal":(0,"assistant",SUGGEST.rstrip("。")),
    "reason":(0,"assistant",WHY.rstrip("。")),
    "adoption":(0,"user",YES.rstrip("。")),
    "observed":(2,"user","三件捐赠品上的字糊成一片"),
    "current":(2,"user","编号牌改为刻号木牌"),
}


def overlap():
    def grams(words):
        return set(zip(words,words[1:]))
    query=grams(QUESTION)
    scored=[]
    for n,visit in enumerate(VISITS):
        for i,line in enumerate(visit["turns"]):
            item=dict(role="user",text=line) if isinstance(line,str) else line
            score=len(query & grams(item["text"]))
            if score:
                scored.append((score,n,i,item["role"],item["text"]))
    return [(n,who,text) for _,n,_,who,text in sorted(scored,reverse=True)[:6]]


def score(rows):
    hits=[k for k,(source,speaker,phrase) in REQUIRED.items()
          if any(n==source and who==speaker and phrase in text for n,who,text in rows)]
    return dict(count=len(rows),hits=hits,distractors=sum(n==1 for n,_,_ in rows))


def measure(area):
    sys.path.insert(0,str(HERE.parent/"threads"))
    import feed
    root=feed.setup(area,SRC)
    from northstar_agent_memory import policy,product
    from northstar_agent_memory.core import db,vault
    if root.resolve()!=area/"home"/"data" or not vault.enrolled(root):
        raise RuntimeError("fresh synthetic vault required")
    os.environ[db.TEST_MARKER]="1"
    if not db._is_test_run(root):
        raise RuntimeError("unrecognized synthetic root")
    pid=feed.sample.register(root,area/"work")
    sources=[r["source_id"] for r in feed.add(root,pid,area,VISITS)]
    query=("recall",dict(query=QUESTION,mode="pull"))
    replies=feed.call(SRC,root,pid,dict(recall=query,handoff=("handoff",{})))
    # The host schema has no limit argument. Score only the first six
    # direct entries, keeping the entire reply for the revocation check.
    items=replies["recall"]["items"][:6]
    direct=[(sources.index(r["source_id"]),r["speaker"],r["text"]) for r in items]
    extra=[]
    for row in items:
        ref=row.get("change_evidence")
        if row.get("attribution")=="adopted_assistant" and ref:
            source=product.tool_call(root,pid,"source",dict(source_id=ref["source_id"],
                                     message_id=ref["message_id"]),session="fresh")
            for m in source.get("messages",[]):
                if m["id"]==ref["message_id"]:
                    extra.append((sources.index(ref["source_id"]),m["speaker"],m["text"]))
    state=replies["handoff"]["state"]
    commitments=[r for kind in ("decision","conclusion") for r in state.get(kind,[])]
    policy.select_sources(root,pid,sources[1:],reader="fresh")
    restricted=feed.call(SRC,root,pid,dict(recall=query))["recall"]
    text=json.dumps(restricted,ensure_ascii=False)
    return dict(prompt=score([(-1,"user",QUESTION)]),overlap=score(overlap()),direct=score(direct),
                with_confirmation=score(direct+extra),
                cards=[dict(source=n,speaker=who,kind=r.get("kind"),status=r.get("status"),
                            attribution=r.get("attribution")) for (n,who,_),r in zip(direct,items,strict=True)],
                handoff_has_old=any("编号牌用纸签" in r["text"] for r in commitments),
                handoff_has_new=any("编号牌改为刻号木牌" in r["text"] for r in commitments),
                restricted_has_prior=any(term in text for term in (sources[0],WHY.rstrip("。"),"就按你说的")),
                restricted_has_new="编号牌改为刻号木牌" in text)


def main(probe=measure):
    if sys.platform!="win32":
        raise SystemExit("This development probe uses the managed Windows synthetic wrapper.")
    sys.path.insert(0,str(SRC))
    from northstar_agent_memory import paths
    parent=paths.windows_test_parent()
    base=Path(tempfile.gettempdir()).resolve()
    if base.parent!=parent or not base.name.startswith("probe-") or os.environ.get("NORTHSTAR_HOME")!=str(base/"home"):
        raise SystemExit("Use experiments/windows_synthetic.py")
    with tempfile.TemporaryDirectory(dir=base,prefix="choice-") as directory:
        area=Path(directory).resolve()
        if area.parent!=base:
            raise RuntimeError("unexpected probe storage")
        print(json.dumps(probe(area),ensure_ascii=True,indent=2))


if __name__=="__main__":
    main()
