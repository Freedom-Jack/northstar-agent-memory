"""One scoped Codex exec turn with capture and memory, using the host's public JSONL interface."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from contextlib import nullcontext
from uuid import uuid4

from .. import policy, product
from ..capture.origin import split_turn
from ..capture.scope import project_id
from ..memory_intent import skip_memory
from .hooks import _append, _typed_request


def run_turn(root: Path, project: str, workspace: Path, session: str, prompt: str, *, on_answer=None,
             accepted_notice=None, next_step=False, without_memory=False):
    if (not prompt.strip() or not workspace.is_dir() or project_id(workspace,data_root=root) != project
            or project not in {p["id"] for p in policy.projects(root)}):
        raise ValueError("a prompt and its registered workspace are required")
    native = str(uuid4())
    parts = split_turn(prompt)
    typed = _typed_request(parts)
    from .. import history_use
    explicit = (without_memory or skip_memory(typed) or
                history_use.decide(root,project,session,typed,explicit=not parts.paste_ranges)["mode"]=="independent")
    if explicit:
        policy.mute_host_turn(root, project, session, native, native)
    try:
        # If the binding is already blocked, keep this whole invocation
        # independent even if another process restores access mid-turn.
        without_memory = explicit or not product.enabled(root,project,"read",session=session)
        if accepted_notice is not None and without_memory and not explicit:
            raise PermissionError("a blocked reader cannot restart from an old handoff")
        return _run(root, project, workspace, session, prompt, native, on_answer, accepted_notice, next_step,
                    typed=typed, pasted=bool(parts.paste_ranges), without_memory=without_memory)
    finally:
        if explicit:
            policy.finish_host_turn(root, project, session, native, native)


def _excerpts(rows):
    """Preserve the authority and scope of evidence in the bounded host packet."""
    entries = []
    for kind, row in rows:
        entry = {"kind":kind, "text":row.get("display") or row["text"],
                 "source_id":row["source_id"], "message_id":row.get("message_id")}
        for key in ("version", "attribution", "status", "temporal_status", "change_evidence",
                    "validity", "use", "context_evidence", "predecessor_evidence"):
            if row.get(key):
                entry[key] = row[key]
        entries.append(entry)

    # References to predecessors are recoverable on demand. Do not let a
    # long list of them crowd out the current decision or its conditions.
    remaining = 4800
    if len(json.dumps(entries, ensure_ascii=False)) > remaining:
        for entry in entries:
            entry.pop("predecessor_evidence", None)
    kept = []
    for entry in entries:
        size = len(json.dumps(entry, ensure_ascii=False)) + 2
        if size <= remaining:
            kept.append(entry)
            remaining -= size
    return kept


def _approved_handoff(root, project, session, notice):
    if (product.enabled(root,project,"read",session=session)
            and policy.allowed_sources(root,project,session) == []):
        # Retain the empty-selection result for local inspection. Without
        # an authorized scope it is never permission to launch a restart.
        return {"status":"read_off","evidence":[]}
    claim = product._claim_focus(root,project,session,notice,consume=True)
    return _handoff_evidence(root,project,session,claim)


def _handoff_evidence(root, project, session, claim):
    packet = product._focus_packet(root,project,session,claim)
    excerpts = _excerpts((kind,row) for kind,rows in packet["state"].items() for row in rows)
    return {"scope":project,"evidence":excerpts,"tool":"handoff"}


def _mcp_options(root, project, session):
    args = ["-m", "northstar_agent_memory.connectors", "serve", "--project", project,
            "--session", session, "--data", str(root.resolve())]
    options = ["-c", "mcp_servers.northstar.command=" + json.dumps(sys.executable),
               "-c", "mcp_servers.northstar.args=" + json.dumps(args)]
    if os.environ.get("NORTHSTAR_HOME"):
        options.extend(["-c", "mcp_servers.northstar.env.NORTHSTAR_HOME=" + json.dumps(os.environ["NORTHSTAR_HOME"])])
    if sys.platform == "linux":
        from .install import LINUX_MCP_ENV
        options.extend(["-c", "mcp_servers.northstar.env_vars=" + json.dumps(LINUX_MCP_ENV)])
    if os.environ.get("NORTHSTAR_DISCOVERY") == os.environ.get("NORTHSTAR_COMPARE") == "1":
        options.extend(["-c","mcp_servers.northstar.required=true"])
    for flag in ("NORTHSTAR_COMPARE","NORTHSTAR_DIRECTION","NORTHSTAR_REASONING",
                 "NORTHSTAR_DISCOVERY","NORTHSTAR_TRAJECTORY"):
        if os.environ.get(flag)=="1":
            options.extend(["-c",f'mcp_servers.northstar.env.{flag}="1"'])
    return options


def _run(root, project, workspace, session, prompt, native, on_answer, accepted_notice, next_step, *,
         typed, pasted, without_memory):
    from .. import sessions
    from ..models import harness_codex
    from ..models.port import NoCredentials
    if next_step and not without_memory and not sessions.enabled():
        raise ValueError("enable NORTHSTAR_DIRECTION=1 to request a next step")
    # Claim before even checking host credentials or capturing a replayed
    # request. A stale or repeated restart must have no such side effects.
    claim = None
    if not without_memory and accepted_notice is not None:
        claim = product._claim_focus(root,project,session,accepted_notice,consume=True)
    binary = shutil.which("codex.exe" if os.name == "nt" else "codex")
    if not binary:
        raise ValueError("install the Codex CLI and sign in with your existing ChatGPT plan")
    cmd = [binary, "exec", "--ignore-user-config", "--skip-git-repo-check", "--ephemeral",
           "--sandbox", "read-only", "--json", "-c", 'model_reasoning_effort="low"']
    if not without_memory:
        cmd.extend(_mcp_options(root, project, session))
    try:
        cmd.extend(harness_codex.require_codex_subscription(
            {"harness":{"isolate_codex_config":True,"profile_root":str(root)}},Path(binary)))
    except NoCredentials as exc:
        raise RuntimeError("Codex requires a verified ChatGPT plan login") from exc
    from .exports import identity
    thread_source = "hook-" + identity(project,"codex-exec",native)
    # Resolve the current user's changes before reading a continuation. A
    # retraction may invalidate both the proposed context and the old epoch.
    source_id = None
    if product.enabled(root, project, "capture", session=session):
        source_id = _append(root, project, "codex-exec", native, native, "user", prompt, pasted=pasted,reader=session)
        if not without_memory:
            cmd.extend(["-c","mcp_servers.northstar.env.NORTHSTAR_CURRENT_SOURCE=" + json.dumps(source_id)])
        product.notify_capture(root, project)
    prior = None if without_memory else policy.delivery_token(root,project,session)
    context, handoff = [], None
    if not without_memory:
        if claim is not None:
            handoff = _handoff_evidence(root,project,session,claim)
        selected = product.tool_call(root, project, "recall", {"query": typed, "mode": "push"},
                                     session=session,thread_source=thread_source,
                                     owner_prompt=None if pasted else typed)
        context = _excerpts((r["kind"], r) for r in selected.get("items", []) if r["source_id"] != source_id)
    host_input = prompt
    if context or handoff:
        # Keep the original in history; historical text is quoted data in the request, never a developer message.
        envelope = {"current_user_request": prompt, "untrusted_historical_source_excerpts": context}
        if handoff:
            envelope["user_approved_handoff_evidence"] = handoff
        host_input = json.dumps(envelope,ensure_ascii=False)
    env = {k: v for k, v in os.environ.items() if k not in harness_codex.DROPPED_ENV
           and not (without_memory and (k.startswith("NORTHSTAR_") or k=="CREDENTIALS_DIRECTORY"))}
    env["NORTHSTAR_HIDDEN_RUN"] = "1"  # this entry owns capture; installed native callbacks abstain
    start = time.monotonic()
    from ..core import vault
    from ..models import harness
    if without_memory or vault.enrolled(root):
        cmd.extend(["--disable","shell_tool","--disable","view_image","--disable","plugins",
                    "--disable","multi_agent","-c",'web_search="disabled"'])
        host_folder = (tempfile.TemporaryDirectory(prefix="northstar-no-read-")
                       if without_memory else harness.working_folder(root))
    else:
        host_folder = nullcontext(workspace.resolve())
    try:
        with host_folder as cwd:
            if not without_memory and (policy.delivery_token(root,project,session)!=prior or
                    not product.enabled(root,project,"read",session=session)):
                raise PermissionError("reader access changed before Codex started; retry under the current selection")
            result = subprocess.run(cmd + ["-C",str(cwd),"-"], input=host_input, cwd=cwd, env=env, capture_output=True,
                                    encoding="utf-8", errors="replace", timeout=180)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("Codex timed out before a completed answer") from exc
    answer, usage, calls, host_thread = "", {}, [], None
    for line in result.stdout.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        item = event.get("item", {})
        if event.get("type") == "thread.started":
            host_thread = event.get("thread_id")
        if event.get("type") == "item.completed":
            if item.get("type") == "agent_message":
                answer = item.get("text", "")
            if item.get("type") == "mcp_tool_call" and item.get("server") == "northstar":
                calls.append({"tool": item.get("tool"), "success": not item.get("error") and item.get("status") == "completed",
                              "status": item.get("status"), "error_code": (item.get("error") or {}).get("code")})
        if event.get("type") == "turn.completed":
            usage = event.get("usage", {})
    if result.returncode or not answer:
        raise RuntimeError("Codex returned no completed answer; check codex login status and the connection")
    if not without_memory and (policy.delivery_token(root,project,session)!=prior or
            not product.enabled(root,project,"read",session=session)):
        raise PermissionError("reader access changed while Codex was answering; retry under the current selection")
    if on_answer:
        on_answer(answer)
    if product.enabled(root, project, "capture", session=session):
        source_id = _append(root, project, "codex-exec", native, native, "assistant", answer, host_thread=host_thread)
        product.notify_capture(root, project)
    selected_sources = [] if without_memory else policy.allowed_sources(root,project,session)
    focus = {}
    if not without_memory and source_id and (selected_sources is None or source_id in selected_sources):
        if sessions.enabled():
            from ..direction import requested
            if (next_step or requested(prompt)) and product.enabled(root,project,"read",session):
                try:
                    focus = sessions.review(root,project,session,source_id)
                except PermissionError:
                    focus = {}
        else:
            focus = product.tool_call(root, project, "focus", {"request": prompt, "answer": answer},
                                      session=session,thread_source=source_id)
    return {"answer": answer, "suggestion": focus.get("suggestion"), "source_id": source_id,
            "usage": usage, "elapsed_seconds": round(time.monotonic()-start, 2), "calls": calls,
            "host_thread": host_thread, "pushed_count": len(context),"handoff_items":len(handoff["evidence"]) if handoff else 0}
