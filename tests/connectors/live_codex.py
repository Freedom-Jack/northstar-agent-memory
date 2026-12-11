"""Opt-in real Codex MCP smoke. Writes a disposable synthetic corpus, reports no chat content."""

import json
import os
import platform
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from northstar_agent_memory import product
from northstar_agent_memory.connectors import import_chat


def main():
    exe = shutil.which("codex.exe" if os.name == "nt" else "codex")
    if not exe:
        raise SystemExit("Codex binary unavailable")
    version = subprocess.run([exe, "--version"], capture_output=True, text=True, check=True).stdout.strip()
    with tempfile.TemporaryDirectory(prefix="northstar-real-codex-") as folder:
        tmp = Path(folder)
        os.environ["NORTHSTAR_HOME"] = folder
        workspace, data = tmp / "work", tmp / "profile"
        workspace.mkdir()
        project = product.register(data, workspace)
        nonce = "CEDAR-" + secrets.token_hex(4)
        export = tmp / "synthetic.json"
        export.write_text(json.dumps({"uuid": "synthetic", "chat_messages": [
            {"uuid": "turn-1", "sender": "human", "text": f"I decided to ship under the fictional release identifier {nonce}.",
             "created_at": "2026-01-01T00:00:00Z"}]}))
        result = import_chat(data, project, "claude-chat", export, conversation_id="synthetic")
        source_id = result["source_id"]
        args = ["-m", "northstar_agent_memory.connectors", "serve", "--data", str(data), "--project", project]
        cmd = [exe, "exec", "--skip-git-repo-check", "--ignore-user-config", "--ignore-rules", "--ephemeral",
               "--json", "--sandbox", "read-only", "-C", str(workspace), "-c", 'model_reasoning_effort="low"',
               "-c", "mcp_servers.northstar.command=" + json.dumps(sys.executable),
               "-c", "mcp_servers.northstar.env.NORTHSTAR_HOME=" + json.dumps(folder),
               "-c", "mcp_servers.northstar.args=" + json.dumps(args), "-"]
        prompt = (f"Call your northstar source MCP tool for source_id {source_id}, a synthetic test record. "
                  "Answer with only the release identifier it returns. Use only the Northstar MCP tool, no shell.")
        env = {k: v for k, v in os.environ.items() if k not in ("OPENAI_API_KEY", "CODEX_API_KEY", "ANTHROPIC_API_KEY")}
        start = time.monotonic()
        try:
            run = subprocess.run(cmd, input=prompt, cwd=workspace, env=env, capture_output=True,
                                 encoding="utf-8", errors="replace", timeout=150)
        except subprocess.TimeoutExpired:
            print(json.dumps({"host": version, "result": "timeout", "seconds": round(time.monotonic()-start, 2)}))
            return 1
        events = []
        for line in run.stdout.splitlines():
            try:
                events.append(json.loads(line))
            except ValueError:
                pass
        items = [e["item"] for e in events if e.get("type") == "item.completed" and "item" in e]
        called = any(i.get("type") == "mcp_tool_call" and i.get("server") == "northstar" and
                     i.get("tool") == "source" and not i.get("error") for i in items)
        answer = next((i.get("text", "") for i in reversed(items) if i.get("type") == "agent_message"), "")
        passed = run.returncode == 0 and nonce in answer and called
        errors = run.stderr.lower() + "\n" + " ".join(
            str(e.get("message", e.get("error", ""))).lower() for e in events if e.get("type") in ("error", "turn.failed"))
        tags = [s for s in ("network", "failed to connect", "stream disconnected", "usage limit", "unauthorized",
                            "access is denied", "not logged in", "unknown argument", "not supported", "401", "403")
                if s in errors]
        print(json.dumps({"os": platform.platform(), "host": version, "transport": "stdio", "project": "disposable synthetic",
                          "subscription_route": True, "model": "host default, served model not reported",
                          "events": [e.get("type") for e in events], "completed_item_types": [i.get("type") for i in items],
                          "called_source": called, "matched_unseen_nonce": nonce in answer, "exit": run.returncode,
                          "usage": [e.get("usage") for e in events if e.get("type") == "turn.completed"],
                          "elapsed_seconds": round(time.monotonic()-start, 2), "error_categories": tags,
                          "passed": passed}, indent=2))
        return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
