"""The six SQLite stores and how they open (MEMORY-ARCHITECTURE §2.1, §3.1).

`open_store(name)` returns one connection to `<data root>/<name>.db` with the PRAGMAs of §3.1, after applying any
pending schema migrations. Each store has one writer; this module only opens connections and keeps the rules of
the files themselves. Schema files live in `schema/`: `<store>.sql` is version 1, `<store>.<n>.sql` is version n.
"""

from __future__ import annotations

import json
import os
import plistlib
import re
import sqlite3
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator, Mapping

from northstar_agent_memory import paths
from northstar_agent_memory.core import vault
from northstar_agent_memory.core.ids import utc_now

STORES = ("history", "memory", "working", "index", "overview", "runs")
DEFAULT_TENANT = "local"  # every table carries tenant_id (§3.3)

# Full sync where a lost write would lose canonical data; the derived stores can be rebuilt (§3.1).
SYNCHRONOUS = {
    "history": "FULL",
    "memory": "FULL",
    "working": "FULL",
    "runs": "FULL",
    "index": "NORMAL",
    "overview": "NORMAL",
}
BUSY_TIMEOUT_MS = 5000

SCHEMA_DIR = Path(__file__).parent / "schema"


class EncryptionRequired(RuntimeError):
    """Real capture stays off until the data folder is encrypted at rest (PL-3, §3.1)."""


# Set this (to anything but "" or "0") only in a test run: it lets the stores open on an unencrypted volume.
TEST_MARKER = "NORTHSTAR_TEST_MODE"
_BOOT_MOUNTS = ("/", "/System/Volumes/Data")


def _fdesetup_status() -> str:
    result = subprocess.run(["/usr/bin/fdesetup", "status"], capture_output=True, text=True, timeout=10, check=True)
    return result.stdout


def _volume_device(path: Path) -> str:
    """The device node of the volume that holds `path` (or the nearest folder above it that exists), from `df`."""
    probe = path.resolve()
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    result = subprocess.run(["/bin/df", "-P", str(probe)], capture_output=True, text=True, timeout=10, check=False)
    lines = result.stdout.strip().splitlines()
    if result.returncode != 0 or len(lines) < 2 or not re.fullmatch(r"/dev/disk\d+(s\d+)*", lines[-1].split()[0]):
        raise ValueError(f"could not find the volume that holds {probe}")
    return lines[-1].split()[0]


def _diskutil(*args) -> dict[str, Any]:
    result = subprocess.run(["/usr/sbin/diskutil", *args], capture_output=True, timeout=10, check=False)
    info = plistlib.loads(result.stdout)
    if not isinstance(info, dict):
        raise ValueError("malformed diskutil response")
    if result.returncode != 0 or "Error" in info:
        raise ValueError(f"diskutil could not describe the volume: {info.get('ErrorMessage') or result.returncode}")
    return info


def _volume_info(path: Path) -> dict[str, Any]:
    """Match a mounted device to its APFS encryption state. DMG container encryption is separate."""
    device = _volume_device(path)
    info = _diskutil("info", "-plist", device)
    ident = info.get("DeviceIdentifier")
    if ident != device.removeprefix("/dev/") or not info.get("MountPoint"):
        raise ValueError("diskutil could not match the mounted profile device")
    if info.get("MountPoint") in _BOOT_MOUNTS or info.get("FilesystemType") != "apfs":
        return info
    container = info.get("APFSContainerReference", "")
    if not isinstance(container,str) or not re.fullmatch(r"disk\d+", container):
        raise ValueError("diskutil could not identify the mounted APFS container")
    data = _diskutil("apfs", "list", "-plist", container)
    containers = data.get("Containers")
    if not isinstance(containers, list):
        raise ValueError("missing APFS container inventory")
    rows = [v for c in containers if isinstance(c,dict) and c.get("ContainerReference")==container
            and isinstance(c.get("Volumes"),list) for v in c["Volumes"]
            if isinstance(v,dict) and v.get("DeviceIdentifier")==ident]
    if len(rows) != 1 or (info.get("VolumeUUID") and info["VolumeUUID"] != rows[0].get("APFSVolumeUUID")):
        raise ValueError("diskutil could not match the APFS volume in its container")
    return {**info, **{k:rows[0].get(k) for k in ("FileVault","Locked","Encryption","CryptoMigrationOn")}}


