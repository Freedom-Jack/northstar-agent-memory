"""Opt-in, bounded, single-project interpretation through the existing plan port."""
from __future__ import annotations

import json
import os

from . import policy
from .core import vault
from .focus import PlanPort
from .models.port import ModelError, ModelRequest


def enabled():
    return os.environ.get("NORTHSTAR_REASONING") == "1"


def allowed(root, project):
    return (enabled() and not policy.isolated(root) and vault.enrolled(root)
            and policy.preference(root,project,"reasoning_plan","off") == "openai")


def configure(root,project,plan):
    if plan not in ("off","openai") or policy.isolated(root):
        raise ValueError("invalid or isolated plan target")
    if plan=="openai" and not vault.enrolled(root):
        raise PermissionError("an enrolled vault is required for semantic processing")
    with policy.settings(root) as conn:
        conn.execute("INSERT OR REPLACE INTO preferences VALUES(?, 'reasoning_plan', ?)",(project,plan))
        policy.invalidate(conn,project)
    return {"reasoning_plan":plan}


def request(task,packet):
    text = json.dumps(packet["data"],separators=(",",":"),ensure_ascii=False)
    if len(text)>16000:
        raise ValueError("scope too large")
    return ModelRequest(purpose="northstar.review."+task,role="worker_small",family="openai",
                        effort="low",allow_fallback=False,system=packet["system"],schema=packet["schema"],
                        messages=[{"role":"user","content":text}],max_tokens=2400)


def interpret(root, project, task, packet, guard):
    """Recheck after executable discovery/login, before sending, and again before release."""
    def validate():
        if not allowed(root,project) or not guard():
            raise PermissionError("the authorized evidence changed")
    if not allowed(root,project):
        return None
    try:
        query = request(task,packet)
    except ValueError:
        return None
    validate()
    port = PlanPort(root,project,"openai")
    port.port.config["harness"].update(timeout_s=120,require_plan_login=True)
    port.port.before_request = validate
    try:
        result = port.complete(query)
    except (ModelError, OSError):
        validate()
        return None
    validate()
    return result.parsed if isinstance(result.parsed,dict) else None
