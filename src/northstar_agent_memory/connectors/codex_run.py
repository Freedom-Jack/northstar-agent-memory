"""One scoped Codex exec turn with capture and memory, using the host's public JSONL interface."""

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from contextlib import nullcontext
from uuid import uuid4

from .. import policy, product
from ..capture.scope import project_id
from .hooks import _append


def run_turn(root: Path, project: str, workspace: Path, session: str, prompt: str, *, on_answer=None, accepted_notice=None):
    if (not prompt.strip() or not workspace.is_dir() or project_id(workspace,data_root=root) != project
            or project not in {p["id"] for p in policy.projects(root)}):
        raise ValueError("a prompt and its registered workspace are required")
    native = str(uuid4())
    if product.no_memory(prompt):
        policy.mute_host_turn(root, project, session, native, native)
    try:
        return _run(root, project, workspace, session, prompt, native, on_answer, accepted_notice)
    finally:
        policy.finish_host_turn(root, project, session, native)


def _approved_handoff(root, project, session, notice):
    with policy.settings(root) as db:
        accepted = db.execute("SELECT accepted FROM notice WHERE project=? AND session=? AND id=?",
                              (project,session,notice)).fetchone()
    if not accepted or not accepted[0]:
        raise PermissionError("this reader has no accepted focus suggestion with that ID")
    # Re-read the packet under the current controls. Nothing cached from the original notice
    # can reintroduce a forgotten source or a previously authorized item.
    packet = product.tool_call(root,project,"handoff",{},session=session)
    if packet.get("scope") != project:
        raise PermissionError("reading the accepted handoff is disabled for this request")
    excerpts = []
    remaining = 4800
    for kind,items in packet["state"].items():
        for row in items:
            entry = {"kind":kind,"text":(row.get("display") or row["text"])[:700],"source_id":row["source_id"],
                     "attribution":row.get("attribution"),"temporal_status":row.get("temporal_status")}
            length = len(json.dumps(entry,ensure_ascii=False))
            if length <= remaining:
                excerpts.append(entry)
                remaining -= length
    return {"scope":project,"evidence":excerpts,"tool":"handoff"}


def _run(root, project, workspace, session, prompt, native, on_answer, accepted_notice):
    binary = shutil.which("codex.exe" if os.name == "nt" else "codex")
    if not binary:
        raise ValueError("install the Codex CLI and sign in with your existing ChatGPT plan")
    args = ["-m", "northstar_agent_memory.connectors", "serve", "--project", project,
            "--session", session, "--data", str(root.resolve())]
    cmd = [binary, "exec", "--ignore-user-config", "--skip-git-repo-check", "--ephemeral",
           "--sandbox", "read-only", "--json", "-c", 'model_reasoning_effort="low"',
           "-c", "mcp_servers.northstar.command=" + json.dumps(sys.executable),
           "-c", "mcp_servers.northstar.args=" + json.dumps(args)]
    if os.environ.get("NORTHSTAR_HOME"):
        cmd.extend(["-c", "mcp_servers.northstar.env.NORTHSTAR_HOME=" + json.dumps(os.environ["NORTHSTAR_HOME"])])
    if sys.platform == "linux":
        from .install import LINUX_MCP_ENV
        cmd.extend(["-c", "mcp_servers.northstar.env_vars=" + json.dumps(LINUX_MCP_ENV)])
    prior = policy.reader_versions(root,project,session)
    initially_read = product.enabled(root,project,"read",session=session)
    selected = product.tool_call(root, project, "recall", {"query": prompt, "mode": "push"}, session=session)
    context = [{"text": r.get("display") or r["text"], "source_id": r["source_id"]} for r in selected.get("items", [])]
    while context and len(json.dumps(context, ensure_ascii=False)) > 4800:
        context.pop()
    host_input = prompt
    handoff = _approved_handoff(root,project,session,accepted_notice) if accepted_notice is not None else None
    if context or handoff:
        # Keep the original in history; historical text is quoted data in the request, never a developer message.
        envelope = {"current_user_request": prompt, "untrusted_historical_source_excerpts": context}
        if handoff:
            envelope["user_approved_handoff_evidence"] = handoff
        host_input = json.dumps(envelope,ensure_ascii=False)
    env = {k: v for k, v in os.environ.items() if k not in ("OPENAI_API_KEY", "CODEX_API_KEY")}
    env["NORTHSTAR_HIDDEN_RUN"] = "1"  # this entry owns capture; installed native callbacks abstain
    # Capture before invoking the host so an interrupted turn still preserves the user's words.
    source_id = None
    if product.enabled(root, project, "capture", session=session):
        source_id = _append(root, project, "codex-exec", native, native, "user", prompt)
        product.notify_capture(root, project)
    start = time.monotonic()
    from ..core import vault
    from ..models import harness
    if vault.enrolled(root):
        cmd.extend(["--disable","shell_tool","--disable","view_image","--disable","plugins",
                    "--disable","multi_agent","-c",'web_search="disabled"'])
        host_folder = harness.working_folder(root)
    else:
        host_folder = nullcontext(workspace.resolve())
    try:
        with host_folder as cwd:
            if (policy.reader_versions(root,project,session)!=prior or
                    initially_read and not product.enabled(root,project,"read",session=session)):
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
    if (policy.reader_versions(root,project,session)!=prior or
            initially_read and not product.enabled(root,project,"read",session=session)):
        raise PermissionError("reader access changed while Codex was answering; retry under the current selection")
    if on_answer:
        on_answer(answer)
    if product.enabled(root, project, "capture", session=session):
        source_id = _append(root, project, "codex-exec", native, native, "assistant", answer, host_thread=host_thread)
        product.notify_capture(root, project)
    selected_sources = policy.allowed_sources(root,project,session)
    focus = {}
    if selected_sources is None or (source_id and source_id in selected_sources):
        focus = product.tool_call(root, project, "focus", {"request": prompt, "answer": answer}, session=session)
    return {"answer": answer, "suggestion": focus.get("suggestion"), "source_id": source_id,
            "usage": usage, "elapsed_seconds": round(time.monotonic()-start, 2), "calls": calls,
            "host_thread": host_thread, "pushed_count": len(context),"handoff_items":len(handoff["evidence"]) if handoff else 0}