def _darwin_temp(path: Path) -> bool:
    resolved = path.resolve()
    if any(folder in resolved.parents for folder in (Path("/private/tmp"),Path("/private/var/tmp"))):
        return True
    base = Path("/private/var/folders")
    if not resolved.is_relative_to(base):
        return False
    parts = resolved.relative_to(base).parts
    return len(parts) >= 4 and parts[2] == "T"


def _windows_temp(path: Path) -> bool:
    """Only accept a child of the current user's Windows local Temp directory."""
    import ctypes
    if os.name != "nt":
        return False
    local = ctypes.create_unicode_buffer(32768)
    if ctypes.windll.shell32.SHGetFolderPathW(None, 28, None, 0, local):  # CSIDL_LOCAL_APPDATA
        return False
    return (Path(local.value) / "Temp") in path.resolve().parents


def _is_test_run(root: Path) -> bool:
    """Synthetic storage needs an explicit marker and a platform-owned temporary location."""
    if os.environ.get(TEST_MARKER) != "1":
        return False
    if sys.platform == "darwin":
        return _darwin_temp(root)
    if sys.platform == "linux":
        return any(folder in root.resolve().parents for folder in (Path("/tmp"), Path("/var/tmp")))
    return sys.platform == "win32" and _windows_temp(root)


