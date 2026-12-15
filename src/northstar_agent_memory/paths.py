"""Where Northstar keeps its files.

Personal data lives only under the data root (MEMORY-ARCHITECTURE §3.1), never in
the repository. Public benchmark downloads live under the cache root.
Set NORTHSTAR_HOME to move both roots (tests always do).
"""

from __future__ import annotations

import os
import hashlib
import sys
from pathlib import Path


def xdg_home(name, default):
    value = os.environ.get(name)
    return Path(value) if value and Path(value).is_absolute() else Path.home()/default


def _linux_locations():
    return (xdg_home("XDG_DATA_HOME",".local/share")/"northstar",
            Path.home()/"Library/Application Support/Northstar")


def _linux_root():
    modern,legacy=_linux_locations()
    for candidate in (modern,legacy):
        if os.path.lexists(candidate) and not candidate.is_dir():
            raise ValueError(f"Northstar profile path is unavailable: {candidate}")
    if legacy.exists() and modern.exists() and not modern.samefile(legacy):
        raise ValueError(f"two distinct Linux profile directories exist: {legacy} and {modern}; keep both and reconcile before starting")
    return legacy.resolve() if legacy.exists() else modern


def migrate_xdg():
    """Expose a legacy directory at the XDG location without moving, copying or merging its contents."""
    if not sys.platform.startswith("linux") or os.environ.get("NORTHSTAR_HOME"):
        raise ValueError("XDG migration applies to the default Linux profile")
    modern,legacy=_linux_locations()
    current=_linux_root()
    if not legacy.exists():
        return {"status":"xdg_default","data":str(modern)}
    if modern.exists():
        return {"status":"already_linked","data":str(current),"xdg":str(modern)}
    modern.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    try:
        modern.symlink_to(current,target_is_directory=True)
    except FileExistsError:
        if not modern.is_dir() or not modern.samefile(current):
            raise ValueError("the XDG destination changed during migration")
    return {"status":"linked","data":str(current),"xdg":str(modern)}


def data_root() -> Path:
    """The authoritative profile for this machine and user; NORTHSTAR_HOME overrides platform defaults."""
    home = os.environ.get("NORTHSTAR_HOME")
    if home:
        return Path(home) / "data"
    if sys.platform == "win32":
        legacy = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local")) / "Northstar" / "data"
        base = os.environ.get("DEV_DATA_ROOT")
        if not base:
            return legacy
        root = Path(base).expanduser()
        if not root.is_absolute() or not root.is_dir():
            raise ValueError("DEV_DATA_ROOT must be an available absolute directory")
        destination = root / "projects" / "northstar-agent-memory" / "data"
        if legacy != destination and (legacy / "profile.db").exists():
            raise ValueError("Existing Northstar profile detected. Migrate it or set NORTHSTAR_HOME explicitly.")
        return destination
    if sys.platform.startswith("linux"):
        return _linux_root()
    return Path.home() / "Library" / "Application Support" / "Northstar"


def cache_root() -> Path:
    """Public, re-downloadable data such as benchmark files."""
    home = os.environ.get("NORTHSTAR_HOME")
    if home:
        return Path(home) / "cache"
    if sys.platform == "win32":
        return data_root().parent / "cache"
    if sys.platform.startswith("linux"):
        return xdg_home("XDG_CACHE_HOME",".cache")/"northstar"
    return Path.home() / "Library" / "Caches" / "Northstar"


def state_root(profile=None):
    """Operational diagnostics. Locks stay in the canonical data directory across old and new clients."""
    profile=Path(profile) if profile is not None else data_root()
    if sys.platform.startswith("linux") and not os.environ.get("NORTHSTAR_HOME"):
        modern,legacy=_linux_locations()
        if profile.resolve()==modern.resolve() and not legacy.exists():
            profile_id = hashlib.sha256(os.fsencode(profile.resolve())).hexdigest()[:24]
            return xdg_home("XDG_STATE_HOME",".local/state")/"northstar"/profile_id
    return profile


def eval_root() -> Path:
    """Evaluation records: model-call recordings, the cost ledger, results.

    Results computed from the user's own chats are personal data, so they stay here.
    """
    configured = os.environ.get("NORTHSTAR_EVAL_HOME")
    return Path(configured).expanduser() if configured else data_root() / "eval"


def bench_root() -> Path:
    """Downloaded public benchmarks (LongMemEval and the like)."""
    return cache_root() / "bench"


def harness_cwd() -> Path:
    """The empty folder that hidden harness runs start in (DESIGN §1.4), so no project files reach a run."""
    return data_root() / "harness-cwd"


def ensure(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path

def windows_test_parent() -> Path:
    """Use a dedicated scratch tree from the signed-in user's persistent Windows settings.

    Process TEMP, TMPDIR and NORTHSTAR_HOME must not grant a test exception to a real profile.
    """
    import ctypes
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
            value, _ = winreg.QueryValueEx(key, "DEV_DATA_ROOT")
    except FileNotFoundError:
        value = ""
    if value:
        root = Path(value)
        if not root.is_absolute() or not root.is_dir():
            raise ValueError("Windows development storage is unavailable")
        parent = root / "cache" / "northstar-agent-memory" / "tests"
        if parent.resolve() != parent:
            raise ValueError("Linked test directories are not permitted")
        return parent
    local = ctypes.create_unicode_buffer(32768)
    if ctypes.windll.shell32.SHGetFolderPathW(None, 28, None, 0, local):
        raise ValueError("Windows local temporary directory unavailable")
    return Path(local.value) / "Temp"
