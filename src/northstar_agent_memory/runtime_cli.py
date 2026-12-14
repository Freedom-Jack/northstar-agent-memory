"""The local user's control plane. MCP readers cannot grant themselves access."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sqlite3
import sys
import uuid

from . import operations as ops, policy, product
from .paths import data_root, migrate_xdg, state_root


def add_parser(top):
    desk = top.add_parser("desk", help="personal workspace, knowledge, focus, permissions and recovery")
    cmds = desk.add_subparsers(dest="desk_command",required=True)
    def command(name,help):
        p = cmds.add_parser(name,help=help)
        p.set_defaults(func=run)
        return p
    def scoped(name,help):
        p = command(name,help)
        p.add_argument("--project",required=True,help="registered project ID or directory")
        p.add_argument("--session",default="default")
        return p
    p = command("init","register a personal project on this machine")
    p.add_argument("folder",type=Path)
    p.add_argument("--model",choices=["local","openai","anthropic"],default=None,help="authorize the selected existing plan for this project's text")
    p.add_argument("--daily-calls",type=int,help="maximum maintenance and focus model attempts per UTC day")
    command("worker","run maintenance in the foreground for a process supervisor")
    for name,help in [("status","projects, worker and counters"),("start","start background maintenance"),("stop","stop the background worker"),
                      ("rebuild","rebuild the notebook indexes and check database integrity"),("legacy","list unbound legacy sources")]:
        command(name,help)
    command("migrate-xdg","link an existing Linux profile at its per-user XDG data location")
    for name in ("backup","verify"):
        command(name,name+" a private snapshot").add_argument("folder",type=Path)
    p = command("restore","restore into a new private data folder")
    p.add_argument("backup",type=Path)
    p.add_argument("destination",type=Path)
    command("erase","erase the stopped local profile").add_argument("--confirm",required=True)
    scoped("bind-source","attach one reviewed legacy source to a project").add_argument("source_id")
    p = scoped("forget-source","erase this source from the local notebook and suppress re-import")
    p.add_argument("source_id")
    p.add_argument("--confirm",required=True,help="repeat the source ID to confirm deletion")
    scoped("remember","capture an explicitly supplied user turn").add_argument("text")
    p = scoped("read","ask for task evidence, a map, a source or a handoff")
    p.add_argument("name",choices=["recall","compare","overview","source","handoff","candidates","relations","focus"])
    p.add_argument("--args",default="{}",help="JSON object with tool arguments")
    p = scoped("ask","ask the local notebook for cited passages")
    p.add_argument("question")
    scoped("compare","compare experiences relevant to a new question").add_argument("question")
    scoped("reasoning","allow on-demand semantic review of this project's selected text via an existing plan").add_argument(
        "plan", choices=["off","openai"])
    p = scoped("next","review gaps in an explicitly selected conversation")
    p.add_argument("source_id")
    p.add_argument("--practice", action="store_true", help="explicitly request a practice proposal if appropriate")
    p = scoped("respond","answer a specific pending suggestion within that conversation")
    p.add_argument("source_id")
    p.add_argument("offer_id")
    p.add_argument("reply")
    scoped("cancel-next","invalidate this reader's pending conversation offers")
    scoped("map","open the interactive local knowledge reader").add_argument("--no-browser",action="store_true")
    scoped("read-status","list the local reader's exclusions and conversation controls")
    p = scoped("read-control","change a specific exclusion from a fresh local status")
    p.add_argument("action",choices=["session","turn","resume"])
    p.add_argument("--target",required=True,help="target from read-status, or * for the whole binding")
    p.add_argument("--revision",required=True)
    p.add_argument("--checkpoint",help="required for a registered conversation")
    scoped("launcher","install or remove this project's personal desktop launcher").add_argument("--remove",action="store_true")
    scoped("maintain","drain one bounded maintenance batch")
    p = scoped("control","change a project control or mute a particular session")
    p.add_argument("control",choices=["read","capture","update"])
    p.add_argument("value",choices=["on","off"])
    p.add_argument("--session-only",action="store_true")
    p = scoped("sources","restrict readable sources to named IDs or restore full project access")
    p.add_argument("--reader",help="limit a bound reader's access; omit to change the project-wide maintenance and read policy")
    m = p.add_mutually_exclusive_group()
    m.add_argument("--allow",nargs="*")
    m.add_argument("--all",action="store_true")
    p = scoped("grant","grant or revoke explicit cross-project pull")
    p.add_argument("other")
    p.add_argument("value",choices=["on","off"])
    p = scoped("correct","correct or undo an item by ID")
    p.add_argument("item_id")
    p.add_argument("action",choices=["replace","retract","undo","adopt","retopic"])
    p.add_argument("text",nargs="?",default="")
    p.add_argument("--reason",default="")
    p.add_argument("--version",type=int)
    p = scoped("relation","accept or dismiss a proposed work relation")
    p.add_argument("relation_id")
    p.add_argument("value",choices=["accept","dismiss"])
    p = scoped("accept-focus","accept a specific suggestion and optionally start a fresh Codex turn")
    p.add_argument("notice_id")
    p.add_argument("--restart-codex",action="store_true",help="authorize a new Codex session to read the project handoff")
    p.add_argument("--request",help="the user's new request for the fresh session")


def resolve(root,value):
    options = policy.projects(root)
    for p in options:
        if p["id"] == value:
            return value
    path = Path(value).expanduser()
    if path.is_dir():
        from .capture.scope import project_id
        found = project_id(path,data_root=root)
        if found in {p["id"] for p in options}:
            return found
    raise ValueError("unregistered project; run northstar desk init FOLDER")


def remember(root, project, text, session, *, title=None):
    from .core.history import SQLiteHistoryStore
    from .core.ids import utc_now
    from .transcript import Source, Message
    from .capture.secrets import scrub
    if not policy.enabled(root,project,"capture"):
        return {"status":"capture_off"}
    stamp = utc_now()
    sid = "note:"+uuid.uuid4().hex
    clean,_ = scrub(text)
    from . import history_use
    msg = Message(sid+":1",sid,0,"user",clean,occurred_at=stamp,meta=history_use.metadata(clean,session))
    with SQLiteHistoryStore(root) as history:
        history.add_source_from_transcript(Source(sid,app="northstar-desk",title=scrub(title)[0] if title else None,
                                                  started_at=stamp,messages=[msg]),scope=project)
    history_use.register(root,project,session,sid,msg.id,msg.meta)
    return {"source_id":sid,"maintenance":product.notify_capture(root,project)}


def decide(root,project,session,rid,confirm):
    from .maintenance import decide_relation
    if not policy.enabled(root,project,"update") or rid not in {r["id"] for r in product.tool_call(root,project,"candidates",{},session=session).get("relations",[])}:
        raise PermissionError("candidate outside the editable scope")
    return decide_relation(root,scope=project,relation_id=rid,confirm=confirm)


def dispatch(a,root):
    cmd = a.desk_command
    if cmd == "worker":
        ops.worker(root,resume=True)
        return {"running":ops.running(root)}
    if cmd == "migrate-xdg":
        return migrate_xdg()
    if cmd == "init":
        if a.daily_calls is not None and not 0 <= a.daily_calls <= 10000:
            raise ValueError("daily calls must be between 0 and 10000")
        project = policy.register(root,a.folder)
        with policy.settings(root) as db:
            if a.model:
                db.execute("INSERT OR REPLACE INTO preferences VALUES(?, 'model', ?)",(project,a.model))
            if a.daily_calls is not None:
                db.execute("INSERT OR REPLACE INTO preferences VALUES(?, 'daily_calls', ?)",(project,str(a.daily_calls)))
        return {"project":project,"path":str(a.folder.resolve()),"model":policy.preference(root,project,"model","local"),
                "daily_calls":int(policy.preference(root,project,"daily_calls","24"))}
    if cmd == "status":
        status = state_root(root)/"worker.status.json"
        with policy.settings(root) as db:
            counts = [dict(r) for r in db.execute("SELECT * FROM signal")]
            usage = [dict(r) for r in db.execute("SELECT * FROM plan_usage ORDER BY day DESC LIMIT 100")] if db.execute(
                "SELECT 1 FROM sqlite_master WHERE name='plan_usage'").fetchone() else []
            projects = [dict(r) for r in db.execute("""SELECT p.*,
                coalesce(m.value,'local') model,cast(coalesce(b.value,'24') AS integer) daily_calls
                FROM project p LEFT JOIN preferences m ON m.project=p.id AND m.key='model'
                LEFT JOIN preferences b ON b.project=p.id AND b.key='daily_calls' ORDER BY p.name,p.id""")]
        return {"root":str(root),"state_root":str(state_root(root)),"running":ops.running(root),"projects":projects,"signals":counts,
                "model_usage":usage,
                "last_worker":json.loads(status.read_text(encoding="utf-8")) if status.is_file() else None}
    if cmd in {"start","stop","rebuild"}:
        return getattr(ops,cmd)(root)
    if cmd == "backup":
        return ops.backup(root,a.folder)
    if cmd == "restore":
        return ops.restore(a.backup,a.destination,current=root)
    if cmd == "verify":
        return {"verified_files":len(ops.verify(a.folder)["sha256"])}
    if cmd == "legacy":
        return {"sources":ops.legacy_sources(root)}
    if cmd == "erase":
        return ops.forget(root,a.confirm)
    project = resolve(root,a.project)
    if cmd in ("read-status","read-control"):
        from . import read_access
        if cmd=="read-status":
            return read_access.status(root,project,a.session,local=True)
        return read_access.control(root,project,a.session,target=a.target,action=a.action,
                                   expected_revision=a.revision,checkpoint=a.checkpoint)
    if cmd == "bind-source":
        return ops.claim_legacy(root,project,a.source_id)
    if cmd == "forget-source":
        if a.confirm!=a.source_id:
            raise ValueError("repeat the exact source ID to confirm")
        from .forgetting import forget_source
        return forget_source(root,project,a.source_id)
    if cmd == "control":
        policy.set_control(root,project,a.control,a.value=="on",session=a.session if a.session_only else None)
        if a.control=="update" and a.value=="on" and (root/"history.db").is_file():
            ops.start(root)
            (root/"worker.wake").touch()
    elif cmd == "grant":
        policy.grant(root,project,resolve(root,a.other),a.value=="on")
    elif cmd == "sources":
        if not a.all and a.allow is None:
            effective=policy.allowed_sources(root,project,a.reader)
            return {"project":project,"reader":a.reader,"all_sources":effective is None,"allowed":effective}
        policy.select_sources(root,project,None if a.all else a.allow,reader=a.reader)
    elif cmd == "remember":
        return remember(root,project,a.text,a.session)
    elif cmd == "maintain":
        return product.after_capture(root,project)
    elif cmd == "compare":
        return product.tool_call(root,project,"compare",{"query":a.question},session=a.session)
    elif cmd == "reasoning":
        from . import reasoning
        return reasoning.configure(root,project,a.plan)
    elif cmd == "cancel-next":
        with policy.settings(root) as db:
            count = db.execute("DELETE FROM direction_offer WHERE project=? AND reader=?",(project,a.session)).rowcount
        return {"cancelled":count}
    elif cmd in {"next","respond"}:
        from . import sessions
        if cmd == "next":
            return sessions.review(root,project,a.session,a.source_id,requested=True,practice=a.practice)
        return sessions.respond(root,project,a.session,a.source_id,a.offer_id,a.reply)
    elif cmd == "ask":
        return product.tool_call(root,project,"recall",{"query":a.question,"mode":"resume" if product.intent(a.question)=="resume" else "pull"},session=a.session)
    elif cmd == "read":
        return product.tool_call(root,project,a.name,json.loads(a.args),session=a.session)
    elif cmd == "correct":
        return product.tool_call(root,project,"correct",{"item_id":a.item_id,"action":a.action,"text":a.text,"reason":a.reason,"expected_version":a.version},session=a.session)
    elif cmd == "relation":
        return decide(root,project,a.session,a.relation_id,a.value=="accept")
    elif cmd == "accept-focus":
        if bool(a.request and a.request.strip()) != a.restart_codex:
            raise ValueError("supply both --restart-codex and a nonempty --request to start a new session")
        if a.restart_codex and product.no_memory(a.request):
            raise ValueError("this request disables the memory needed for a handoff")
        handoff = product.accept_focus(root,project,a.session,a.notice_id)
        if not a.restart_codex:
            return handoff
        from .connectors.codex_run import run_turn
        workspace = next(Path(p["path"]) for p in policy.projects(root) if p["id"] == project)
        # Keep stdout machine-readable and show the new answer before its own focus check starts.
        outcome = run_turn(root,project,workspace,a.session,a.request,accepted_notice=a.notice_id,
                           on_answer=lambda answer: print(answer,file=sys.stderr,flush=True))
        return {"status":"restarted","notice_id":a.notice_id,**outcome}
    elif cmd == "launcher":
        from .launcher import install
        return install(root,project,a.session,remove=a.remove)
    elif cmd == "map":
        from .reader_ui import serve
        serve(root,project,a.session,open_browser=not a.no_browser)
    return {"status":"ok"}


def run(args):
    try:
        result = dispatch(args,data_root())
        print(json.dumps(result,ensure_ascii=True,indent=2))
        return 0
    except (OSError, ValueError, KeyError, RuntimeError, sqlite3.Error) as err:
        print(f"Northstar: {err}",file=sys.stderr)
        return 1


def desk_main(argv):
    parser = argparse.ArgumentParser(prog="northstar")
    add_parser(parser.add_subparsers(required=True))
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    if len(sys.argv)==3 and sys.argv[1]=="worker":
        ops.worker(Path(sys.argv[2]))
    else:
        sys.exit(desk_main(sys.argv[1:]))
