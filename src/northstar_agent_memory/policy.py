"""Trusted local profile configuration. Connectors bind a project and session outside tool input."""
from __future__ import annotations

from contextlib import closing, contextmanager
from pathlib import Path
import sqlite3

from .capture.scope import project_id
from .core import reader_handles, vault


@reader_handles.reuse("profile.db", commit=True)
@contextmanager
def settings(root):
    root = Path(root)
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    with closing(vault.connect(root / "profile.db",root=root,timeout=15)) as db:
        db.row_factory = vault.row_factory(db)
        db.execute("PRAGMA foreign_keys=ON")
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        # Unconsumed opportunities are disposable. They confer no authority.
        if "task_veto" not in tables:
            db.execute("""CREATE TABLE IF NOT EXISTS task_veto(
                project TEXT,reader TEXT,source TEXT,instance TEXT,reason TEXT,
                PRIMARY KEY(project,reader,source,instance,reason))""")
        if "course_notice" not in tables:
            db.execute("""CREATE TABLE IF NOT EXISTS course_notice(
                project TEXT,reader TEXT,source TEXT,turn TEXT,version TEXT,created REAL,
                last_signal TEXT,used INTEGER,PRIMARY KEY(project,reader,source))""")
        if {"read_conversation","read_receipt"} & tables:
            # CREATE IF NOT EXISTS here could silently replace lost exclusions
            # with an empty allow-all policy. A partial profile is unavailable.
            if not {"project","muted","reader_mute","read_conversation","read_receipt","reader_filter",
                    "reader_source","selected","preferences","control_epoch","forgotten","grants"} <= tables:
                raise RuntimeError("读取权限记录不完整，请检查本地资料库。")
            with db:
                yield db
            return
        db.executescript("""
            BEGIN IMMEDIATE;
            CREATE TABLE IF NOT EXISTS project(id TEXT PRIMARY KEY,path TEXT NOT NULL,name TEXT NOT NULL,
                capture INTEGER NOT NULL DEFAULT 1,update_on INTEGER NOT NULL DEFAULT 1,read_on INTEGER NOT NULL DEFAULT 1);
            CREATE TABLE IF NOT EXISTS muted(project TEXT,session TEXT,PRIMARY KEY(project,session));
            CREATE TABLE IF NOT EXISTS reader_mute(
                project TEXT, reader TEXT, native_session TEXT, turn TEXT,
                PRIMARY KEY(project,reader,native_session,turn));
            CREATE TABLE IF NOT EXISTS read_conversation(
                project TEXT, reader TEXT, source TEXT, host TEXT, head TEXT, seen REAL, ended INTEGER, instance TEXT,
                PRIMARY KEY(project,reader,source));
            CREATE TABLE IF NOT EXISTS read_receipt(
                project TEXT, reader TEXT, source TEXT, turn TEXT, phase TEXT, restriction TEXT,
                PRIMARY KEY(project,reader,source,turn));
            CREATE INDEX IF NOT EXISTS active_reads ON read_receipt(project,reader,source,turn)
                WHERE phase IN ('open','finishing');
            CREATE TABLE IF NOT EXISTS grants(owner TEXT,other TEXT,PRIMARY KEY(owner,other));
            CREATE TABLE IF NOT EXISTS selected(project TEXT,source TEXT,PRIMARY KEY(project,source));
            CREATE TABLE IF NOT EXISTS reader_filter(project TEXT,reader TEXT,restricted INTEGER NOT NULL,
                generation INTEGER NOT NULL,PRIMARY KEY(project,reader));
            CREATE TABLE IF NOT EXISTS reader_source(project TEXT,reader TEXT,source TEXT,
                PRIMARY KEY(project,reader,source),FOREIGN KEY(project,reader) REFERENCES reader_filter(project,reader));
            CREATE TABLE IF NOT EXISTS preferences(project TEXT,key TEXT,value TEXT,PRIMARY KEY(project,key));
            CREATE TABLE IF NOT EXISTS notice(project TEXT,session TEXT,id TEXT,created REAL,accepted INTEGER DEFAULT 0,
                PRIMARY KEY(project,session,id));
            CREATE TABLE IF NOT EXISTS signal(project TEXT,kind TEXT,n INTEGER,PRIMARY KEY(project,kind));
            CREATE TABLE IF NOT EXISTS forgotten(project TEXT,source TEXT,PRIMARY KEY(project,source));
            CREATE TABLE IF NOT EXISTS control_epoch(project TEXT PRIMARY KEY,generation INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS direction_offer(
                project TEXT,reader TEXT,source TEXT,offer TEXT,digest TEXT,created REAL,used INTEGER,
                PRIMARY KEY(project,reader,source));
            COMMIT;
        """)
        with db:
            yield db


