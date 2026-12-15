"""Explicit Windows EFS enrollment, limited to an empty or freshly registered Northstar profile."""

from __future__ import annotations

import ctypes
import os
import sqlite3
import stat
import sys
from contextlib import closing
from pathlib import Path

from northstar_agent_memory import paths
from northstar_agent_memory.core import db


def _plain_object(path, root_device):
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode) or getattr(info,"st_file_attributes",0) & stat.FILE_ATTRIBUTE_REPARSE_POINT or info.st_dev != root_device:
        raise ValueError("enrollment refuses reparse points and cross-volume objects")
    if path.is_file() and info.st_nlink != 1:
        raise ValueError("enrollment refuses hard-linked files")


def _check_registration(file):
    known = {"project","muted","reader_mute","grants","selected","reader_filter","reader_source","preferences",
             "notice","signal","forgotten","control_epoch","direction_offer","course_notice","task_veto","read_conversation","read_receipt"}
    with closing(sqlite3.connect(file.as_uri()+"?mode=ro",uri=True)) as conn:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        columns = {r[1] for r in conn.execute("PRAGMA table_info(project)")}
        if not {"project","preferences"} <= tables or tables-known or not {"id","path","capture","read_on","update_on"} <= columns:
            raise ValueError("profile.db does not match a freshly registered Northstar profile")
        if any(conn.execute(f"SELECT 1 FROM {t} LIMIT 1").fetchone() for t in tables-{"project","preferences"}):
            raise ValueError("profile has already been used; choose an empty Northstar profile for EFS enrollment")


def _fresh_objects(root, *, pending_key=None):
    if (sys.platform != "linux" and root.name != "data") or root.absolute() != paths.data_root().absolute():
        raise ValueError("enrollment is limited to the configured Northstar data subdirectory")
    for parent in [root,*root.parents]:
        if (parent/".git").exists():
            raise ValueError("choose a private Northstar profile outside version control")
        if parent.is_symlink() or parent.exists() and getattr(parent.lstat(),"st_file_attributes",0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError("enrollment refuses linked paths")
    root.mkdir(parents=True,exist_ok=True)
    target = root.resolve()
    device = target.stat().st_dev
    allowed_dirs = {"harness-config","harness-cwd"}
    allowed_files = {"profile.db","harness-config/codex-base-instructions.md"}
    objects = [target]
    for path in target.rglob("*"):
        _plain_object(path,device)
        name = path.relative_to(target).as_posix()
        if pending_key is not None and path.is_file() and name in {"vault.dpapi.pending","vault.keyfile.pending","vault.macos-keyfile.pending","profile.db.vault-stage","profile.db.vault-stage-journal"}:
            pass
        elif path.is_dir() and name in allowed_dirs:
            pass
        elif path.is_file() and name in allowed_files:
            if name=="profile.db":
                from . import vault
                if pending_key is not None and not vault._plain_header(path):
                    with closing(vault._open(path,pending_key,read_only=True)) as connection:
                        vault._verify(connection)
                else:
                    _check_registration(path)
            else:
                from northstar_agent_memory.config import CODEX_BASE_INSTRUCTIONS
                if path.read_text(encoding="utf-8")!=CODEX_BASE_INSTRUCTIONS:
                    raise ValueError("the harness configuration contains user changes; choose a fresh profile")
        else:
            raise ValueError("profile contains additional data or an active writer; use a fresh dedicated data profile")
        objects.append(path)
    return objects


def enroll_efs(root: Path):
    if os.name != "nt":
        raise ValueError("EFS enrollment requires Windows")
    root = Path(root)
    # Validate all targets before modifying any file. No recursive shell command or outside path is accepted.
    objects = _fresh_objects(root)
    from ctypes import wintypes
    function = ctypes.WinDLL("advapi32",use_last_error=True).EncryptFileW
    function.argtypes = [wintypes.LPCWSTR]
    function.restype = wintypes.BOOL
    for path in objects:
        _plain_object(path,root.stat().st_dev)
        if not function(str(path)):
            code = ctypes.get_last_error()
            raise db.EncryptionRequired(f"Windows EFS returned {code}; protection may be partially applied, rerun enrollment after correcting the filesystem or account condition")
    if not db.windows_efs_tree(root):
        raise db.EncryptionRequired("EFS did not verify every object in the profile; capture remains disabled")
    return len(objects)
