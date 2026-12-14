"""Selective deletion for the personal edition, with durable retry and import suppression."""
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path

from . import maintenance,policy
from .capture import spool
from .core import db, vault
from .core.history import SQLiteHistoryStore


def _clean_spools(root,sid):
    for path in spool.spool_files(root):
        # Exclusive descriptor lock also serializes new hook appends.
        with path.open("r+b") as stream:
            if not spool._lock_fd(stream.fileno(),True):
                raise RuntimeError("capture spool busy; retry forgetting")
            stream.seek(0)
            lines = stream.readlines()
            offset = spool.watermark(path)
            cleaned = []
            for line in lines:
                try:
                    record = json.loads(line)
                except ValueError:
                    if sid.encode() in line:
                        raise ValueError("damaged capture spool contains source ID; use full profile erasure")
                    record = {}
                if record.get("session_id") != sid:
                    cleaned.append(line)
            if len(cleaned)!=len(lines):
                # Mark from zero first. A crash before completion replays retained rows idempotently.
                spool.set_watermark(path,0)
                # Keep the byte length and offsets of all other records: overwrite matching rows
                # with whitespace instead of shifting the spool or buffering an in-place truncation.
                stream.seek(0)
                kept = 0
                for line in lines:
                    if kept<len(cleaned) and line==cleaned[kept]:
                        stream.seek(len(line),1)
                        kept+=1
                    else:
                        stream.write(b" "*(len(line)-1)+b"\n")
                stream.flush()
                os.fsync(stream.fileno())
                spool.set_watermark(path,offset)


def _forget_working(root, mids):
    """Delete only records grounded in the erased source. The new reader never queries working.db."""
    if not (root/"working.db").is_file():
        return
    with closing(db.open_store("working",root)) as working:
        working.execute("PRAGMA secure_delete=ON")
        with db.transaction(working):
            working.execute("CREATE TEMP TABLE erased(mid TEXT PRIMARY KEY)")
            working.executemany("INSERT INTO erased VALUES(?)",((m,) for m in mids))
            working.execute("""UPDATE work_thread SET goal_text=NULL,goal_basis=NULL,goal_message_id=NULL
                               WHERE tenant_id='local' AND goal_message_id IN erased""")
            for table,field in (("live_decision","message_id"),("version_feedback","message_id"),
                                ("side_topic","opened_at_message")):
                working.execute(f"DELETE FROM {table} WHERE tenant_id='local' AND {field} IN erased")
        if working.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0]:
            raise RuntimeError("working store busy; retry source deletion")


def forget_source(root,project,sid):
    from .operations import running
    root=Path(root)
    lock=spool.try_lock(spool.lock_path(root))
    if lock is None:
        raise RuntimeError("capture is busy; retry source deletion")
    try:
        if running(root):
            raise RuntimeError("stop the maintenance worker before source deletion")
        with SQLiteHistoryStore(root) as store:
            conn=store.conn
            info=store.get_source_info(sid)
            with policy.settings(root) as profile:
                prior=profile.execute("SELECT 1 FROM forgotten WHERE project=? AND source=?",(project,sid)).fetchone()
            if (info is None and not prior) or (info and info["scope"]!=project):
                raise ValueError("unknown source in this project")
            # v1 historical gates can retain literal quotations in append-only events. A partial
            # deletion there would break replay or leave archived text mislabelled as erased.
            if (root/"memory.db").exists():
                with closing(vault.connect(root/"memory.db",root=root)) as memory:
                    vault.attach(memory,root,root/"history.db","hist")
                    if memory.execute("""SELECT 1 FROM event e JOIN hist.message m ON
                        instr(e.payload,m.id)>0 WHERE m.source_id=? LIMIT 1""",(sid,)).fetchone():
                        raise ValueError("legacy event log retains evidence for this source; use full profile erasure for these records")
            purge="forget-"+hashlib.sha256((project+"/"+sid).encode()).hexdigest()
            with policy.settings(root) as profile:
                profile.execute("INSERT OR IGNORE INTO forgotten VALUES(?,?)",(project,sid))
                policy.invalidate(profile,project)
            _forget_working(root,[r[0] for r in conn.execute(
                "SELECT id FROM message WHERE source_id=? AND tenant_id='local'",(sid,))])
            with db.transaction(conn):
                conn.execute("""CREATE TRIGGER IF NOT EXISTS forgotten_source_no_insert BEFORE INSERT ON source
                    WHEN EXISTS(SELECT 1 FROM purge_authorization WHERE tenant_id=NEW.tenant_id
                      AND target_table='source' AND target_id=NEW.id AND purge_id LIKE 'forget-%')
                    BEGIN SELECT RAISE(ABORT,'this source has been forgotten'); END""")
                targets=[("source",sid)]
                for table in ("message","work_event"):
                    targets.extend((table,r[0]) for r in conn.execute(f"SELECT id FROM {table} WHERE source_id=? AND tenant_id='local'",(sid,)))
                targets.extend(("blob",r[0]) for r in conn.execute("""SELECT DISTINCT snapshot_sha256 FROM work_event w
                    WHERE source_id=? AND snapshot_sha256 IS NOT NULL AND NOT EXISTS
                    (SELECT 1 FROM work_event other WHERE other.source_id!=? AND other.snapshot_sha256=w.snapshot_sha256)""",(sid,sid)))
                targets.extend(("reconciliation",r[0]) for r in conn.execute("""SELECT id FROM reconciliation WHERE
                    reported_message_id IN (SELECT id FROM message WHERE source_id=?) OR
                    verbatim_message_id IN (SELECT id FROM message WHERE source_id=?)""",(sid,sid)))
                store.authorize_purge(purge,targets)
            store.purge_authorized(purge)
            maintenance.purge_source(root,scope=project,source_id=sid)
            if (root/"index.db").exists():
                with closing(db.open_store("index",root)) as idx,db.transaction(idx):
                    idx.execute("DELETE FROM history_vectors WHERE exchange_id IN (SELECT exchange_id FROM history_keys WHERE source_id=?)",(sid,))
                    idx.execute("DELETE FROM history_keys WHERE source_id=?",(sid,))
            _clean_spools(root,sid)
            with policy.settings(root) as profile:
                profile.execute("DELETE FROM selected WHERE project=? AND source=?",(project,sid))
                profile.execute("DELETE FROM reader_source WHERE source=?",(sid,))
            return {"status":"forgotten","source_id":sid,"retained":["source identifier to prevent re-import","external backups","original host records","previously delivered copies"]}
    finally:
        spool.unlock(lock)
