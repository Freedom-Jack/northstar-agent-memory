"""Product-backed QA and a small project-state baseline.

The retriever accepts only the public observations and the current request. Gold,
question type, benchmark labels, and future messages never enter its database.
Every independent probe gets its own data root.
"""

from __future__ import annotations

import hashlib
import tempfile
import time
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path

from northstar_agent_memory.core.history import SQLiteHistoryStore
from northstar_agent_memory.eval import baselines as bl
from northstar_agent_memory.eval.tokens import fit_to_budget
from northstar_agent_memory.eval.types import QAItem
from northstar_agent_memory.transcript import Source


def _instant(value: str) -> datetime:
    when = datetime.fromisoformat(value)
    return when.replace(tzinfo=timezone.utc) if when.tzinfo is None else when.astimezone(timezone.utc)


def observed(sources: list[Source], cutoff: str | None) -> list[Source]:
    """Keep app roles and message provenance, discard the benchmark's metadata."""
    until = _instant(cutoff) if cutoff else None
    kept = []
    for source in sources:
        if until and source.started_at and _instant(source.started_at) > until:
            continue
        messages = []
        for message in source.messages:
            at = message.occurred_at or source.started_at
            if until and (not at or _instant(at) > until):
                continue
            messages.append(replace(message, occurred_at=at, meta={}))
        if messages:
            kept.append(replace(source, messages=messages, meta={}))
    return kept


@dataclass
class Context:
    text: str
    message_ids: list[str]
    stats: dict


def _project(source: Source) -> str:
    return source.project or "study"


def project_state(sources: list[Source], active: str, budget: int) -> Context:
    turns = [m for s in sources if _project(s) == active for m in s.messages if m.speaker == "user"][-3:]
    return fit_lines([(m.id, m.text) for m in reversed(turns)], budget, {})


def fit_lines(lines: list[tuple[str, str]], budget: int, stats: dict) -> Context:
    def render(row: tuple[str, str]) -> str:
        return f"[{row[0]}] {row[1]}\n"

    fitted = fit_to_budget(lines, budget, key=render)
    out = fitted.text if fitted.truncated else "".join(render(row) for row in fitted.blocks)
    ids = [mid for mid, _ in fitted.blocks if f"[{mid}]" in (out or "")]
    return Context(out or "", ids, stats)


def retrieve(sources: list[Source], active: str, query: str, *, mode: str, read: bool, budget: int, port=None, family="openai") -> Context:
    from northstar_agent_memory import maintenance, product

    from northstar_agent_memory.legacy_storage import eval_destination
    with tempfile.TemporaryDirectory(prefix="northstar-study-", dir=eval_destination()) as folder:
        scratch = Path(folder)
        root = scratch / "data"
        scopes = {}
        for name in sorted({active, *(_project(s) for s in sources)}):
            # Project names come from the corpus. Never resolve them as host paths.
            workspace = scratch / "workspaces" / hashlib.sha256(name.encode()).hexdigest()
            workspace.mkdir(parents=True)
            scopes[name] = product.register(root, workspace)
        start = time.perf_counter()
        with SQLiteHistoryStore(root) as archive:
            for source in sources:
                archive.add_source_from_transcript(source, scope=scopes[_project(source)])
        maintenance_runs = []
        while True:
            result = maintenance.maintain(root, scopes=list(scopes.values()), port=port, family=family)
            maintenance_runs.append(result)
            if result.get("status") != "ok":
                raise RuntimeError(f"product maintenance stopped: {result.get('status')}")
            if not result.get("pending"):
                break
            if not result.get("processed"):
                raise RuntimeError("maintenance did not advance through the observed history")
        preparation = time.perf_counter() - start
        if not read:
            product.set_control(root, scopes[active], "read", False, session="eval")
        start = time.perf_counter()
        packet = product.tool_call(root, scopes[active], "recall", {"query": query, "mode": mode}, session="eval")
        elapsed = time.perf_counter() - start
        rows = []
        for item in packet["items"]:
            mid = item["message_id"]
            details = [item.get(k) for k in ("kind", "status", "speaker", "attribution", "occurred_at") if item.get(k)]
            rows.append((mid, " | ".join([*(str(d) for d in details), item.get("display") or item["text"]])))
        stats = {"maintenance_s": preparation, "retrieval_s": elapsed,
                 "maintenance": [{key: run.get(key) for key in ("processed", "pending", "calls", "input_tokens",
                                  "output_tokens", "cost_usd", "latency_s")} for run in maintenance_runs]}
        return fit_lines(rows, budget, stats)


class Northstar(bl._Base):
    system = "northstar"

    def answer(self, item):
        sources = observed(item.haystack, item.question_date)
        active = _project(sources[-1]) if sources else "study"
        context = retrieve(sources, active, item.question, mode="pull", read=True, budget=self.token_budget)
        return self._answer_from(item, context.text, context.message_ids, context.stats)


class ProjectState(bl._Base):
    system = "state"

    def answer(self, item: QAItem):
        sources = observed(item.haystack, item.question_date)
        active = _project(sources[-1]) if sources else "study"
        context = project_state(sources, active, self.token_budget)
        return self._answer_from(item, context.text, context.message_ids, context.stats)
