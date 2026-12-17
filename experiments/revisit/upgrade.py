"""Offline upgrade probe. Writes to a new output directory and an isolated Windows temp tree."""
from pathlib import Path
from argparse import Namespace
import sys,os,json,hashlib,runpy,subprocess,tempfile,time

here=Path(__file__).resolve().parent
repo=here.parents[1]
if len(sys.argv)==3:
    os.environ["REVISIT_3B"]=str(Path(sys.argv[1]).resolve(strict=True))
    os.environ["REVISIT_OUTPUT"]=str(Path(sys.argv[2]).resolve())
elif len(sys.argv)!=4:
    raise SystemExit("Usage: upgrade.py PATH_TO_3B_SRC NEW_OUTPUT_DIRECTORY")
old=Path(os.environ["REVISIT_3B"])
sys.path.insert(0,str(repo/"experiments/revisit"))
import sample

def runtime(package):
    tree=package/"northstar_agent_memory"
    h=hashlib.sha256()
    for p in sorted(x for x in tree.rglob("*") if x.suffix in {".py",".sql",".js",".html",".css"}):
        h.update(p.relative_to(tree).as_posix().encode()+b"\0")
        h.update(hashlib.sha256(p.read_bytes().replace(b"\r\n",b"\n")).digest())
    return h.hexdigest()

def test_folder():
    # Select the same scratch parent even when probing the unmodified historical runtime.
    policy = runpy.run_path(str(repo/"src/northstar_agent_memory/paths.py"))
    folder = policy["windows_test_parent"]()
    folder.mkdir(parents=True, exist_ok=True)
    return folder

def independent():
    out=Path(os.environ["REVISIT_OUTPUT"])
    out.mkdir(parents=True,exist_ok=False)
    print(out.name,flush=True)
    import shutil
    shutil.copytree(repo/"src",out/"src",ignore=shutil.ignore_patterns("__pycache__","*.pyc"))
    assert runtime(repo/"src")==runtime(out/"src"),"source changed during snapshot"
    print("reconcile selection", "reconcile_selection" in (out/"src/northstar_agent_memory/policy.py").read_text(encoding="utf8"))
    with tempfile.TemporaryDirectory(prefix="nstar-01-audit-",dir=test_folder()) as temp:
        area=Path(temp).resolve()
        for cmd in ("create","upgrade","reopen","rollback","earlier-probes","migrated-probes","fresh-probes"):
            start=time.monotonic()
            subprocess.run([sys.executable,"-I","-X","utf8","-B",str(Path(__file__).resolve()),cmd,
                            str(out),str(area)],check=True,cwd=here,timeout=300)
            print(cmd,round(time.monotonic()-start,1),flush=True)
    print("disposed",not area.exists(),flush=True)

if len(sys.argv)==3:
    independent()
    raise SystemExit()

phase,out,area=sys.argv[1],Path(sys.argv[2]).resolve(),Path(sys.argv[3]).resolve()
assert out==Path(os.environ["REVISIT_OUTPUT"]) and area.parent==test_folder().resolve() and area.name.startswith("nstar-01-audit-")
package=old if phase in ("create","rollback","earlier-probes") else out/"src"
start=runtime(package)
if package==old:
    assert start=="bdedcd845d19da8d205f163c30a92257fc0dfbacbd82a38b5b9e4ea075dd03d4"
for key in tuple(os.environ):
    if key.startswith(("NORTHSTAR_","OPENAI_","ANTHROPIC_","CODEX_","CLAUDE_")):
        del os.environ[key]
os.environ.update(NORTHSTAR_HOME=str(area/"home"),NORTHSTAR_COMPARE="1",NORTHSTAR_DISCOVERY="1",
                  NORTHSTAR_NO_KEYCHAIN="1")
sys.path.insert(0,str(package))
import northstar_agent_memory as ns
from northstar_agent_memory import paths,policy,product,operations,comparison
from northstar_agent_memory.runtime_cli import dispatch
from northstar_agent_memory.core import vault
from northstar_agent_memory.forgetting import forget_source
assert Path(ns.__file__).resolve().is_relative_to(package)
live=paths.data_root()
assert live == area/"home"/"data" and live.resolve().is_relative_to(area)
if phase != "create":
    vault.verify(live)
root=live
q="我之前决定怎么给修伞摊的伞做标记？天文台开放夜周末机动票现在怎么办？"
def tool(name,reader="new",**kw):
    return product.tool_call(root,project,name,kw,session=reader)
def state():
    return tool("handoff").get("state",{}).get("decision",[])
def choices():
    return [r["text"] for r in state()]
def maintenance():
    return dispatch(Namespace(desk_command="maintain",project=project,session="maintenance"),root)
def record(label,obj):
    with (out/(phase+".jsonl")).open("a",encoding="utf8") as file:
        file.write(json.dumps({label:obj},ensure_ascii=False)+"\n")
    if not label.startswith("_"):print(label,obj,flush=True)
def probe(label,reader="new"):
    payload={m:tool("recall",reader,query=q,mode=m) for m in ("pull","push","resume")}
    payload.update(handoff=tool("handoff",reader),compare=tool("compare",reader,query=q),
                   pool=comparison.evidence_pool(root,project,{},reader))
    record("_"+label,payload)
    record(label,{"current":[r["text"] for r in payload["handoff"].get("state",{}).get("decision",[])],
           "stale":[k for k,v in payload.items() if any(w in str(v) for w in ("因为便宜","周末留出"))],
           "new":[k for k,v in payload.items() if "刻号铝牌" in str(v) or "排队的人直接进" in str(v)]})
    return payload

