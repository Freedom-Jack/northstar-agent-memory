"""Single-user lifecycle operations. Backups are immutable verified directories."""
from __future__ import annotations

from contextlib import ExitStack, closing
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import time

from . import policy
from .capture import spool
from .core import db, vault
from .paths import state_root


_DATABASE = {".db",".sqlite",".sqlite3"}


def _plain_tree(root):
    for path in [root,*root.rglob("*")]:
        info = path.lstat()
        if path.is_symlink() or getattr(info,"st_file_attributes",0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError("private data trees cannot contain symbolic links or reparse points")
        if path.is_file() and info.st_nlink != 1:
            raise ValueError("private data trees cannot contain hard-linked files")


def _sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def _files(root):
    return sorted((p for p in root.rglob("*") if p.is_file() and p.name not in
                   {"worker.lock","worker.stop","worker.wake","worker.status.tmp","worker.status.json"} and
                   not p.name.endswith(("-shm","-wal","-journal",".lock"))),key=lambda p:p.as_posix())


def _safe_location(path):
    if any((folder / ".git").exists() for folder in [path,*path.parents]):
        raise ValueError("use a private directory outside version control")


def _copy_profile(source,dest):
    _plain_tree(source)
    protected = vault.enrolled(source)
    files = _files(source)
    before = {p:(p.stat().st_size,p.stat().st_mtime_ns) for p in files}
    # Hold a write reservation on every DB before copying any of them. Opening independent read
    # connections for the backup avoids self-deadlock. A new file or spool write invalidates this copy.
    with ExitStack() as locks:
        for path in files:
            if path.is_symlink() or not path.resolve().is_relative_to(source):
                raise ValueError("a private profile must not contain links outside its root")
            if path.suffix in _DATABASE:
                conn = locks.enter_context(closing(vault.connect(path,root=source,timeout=3)))
                conn.execute("BEGIN IMMEDIATE")
        for path in files:
            target = dest / path.relative_to(source)
            target.parent.mkdir(exist_ok=True,parents=True,mode=0o700)
            if path.suffix in _DATABASE:
                with closing(vault.connect(path,root=source)) as read:
                    if protected:
                        # SQLCipher's online backup API requires identical codec configuration.
                        # Export between separately salted encrypted files instead.
                        vault.attach(read,source,target,"snapshot")
                        read.execute("SELECT sqlcipher_export('snapshot')").fetchone()
                        for name in ("user_version","application_id"):
                            number = int(read.execute("PRAGMA main."+name).fetchone()[0])
                            read.execute(f"PRAGMA snapshot.{name}={number}")
                        read.commit()
                        read.execute("DETACH DATABASE snapshot")
                    else:
                        with closing(vault.connect(target,root=source)) as write:
                            read.backup(write)
                with closing(vault.connect(target,root=source)) as write:
                    # A snapshot has no writers. Fold all journal pages into the file so a
                    # read-only integrity check cannot leave a sidecar outside the manifest.
                    write.execute("PRAGMA journal_mode=DELETE").fetchone()
                    if write.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                        raise ValueError("database integrity check failed")
            elif protected and path.relative_to(source).as_posix() not in vault.MARKERS:
                with path.open("rb") as plain, target.open("xb") as wrapped:
                    while chunk := plain.read(1024*1024):
                        block = vault.protect(source,chunk)
                        wrapped.write(len(block).to_bytes(4,"big"))
                        wrapped.write(block)
            else:
                shutil.copyfile(path,target)
        if _files(source) != files or any((p.stat().st_size,p.stat().st_mtime_ns)!=v for p,v in before.items() if p.suffix not in {".db",".sqlite",".sqlite3"}):
            raise RuntimeError("profile changed during backup; retry while capture is idle")


def backup(root,destination):
    root,destination = Path(root).resolve(),Path(destination).resolve()
    _safe_location(destination)
    if destination.exists() or destination.is_relative_to(root) or not (root/"profile.db").is_file():
        raise ValueError("choose a new backup directory outside the initialized profile")
    destination.parent.mkdir(parents=True,exist_ok=True)
    protected = vault.enrolled(root)
    if not protected:
        db.require_encryption(destination)
    with tempfile.TemporaryDirectory(dir=destination.parent) as temp:
        stage = Path(temp)/"snapshot"
        stage.mkdir(mode=0o700)
        _copy_profile(root,stage)
        manifest = {p.relative_to(stage).as_posix():_sha(p) for p in _files(stage)}
        header = json.dumps({"format":2 if protected else 1,"sha256":manifest},indent=2).encode()
        (stage/"backup-manifest.json").write_bytes(vault.protect(root,header) if protected else header)
        verify(stage)
        stage.rename(destination)
    return {"files":len(manifest),"backup":str(destination)}


def verify(folder):
    folder = Path(folder).resolve(strict=True)
    _plain_tree(folder)
    protected = vault.enrolled(folder)
    header = (folder/"backup-manifest.json").read_bytes()
    manifest = json.loads(vault.unprotect(folder,header) if protected else header)
    actual = {p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file() and p.name!="backup-manifest.json"}
    if manifest.get("format")!=(2 if protected else 1) or actual!=set(manifest["sha256"]) or "profile.db" not in actual:
        raise ValueError("backup manifest does not match files")
    for rel in actual:
        path = folder / rel
        if path.is_symlink() or not path.resolve().is_relative_to(folder) or _sha(path)!=manifest["sha256"][rel]:
            raise ValueError("backup file failed verification")
    return manifest


_AUTHORITY_TABLES = (
    ("profile.db",("project","selected","muted","reader_mute","grants","reader_filter",
                   "reader_source","forgotten","preferences","control_epoch","read_conversation","read_receipt")),
    ("notebook.db",("unit","passage","revision","relation","relation_state","relation_basis","suppressed_turn",
                    "decision_binding","decision_scan_v1","decision_scan_v2","decision_scope_v1","workspace_membership")),
    ("history.db",("source","message","work_event","purge_authorization")),
    ("memory.db",None),
)


def _authority(root):
    """Logical rows survive SQLCipher re-export. Never trust a path stored in a backup."""
    digest = hashlib.sha256()
    for filename,tables in _AUTHORITY_TABLES:
        if not (root/filename).is_file():
            continue
        with closing(vault.connect(root/filename,root=root,read_only=True)) as conn:
            conn.execute("BEGIN")
            available = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
            for table in (available if tables is None else tables):
                if table not in available:
                    continue
                digest.update(table.encode())
                # SQLCipher export may change physical row order. Sort only row digests in memory.
                for h in sorted(hashlib.sha256(repr(tuple(row)).encode()).digest()
                                for row in conn.execute('SELECT * FROM "' + table.replace('"','""') + '"')):
                    digest.update(h)
    return digest.digest()


def _reserve_matching_authority(stage, trusted, locks):
    """Let revocations commit during hashing. Reserve publication only if no writer intervened."""
    expected = _authority(stage)

    def identities():
        files = {}
        for name,_ in sorted(_AUTHORITY_TABLES):
            if (trusted/name).is_file():
                info = (trusted/name).stat()
                files[name] = (info.st_dev,info.st_ino)
        return files

    files = identities()
    if "profile.db" not in files:
        return False
    watched = []
    for name in files:
        conn = locks.enter_context(closing(vault.connect(trusted/name,root=trusted,timeout=0)))
        watched.append((conn,conn.execute("PRAGMA data_version").fetchone()[0]))
    if _authority(trusted) != expected:
        return False
    # data_version is meaningful only on the same connection. Reserve writers in
    # backup order without waiting, and retain the reservations through rename.
    for conn,version in watched:
        try:
            conn.execute("BEGIN IMMEDIATE")
        except conn.OperationalError:
            return False
        if conn.execute("PRAGMA data_version").fetchone()[0] != version:
            return False
    return files == identities() and not policy.isolated(trusted)


def restore(folder,dest,*,current=None):
    folder,dest = Path(folder).resolve(),Path(dest).resolve()
    _safe_location(dest)
    if dest.exists() or dest.is_relative_to(folder):
        raise ValueError("restore to a new data directory; the current profile stays available")
    manifest = verify(folder)
    dest.parent.mkdir(parents=True,exist_ok=True)
    protected = manifest["format"]==2
    if not protected:
        db.require_encryption(dest)
    with tempfile.TemporaryDirectory(dir=dest.parent) as temp, ExitStack() as locks:
        stage = Path(temp)/"restored"
        stage.mkdir(mode=0o700)
        for rel,digest in manifest["sha256"].items():
            target = stage / rel
            target.parent.mkdir(parents=True,exist_ok=True)
            if _sha(folder/rel)!=digest:
                raise ValueError("restore verification failed")
            if protected and rel not in vault.MARKERS and target.suffix not in _DATABASE:
                with (folder/rel).open("rb") as wrapped, target.open("xb") as plain:
                    while size := wrapped.read(4):
                        length=int.from_bytes(size,"big")
                        if len(size)!=4 or not 0<length<=2*1024*1024:
                            raise ValueError("invalid protected snapshot block")
                        plain.write(vault.unprotect(folder,wrapped.read(length)))
            else:
                shutil.copyfile(folder/rel,target)
                if _sha(target)!=digest:
                    raise ValueError("restore verification failed")
        if protected:
            vault.verify(stage)
        trusted = Path(current).resolve() if current is not None else None
        ready = bool(trusted and trusted != folder and not policy.isolated(trusted)
                     and not policy.isolated(stage) and _reserve_matching_authority(stage,trusted,locks))
        # Discard pending approvals even for an exact restore. Restore never resumes actions.
        with policy.settings(stage) as conn:
            conn.execute("DELETE FROM direction_offer")
            conn.execute("DELETE FROM course_notice")
            conn.execute("DELETE FROM notice")
            if not ready:
                (stage/"restore.quarantine").write_text("No matching current authority. Offline inspection only.\n")
                conn.execute("UPDATE project SET read_on=0,capture=0,update_on=0")
        stage.rename(dest)
    return {"restored":str(dest),"files":len(manifest["sha256"]),"quarantined":not ready}


def legacy_sources(root):
    from .core.history import SQLiteHistoryStore
    with SQLiteHistoryStore(root) as store:
        return [dict(r) for r in store.conn.execute("SELECT id,project,scope,app FROM source WHERE tenant_id='local' ORDER BY id")
                if not any(p["id"] == r["scope"] for p in policy.projects(root))]


def claim_legacy(root,project,source_id):
    """A deliberate local rebind of one quarantined legacy source; retain authorship, originals and audit."""
    from .core.history import SQLiteHistoryStore
    from .maintenance import gated_scope_held
    if project not in {p["id"] for p in policy.projects(root)}:
        raise ValueError("register the destination project first")
    with SQLiteHistoryStore(root) as store, db.transaction(store.conn):
        conn = store.conn
        source = store.get_source_info(source_id)
        if not source:
            raise ValueError("unknown source")
        if gated_scope_held(root,source["scope"]) or gated_scope_held(root,project):
            raise ValueError("a held scope must be released before binding a legacy source")
        if source["scope"] == project:
            return {"id":source_id,"scope":project}
        import re
        if not source["scope"].startswith("project:") or re.fullmatch(r"project:[a-f0-9]{32}",source["scope"]):
            raise ValueError("only legacy named project scopes can be rebound")
        trigger = conn.execute("SELECT sql FROM sqlite_master WHERE type='trigger' AND name='source_identity_frozen'").fetchone()[0]
        conn.execute("CREATE TABLE IF NOT EXISTS scope_migration(source_id TEXT PRIMARY KEY,old_scope TEXT,new_scope TEXT,at TEXT)")
        conn.execute("DROP TRIGGER source_identity_frozen")
        conn.execute("UPDATE source SET scope=? WHERE id=? AND tenant_id='local'",(project,source_id))
        conn.execute(trigger)
        conn.execute("INSERT INTO scope_migration VALUES(?,?,?,?)",(source_id,source["scope"],project,datetime.now(timezone.utc).isoformat()))
    return {"id":source_id,"scope":project}


def rebuild(root):
    """Rebuild SQL indexes of the live notebook and validate every authoritative SQLite store."""
    from .maintenance.store import database,SCHEMA
    checked = []
    with database(root) as conn,db.transaction(conn):
        for stmt in db.statements(SCHEMA):
            if stmt.lstrip().startswith("CREATE INDEX"):
                conn.execute(stmt)
        for row in conn.execute("SELECT name FROM main.sqlite_master WHERE type='index' AND sql IS NOT NULL").fetchall():
            name = row[0].replace('"','""')
            conn.execute(f'REINDEX main."{name}"')
    for path in Path(root).glob("*.db"):
        with closing(vault.connect(path,root=root,read_only=True)) as conn:
            if conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise ValueError(f"restore {path.name} from a verified backup")
        checked.append(path.name)
    return {"rebuilt":"notebook indexes","verified":checked}


def worker(root, interval=15, *, resume=False):
    from .product import after_capture
    root = Path(root)
    if policy.isolated(root):
        raise PermissionError("offline recovery copy")
    root.mkdir(parents=True,exist_ok=True)
    fd = spool.try_lock(root/"worker.lock")
    if fd is None:
        return
    try:
        if resume:
            (root/"worker.stop").unlink(missing_ok=True)
        while not (root/"worker.stop").exists():
            (root/"worker.wake").unlink(missing_ok=True)
            status = {}
            for project in policy.projects(root):
                try:
                    status[project["id"]] = after_capture(root,project["id"]) if (root/"history.db").is_file() else {"status":"idle"}
                except Exception as err:
                    status[project["id"]] = {"status":"error","error":type(err).__name__}
            status_folder=state_root(root)
            status_folder.mkdir(parents=True,mode=0o700,exist_ok=True)
            path = status_folder/"worker.status.json"
            tmp = path.with_suffix(".tmp")
            # The profile-wide writer lock and the profile-specific state directory
            # give this publisher exclusive use of the staging filename. Do not follow
            # a stale link left there; status is readable only by the current user.
            tmp.unlink(missing_ok=True)
            fd_status = os.open(tmp,os.O_WRONLY | os.O_CREAT | os.O_EXCL,0o600)
            with os.fdopen(fd_status,"w",encoding="utf-8") as handle:
                json.dump({"pid":os.getpid(),"when":time.time(),"projects":status},handle)
            os.replace(tmp,path)
            until = time.monotonic()+interval
            while time.monotonic()<until and not (root/"worker.stop").exists() and not (root/"worker.wake").exists():
                time.sleep(.2)
    finally:
        spool.unlock(fd)


def running(root):
    return spool.lock_held(Path(root)/"worker.lock")


def start(root):
    root = Path(root)
    if policy.isolated(root):
        raise PermissionError("offline recovery copy")
    if running(root):
        return {"running":True}
    (root/"worker.stop").unlink(missing_ok=True)
    proc = subprocess.Popen([sys.executable,"-I","-m","northstar_agent_memory.runtime_cli","worker",str(root)],
               cwd=root,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
               creationflags=subprocess.CREATE_NO_WINDOW if os.name=="nt" else 0,start_new_session=os.name!="nt")
    for _ in range(100):
        if running(root):
            return {"running":True,"pid":proc.pid}
        if proc.poll() is not None:
            break
        time.sleep(.05)
    raise RuntimeError("worker did not start; run the worker in the foreground for diagnostics")


def stop(root):
    if running(root):
        (Path(root)/"worker.stop").touch()
        for _ in range(150):
            if not running(root):
                break
            time.sleep(.1)
    return {"running":running(root)}


def forget(root, confirmation):
    """Erase this entire stopped profile, including derived data, caches inside it and the legacy spool."""
    root = Path(root)
    from . import paths
    configured_linux = sys.platform == "linux" and root.absolute() == paths.data_root().absolute()
    configured_mac = (sys.platform == "darwin" and not os.environ.get("NORTHSTAR_HOME")
                      and root.absolute() == paths.data_root().absolute()
                      and root.resolve() == Path.home().resolve() / "Library" / "Application Support" / "Northstar")
    eligible = root.name == "data" or configured_linux or configured_mac
    if (not eligible or root.is_symlink() or root.is_junction()
            or root.resolve() in (Path.home().resolve(),Path(root.anchor))):
        raise ValueError("erase requires the initialized Northstar data subdirectory")
    root = root.resolve()
    if confirmation!="ERASE-NORTHSTAR" or not (root/"profile.db").is_file():
        raise ValueError("explicit ERASE-NORTHSTAR confirmation and an initialized profile required")
    if running(root) or spool.lock_held(spool.lock_path(root)):
        raise ValueError("stop the worker and disconnect writers before erasing")
    # Refuse broader directory trees even when a stray profile.db exists.
    _safe_location(root)
    _plain_tree(root)
    known_dirs = {"blobs","capture","spool","harness-cwd","harness-config","eval","models"}
    known_files = {"profile.db","notebook.db","worker.status.json","worker.status.tmp","worker.stop","worker.lock",
                   "worker.wake","settings.toml",*vault.MARKERS,*[name+".db" for name in db.STORES]}
    for path in root.iterdir():
        base=path.name.removesuffix("-wal").removesuffix("-shm").removesuffix("-journal")
        if (path.is_dir() and path.name not in known_dirs) or (path.is_file() and base not in known_files):
            raise ValueError("profile contains an unrecognized entry; move it somewhere safe before erasing: "+path.name)
    with closing(vault.connect(root/"profile.db",root=root,read_only=True)) as conn:
        conn.execute("SELECT id,path FROM project LIMIT 1").fetchall()
    if sys.platform == "linux" and not os.environ.get("NORTHSTAR_HOME") and configured_linux:
        state = paths.state_root(root)
        if state != root and state.exists():
            if state.resolve() != state.absolute() or state.stat().st_uid != os.geteuid():
                raise ValueError("cannot verify ownership of external Northstar worker status")
            status_files = [state/name for name in ("worker.status.json", "worker.status.tmp")]
            for file in status_files:
                if os.path.lexists(file) and (file.is_symlink() or not file.is_file() or file.stat().st_nlink != 1):
                    raise ValueError("unrecognized entry at external worker status path")
            for file in status_files:
                file.unlink(missing_ok=True)
        modern, legacy = paths._linux_locations()
        if root == legacy.resolve() and modern.is_symlink() and modern.resolve() == root:
            modern.unlink()
    shutil.rmtree(root)
    return {"erased":str(root),"retained":["external backups","original host conversations","already delivered context"]}