def register(root, path):
    path = Path(path).expanduser().resolve(strict=True)
    if not path.is_dir():
        raise ValueError("register a project directory")
    project = project_id(path,data_root=root)
    with settings(root) as db:
        db.execute("INSERT OR IGNORE INTO project(id,path,name) VALUES(?,?,?)",(project,str(path),path.name))
    return project


def projects(root):
    with settings(root) as db:
        return [dict(r) for r in db.execute("SELECT * FROM project ORDER BY name,id")]


_COLUMNS = {"capture":"capture","update":"update_on","read":"read_on"}


def invalidate(db, project):
    """An intervening denial matters even if access is restored before delivery."""
    db.execute("""INSERT INTO control_epoch VALUES(?,1) ON CONFLICT(project)
                  DO UPDATE SET generation=generation+1""",(project,))
    db.execute("DELETE FROM direction_offer WHERE project=?",(project,))
    db.execute("DELETE FROM course_notice WHERE project=?",(project,))
    db.execute("DELETE FROM notice WHERE project=?",(project,))


def enabled(root, project, control, session="default"):
    if isolated(root):
        return False
    if control == "read":
        from .maintenance import gated_scope_held
        if gated_scope_held(root,project):
            return False
    with settings(root) as db:
        db.execute("BEGIN")
        row = db.execute(f"SELECT {_COLUMNS[control]} FROM project WHERE id=?", (project,)).fetchone()
        if not row or not row[0]:
            return False
        if control != "read":
            return True
        from .read_access import blocked
        return not blocked(db,project,session)


def isolated(root):
    return any((Path(root)/marker).exists() for marker in ("restore.quarantine","backup-manifest.json"))


def mute_host_turn(root, project, reader, native_session, turn, *, whole_session=False):
    """A trusted callback requests an exclusion. Overlapping conversations abstain conservatively."""
    with settings(root) as db:
        db.execute("INSERT OR IGNORE INTO reader_mute VALUES(?,?,?,?)",
                   (project, reader, native_session, "" if whole_session else turn))
        invalidate_reader(db,project,reader)


def invalidate_reader(db,project,reader):
    # A denial and a subsequent restoration must still invalidate earlier work.
    db.execute("""INSERT INTO reader_filter VALUES(?,?,0,1) ON CONFLICT(project,reader)
                  DO UPDATE SET generation=generation+1""", (project, reader))
    db.execute("DELETE FROM direction_offer WHERE project=? AND reader=?", (project, reader))
    db.execute("DELETE FROM course_notice WHERE project=? AND reader=?", (project, reader))
    db.execute("DELETE FROM notice WHERE project=? AND session=?", (project, reader))


def finish_host_turn(root, project, reader, native_session, turn=None):
    """Release an internal runner's exclusion. Native hooks use read_access instead."""
    with settings(root) as db:
        if turn is None:
            db.execute("DELETE FROM reader_mute WHERE project=? AND reader=? AND native_session=?",
                       (project, reader, native_session))
        else:
            db.execute("DELETE FROM reader_mute WHERE project=? AND reader=? AND native_session=? AND turn=?",
                       (project, reader, native_session, turn))


def set_control(root, project, control, value, *, session=None):
    column = _COLUMNS[control]
    with settings(root) as db:
        if not db.execute("SELECT 1 FROM project WHERE id=?", (project,)).fetchone():
            raise ValueError("unknown project")
        if session is None:
            invalidate(db,project)
            db.execute(f"UPDATE project SET {column}=? WHERE id=?", (int(bool(value)), project))
        elif control != "read":
            raise ValueError("only read can be set per session")
        elif value:
            db.execute("DELETE FROM muted WHERE project=? AND session=?", (project,session))
        else:
            db.execute("INSERT OR IGNORE INTO muted VALUES(?,?)", (project,session))
        if session is not None:
            invalidate_reader(db,project,session)
    if value and control == "update" and session is None and (Path(root)/"notebook.db").exists():
        from .maintenance import resume_maintenance, reconcile_selection
        resume_maintenance(root,scope=project)
        reconcile_selection(root,scope=project)


def grant(root, project, other, allow=True):
    with settings(root) as db:
        for item in (project,other):
            if not db.execute("SELECT 1 FROM project WHERE id=?", (item,)).fetchone():
                raise ValueError("unknown project")
        invalidate(db, project)
        if allow:
            db.execute("INSERT OR IGNORE INTO grants VALUES(?,?)", (project,other))
        else:
            db.execute("DELETE FROM grants WHERE owner=? AND other=?", (project,other))


