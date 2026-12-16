"""Native code-host callbacks. No transcript discovery and no continuation or blocking decisions."""

from pathlib import Path

from ..capture.origin import split_turn
from ..capture.scope import hidden_run, project_id
from ..capture.secrets import scrub
from ..core.history import SQLiteHistoryStore
from ..core import reader_handles
from ..core.ids import utc_now
from ..memory_intent import directive
from .. import history_use
from ..transcript import Message, Source
from .exports import identity

CODE_HOSTS = ("codex", "claude-code")


def _typed_request(parts):
    """Only the author's input can mute a reader or request context."""
    typed = parts.user_text
    for start, end in reversed(parts.paste_ranges):
        typed = typed[:start] + " " + typed[end:]
    return typed.strip()


def _append(root, project, host, native_session, turn, role, raw, pasted=False, host_thread=None, workspace=None, reader=None):
    sid = "hook-" + identity(project, host, native_session)
    mid = "msg-" + identity(sid, turn, role)
    text = scrub(raw)[0]
    with SQLiteHistoryStore(root) as store, store.batch():
        meta = ({"capture_id": native_session, "capture": "codex-exec-jsonl"} if host == "codex-exec"
                else {"native_id": native_session, "capture": "native-hook"})
        if role == "user" and workspace and (workspace/".git").exists() and store.get_source_info(sid) is None:
            from ..capture.work_events import observed_head
            meta["initial_head"] = observed_head(workspace)
        store.add_source(Source(sid, app=host, project=project, started_at=utc_now(), meta=meta), scope=project)
        previous = store.get_message(mid)
        if previous is None:
            ordinal = store.conn.execute("SELECT COALESCE(MAX(ordinal),-1)+1 FROM message WHERE source_id=?", (sid,)).fetchone()[0]
        else:
            ordinal = previous.message.ordinal
        origin = ("pasted" if pasted else "typed") if role == "user" else "assistant_output"
        msg = Message(mid, sid, ordinal, role, text, occurred_at=utc_now(), origin=origin,
                      agent=host, model_family=None if role == "user" else ("openai" if host.startswith("codex") else "anthropic"),
                      meta={**(history_use.metadata(text,reader) if origin=="typed" else {}),
                            "native_turn_id": turn, "timestamp_basis": "host-observed", "host_thread": host_thread})
        added = store.append_message(msg)
    if added and origin=='typed':
        history_use.register(root,project,reader,sid,mid,msg.meta)
    return sid


def callback(root: Path, project: str, workspace: Path, host: str, session: str, event: dict):
    if hidden_run() or host not in CODE_HOSTS or not isinstance(event, dict) or event.get("agent_id"):
        return {}
    cwd = event.get("cwd")
    if not isinstance(cwd, str) or not Path(cwd).is_absolute() or not Path(cwd).resolve().is_relative_to(workspace.resolve()):
        return {}
    here = Path(cwd).resolve()
    while here != workspace.resolve():
        if (here / ".git").exists() and project_id(here,data_root=root) != project:
            return {}
        here = here.parent
    from .. import read_access, sessions
    natural_session = event.get("session_id")
    turn = event.get("turn_id" if host == "codex" else "prompt_id")
    kind = event.get("hook_event_name")
    if kind not in ("UserPromptSubmit","Stop","Interrupt","SessionEnd") and not (
            host=="claude-code" and kind=="StopFailure"):
        return {}
    valid_session = isinstance(natural_session,str) and bool(natural_session.strip())
    valid_turn = isinstance(turn,str) and bool(turn.strip())
    source = "hook-"+identity(project,host,natural_session) if valid_session else None
    rule = None
    if kind=="UserPromptSubmit":
        raw = event.get("prompt")
        if not isinstance(raw,str) or not raw.strip():
            return {}
        parts = split_turn(raw)
        if not parts.user_text.strip():
            return {}
        if event.get("stop_hook_active") or event.get("synthetic"):
            return {}
        with reader_handles.operation(root,controls_only=True):
            route = history_use.decide(root,project,session,_typed_request(parts),source=source,
                                       explicit=valid_session and valid_turn and not parts.paste_ranges)
        rule = route["rule"]
        if rule=="resume" and directive(raw)!="resume":
            rule=None
        if not valid_session or not valid_turn:
            if rule in ("turn","session"):
                read_access.unknown(root,project,session,host,source)
            return {}
        if not read_access.begin(root,project,session,host,source,turn,rule,prompt=raw,route=route):
            return {}
    if not valid_session:
        return {}
    if kind=="SessionEnd":
        if read_access.end(root,project,session,source,turn if valid_turn else None):
            sessions.cancel(root,project,session,source)
        return {}
    if not valid_turn:
        return {}
    with read_access.conversation(project,session,source):
        if kind=="UserPromptSubmit":
            result = _message(root,project,workspace,host,session,event,natural_session,turn,kind)
            if rule=="resume":
                # The host event has no monotonic application-level sequence.
                # A delayed, previously unseen grant cannot be distinguished
                # from a fresh one, so request local confirmation instead.
                state=read_access.status(root,project,session)
                if not state["readable"]:
                    return {"systemMessage":"Northstar 仍未读取旧资料。请本人在本地知识地图的「读取权限」核对会话并恢复。"}
            return result
        if not read_access.completing(root,project,session,source,turn):
            return {}
        try:
            if kind in ("Interrupt","StopFailure"):
                # A provider failure is not an assistant answer or practice evidence.
                sessions.cancel(root,project,session,source)
                return {}
            return _message(root,project,workspace,host,session,event,natural_session,turn,kind)
        finally:
            read_access.finish(root,project,session,source,turn)


