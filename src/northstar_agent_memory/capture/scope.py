"""The scope gate and the self-capture guard (connectors-claude-code-and-codex.md §7, §11; MEMORY-ARCHITECTURE §7 I24).

Only a session whose working folder lies inside one of the user's personal folders is captured. The folders are
`[capture] personal_paths` in <data root>/settings.toml ("~" allowed). Everything else is ignored silently: no spool
line, no log line, no counter.

- The working folder is resolved before it is compared (symlinks followed, "~" expanded), so a link inside a personal
  folder that points out of it does not count, and one that points in does.
- A worktree under a personal repository counts: Claude Code keeps them in <repo>/.claude/worktrees/<name>, which is
  inside the repository's folder.
- Folders are compared the way the volume does. macOS (APFS and HFS+ as shipped) and Windows ignore case, so there
  "~/personal" is the folder "~/Personal" and a working folder spelled in another case is still inside it; Linux does
  not. The comparison goes through `os.path.normcase` plus case folding (and, on macOS, Unicode normalisation, which
  APFS also ignores), per path part, so "Personal2" is never taken for "Personal". Names that are shown or used for
  a project keep their own spelling.
- The data root is never in scope, even when it lies inside a personal folder: Northstar's own runs start in an empty
  folder under it (models/harness.py) and are never captured (I24).
- A hidden run (a Northstar-launched `claude -p` or `codex exec`) carries NORTHSTAR_HIDDEN_RUN=1 in its environment,
  which the hooks it starts inherit. Hooks and the ingester stop at once when it is set.

Python's standard library and paths.py only: the hook runs on every event and pays for each import.
"""

from __future__ import annotations

import os
import hashlib
import hmac
import platform
import uuid
import secrets
import stat
import tempfile
from contextlib import closing
from functools import lru_cache
import sys
import unicodedata
from pathlib import Path
from typing import Any, Mapping

from northstar_agent_memory import paths

HIDDEN_RUN_ENV = "NORTHSTAR_HIDDEN_RUN"

_WORKTREES = (".claude", "worktrees")

# Whether this platform's usual file system ignores case. A module value, so a test can try both.
CASE_INSENSITIVE = sys.platform in ("darwin", "win32")


def hidden_run(env: Mapping[str, str] | None = None) -> bool:
    """True when this process is one of Northstar's own hidden runs (I24): the marker is set to anything but "" or "0"."""
    env = os.environ if env is None else env
    return env.get(HIDDEN_RUN_ENV, "") not in ("", "0")


def _resolve(path: object) -> Path | None:
    """An absolute, resolved path, or None for anything that is not one (empty, relative, unreadable)."""
    if not isinstance(path, (str, os.PathLike)) or not str(path).strip():
        return None
    try:
        expanded = Path(os.path.expanduser(str(path)))
        if not expanded.is_absolute():
            return None
        return expanded.resolve()
    except (OSError, RuntimeError, ValueError):  # a symlink loop, a NUL byte, no home folder
        return None


def personal_paths(config: Mapping[str, Any]) -> list[Path]:
    """The personal folders from `[capture].personal_paths`, resolved. A single string counts as a list of one."""
    section = config.get("capture", {}) if isinstance(config, Mapping) else {}
    raw = section.get("personal_paths", []) if isinstance(section, Mapping) else []
    if isinstance(raw, str):
        raw = [raw]
    if not isinstance(raw, (list, tuple)):
        return []
    return [p for p in (_resolve(item) for item in raw) if p is not None]


def _fold(part: str) -> str:
    """One path part as the file system compares it: normcase and case folding where case is ignored (then in one
    Unicode form, which APFS ignores too). On a case-sensitive file system, the part itself."""
    if not CASE_INSENSITIVE:
        return part
    return unicodedata.normalize("NFC", os.path.normcase(part).casefold())


def _key(path: Path) -> tuple[str, ...]:
    return tuple(_fold(part) for part in path.parts)


def _inside(path: Path, root: Path) -> bool:
    """Whether `path` is `root` or lies below it, part by part (so /a/b2 is not inside /a/b)."""
    mine, theirs = _key(path), _key(root)
    return mine[: len(theirs)] == theirs


def _owner(cwd: object, config: Mapping[str, Any], data_root: Path | None) -> tuple[Path, Path] | None:
    """(resolved working folder, the personal folder that holds it), or None when out of scope."""
    resolved = _resolve(cwd)
    if resolved is None:
        return None
    root = _resolve(paths.data_root() if data_root is None else data_root)
    if root is not None and _inside(resolved, root):
        return None
    for personal in personal_paths(config):
        if _inside(resolved, personal):
            return resolved, personal
    return None


def in_scope(cwd: object, config: Mapping[str, Any], *, data_root: Path | None = None) -> bool:
    """Whether a session working in `cwd` is captured (§7). `data_root` is for tests; it defaults to paths.data_root()."""
    return capture_scope(cwd, config, data_root=data_root) is not None


def capture_scope(cwd, config, *, data_root=None):
    key = project_scope(cwd, config, data_root=data_root)
    root = data_root or paths.data_root()
    if key and (root / "profile.db").is_file():
        from northstar_agent_memory.policy import settings
        with settings(root) as db:
            row = db.execute("SELECT capture FROM project WHERE id=?", (key,)).fetchone()
            if row and not row[0]:
                return None
    return key