def authorized(root, project, requested, session):
    if not enabled(root,project,"read",session):
        return []
    with settings(root) as db:
        allowed = {project, *(r[0] for r in db.execute("SELECT other FROM grants WHERE owner=?",(project,)))}
    if any(p not in allowed for p in requested):
        raise PermissionError("source project outside the granted scope")
    return [p for p in requested if enabled(root,p,"read",session)]


def select_sources(root,project,sources,*,reader=None):
    """Narrow a specific reader, or set the project-wide policy used for maintenance and all readers."""
    if reader is not None and (not isinstance(reader,str) or not reader.strip()):
        raise ValueError("supply a nonempty reader binding")
    with settings(root) as db:
        if not db.execute("SELECT 1 FROM project WHERE id=?",(project,)).fetchone():
            raise ValueError("unknown project")
        if reader is None:
            db.execute("DELETE FROM direction_offer WHERE project=?",(project,))
            db.execute("DELETE FROM course_notice WHERE project=?",(project,))
            db.execute("DELETE FROM notice WHERE project=?",(project,))
        else:
            db.execute("DELETE FROM direction_offer WHERE project=? AND reader=?",(project,reader))
            db.execute("DELETE FROM course_notice WHERE project=? AND reader=?",(project,reader))
            db.execute("DELETE FROM notice WHERE project=? AND session=?",(project,reader))
        db.execute("""INSERT INTO reader_filter VALUES(?,?,?,1) ON CONFLICT(project,reader) DO UPDATE SET
                      restricted=excluded.restricted,generation=generation+1""",(project,reader or "",int(sources is not None)))
        if reader is None:
            db.execute("DELETE FROM selected WHERE project=?", (project,))
            db.execute("INSERT OR REPLACE INTO preferences VALUES(?, 'source_filter', ?)", (project, str(int(sources is not None))))
            db.executemany("INSERT OR IGNORE INTO selected VALUES(?,?)", ((project,s) for s in sources or []))
        else:
            db.execute("DELETE FROM reader_source WHERE project=? AND reader=?", (project,reader))
            db.executemany("INSERT OR IGNORE INTO reader_source VALUES(?,?,?)", ((project,reader,s) for s in sources or []))
    if reader is None and (Path(root)/"notebook.db").is_file():
        # A restriction can be lifted after the choice and the change were
        # maintained separately. Reconcile only under the committed policy.
        from .maintenance import reconcile_selection
        reconcile_selection(root,scope=project)


def allowed_sources(root,project,reader=None,*,bound=None):
    """Intersect the target's project filter with the target and launching binding's reader filters."""
    with settings(root) as db:
        db.execute("BEGIN")
        return sources_in(db,project,reader,bound)


def sources_in(db,project,reader,bound=None):
    flag = db.execute("SELECT value FROM preferences WHERE project=? AND key='source_filter'",(project,)).fetchone()
    filters = []
    if flag and flag[0] == "1":
        filters.append({r[0] for r in db.execute("SELECT source FROM selected WHERE project=?", (project,))})
    if reader is not None:
        for scope in {project,bound or project}:
            if db.execute("SELECT 1 FROM reader_filter WHERE project=? AND reader=? AND restricted=1",(scope,reader)).fetchone():
                filters.append({r[0] for r in db.execute("SELECT source FROM reader_source WHERE project=? AND reader=?",(scope,reader))})
    return sorted(set.intersection(*filters)) if filters else None


def reader_versions(root,project,reader):
    """Concurrency token. Include global and named binding changes even when an allowlist changes back."""
    with settings(root) as db:
        db.execute("BEGIN")
        return versions_in(db,project,reader)


def versions_in(db,project,reader):
    targets = {project,*(r[0] for r in db.execute("SELECT other FROM grants WHERE owner=?",(project,)))}
    placeholders = ",".join("?" for _ in targets)
    query = f"""SELECT project,reader,generation FROM reader_filter
                WHERE reader IN ('',?) AND project IN ({placeholders}) ORDER BY project,reader"""
    changes = db.execute(f"""SELECT project,generation FROM control_epoch
                            WHERE project IN ({placeholders}) ORDER BY project""",list(targets))
    return sorted(targets),[tuple(r) for r in db.execute(query,[reader,*targets])],[tuple(r) for r in changes]


def delivery_token(root,project,reader):
    from .maintenance.store import epochs
    auth = reader_versions(root,project,reader)
    return auth,epochs(root,auth[0])


def preference(root,project,key,default=None):
    with settings(root) as db:
        row = db.execute("SELECT value FROM preferences WHERE project=? AND key=?", (project,key)).fetchone()
        return row[0] if row else default


def signal(root,project,kind):
    with settings(root) as db:
        db.execute("INSERT INTO signal VALUES(?,?,1) ON CONFLICT(project,kind) DO UPDATE SET n=n+1",(project,kind))
