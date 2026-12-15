"""Local annotation journal. Raw message text remains in history.db, ownership is single user."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from contextlib import contextmanager, closing
from pathlib import Path

from northstar_agent_memory.core import db, reader_handles, vault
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

# Keep the decision journal immutable. A v3 decision has no explicit binding,
# so only the original endpoints are safe to carry forward without a review.
BOUND_RELATIONS = """
CREATE TABLE IF NOT EXISTS relation_basis (
  seq INTEGER PRIMARY KEY REFERENCES relation_state(seq) ON DELETE CASCADE,
  scope TEXT NOT NULL, left_version INTEGER NOT NULL, right_version INTEGER NOT NULL
);
INSERT OR IGNORE INTO relation_basis
  SELECT s.seq,l.scope,1,1 FROM relation_state s JOIN relation l ON l.id=s.relation_id;
CREATE TABLE IF NOT EXISTS suppressed_turn (
  uid TEXT PRIMARY KEY REFERENCES unit(uid) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS revision_epoch(scope TEXT PRIMARY KEY, generation INTEGER NOT NULL);
"""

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


@reader_handles.reuse("notebook.db", "history.db")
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
        if version > 4:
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
        if version < 4:
            conn.executescript("BEGIN IMMEDIATE;\n"+BOUND_RELATIONS+"\nPRAGMA user_version=4; COMMIT;")
        # Additive span identity for a message that changes multiple decisions.
        # Existing v4 clients can still follow the message-level citation.
        conn.execute("""CREATE TABLE IF NOT EXISTS decision_binding(
            id TEXT NOT NULL,version INTEGER NOT NULL,origin_id TEXT NOT NULL REFERENCES passage(id) ON DELETE CASCADE,
            PRIMARY KEY(id,version),FOREIGN KEY(id,version) REFERENCES revision(id,version) ON DELETE CASCADE)""")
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
    if version > 1:
        conn.execute("""INSERT INTO revision_epoch SELECT scope,1 FROM passage JOIN unit USING(uid)
            WHERE id=? ON CONFLICT(scope) DO UPDATE SET generation=generation+1""",(pid,))


@reader_handles.reuse("notebook.db")
@contextmanager
def _epoch_reader(root):
    # Use a separate autocommit reader, never an open journal transaction.
    with closing(vault.connect(Path(root)/"notebook.db",root=root,read_only=True,timeout=10,
                               isolation_level=None)) as conn:
        yield conn


def epochs(root, scopes):
    path = Path(root)/"notebook.db"
    if not path.is_file() or not scopes:
        return []
    # Sampling a delivery token cannot migrate a notebook or open the history for writing.
    with _epoch_reader(root) as conn:
        if conn.execute("PRAGMA user_version").fetchone()[0] < 4:
            return []
        return [tuple(row) for row in conn.execute(
            f"SELECT * FROM revision_epoch WHERE scope IN ({placeholders(scopes)}) ORDER BY scope",scopes)]


def records(root, *, scopes, as_of=None, source_ids=None, include_history=False):
    """Return source-linked records; historical reads use the time Northstar could have known material."""
    if not scopes or source_ids is not None and not source_ids:
        return []
    cutoff = normalize_time(as_of) if as_of is not None else None
    with database(root) as conn:
        return _read_records(root,conn,scopes,cutoff,source_ids,include_history)


def review_pending(root, *, scope, source_ids=None, conn=None):
    """Current scope only. Probe metadata, never reclassify or disclose source content."""
    if source_ids is not None and not source_ids:
        return False
    if conn is None:
        if not (Path(root)/"notebook.db").is_file() or not (Path(root)/"history.db").is_file():
            return False
        with database(root) as opened:
            return review_pending(root,scope=scope,source_ids=source_ids,conn=opened)
    present = {r[0] for r in conn.execute("""SELECT name FROM sqlite_master WHERE type='table'
        AND name IN ('decision_scope_v1','decision_scan_v2')""")}
    query = """ FROM unit u JOIN hist.message m ON m.id=u.message_id AND m.source_id=u.source_id
        JOIN hist.source s ON s.tenant_id=m.tenant_id AND s.id=m.source_id AND s.scope=u.scope
        WHERE m.tenant_id='local' AND m.speaker='user' AND m.origin='typed'
        AND m.fidelity IN ('verbatim','reconciled') AND s.kind!='northstar_output' AND u.state='done'
        AND u.scope=? AND NOT EXISTS(SELECT 1 FROM suppressed_turn sup WHERE sup.uid=u.uid)"""
    args = [scope]
    if source_ids is not None:
        query += f" AND u.source_id IN ({placeholders(source_ids)})"
        args.extend(source_ids)
    if "decision_scan_v2" in present:
        query += " AND NOT EXISTS(SELECT 1 FROM decision_scan_v2 d WHERE d.uid=u.uid)"
    if conn.execute("SELECT 1"+query+" LIMIT 1",args).fetchone():
        return True
    if "decision_scope_v1" not in present:
        return False
    fingerprint = None if source_ids is None else key(*sorted(set(source_ids)))
    visible = "" if source_ids is None else f" AND u.source_id IN ({placeholders(source_ids)})"
    return conn.execute("""SELECT 1 FROM decision_scope_v1 d JOIN passage p USING(id) JOIN unit u USING(uid)
        WHERE u.scope=? AND d.selection IS NOT ? AND NOT EXISTS(SELECT 1 FROM suppressed_turn x WHERE x.uid=u.uid)
        AND NOT EXISTS(SELECT 1 FROM revision r WHERE r.id=d.id AND r.version>1 AND r.action!='review')"""
        +visible+" LIMIT 1",[scope,fingerprint,*(source_ids or [])]).fetchone() is not None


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
        # Dispositions are needed for the reverse citation even when only active
        # rows will be delivered. They undergo exactly the same scope checks.
        where.append("v.n=1")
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
             substr(s.text,p.start+1,p.end-p.start) source_quote,p.start,p.end,v.version,v.action,v.via_message_id,
             (SELECT source_id FROM hist.message WHERE tenant_id='local' AND id=v.via_message_id) via_source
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
        row = dict(row)
        if source := row.pop("via_source"):
            row["change_evidence"] = {"source_id":source, "message_id":row["via_message_id"]}
        if row["id"].startswith("legacy:"):
            original = legacy.get(row["id"])
            if original and (original["status"] == "active" or include_history):
                output.append(dict(row,evidence_ids=original["evidence_ids"]))
        elif not any(row["start"]<end and start<row["end"] for start,end in owned.get(row["message_id"],())):
            output.append(dict(row))
    output.extend(r for pid,r in legacy.items() if pid not in edited and (r["status"]=="active" or include_history))
    # Only release the disposition, never the text of a hidden antecedent.
    # A future change to the disposition cannot rewrite a historical view.
    bindings = {(r["id"],r["version"]):r["origin_id"] for r in conn.execute(f"""
        SELECT b.id,b.version,b.origin_id FROM decision_binding b JOIN passage p ON p.id=b.id
        JOIN unit u USING(uid) WHERE u.scope IN ({placeholders(scopes)})""",scopes)}
    disputed = set()
    disputed_origins = set()
    for item in conn.execute(f"""WITH versions AS (
        SELECT *,row_number() OVER (PARTITION BY id ORDER BY version DESC) n FROM revision {cut})
        SELECT via_message_id,id,version FROM versions JOIN passage USING(id) JOIN unit USING(uid)
        WHERE status='disputed' AND n=1 AND scope IN ({placeholders(scopes)})""",
        [*([cutoff]*3 if cutoff else []), *scopes]):
        if origin := bindings.get((item["id"],item["version"])):
            disputed_origins.add(origin)
        else:
            disputed.add(item["via_message_id"])
    # A control that the owner has explicitly undone is history too. This
    # projection uses only disposition IDs at the requested time. It never
    # releases a hidden target's text or treats its absence as an undo.
    undone = set()
    if bindings:
        undone = {r[0] for r in conn.execute(f"""WITH versions AS (
            SELECT *,row_number() OVER (PARTITION BY id ORDER BY version DESC) n FROM revision {cut})
            SELECT b.origin_id FROM decision_binding b JOIN versions initial ON initial.id=b.id AND initial.version=b.version
            JOIN versions latest ON latest.id=b.id AND latest.n=1
            JOIN passage p ON p.id=b.id JOIN unit u USING(uid)
            WHERE u.scope IN ({placeholders(scopes)}) AND initial.status IN ('retracted','disputed')
            GROUP BY b.origin_id HAVING min(latest.status='active' AND latest.version>b.version)=1""",
            [*([cutoff]*3 if cutoff else []), *scopes])}
    for r in output:
        if r["id"] in undone and r["kind"]=="decision_change" and r["status"]=="active":
            r["status"]="superseded"
        if r["kind"] in {"decision_change","decision"} and (
                r["message_id"] in disputed or r["id"] in disputed_origins):
            r["kind"] = "needs_confirmation"
    _decision_links(conn, output, cutoff, owned, bindings)
    return output if include_history else [r for r in output if r["status"]=="active"]


def _decision_links(conn, rows, cutoff, owned, bindings):
    """Bind each change to visible predecessors, without embedding their old wording."""
    from .decisions import decision_event, has_specific_day, is_exception, observation
    heads = {}
    for row in rows:
        if row["id"] not in heads or row["version"]>heads[row["id"]]["version"]:
            heads[row["id"]] = row
    # Exceptions are live citations, not irreversible updates to the general
    # choice. Both endpoints must be authorized at the requested cutoff.
    live = [r for r in heads.values() if r["status"]=="active"
            and r["kind"] in {"decision","decision_change"}
            and r["attribution"] in {"user_stated","user_corrected"}]
    for exception in live:
        if not has_specific_day(exception["text"]) or not (event := decision_event(exception["text"])):
            continue
        bases = [r for r in live if r["kind"]=="decision" and r["scope"]==exception["scope"]
                 and r["id"]!=exception["id"]
                 and normalize_time(r["occurred_at"])<=normalize_time(exception["occurred_at"])
                 and is_exception(event,r["text"])]
        if len(bases)==1:
            bases[0].setdefault("exception_evidence",[]).append(
                {k:exception[k] for k in ("source_id","message_id","id","version")})
    changes = {}
    for row in heads.values():
        if row["kind"] not in {"decision","decision_change","needs_confirmation","conclusion"}:
            continue
        via = row.get("change_evidence")
        if via and row["status"] in {"superseded","disputed","retracted"}:
            key = (row["scope"],via["source_id"],via["message_id"])
            changes.setdefault(key,[]).append({k:row[k] for k in ("source_id","message_id","id","version")})
    if not changes:
        return
    from collections import Counter
    counts = Counter((r["scope"],r["source_id"],r["message_id"]) for r in heads.values()
                     if r["kind"] in {"decision","decision_change","needs_confirmation"})
    for row in heads.values():
        key = (row["scope"],row["source_id"],row["message_id"])
        if key not in changes or row["kind"] not in {"decision","decision_change","needs_confirmation"}:
            continue
        # An edited replacement may no longer use change vocabulary. The original
        # binding remains valid, but an adjacent observation might no longer explain it.
        predecessors = [p for p in changes[key] if p["id"]!=row["id"] and
                        bindings.get((p["id"],p["version"]),row["id"] if counts[key]==1 else None)==row["id"]]
        if not predecessors:
            continue
        row["predecessor_evidence"] = predecessors
        if (row["status"]!="active" or row["attribution"]!="user_stated" or
                row["text"]!=row["source_quote"]):
            continue
        context = _adjacent_context(conn,row,cutoff,owned)
        if context and observation(context["text"],row["text"],context["message_id"]==row["message_id"]):
            row["context_evidence"] = context


def _adjacent_context(conn,row,cutoff,owned):
    """The immediately preceding sentence or turn in the same authorized branch."""
    message = conn.execute("""SELECT id,ordinal,branch,speaker,origin,text,fidelity,occurred_at,recorded_at
        FROM hist.message WHERE tenant_id='local' AND source_id=? AND id=?""",
        (row["source_id"],row["message_id"])).fetchone()
    if message is None:
        return None
    prefix = message["text"][:row["start"]].strip()
    if prefix:
        import re
        sentences = [part.strip() for part in re.split(r"(?<=[。！？!?])|(?<=\.)\s+|\n",prefix) if part.strip()]
        text = sentences[-1] if sentences else ""
    else:
        message = conn.execute("""SELECT id,ordinal,branch,speaker,origin,text,fidelity,occurred_at,recorded_at
            FROM hist.message WHERE tenant_id='local' AND source_id=? AND branch=? AND ordinal<?
            ORDER BY ordinal DESC LIMIT 1""",(row["source_id"],message["branch"],message["ordinal"])).fetchone()
        if message is None:
            return None
        text = message["text"]
    if (not text or len(text)>300 or message["speaker"]!="user" or message["origin"]!="typed" or
            message["fidelity"] not in {"verbatim","reconciled"} or message["id"] in owned):
        return None
    occurred = message["occurred_at"] or message["recorded_at"]
    if normalize_time(occurred)>normalize_time(row["occurred_at"]) or (
            cutoff and max(normalize_time(occurred),normalize_time(message["recorded_at"]))>cutoff):
        return None
    # Fail closed for a changed, withdrawn, hidden or not-yet-processed
    # observation, even if its source remains visible.
    if not conn.execute("""SELECT 1 FROM unit u WHERE u.scope=? AND u.source_id=? AND u.message_id=?
            AND u.state='done' AND NOT EXISTS (SELECT 1 FROM suppressed_turn x WHERE x.uid=u.uid)
            AND NOT EXISTS (SELECT 1 FROM passage p JOIN revision r USING(id) WHERE p.uid=u.uid
                AND p.id!=? AND (r.version>1 OR r.status!='active' OR r.attribution!='user_stated')
                AND NOT (r.action='review' AND r.status='superseded' AND r.kind='result'))""",
            (row["scope"],row["source_id"],message["id"],row["id"])).fetchone():
        return None
    return dict(source_id=row["source_id"],message_id=message["id"],text=text,speaker="user",occurred_at=occurred)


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
        if action=="undo" and row["status"]=="superseded" and row["kind"] in {"decision","conclusion"}:
            raise ValueError("这项决定已被替换。请在后来的决定上更正当前做法，避免同时恢复互斥的安排。")
        basis = row
        if action == "undo":
            # Replay the edit stack. Undo appends a snapshot, but must not
            # itself become the next undo target or two snapshots toggle.
            stack = []
            for revision in conn.execute("SELECT * FROM revision WHERE id=? ORDER BY version",(item_id,)):
                if revision["action"]=="review":
                    # The old automatic classification remains in history, not in the edit stack.
                    stack = [revision]
                elif revision["action"] == "undo":
                    if len(stack)>1:
                        stack.pop()
                else:
                    stack.append(revision)
            if len(stack) < 2:
                raise ValueError("no change to undo")
            basis = stack[-2]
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


def _journal(conn, rid, status, stamp, origin):
    seq = conn.execute("INSERT INTO relation_state(relation_id,status,recorded_at,origin) VALUES(?,?,?,?)",
                       (rid,status,stamp,origin)).lastrowid
    conn.execute("""INSERT INTO relation_basis SELECT ?,scope,
        (SELECT max(version) FROM revision WHERE id=left_id),
        (SELECT max(version) FROM revision WHERE id=right_id)
        FROM relation WHERE id=?""",(seq,rid))


def _review_id(edge, left, right):
    if left == right == 1:
        return edge["id"]
    return edge["id"] + "." + key(edge["scope"],str(left),str(right))


def propose_relation(conn, scope, left, right, reason, stamp):
    """The projection and its first journal entry belong to the worker's passage transaction."""
    rid = key(left,right)
    inserted = conn.execute("INSERT OR IGNORE INTO relation VALUES(?,?,?,?,?,?,?)",
                            (rid,scope,left,right,reason,"candidate",stamp)).rowcount
    if inserted:
        _journal(conn,rid,"candidate",stamp,"proposal")


def relations(root, *, scope, candidates=False, as_of=None, source_ids=None):
    """Read known relationship state and active endpoints at a cutoff, under present source permissions."""
    if source_ids is not None and not source_ids:
        return []
    cutoff = normalize_time(as_of) if as_of is not None else None
    status = "candidate" if candidates else "confirmed"
    date_clause = " AND julianday(prior.recorded_at)<=julianday(?)" if cutoff else ""
    with database(root) as conn:
        conn.execute("BEGIN")  # keep the edge and its two endpoints in one read snapshot
        rows = conn.execute(f"""SELECT l.id,l.scope,l.left_id,l.right_id,l.reason,s.status,s.recorded_at,
            b.scope bound_scope,b.left_version,b.right_version
            FROM relation l JOIN relation_state s ON s.seq=(
              SELECT MAX(prior.seq) FROM relation_state prior WHERE prior.relation_id=l.id{date_clause})
            JOIN relation_basis b ON b.seq=s.seq
            WHERE l.scope=? AND s.status!='rejected' ORDER BY l.id""", [*([cutoff] if cutoff else []),scope]).fetchall()
        if not rows:
            return []
        visible = {r["id"]:r["version"] for r in _read_records(root,conn,[scope],cutoff,source_ids,False)}
        result = []
        for edge in rows:
            ids = edge["left_id"],edge["right_id"]
            if not all(i in visible for i in ids):
                continue
            versions = tuple(visible[i] for i in ids)
            stale = scope != edge["bound_scope"]
            for pid,bound,current in zip(ids,(edge["left_version"],edge["right_version"]),versions):
                # Undo of a pure withdrawal restores identical words and context.
                # A replacement, reclassification or adoption always needs a new decision.
                if current < bound or conn.execute("""SELECT 1 FROM revision r JOIN revision base USING(id)
                        WHERE r.id=? AND base.version=? AND r.version>base.version AND r.version<=?
                        AND (r.action NOT IN ('retract','undo') OR r.replacement IS NOT base.replacement
                             OR r.kind!=base.kind OR r.topic!=base.topic OR r.attribution!=base.attribution
                             OR r.via_message_id IS NOT base.via_message_id)""",(pid,bound,current)).fetchone():
                    stale = True
            actual = "candidate" if stale else edge["status"]
            if actual == status:
                result.append(dict(edge,id=_review_id(edge,*versions),status=actual,
                    left_current=versions[0],right_current=versions[1],
                    reason="端点或所属项目已改变，请重新核对" if stale else edge["reason"]))
        return result


def decide_relation(root, *, scope, relation_id, confirm):
    if not isinstance(confirm, bool):
        raise ValueError("confirmation must be boolean")
    with database(root) as conn, db.transaction(conn):
        state = "confirmed" if confirm else "rejected"
        rid = relation_id.partition(".")[0]
        old = conn.execute("SELECT * FROM relation WHERE id=? AND scope=?",(rid,scope)).fetchone()
        if old is None:
            raise ValueError("unknown relationship in authorized scope")
        heads = [conn.execute("SELECT version,status FROM revision WHERE id=? ORDER BY version DESC LIMIT 1",
                              (old[k],)).fetchone() for k in ("left_id","right_id")]
        if any(not h or h["status"]!="active" for h in heads):
            raise ValueError("inactive relation endpoint")
        versions = tuple(h["version"] for h in heads)
        if _review_id(old,*versions) != relation_id:
            raise ValueError("relationship changed; review the current endpoints")
        prior = conn.execute("""SELECT b.scope,b.left_version,b.right_version FROM relation_basis b
            JOIN relation_state s USING(seq) WHERE s.relation_id=? ORDER BY seq DESC LIMIT 1""",(rid,)).fetchone()
        if old["status"] != state or not prior or tuple(prior)!=(scope,*versions):
            # A repeated request is a no-op. A wall-clock rollback cannot date a reversal before its predecessor.
            stamp = max(utc_now(), normalize_time(old["recorded_at"]))
            conn.execute("UPDATE relation SET status=?,recorded_at=? WHERE id=?", (state,stamp,rid))
            _journal(conn,rid,state,stamp,"decision")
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
            conn.execute("INSERT OR IGNORE INTO suppressed_turn SELECT uid FROM passage WHERE id=?",(dep["id"],))
            conn.execute("DELETE FROM passage WHERE id=?",(dep["id"],))
        return conn.execute("DELETE FROM unit WHERE scope=? AND source_id=?", (scope,source_id)).rowcount


def purge_scope(root, *, scope):
    with database(root) as conn, db.transaction(conn):
        conn.execute("DELETE FROM budget_pause WHERE scope=?",(scope,))
        return conn.execute("DELETE FROM unit WHERE scope=?", (scope,)).rowcount


def resume_maintenance(root, *, scope):
    with database(root) as conn, db.transaction(conn):
        return conn.execute("DELETE FROM budget_pause WHERE scope=?",(scope,)).rowcount
