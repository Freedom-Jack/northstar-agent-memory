"""Native code-host callbacks. No transcript discovery and no continuation or blocking decisions."""

from pathlib import Path
import re

from ..capture.origin import split_turn
from ..capture.scope import hidden_run, project_id
from ..capture.secrets import scrub
from ..core.history import SQLiteHistoryStore
from ..core.ids import utc_now
from ..transcript import Message, Source
from .exports import identity

CODE_HOSTS = ("codex", "claude-code")
CHAT_WIDE = re.compile(r"(?:this|entire|whole|rest of (?:the|this))\s+(?:chat|conversation|session)|(?:整个|本次|这次|此次|这个|这段)(?:会话|聊天|对话)", re.I)


def _append(root, project, host, native_session, turn, role, raw, pasted=False, host_thread=None, workspace=None):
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
                      meta={"native_turn_id": turn, "timestamp_basis": "host-observed", "host_thread": host_thread})
        store.append_message(msg)
    return sid


def callback(root: Path, project: str, workspace: Path, host: str, session: str, event: dict):
    from .. import policy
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
    natural_session = event.get("session_id")
    turn = event.get("turn_id" if host == "codex" else "prompt_id")
    if not isinstance(natural_session, str) or not natural_session:
        return {}
    kind = event.get("hook_event_name")
    if kind == "SessionEnd":
        policy.finish_host_turn(root, project, session, natural_session)
        return {}
    if not isinstance(turn, str) or not turn:
        return {}
    if kind == "Interrupt":
        policy.finish_host_turn(root, project, session, natural_session, turn)
        return {}
    if kind not in ("UserPromptSubmit", "Stop"):
        return {}
    try:
        return _message(root, project, workspace, host, session, event, natural_session, turn, kind)
    finally:
        if kind == "Stop":
            policy.finish_host_turn(root, project, session, natural_session, turn)


def _message(root, project, workspace, host, session, event, natural_session, turn, kind):
    from .. import policy, product
    role = "user" if kind == "UserPromptSubmit" else "assistant"
    raw = event.get("prompt" if role == "user" else "last_assistant_message")
    if not isinstance(raw, str) or not raw.strip():
        return {}
    pasted = False
    if role == "user":
        parts = split_turn(raw)
        # Marked external pastes cannot become a first-person claim or an authorization.
        raw = parts.user_text
        typed = raw
        for start, end in reversed(parts.paste_ranges):
            typed = typed[:start] + typed[end:]
        pasted = bool(parts.paste_ranges)
        if product.no_memory(typed):
            policy.mute_host_turn(root, project, session, natural_session, turn, whole_session=bool(CHAT_WIDE.search(typed)))
    read = product.enabled(root, project, "read", session=session)
    capture = product.enabled(root, project, "capture", session=session)
    output = {}
    if role == "user" and read:
        # Select context before capturing this prompt so it cannot be its own recall result.
        result = product.tool_call(root, project, "recall", {"query": typed, "mode": "push"}, session=session)
        items = result.get("items", [])
        if items:
            # Hosts elevate hook output to additional instructions. The source words travel
            # through the MCP tool result, leaving this privileged envelope entirely constant.
            hint = "Project evidence is available in Northstar recall (mode push, current request)."
            output = {"hookSpecificOutput": {"hookEventName": kind, "additionalContext": hint}}
    if capture and raw.strip():
        sid = _append(root, project, host, natural_session, turn, role, raw, pasted=pasted,workspace=workspace)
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
                result = product.tool_call(root, project, "focus", {"request": prior.message.text, "answer": raw}, session=session)
                suggestion = result.get("suggestion")
                if suggestion:
                    output = {"systemMessage": str(suggestion["reason"]) + " — " + str(suggestion["action"])
                              + " (Northstar notice " + suggestion["id"] + ")"}
    return output