record("runtime",start)
if phase=="create":
    assert not live.exists()
    # The older runtime only allowed unencrypted fixtures in the OS Temp directory.
    # Exercise the encrypted profile path for both versions on the data drive.
    vault.enroll(live)
    project=sample.register(live,area/"work")
    captured=[sample.capture(live,project,area,s) for s in sample.stories()[:2]]
    record("_captured",captured)
    earlier=[r[0]["source_id"] for r in captured]
    later=[r[1]["source_id"] for r in captured]
    (area/"ids.json").write_text(json.dumps((project,earlier,later)))
    record("3B",choices())
    operations.backup(live,area/"pre")
    record("pre_backup_files",len(operations.verify(area/"pre")["sha256"]))
    for dest in ("rollback","filtered","partial","purge","pause","split"):
        record("before_"+dest,operations.restore(area/"pre",area/dest,current=live)["quarantined"])
else:
    project,earlier,later=json.loads((area/"ids.json").read_text())
if phase=="upgrade":
    record("before_status",tool("handoff").get("status"))
    record("before_maintenance",choices())
    record("maintain",maintenance())
    record("repeat",maintenance())
    probe("after")
    record("_current",state())
    record("rebuild",operations.rebuild(live))
    record("rebuilt",choices())
    operations.backup(live,area/"post")
    record("post_backup_files",len(operations.verify(area/"post")["sha256"]))
    record("post_restore_quarantined",operations.restore(area/"post",area/"post-restore",current=live)["quarantined"])
    record("restore_pre_over_changed_quarantined",operations.restore(area/"pre",area/"stale",current=live)["quarantined"])
    root=area/"stale"
    record("stale_read",tool("handoff"))
    root=live
    policy.select_sources(live,project,earlier,reader="guest")
    probe("guest_earlier","guest")
    policy.select_sources(live,project,later,reader="guest")
    view=probe("guest_later","guest")
    record("earlier_ids_leaked",any(s in str(view) for s in earlier))
    policy.select_sources(live,project,None,reader="guest")
    record("guest_reenabled",tool("handoff","guest")["state"].keys().__str__())
    policy.set_control(live,project,"read",False,session="guest")
    record("guest_read_off",tool("handoff","guest"))
    policy.set_control(live,project,"read",True,session="guest")
    policy.select_sources(live,project,earlier)
    record("revoked",choices())
    record("revoked_rebuild",operations.rebuild(live))
    record("revoked_maintenance",maintenance())
    record("revoked_after",choices())
    policy.select_sources(live,project,None)
    record("reauthorized",choices())
    root=area/"filtered"
    policy.select_sources(root,project,later)
    record("later_only_maintain",maintenance())
    record("later_only",choices())
    policy.select_sources(root,project,None)
    record("late_enable_earlier_immediate",choices())
    record("late_enable_earlier_maintain",maintenance())
    record("late_enable_earlier",choices())
    root=area/"partial"
    policy.select_sources(root,project,earlier)
    record("earlier_only_maintain",maintenance())
    record("earlier_only",choices())
    policy.select_sources(root,project,None)
    record("late_enable_later_immediate",choices())
    record("late_enable_later_maintain",maintenance())
    record("late_enable_later",choices())
    root=area/"pause"
    policy.select_sources(root,project,later)
    record("pause_initial",maintenance())
    policy.set_control(root,project,"update",False)
    policy.select_sources(root,project,None)
    record("pause_status",tool("handoff").get("status"))
    record("pause_pending",choices())
    record("pause_maintain",maintenance())
    policy.set_control(root,project,"update",True)
    record("pause_enabled",maintenance())
    record("pause_done",choices())
    root=area/"split"
    policy.select_sources(root,project,later)
    record("split_initial",maintenance())
    policy.select_sources(root,project,[earlier[0],*later])
    record("split_one",choices())
    policy.select_sources(root,project,[earlier[1],*later])
    record("split_two",choices())
    policy.select_sources(root,project,None)
    record("split_done",choices())
    root=area/"purge"
    record("purge_maintain",maintenance())
    for sid in later:
        record("forget_status",forget_source(root,project,sid)["status"])
    record("after_forget",maintenance())
    operations.rebuild(root)
    probe("after_forget_rebuilt")
    record("older_restore_quarantined",operations.restore(area/"post",area/"purged-restore",current=root)["quarantined"])
if phase=="reopen":
    for name in ("home/data","post-restore","filtered","partial","purge"):
        root=area/name
        record(name,choices())
    root=area/"purged-restore"
    record("purged_restore_read",tool("handoff"))
if phase=="rollback":
    root=area/"rollback"
    record("pre",choices())
    root=area/"post-restore"
    record("post",choices())
if phase.endswith("-probes"):
    skip=phase=="migrated-probes"
    cases=json.loads((repo/"experiments/revisit/development.json").read_bytes())
    cases=[r for r in cases if r["slug"] in {"quotation","speech","later-choice","puppet","cello"}]
    cases.append(dict(slug="combined",visits=[["我决定给修伞摊的伞挂手写纸签，因为便宜，丢了也好补。"],["实测三把伞的号码都洇掉了。修伞摊以后改挂刻号铝牌，手写纸签就不用了。"]]))
    for case in cases:
        key=case["slug"]
        workspace=area/("new-" if phase=="fresh-probes" else "old-")/key
        if not skip:
            workspace.parent.mkdir(exist_ok=True)
            project=sample.register(root,workspace)
            story=dict(slug=key,title="",medium="export",visits=case["visits"],
                       order=case.get("order",range(len(case["visits"]))))
            sample.capture(root,project,workspace,story)
            (workspace/"pid.txt").write_text(project)
        else:
            project=(workspace/"pid.txt").read_text()
            record(key+"-maintain",maintenance())
            operations.rebuild(root)
        record(key,choices())
        record("_"+key,tool("handoff"))
record("runtime_end",runtime(package))
