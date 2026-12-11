"""Trusted local profile configuration. Connectors bind a project and session outside tool input."""
from __future__ import annotations

from contextlib import closing, contextmanager
from pathlib import Path
import sqlite3

from .capture.scope import project_id
from .core import vault


@contextmanager
def settings(root):
    root = Path(root)
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    with closing(vault.connect(root / "profile.db",root=root,timeout=15)) as db:
        db.row_factory = vault.row_factory(db)
        db.executescript("""
            PRAGMA foreign_keys=ON;
            CREATE TABLE IF NOT EXISTS project(id TEXT PRIMARY KEY,path TEXT NOT NULL,name TEXT NOT NULL,
                capture INTEGER NOT NULL DEFAULT 1,update_on INTEGER NOT NULL DEFAULT 1,read_on INTEGER NOT NULL DEFAULT 1);
            CREATE TABLE IF NOT EXISTS muted(project TEXT,session TEXT,PRIMARY KEY(project,session));
            CREATE TABLE IF NOT EXISTS reader_mute(
                project TEXT, reader TEXT, native_session TEXT, turn TEXT,
                PRIMARY KEY(project,reader,native_session,turn));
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


def enabled(root, project, control, session="default"):
    if control == "read":
        from .maintenance import gated_scope_held
        if gated_scope_held(root,project):
            return False
    with settings(root) as db:
        row = db.execute(f"SELECT {_COLUMNS[control]} FROM project WHERE id=?", (project,)).fetchone()
        if not row or not row[0]:
            return False
        if control != "read":
            return True
        return not db.execute(
            "SELECT 1 FROM muted WHERE project=? AND session=? UNION ALL "
            "SELECT 1 FROM reader_mute WHERE project=? AND reader=? LIMIT 1",
            (project,session,project,session)).fetchone()


def mute_host_turn(root, project, reader, native_session, turn, *, whole_session=False):
    """A trusted callback requests an exclusion. Overlapping conversations abstain conservatively."""
    with settings(root) as db:
        db.execute("INSERT OR IGNORE INTO reader_mute VALUES(?,?,?,?)",
                   (project, reader, native_session, "" if whole_session else turn))


def finish_host_turn(root, project, reader, native_session, turn=None):
    """A real Stop/Interrupt releases one turn. SessionEnd releases only that conversation's leases."""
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
            db.execute(f"UPDATE project SET {column}=? WHERE id=?", (int(bool(value)), project))
        elif control != "read":
            raise ValueError("only read can be set per session")
        elif value:
            db.execute("DELETE FROM muted WHERE project=? AND session=?", (project,session))
            db.execute("DELETE FROM reader_mute WHERE project=? AND reader=?", (project, session))
        else:
            db.execute("INSERT OR IGNORE INTO muted VALUES(?,?)", (project,session))
    if value and control == "update" and session is None and (Path(root)/"notebook.db").exists():
        from .maintenance.store import resume_maintenance
        resume_maintenance(root,scope=project)


def grant(root, project, other, allow=True):
    with settings(root) as db:
        for item in (project,other):
            if not db.execute("SELECT 1 FROM project WHERE id=?", (item,)).fetchone():
                raise ValueError("unknown project")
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
        db.execute("""INSERT INTO reader_filter VALUES(?,?,?,1) ON CONFLICT(project,reader) DO UPDATE SET
                      restricted=excluded.restricted,generation=generation+1""",(project,reader or "",int(sources is not None)))
        if reader is None:
            db.execute("DELETE FROM selected WHERE project=?", (project,))
            db.execute("INSERT OR REPLACE INTO preferences VALUES(?, 'source_filter', ?)", (project, str(int(sources is not None))))
            db.executemany("INSERT OR IGNORE INTO selected VALUES(?,?)", ((project,s) for s in sources or []))
        else:
            db.execute("DELETE FROM reader_source WHERE project=? AND reader=?", (project,reader))
            db.executemany("INSERT OR IGNORE INTO reader_source VALUES(?,?,?)", ((project,reader,s) for s in sources or []))


def allowed_sources(root,project,reader=None,*,bound=None):
    """Intersect the target's project filter with the target and launching binding's reader filters."""
    with settings(root) as db:
        db.execute("BEGIN")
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
        targets = {project,*(r[0] for r in db.execute("SELECT other FROM grants WHERE owner=?",(project,)))}
        placeholders = ",".join("?" for _ in targets)
        query = f"""SELECT project,reader,generation FROM reader_filter
                    WHERE reader IN ('',?) AND project IN ({placeholders}) ORDER BY project,reader"""
        return sorted(targets),[tuple(r) for r in db.execute(query,[reader,*targets])]


def preference(root,project,key,default=None):
    with settings(root) as db:
        row = db.execute("SELECT value FROM preferences WHERE project=? AND key=?", (project,key)).fetchone()
        return row[0] if row else default


def signal(root,project,kind):
    with settings(root) as db:
        db.execute("INSERT INTO signal VALUES(?,?,1) ON CONFLICT(project,kind) DO UPDATE SET n=n+1",(project,kind))
