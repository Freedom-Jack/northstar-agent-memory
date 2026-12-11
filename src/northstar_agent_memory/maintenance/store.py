"""Local annotation journal. Raw message text remains in history.db, ownership is single user."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from contextlib import contextmanager, closing
from pathlib import Path

from northstar_agent_memory.core import db, vault
from northstar_agent_memory.core.ids import utc_now
from northstar_agent_memory.core.reader import normalize_time
from .legacy import gated_records


RELATION_HISTORY_SCHEMA = """
CREATE TABLE IF NOT EXISTS relation_state (
  seq INTEGER PRIMARY KEY, relation_id TEXT NOT NULL REFERENCES relation(id) ON DELETE CASCADE,
  status TEXT NOT NULL, recorded_at TEXT NOT NULL, origin TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS relation_state_order ON relation_state(relation_id,seq);
"""

SCHEMA = """
CREATE TABLE IF NOT EXISTS unit (
  uid TEXT PRIMARY KEY, scope TEXT NOT NULL, source_id TEXT NOT NULL, message_id TEXT NOT NULL,
  state TEXT NOT NULL, token TEXT, expires REAL DEFAULT 0, attempts INTEGER NOT NULL DEFAULT 0,
  error TEXT, model TEXT, input_tokens INTEGER DEFAULT 0, output_tokens INTEGER DEFAULT 0,
  cost_usd REAL DEFAULT 0, latency_s REAL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS unit_scope ON unit(scope,source_id,state);
CREATE TABLE IF NOT EXISTS passage (
  id TEXT PRIMARY KEY, uid TEXT NOT NULL REFERENCES unit(uid) ON DELETE CASCADE,
  start INTEGER NOT NULL, end INTEGER NOT NULL, speaker TEXT NOT NULL, occurred_at TEXT NOT NULL,
  recorded_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS passage_unit ON passage(uid);
CREATE TABLE IF NOT EXISTS revision (
  id TEXT NOT NULL REFERENCES passage(id) ON DELETE CASCADE, version INTEGER NOT NULL,
  action TEXT NOT NULL, kind TEXT NOT NULL, topic TEXT NOT NULL, attribution TEXT NOT NULL,
  status TEXT NOT NULL, replacement TEXT, reason TEXT NOT NULL, recorded_at TEXT NOT NULL,
  via_message_id TEXT, PRIMARY KEY(id,version)
);
CREATE TABLE IF NOT EXISTS relation (
  id TEXT PRIMARY KEY, scope TEXT NOT NULL,
  left_id TEXT NOT NULL REFERENCES passage(id) ON DELETE CASCADE,
  right_id TEXT NOT NULL REFERENCES passage(id) ON DELETE CASCADE,
  reason TEXT NOT NULL, status TEXT NOT NULL, recorded_at TEXT NOT NULL
);
""" + RELATION_HISTORY_SCHEMA

# All exported content is restricted to the live authoritative source. The same id in a
# different scope or tenant cannot resurrect a prior annotation after a deletion/restore.
SOURCE_ROWS = """
SELECT 'm:'||m.id uid, s.scope, s.id source_id, m.id message_id, m.speaker, m.origin,
       m.text, s.title, coalesce(m.occurred_at,m.recorded_at) occurred_at, m.recorded_at, m.seq, m.branch, m.ordinal
FROM hist.message m JOIN hist.source s ON m.source_id=s.id AND m.tenant_id=s.tenant_id
WHERE m.tenant_id='local' AND m.fidelity IN ('verbatim','reconciled') AND s.kind!='northstar_output'
UNION ALL
SELECT 'w:'||w.id, s.scope,s.id,w.id,'work','work_event',w.ref,s.title,
       coalesce(w.occurred_at,w.recorded_at),w.recorded_at,w.seq,'',0
FROM hist.work_event w JOIN hist.source s ON w.source_id=s.id AND w.tenant_id=s.tenant_id
WHERE w.tenant_id='local' AND s.kind!='northstar_output'
"""


def key(*parts: str) -> str:
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False).encode()).hexdigest()[:32]


@contextmanager
def database(root: Path):
    root = Path(root)
    if not vault.enrolled(root):
        db.require_encryption(root)
    with closing(db.open_store("history", root)):
        pass
    with closing(vault.connect(root / "notebook.db", root=root, isolation_level=None, timeout=10)) as conn:
        conn.row_factory = vault.row_factory(conn)
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA secure_delete=ON")
        conn.execute("PRAGMA temp_store=MEMORY")
        conn.execute("PRAGMA journal_mode=WAL")
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        if version > 3:
            raise ValueError("newer notebook version: upgrade Northstar")
        if not version:
            conn.executescript("BEGIN IMMEDIATE;\n" + SCHEMA + "\nPRAGMA user_version=1; COMMIT;")
        if version < 2:
            conn.executescript("""BEGIN IMMEDIATE;
              CREATE TABLE IF NOT EXISTS budget_pause(scope TEXT,family TEXT,until REAL,reason TEXT,
                                                      PRIMARY KEY(scope,family));
              PRAGMA user_version=2; COMMIT;""")
        if version < 3:
            # v2 overwrote the date on each decision. Only its last documented state is known.
            conn.executescript("BEGIN IMMEDIATE;\n"+RELATION_HISTORY_SCHEMA+"""
              INSERT INTO relation_state(relation_id,status,recorded_at,origin)
                SELECT id,status,recorded_at,'legacy_snapshot' FROM relation
                WHERE NOT EXISTS (SELECT 1 FROM relation_state WHERE relation_id=relation.id);
              PRAGMA user_version=3; COMMIT;""")
        vault.attach(conn,root,db.store_path("history",root),"hist")
        if conn.execute("SELECT 1 FROM hist.sqlite_master WHERE name='scope_migration'").fetchone():
            # The history transaction is authoritative. An interruption before the annotation
            # projection catches up leaves it hidden by the source join; any subsequent open resumes.
            with db.transaction(conn):
                conn.execute("""UPDATE unit SET scope=m.new_scope FROM hist.scope_migration m
                    WHERE unit.source_id=m.source_id AND unit.scope=m.old_scope""")
                conn.execute("""UPDATE relation SET scope=ul.scope FROM passage pl JOIN unit ul ON ul.uid=pl.uid,
                    passage pr JOIN unit ur ON ur.uid=pr.uid WHERE relation.left_id=pl.id AND relation.right_id=pr.id
                    AND ul.scope=ur.scope AND relation.scope!=ul.scope""")
        yield conn


def placeholders(sequence) -> str:
    return ",".join("?" for _ in sequence)


def add_revision(conn, pid, *, action, kind, topic, attribution, status="active", replacement=None,
                 reason="", via_message_id=None, version=1, stamp=None):
    conn.execute("INSERT INTO revision VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                 (pid, version, action, kind, topic, attribution, status, replacement, reason, stamp or utc_now(),
                  via_message_id))


def records(root, *, scopes, as_of=None, source_ids=None, include_history=False):
    """Return source-linked records; historical reads use the time Northstar could have known material."""
    if not scopes or source_ids is not None and not source_ids:
        return []
    cutoff = normalize_time(as_of) if as_of is not None else None
    with database(root) as conn:
        return _read_records(root,conn,scopes,cutoff,source_ids,include_history)


def _read_records(root, conn, scopes, cutoff, source_ids, include_history):
    arguments = []
    cut = ""
    if cutoff:
        cut = """WHERE julianday(recorded_at)<=julianday(?) AND NOT EXISTS (
            SELECT 1 FROM hist.message origin WHERE origin.tenant_id='local' AND origin.id=revision.via_message_id
            AND (julianday(origin.recorded_at)>julianday(?)
                 OR julianday(coalesce(origin.occurred_at,origin.recorded_at))>julianday(?)))"""
        arguments.extend([cutoff,cutoff,cutoff])
    where = [f"u.scope IN ({placeholders(scopes)})"]
    arguments.extend(scopes)
    if not include_history:
        where.extend(["v.n=1", "v.status='active'"])
    # Evaluate dependencies using only revisions known at this cutoff, while checking present-day authority.
    dependency = """SELECT 1 FROM versions dep LEFT JOIN hist.message origin
        ON origin.tenant_id='local' AND origin.id=dep.via_message_id LEFT JOIN hist.source context
        ON context.tenant_id=origin.tenant_id AND context.id=origin.source_id
        WHERE dep.id=p.id AND dep.via_message_id IS NOT NULL AND
        (context.scope IS NULL OR context.scope!=u.scope"""
    if source_ids is not None:
        where.append(f"u.source_id IN ({placeholders(source_ids)})")
        arguments.extend(source_ids)
        dependency += f" OR origin.source_id NOT IN ({placeholders(source_ids)})"
        arguments.extend(source_ids)
    where.append("NOT EXISTS("+dependency+"))")
    if cutoff:
        where.extend(["julianday(p.occurred_at)<=julianday(?)", "julianday(s.recorded_at)<=julianday(?)"])
        arguments.extend([cutoff,cutoff])
    query = f"""WITH src AS ({SOURCE_ROWS}), versions AS (
      SELECT *,row_number() OVER (PARTITION BY id ORDER BY version DESC) n FROM revision {cut})
      SELECT p.id,u.scope,u.source_id,u.message_id,v.kind,s.title AS source_title,
             coalesce(v.replacement,substr(s.text,p.start+1,p.end-p.start)) text,
             v.topic,p.speaker,v.attribution,v.status,p.occurred_at,v.recorded_at,v.reason,
             substr(s.text,p.start+1,p.end-p.start) source_quote,p.start,p.end,v.version,v.action,v.via_message_id
      FROM passage p JOIN unit u USING(uid) JOIN src s ON s.uid=u.uid AND s.scope=u.scope AND s.source_id=u.source_id
      JOIN versions v ON p.id=v.id WHERE {" AND ".join(where)}
      ORDER BY julianday(p.occurred_at),u.source_id,s.ordinal,p.start,v.version"""
    legacy, owned, held = gated_records(root,conn,scopes,source_ids=source_ids,cutoff=cutoff)
    edited = {r[0] for r in conn.execute("SELECT DISTINCT id FROM revision WHERE id LIKE 'legacy:%'"
            + (" AND julianday(recorded_at)<=julianday(?)" if cutoff else ""),[cutoff] if cutoff else [])}
    output = []
    for row in conn.execute(query,arguments):
        if row["scope"] in held:
            continue
        if row["id"].startswith("legacy:"):
            original = legacy.get(row["id"])
            if original and (original["status"] == "active" or include_history):
                output.append(dict(row,evidence_ids=original["evidence_ids"]))
        elif not any(row["start"]<end and start<row["end"] for start,end in owned.get(row["message_id"],())):
            output.append(dict(row))
    output.extend(r for pid,r in legacy.items() if pid not in edited and (r["status"]=="active" or include_history))
    return output


def correct(root, *, scope, item_id, action, text="", reason="", expected_version=None):
    """Apply an explicit user edit. A retry with the old version fails instead of editing another revision."""
    action = {"correct":"replace","withdraw":"retract"}.get(action, action)
    if action not in {"replace","retract","retopic","undo","adopt"}:
        raise ValueError("unknown correction action")
    if action in {"replace","retopic"} and not text.strip():
        raise ValueError("new text is required")
    with database(root) as conn, db.transaction(conn):
        if item_id.startswith("legacy:") and not conn.execute("SELECT 1 FROM passage WHERE id=?",(item_id,)).fetchone():
            originals,_,_ = gated_records(root,conn,[scope])
            original = originals.get(item_id)
            if not original:
                raise ValueError("unknown legacy record in authorized scope")
            uid = "m:"+original["message_id"]
            conn.execute("""INSERT OR IGNORE INTO unit(uid,scope,source_id,message_id,state)
                            VALUES(?,?,?,?,'retry')""",(uid,scope,original["source_id"],original["message_id"]))
            conn.execute("INSERT INTO passage VALUES(?,?,?,?,?,?,?)",
                         (item_id,uid,original["start"],original["end"],original["speaker"],
                          original["occurred_at"],original["recorded_at"]))
            add_revision(conn,item_id,action="legacy_gate",kind=original["kind"],topic=original["topic"],
                         attribution=original["attribution"],replacement=original["text"],reason=original["reason"],
                         status=original["status"],version=original["version"],stamp=original["recorded_at"])
        row = conn.execute("""SELECT r.* FROM revision r JOIN passage p USING(id) JOIN unit u USING(uid)
                              WHERE r.id=? AND u.scope=? ORDER BY version DESC LIMIT 1""", (item_id,scope)).fetchone()
        if not row:
            raise ValueError("unknown record in authorized scope")
        if expected_version is not None and row["version"] != expected_version:
            raise ValueError("record version changed; refresh the target")
        basis = row
        if action == "undo":
            basis = conn.execute("SELECT * FROM revision WHERE id=? AND version=?", (item_id,row["version"]-1)).fetchone()
            if basis is None:
                raise ValueError("no change to undo")
        status = "retracted" if action == "retract" else basis["status"]
        topic = text.strip() if action == "retopic" else basis["topic"]
        replacement = text.strip() if action == "replace" else basis["replacement"]
        if action == "adopt" and (basis["attribution"] != "not_adopted" or status != "active"):
            raise ValueError("adoption requires an active unadopted assistant answer")
        attr = {"replace":"user_corrected","adopt":"adopted_assistant"}.get(action,basis["attribution"])
        kind = "conclusion" if action == "adopt" else basis["kind"]
        add_revision(conn, item_id, action=action, kind=kind, topic=topic, attribution=attr,
                     status=status, replacement=replacement, reason=reason.strip() or f"User requested {action}",
                     via_message_id=basis["via_message_id"], version=row["version"]+1)
        return {"id":item_id, "version":row["version"]+1, "action":action, "status":status}


def propose_relation(conn, scope, left, right, reason, stamp):
    """The projection and its first journal entry belong to the worker's passage transaction."""
    rid = key(left,right)
    inserted = conn.execute("INSERT OR IGNORE INTO relation VALUES(?,?,?,?,?,?,?)",
                            (rid,scope,left,right,reason,"candidate",stamp)).rowcount
    if inserted:
        conn.execute("INSERT INTO relation_state(relation_id,status,recorded_at,origin) VALUES(?,?,?,'proposal')",
                     (rid,"candidate",stamp))


def relations(root, *, scope, candidates=False, as_of=None, source_ids=None):
    """Read known relationship state and active endpoints at a cutoff, under present source permissions."""
    if source_ids is not None and not source_ids:
        return []
    cutoff = normalize_time(as_of) if as_of is not None else None
    status = "candidate" if candidates else "confirmed"
    date_clause = " AND julianday(prior.recorded_at)<=julianday(?)" if cutoff else ""
    with database(root) as conn:
        conn.execute("BEGIN")  # keep the edge and its two endpoints in one read snapshot
        rows = conn.execute(f"""SELECT l.id,l.scope,l.left_id,l.right_id,l.reason,s.status,s.recorded_at
            FROM relation l JOIN relation_state s ON s.seq=(
              SELECT MAX(prior.seq) FROM relation_state prior WHERE prior.relation_id=l.id{date_clause})
            WHERE l.scope=? AND s.status=? ORDER BY l.id""", [*([cutoff] if cutoff else []),scope,status]).fetchall()
        if not rows:
            return []
        visible = {r["id"] for r in _read_records(root,conn,[scope],cutoff,source_ids,False)}
        return [dict(r) for r in rows if r["left_id"] in visible and r["right_id"] in visible]


def decide_relation(root, *, scope, relation_id, confirm):
    if not isinstance(confirm, bool):
        raise ValueError("confirmation must be boolean")
    with database(root) as conn, db.transaction(conn):
        state = "confirmed" if confirm else "rejected"
        old = conn.execute("SELECT status,recorded_at FROM relation WHERE id=? AND scope=?",
                           (relation_id,scope)).fetchone()
        if old is None:
            raise ValueError("unknown relationship in authorized scope")
        if old["status"] != state:
            # A repeated request is a no-op. A wall-clock rollback cannot date a reversal before its predecessor.
            stamp = max(utc_now(), normalize_time(old["recorded_at"]))
            conn.execute("UPDATE relation SET status=?,recorded_at=? WHERE id=?", (state,stamp,relation_id))
            conn.execute("INSERT INTO relation_state(relation_id,status,recorded_at,origin) VALUES(?,?,?,'decision')",
                         (relation_id,state,stamp))
        return {"id":relation_id, "status":state}


def purge_source(root, *, scope, source_id):
    with database(root) as conn, db.transaction(conn):
        dependents = conn.execute("""SELECT DISTINCT p.id FROM passage p JOIN unit u USING(uid)
            JOIN revision r ON r.id=p.id WHERE u.scope=? AND u.source_id!=? AND r.via_message_id
            IN (SELECT message_id FROM unit WHERE source_id=? AND scope=?)""",
                                  (scope,source_id,source_id,scope)).fetchall()
        for dep in dependents:
            # Remove the dependent annotation, including any correction carrying its content.
            # Keep its completed work unit so later maintenance can't re-import a discredited projection.
            conn.execute("DELETE FROM passage WHERE id=?",(dep["id"],))
        return conn.execute("DELETE FROM unit WHERE scope=? AND source_id=?", (scope,source_id)).rowcount


def purge_scope(root, *, scope):
    with database(root) as conn, db.transaction(conn):
        conn.execute("DELETE FROM budget_pause WHERE scope=?",(scope,))
        return conn.execute("DELETE FROM unit WHERE scope=?", (scope,)).rowcount


def resume_maintenance(root, *, scope):
    with database(root) as conn, db.transaction(conn):
        return conn.execute("DELETE FROM budget_pause WHERE scope=?",(scope,)).rowcount