@reader_handles.control_operation
def _message(root, project, workspace, host, session, event, natural_session, turn, kind):
    from .. import policy, product, sessions
    role = "user" if kind == "UserPromptSubmit" else "assistant"
    raw = event.get("prompt" if role == "user" else "last_assistant_message")
    if not isinstance(raw, str) or not raw.strip():
        return {}
    pasted = False
    if role == "user":
        parts = split_turn(raw)
        # Marked external pastes cannot become a first-person claim or an authorization.
        raw = parts.user_text
        typed = _typed_request(parts)
        pasted = bool(parts.paste_ranges)
    read = product.enabled(root, project, "read", session=session)
    capture = product.enabled(root, project, "capture", session=session)
    token = policy.delivery_token(root,project,session) if read else None
    output = {}
    if role == "user" and read:
        sid = "hook-" + identity(project,host,natural_session)
        hint = None
        if sessions.enabled() and capture:
            with SQLiteHistoryStore(root) as store:
                if store.get_message("msg-" + identity(sid, turn, "user")) is not None:
                    return {}
                if not pasted and sessions.progress_enabled():
                    from .. import resumption
                    if resumption.requested(typed) and not store.get_source_info(sid):
                        hint=resumption.prompt_hint(root,project,session,sid)
            exercise = sessions.native_reply(root,project,session,sid,typed if not pasted else "")
            if exercise:
                output = {"systemMessage":exercise}
        else:
            sessions.cancel(root,project,session,sid)
        # Select context before capturing this prompt so it cannot be its own recall result.
        if not hint:
            result = product.tool_call(root, project, "recall", {"query": typed, "mode": "push"},
                                       session=session,thread_source=sid)
            if result.get("items"):
                hint = "Project evidence is available in Northstar recall (mode push, current request)."
        if hint:
            # Hosts elevate hook output to additional instructions. The source words travel
            # through the MCP tool result, leaving this privileged envelope entirely constant.
            output["hookSpecificOutput"] = {"hookEventName": kind, "additionalContext": hint}
    if capture and raw.strip():
        sid = _append(root, project, host, natural_session, turn, role, raw, pasted=pasted,workspace=workspace,reader=session)
        if role == "assistant" and (workspace/".git").exists():
            from ..capture.work_events import record_commits
            with SQLiteHistoryStore(root) as history:
                info = history.get_source_info(sid)
                record_commits(history, sid, workspace, session_started_at=info["started_at"], session_ended_at=utc_now(),
                               initial_head=info["meta"].get("initial_head"),config={"capture":{"personal_paths":[str(workspace)]}},
                               data_root=root)
        product.notify_capture(root, project)
        selected_sources = policy.allowed_sources(root, project, session) if role == "assistant" and read else []
        if role == "assistant" and read and (selected_sources is None or sid in selected_sources):
            with SQLiteHistoryStore(root) as store:
                prior = store.get_message("msg-" + identity(sid, turn, "user"))
            if prior is not None:
                if sessions.enabled():
                    from ..direction import requested
                    check = sessions.progress_enabled()
                    if prior.message.origin!="typed" or not check and not requested(prior.message.text):
                        return output
                    # An out-of-order Stop must not make a new offer for an older request.
                    with SQLiteHistoryStore(root) as store:
                        latest = store.conn.execute("""SELECT id FROM message WHERE source_id=?
                            AND tenant_id='local' ORDER BY ordinal DESC LIMIT 2""",(sid,))
                        if [r[0] for r in latest] != ["msg-"+identity(sid,turn,who) for who in ("assistant","user")]:
                            return output
                    if check and not event.get("stop_hook_active") and not event.get("synthetic"):
                        from .. import course_notice
                        course_notice.mark(root,project,session,sid,turn)
                    try:
                        result = (sessions.native_check(root,project,session,sid,prior.message.text)
                                  if check else sessions.review(root,project,session,sid,deduplicate=True))
                    except PermissionError:
                        return output
                else:
                    result = product.tool_call(root, project, "focus", {"request": prior.message.text, "answer": raw},
                                               session=session,thread_source=sid)
                suggestion = result.get("suggestion")
                if suggestion:
                    if "id" in suggestion:
                        output = {"systemMessage": str(suggestion["reason"]) + " — " + str(suggestion["action"])
                                  + " (Northstar notice " + suggestion["id"] + ")"}
                    else:
                        output = {"systemMessage": suggestion["reason"]+suggestion["action"]}
    if output:
        with reader_handles.fresh():
            if not product.enabled(root,project,"read",session) or policy.delivery_token(root,project,session)!=token:
                return {}
    return output
