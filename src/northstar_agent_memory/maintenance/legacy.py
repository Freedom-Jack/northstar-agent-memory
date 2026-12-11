"""Read a gated memory.db without rewriting its event history or widening its evidence scope."""

from __future__ import annotations

import sqlite3
from contextlib import closing

from northstar_agent_memory.core import db, vault
from northstar_agent_memory.core.reader import SQLiteMemoryReader, normalize_time


def gated_scope_held(root, scope):
    path = db.store_path("memory",root)
    if not path.exists():
        return False
    relevant = {scope}
    history_path = db.store_path("history",root)
    if history_path.exists():
        with closing(vault.connect(history_path,root=root,read_only=True)) as history:
            if history.execute("SELECT 1 FROM sqlite_master WHERE name='scope_migration'").fetchone():
                relevant.update(r[0] for r in history.execute("SELECT old_scope FROM scope_migration WHERE new_scope=?",(scope,)))
    with closing(vault.connect(path,root=root,read_only=True)) as conn:
        return bool(conn.execute(f"SELECT 1 FROM scope WHERE tenant_id='local' AND id IN ({','.join('?' for _ in relevant)}) AND held=1",
                                 tuple(relevant)).fetchone())


def gated_records(root, notebook, scopes, *, source_ids=None, cutoff=None):
    """Return visible old records and source spans owned by the existing gate (including retired ones)."""
    path = db.store_path("memory",root)
    visible, owned, held = {}, {}, set()
    if not path.exists() or not scopes:
        return visible, owned, held
    marks = ",".join("?" for _ in scopes)
    bindings = {}
    if notebook.execute("SELECT 1 FROM hist.sqlite_master WHERE name='scope_migration'").fetchone():
        bindings = {r[0]:(r[1],r[2]) for r in notebook.execute(
            f"SELECT source_id,old_scope,new_scope FROM hist.scope_migration WHERE new_scope IN ({marks})",scopes)}
    old_scopes = set(scopes) | {s[0] for s in bindings.values()}
    old_marks = ",".join("?" for _ in old_scopes)
    with closing(vault.connect(path,root=root,read_only=True)) as conn:
        conn.row_factory = vault.row_factory(conn)
        conn.execute("BEGIN")
        reader = SQLiteMemoryReader(conn)
        for h in conn.execute(f"SELECT id FROM scope WHERE tenant_id='local' AND held=1 AND id IN ({old_marks})",tuple(old_scopes)):
            held.add(h["id"])
        held.update(new for old,new in bindings.values() if old in held)
        # Scope widening requires the gate's own evidence. Here we require every contributing source to
        # belong to the requested scopes. An unresolvable anchor vetoes the card.
        items = conn.execute(f"SELECT id FROM item WHERE tenant_id='local' AND scope IN ({old_marks})",tuple(old_scopes))
        for entry in items:
            item = reader.get_item(entry["id"],as_of=cutoff)
            if not item or item["scope"] not in old_scopes or item["scope"] in held:
                continue
            evidence = reader.evidence_for(item["id"])
            spans = []
            authorized = bool(evidence)
            for e in evidence:
                message = notebook.execute("""SELECT m.*,s.scope FROM hist.message m JOIN hist.source s
                    ON s.tenant_id=m.tenant_id AND s.id=m.source_id WHERE m.tenant_id='local' AND m.id=?""",
                                           (e["message_id"],)).fetchone()
                if message is None:
                    authorized = False
                    continue
                owned.setdefault(message["id"],[]).append((e["start_char"],e["end_char"]))
                if (message["scope"] not in scopes or message["scope"] in held
                        or item["scope"] != message["scope"] and bindings.get(message["source_id"])!=(item["scope"],message["scope"])
                        or source_ids is not None and message["source_id"] not in source_ids
                        or message["fidelity"]=="model_reported" or e["lineage"]!="primary"
                        or e["quote"] != message["text"][e["start_char"]:e["end_char"]]
                        or cutoff and any(normalize_time(t)>cutoff for t in (message["recorded_at"],message["occurred_at"]) if t)):
                    authorized = False
                spans.append((e,message))
            if not authorized or not spans or len({m["scope"] for _,m in spans}) != 1:
                continue
            e,m = next(((e,m) for e,m in spans if e["role"]=="primary"),spans[0])
            pid = "legacy:"+item["id"]
            kind = {"position":"view","approach":"view","ruled_out":"decision","definition":"conclusion"}.get(item["kind"],item["kind"])
            is_adopted = item["origin"].startswith("adopted:")
            attribution = ("adopted_assistant" if item["check_status"]=="checked" else "system_inference") if is_adopted else "user_stated"
            status = item["status"]
            if kind=="goal" and item["goal_status"] != "active":
                status = item["goal_status"]
            if kind=="question" and item["question_status"] != "open":
                status = item["question_status"]
            visible[pid] = dict(id=pid,scope=m["scope"],source_id=m["source_id"],message_id=m["id"],kind=kind,
                                text=item["line"],topic="Prior knowledge",speaker=m["speaker"],attribution=attribution,
                                status=status,occurred_at=item["said_at"],recorded_at=item["recorded_at"],
                                reason=item["why"],source_quote=e["quote"],start=e["start_char"],end=e["end_char"],
                                version=item["version"],action="legacy_gate",via_message_id=None,
                                evidence_ids=[m["id"] for _,m in spans])
    return visible,owned,held
