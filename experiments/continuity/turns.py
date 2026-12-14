"""Replay synthetic host callbacks and read a real, bound MCP stdio endpoint.

First use --prepare. Pass the same manifest to each run, with its own output
directory and --src. Each probe has an isolated local workspace, no account,
no model and no executor. Successful delivery never scores as action taken.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import tempfile

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
sys.path.insert(0,str(HERE.parent/"trace"))
from advance import Host
from turns_cases import samples


def save(path,data):
    with path.open("x",encoding="utf8") as f:
        json.dump(data,f,ensure_ascii=False,indent=2)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def version(src):
    base=src/"northstar_agent_memory"
    return {name:digest(base/name) for name in
            ("course.py","outline.py","course_notice.py","task_scope.py","session_check.py","sessions.py",
             "connectors/hooks.py","connectors/server.py") if (base/name).exists()}


def run(src,root,spec):
    host=Host(root,src,spec["host"],wire=True)
    for index,(question,answer) in enumerate(spec["turns"]):
        host.say(question,answer)
        if index==0:
            opening=host.tool("project_next")
    progress=host.tool("session_progress")
    signal=host.tool("project_next")
    again=host.tool("project_next")
    return dict(events=host.log,opening=opening,progress=progress,signal=signal,again=again)


def score(spec,observed):
    state=observed["progress"].get("state",{})
    route=state.get("course") or {}
    current=route.get("current")
    steps=route.get("steps",[])
    labels=[s["text"] for s in steps]
    correct=(route.get("owner")=="assistant" and len(labels)==len(spec["plan"]) and
             all(word.casefold() in label.casefold() for word,label in zip(spec["plan"],labels)))
    signal=observed["signal"]
    found=signal.get("course") or {}
    pos=found.get("next")
    next_step=found["steps"][pos]["text"] if pos is not None else None
    back=(found.get("return_to") or {}).get("text","")
    wanted=spec.get("next_step")
    expected=bool(wanted)
    delivered=signal.get("status")=="available"
    quiet=signal.get("status")=="quiet"
    if expected:
        valid=(delivered and wanted.casefold() in (next_step or "").casefold()
               and signal.get("use")=="evidence_only"
               and signal.get("latest",{}).get("answer",{}).get("text")==spec["turns"][-1][1]
               and (not spec.get("back") or spec["back"].casefold() in back.casefold()))
    else:
        valid=quiet and route.get("next") is None
    once=observed["again"].get("status")=="quiet"
    start=observed["opening"].get("status")=="quiet"
    return dict(key=spec["key"],host=spec["host"],owner=route.get("owner"),steps=labels,
                focus=labels[current] if current is not None else None,
                status=route.get("status"),plan=correct,expected=wanted,delivered=delivered,
                actual=next_step,return_to=back,early_quiet=start,duplicate_quiet=once,
                signal_ok=valid,beyond_scope=(delivered and not expected),passed=valid and correct and once and start)


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("manifest",type=Path)
    cli.add_argument("--prepare",action="store_true")
    cli.add_argument("--out",type=Path)
    cli.add_argument("--src",type=Path,default=HERE.parents[1]/"src")
    args=cli.parse_args()
    if args.prepare:
        save(args.manifest,samples())
        print(digest(args.manifest))
        return
    if not args.out:
        cli.error("--out is required for a replay")
    specs=json.loads(args.manifest.read_bytes())
    args.out.mkdir(parents=True,exist_ok=False)
    src=args.src.resolve()
    before=version(src)
    save(args.out/"begin.json",{"manifest":digest(args.manifest),"versions":before})
    scores=[]
    for i,case in enumerate(specs,1):
        # The ordinary vault requires a fresh profile outside every Git root.
        with tempfile.TemporaryDirectory(prefix="ns-synthetic-turn-") as tmp:
            data=run(src,Path(tmp).resolve(),case)
        save(args.out/f"case-{i:02}.json",data)
        scores.append(score(case,data))
        print(case["key"],scores[-1]["status"],scores[-1]["actual"],scores[-1]["passed"],flush=True)
    after=version(src)
    stats={k:sum(bool(r[k]) for r in scores) for k in (
        "passed","plan","signal_ok","beyond_scope","delivered","early_quiet","duplicate_quiet")}
    save(args.out/"results.json",dict(total=len(scores),counts=stats,rows=scores,versions=after,stable=after==before))
    print(stats,after==before,flush=True)


if __name__=="__main__":
    main()