@lru_cache(maxsize=4)
def _os_machine_key(system):
    if system == "win32":
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography") as key:
            return winreg.QueryValueEx(key, "MachineGuid")[0]
    if system == "linux":
        for location in ("/etc/machine-id", "/var/lib/dbus/machine-id"):
            try:
                raw = Path(location).read_text(encoding="ascii").strip()
                value = bytes.fromhex(raw)
            except (OSError, ValueError):
                continue
            if len(raw) == 32 and len(value) == 16 and any(value):
                return hmac.digest(b"Northstar local project identity v1", value, "sha256").hex()
        return None
    return _legacy_machine_key()


@lru_cache(maxsize=16)
def _local_installation_key(folder):
    """Minimal containers and WSL may have neither machine-id nor a stable hardware address."""
    folder.mkdir(mode=0o700,exist_ok=True,parents=True)
    file = folder/"installation-id"
    if not os.path.lexists(file):
        with tempfile.NamedTemporaryFile(dir=folder,delete=False) as handle:
            stage = Path(handle.name)
            handle.write(secrets.token_bytes(32))
        try:
            os.link(stage,file)
        except FileExistsError:
            pass
        finally:
            stage.unlink(missing_ok=True)
    fd = os.open(file,os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as handle:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size != 32 or info.st_uid != os.geteuid() or info.st_mode & 0o077:
            raise ValueError("invalid owner, mode or format on local Northstar installation-id")
        return hmac.digest(b"Northstar local installation v1",handle.read(32),"sha256").hex()


def machine_key() -> str:
    if sys.platform == "linux":
        folder = paths.xdg_home("XDG_CONFIG_HOME",".config")/"northstar"
        # A minimal image may later acquire a system machine-id. Keep the
        # identity it already issued to projects and bound host configs.
        if os.path.lexists(folder/"installation-id"):
            return _local_installation_key(folder)
        return _os_machine_key("linux") or _local_installation_key(folder)
    return _os_machine_key(sys.platform)


@lru_cache(maxsize=1)
def _legacy_machine_key():
    return f"{platform.node()}:{uuid.getnode():012x}"


def project_id(folder: Path, *, data_root: Path | None = None) -> str:
    """Local repository identity. Only accept linked worktrees with a reciprocal Git pointer."""
    folder = folder.expanduser().resolve()
    marker = folder / ".git"
    if marker.is_file():
        pointer = marker.read_text(encoding="utf-8").strip()
        if pointer.startswith("gitdir: "):
            admin = (folder / pointer[8:]).resolve()
            backlink, common = admin / "gitdir", admin / "commondir"
            if backlink.is_file() and common.is_file():
                owner = (admin / common.read_text(encoding="utf-8").strip()).resolve()
                if (admin / backlink.read_text(encoding="utf-8").strip()).resolve() == marker and owner.name == ".git" and admin.parent == owner / "worktrees":
                    folder = owner.parent
    def scoped(key):
        material = "\0".join((key, *_key(folder)))
        return "project:" + hashlib.sha256(material.encode()).hexdigest()[:32]

    current = scoped(machine_key())
    if sys.platform == "linux":
        # A 0.2 preview install may have used its hostname and MAC. Only honor that ID
        # if it derives from this machine and canonical workspace and was actually registered.
        root = data_root if data_root is not None else paths.data_root()
        if (root/"profile.db").is_file():
            from ..core import vault
            with closing(vault.connect(root/"profile.db",root=root,read_only=True)) as db:
                if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='project'").fetchone():
                    # Avoid enumerating adapters on every short-lived hook. Stable
                    # current bindings are overwhelmingly the common case.
                    if not db.execute("SELECT 1 FROM project WHERE id=?", (current,)).fetchone():
                        old = scoped(_legacy_machine_key())
                        if db.execute("SELECT 1 FROM project WHERE id=?", (old,)).fetchone():
                            return old
    return current


def project_scope(cwd: object, config: Mapping[str, Any], *, data_root: Path | None = None) -> str | None:
    """The scope a source starts with: "project:<name>", where the project is the repository that holds `cwd`
    (MEMORY-ARCHITECTURE §2.7: project by default). None when `cwd` is out of scope.

    A Claude Code worktree is named for the repository it hangs from. Where no repository is found between `cwd`
    and the personal folder, the project is the first folder below the personal folder (or the personal folder
    itself, when `cwd` is that folder).
    """
    found = _owner(cwd, config, data_root)
    if found is None:
        return None
    resolved, personal = found
    parts = resolved.parts
    folded = _key(resolved)
    for i in range(len(parts) - 1):
        if folded[i : i + 2] == tuple(_fold(name) for name in _WORKTREES):
            resolved = Path(*parts[:i]) if i else Path(parts[0])
            break
    if not _inside(resolved, personal):  # a worktree folder cut back to above the personal folder
        resolved = personal
    here, home = _key(resolved), _key(personal)
    probe = resolved
    while True:
        if (probe / ".git").exists():
            return project_id(probe, data_root=data_root)
        if _key(probe) == home or probe == probe.parent:
            break
        probe = probe.parent
    if here == home:
        return project_id(personal, data_root=data_root)
    return project_id(personal / resolved.parts[len(personal.parts)], data_root=data_root)