def windows_volume_protected(root: Path) -> bool:
    """Check the actual mount point, including a junction to a different drive. Never request key protectors."""
    import ctypes
    probe = root.resolve()
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    mount = ctypes.create_unicode_buffer(32768)
    if not ctypes.windll.kernel32.GetVolumePathNameW(str(probe), mount, len(mount)):
        raise EncryptionRequired("Windows could not resolve the profile volume")
    drive = mount.value.rstrip("\\")
    if not re.fullmatch("[A-Za-z]:", drive):
        raise EncryptionRequired("enroll a local drive-letter BitLocker volume for this profile")
    ps = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    script = ("$ErrorActionPreference='Stop'; "
              f"$v=Get-BitLockerVolume -MountPoint '{drive}'; "
              "if($v.VolumeStatus -eq 'FullyEncrypted' -and $v.ProtectionStatus -eq 'On' "
              "-and $v.LockStatus -eq 'Unlocked'){exit 0}else{exit 4}")
    try:
        result = subprocess.run([str(ps), "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", script],
                                capture_output=True, timeout=15, check=False,
                                creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    except (OSError, subprocess.SubprocessError) as err:
        raise EncryptionRequired("Windows BitLocker check unavailable; run northstar capture enroll for this profile") from err
    if result.returncode not in (0,4):
        raise EncryptionRequired("Windows could not verify BitLocker; run northstar capture enroll once in an elevated terminal for this user's profile")
    return result.returncode == 0


def windows_efs_tree(root: Path) -> bool:
    """Verify a pre-existing EFS directory and all its files. Inspection never changes encryption."""
    if os.name != "nt" or not root.is_dir():
        return False
    import ctypes
    from ctypes import wintypes
    status = wintypes.DWORD()
    fn = ctypes.windll.advapi32.FileEncryptionStatusW
    fn.argtypes = [wintypes.LPCWSTR,ctypes.POINTER(wintypes.DWORD)]
    fn.restype = wintypes.BOOL
    def encrypted(path):
        return bool(fn(str(path),ctypes.byref(status)) and status.value==1)
    if not encrypted(root):
        return False
    def reraises(error):
        raise error
    try:
        for parent,dirs,files in root.walk(on_error=reraises):
            for name in [*dirs,*files]:
                path = parent/name
                if path.is_symlink() or path.is_junction() or not encrypted(path):
                    return False
    except OSError:
        return False
    return True


def windows_protection_method(root: Path) -> str:
    if windows_efs_tree(root):
        return "windows-efs-v1"
    if windows_volume_protected(root):
        return "windows-bitlocker-v1"
    raise EncryptionRequired("use a fully BitLocker-protected volume or an existing EFS-encrypted profile tree")


def require_encryption(root: Path | None = None) -> None:
    """Require platform-verified protection at this destination unless the platform's synthetic exemption applies."""
    root = paths.data_root() if root is None else root
    if _is_test_run(root):
        return
    if sys.platform == "linux":
        from .linux_storage import luks_device
        if not luks_device(root):
            raise EncryptionRequired("Linux storage protection is unverified; use northstar capture enroll --vault --create-key for a fresh local profile, --vault for an independent mounted key, or a directly mounted LUKS filesystem")
        return
    if sys.platform == "win32":
        from northstar_agent_memory.capture.spool import encryption_stamp, stamp_path, write_encryption_stamp
        if not encryption_stamp(root)[0]:
            if stamp_path(root).is_file():
                write_encryption_stamp(root)  # renew a prior enrollment only after a fresh OS check succeeds
            else:
                windows_protection_method(root)
        return
    if sys.platform != "darwin":
        raise EncryptionRequired("no storage protection provider is available for this platform")
    macos_protection_method(root)


def macos_protection_method(root: Path) -> str:
    """Return OS evidence for this destination. Unknown types/states and in-progress migrations abstain."""
    try:
        info = _volume_info(root)
        if info.get("Locked") is True:
            raise EncryptionRequired(f"the volume holding {root} is locked")
        if info.get("FilesystemType") == "apfs" and info.get("CryptoMigrationOn") in (None,False):
            if info.get("MountPoint") in _BOOT_MOUNTS:
                if _fdesetup_status().strip() == "FileVault is On.":
                    return "FileVault verified on the profile's startup volume"
            elif (info.get("FileVault") is True and info.get("Encryption") is True
                  and info.get("Locked") is False and info.get("CryptoMigrationOn") is False):
                return "verified unlocked encrypted APFS volume"
    except (OSError, subprocess.SubprocessError, ValueError, plistlib.InvalidFileException) as err:
        raise EncryptionRequired(f"could not check that {root} is encrypted: {err}") from err
    raise EncryptionRequired(
        f"{root} is not on an encrypted volume: use a FileVault-protected startup volume or a verified encrypted APFS volume"
    )


# --- starting values -----------------------------------------------------------------------------------------------


def maintenance_setting(
    section: Mapping[str, Any], key: str, default: float, *, whole: bool = False, low: float = 0, high: float | None = None,
    low_open: bool = False,
) -> float:
    """One `[maintenance]` number: the default if the key is missing, else a validated number (ValueError if not).

    `whole` wants a whole number; the value must be at least `low` (above it with `low_open`) and at most `high`."""
    value = section.get(key)
    if value is None:
        return default
    bad = isinstance(value, bool) or not isinstance(value, (int, float)) or (whole and int(value) != value)
    bad = bad or value < low or (low_open and value == low) or (high is not None and value > high)
    if bad:
        kind = "a whole number" if whole else "a number"
        span = f"from {low} to {high}" if high is not None else (f"above {low}" if low_open else f"of {low} or more")
        raise ValueError(f"[maintenance] {key} must be {kind} {span}, got {value!r}")
    return int(value) if whole else float(value)


def store_path(name: str, root: Path | None = None) -> Path:
    if name not in STORES:
        raise ValueError(f"unknown store {name!r}; expected one of {STORES}")
    return (root if root is not None else paths.data_root()) / f"{name}.db"


def blob_path(sha256: str, root: Path | None = None) -> Path:
    """`<data root>/blobs/aa/bb/<sha256>`: snapshots are named by their content hash."""
    if not re.fullmatch(r"[0-9a-f]{64}", sha256):
        raise ValueError(f"not a SHA-256 hex digest: {sha256!r}")
    base = root if root is not None else paths.data_root()
    return base / "blobs" / sha256[:2] / sha256[2:4] / sha256


def open_store(name: str, root: Path | None = None) -> sqlite3.Connection:
    """Open a store, creating and migrating it. Rows come back as sqlite3.Row.

    With no `root` the real data root is used, and then on macOS it must be on an encrypted volume (require_encryption).
    The connection is in autocommit mode: write inside `transaction(conn)`.
    """
    if root is None and not vault.enrolled():
        require_encryption()
    path = store_path(name, root)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = vault.connect(path, root=root, isolation_level=None, timeout=BUSY_TIMEOUT_MS / 1000)
    conn.row_factory = vault.row_factory(conn)
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute(f"PRAGMA synchronous={SYNCHRONOUS[name]}")
        conn.execute("PRAGMA secure_delete=ON")
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA temp_store=MEMORY")
        conn.execute(f"PRAGMA busy_timeout={BUSY_TIMEOUT_MS}")
        migrate(conn, name)
    except BaseException:
        conn.close()
        raise
    return conn


@contextmanager
def transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """BEGIN IMMEDIATE ... COMMIT, or ROLLBACK on any error. One writer at a time; no nesting."""
    if conn.in_transaction:
        raise RuntimeError("already in a transaction")
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
        conn.execute("COMMIT")  # deferred foreign keys are checked here, and a failure leaves the transaction open
    except BaseException:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise


# --- migrations ---------------------------------------------------------------------------------------------


def migration_files(name: str) -> list[tuple[int, Path]]:
    """The schema files of a store as (version, path), in order. `<name>.sql` is version 1."""
    found = []
    for path in SCHEMA_DIR.glob(f"{name}*.sql"):
        if path.name == f"{name}.sql":
            found.append((1, path))
        else:
            match = re.fullmatch(re.escape(name) + r"\.(\d+)\.sql", path.name)
            if match:
                found.append((int(match.group(1)), path))
    found.sort()
    versions = [v for v, _ in found]
    if versions != list(range(1, len(versions) + 1)):
        raise RuntimeError(f"schema files for {name} must be versions 1..n without gaps, found {versions}")
    return found


def statements(script: str) -> Iterator[str]:
    """Split a SQL script into complete statements (trigger bodies stay whole)."""
    buffer = ""
    for line in script.splitlines(keepends=True):
        buffer += line
        if sqlite3.complete_statement(buffer):
            if buffer.strip():
                yield buffer
            buffer = ""
    leftover = [line for line in buffer.splitlines() if line.strip() and not line.strip().startswith("--")]
    if leftover:
        raise ValueError(f"incomplete SQL statement: {leftover[0][:80]!r}")


_VERSION_TABLE = """CREATE TABLE IF NOT EXISTS schema_version (
  tenant_id TEXT NOT NULL DEFAULT 'local',
  store TEXT NOT NULL,
  version INTEGER NOT NULL,
  applied_at TEXT NOT NULL,
  PRIMARY KEY (store, version))"""


def current_version(conn: sqlite3.Connection, name: str) -> int:
    exists = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='schema_version'").fetchone()
    if not exists:
        return 0
    row = conn.execute("SELECT MAX(version) FROM schema_version WHERE store=?", (name,)).fetchone()
    return row[0] or 0


def migrate(conn: sqlite3.Connection, name: str) -> list[int]:
    """Apply each schema file that is not recorded yet, each in one transaction. Returns the versions applied."""
    conn.execute(_VERSION_TABLE)
    applied = []
    for version, path in migration_files(name):
        with transaction(conn):
            done = conn.execute("SELECT 1 FROM schema_version WHERE store=? AND version=?", (name, version)).fetchone()
            if done:
                continue
            for statement in statements(path.read_text(encoding="utf-8")):
                conn.execute(statement)
            conn.execute(
                "INSERT INTO schema_version (store, version, applied_at) VALUES (?, ?, ?)", (name, version, utc_now())
            )
            applied.append(version)
    return applied


# --- row history --------------------------------------------------------------------------------------------


def archive_row(conn: sqlite3.Connection, table: str, row_id: str, seq_to: int) -> bool:
    """Copy the current row of `table` into `<table>_history`, closed at `seq_to` (§2.3 row history).

    Call it before changing or deleting a current-state row. The current row's `seq_from` is the event seq at
    which that state began, and it becomes the history row's `seq_from`. Returns False if there is no such row.
    Call inside the writer's transaction.
    """
    row = conn.execute(f"SELECT * FROM {table} WHERE id = ?", (row_id,)).fetchone()
    if row is None:
        return False
    snapshot = {key: row[key] for key in row.keys()}
    columns = {r["name"] for r in conn.execute(f"PRAGMA table_info({table}_history)")}
    values: dict[str, Any] = {
        "tenant_id": row["tenant_id"],
        "id": row_id,
        "seq_from": row["seq_from"],
        "seq_to": seq_to,
        "snapshot": json.dumps(snapshot, ensure_ascii=False, sort_keys=True),
    }
    if "version" in columns and "version" in snapshot:
        values["version"] = snapshot["version"]
    names = ", ".join(values)
    marks = ", ".join("?" for _ in values)
    conn.execute(f"INSERT INTO {table}_history ({names}) VALUES ({marks})", tuple(values.values()))
    return True
