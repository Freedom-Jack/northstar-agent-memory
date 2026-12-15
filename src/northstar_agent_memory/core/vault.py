"""OS-specific vault key enrollment, SQLCipher stores and authenticated binary snapshots."""

from __future__ import annotations

import ctypes
import hashlib
import os
import re
import secrets
import sqlite3
import sys
from contextlib import closing, contextmanager
from pathlib import Path

from northstar_agent_memory import paths

MARKER = "vault.dpapi"
LINUX_MARKER = "vault.keyfile"
MAC_MARKER = "vault.macos-keyfile"
MARKERS = (MARKER, LINUX_MARKER, MAC_MARKER)
_FILE_MARKERS = {"linux":LINUX_MARKER, "darwin":MAC_MARKER}
PENDING = MARKER + ".pending"
STAGE = "profile.db.vault-stage"
SQLITE_HEADER = b"SQLite format 3\0"
KEY_HEADER = b"Northstar-Vault-1\0"
BLOB_HEADER = b"Northstar-Blob-1\0"


class VaultError(ValueError):
    """An incomplete enrollment, unavailable credential or failed integrity check."""


def _driver():
    try:
        from sqlcipher3 import dbapi2
    except ImportError as error:
        raise VaultError("SQLCipher is required for this vault; reinstall Northstar's platform dependencies") from error
    return dbapi2


def _root(root):
    return Path(root) if root is not None else paths.data_root()


def _plain_header(path):
    with path.open("rb") as handle:
        return handle.read(16) == SQLITE_HEADER


def _marker(root):
    markers = [name for name in MARKERS if os.path.lexists(root/name)]
    if len(markers) > 1:
        raise VaultError("conflicting vault credentials; recover a verified backup")
    return next(iter(markers), None)


def enrolled(root=None):
    root = _root(root)
    if any(os.path.lexists(root/(name+".pending")) for name in MARKERS):
        raise VaultError("vault enrollment was interrupted; run northstar capture enroll --vault to resume")
    if _marker(root):
        return True
    profile = root/"profile.db"
    if profile.is_file() and profile.stat().st_size and not _plain_header(profile):
        raise VaultError("the protected or unreadable profile has no vault credential; recover a verified backup")
    return False


def _dpapi(payload, *, decrypt=False, entropy=None):
    if os.name != "nt":
        raise VaultError("this vault requires the Windows account that enrolled it")
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("length", wintypes.DWORD), ("data", ctypes.c_void_p)]

    def blob(data):
        buffer = ctypes.create_string_buffer(data)
        return Blob(len(data), ctypes.cast(buffer, ctypes.c_void_p))

    crypt = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    function = crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    pointer = ctypes.POINTER(Blob)
    function.argtypes = [pointer, ctypes.c_void_p, pointer, ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, pointer]
    function.restype = wintypes.BOOL
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    kernel.LocalFree.restype = ctypes.c_void_p
    incoming, extra, outgoing = blob(payload), blob(entropy) if entropy is not None else None, Blob()
    if not function(ctypes.byref(incoming), None, ctypes.byref(extra) if extra is not None else None,
                    None, None, 1, ctypes.byref(outgoing)):  # CRYPTPROTECT_UI_FORBIDDEN, current user only
        raise VaultError(f"Windows DPAPI operation failed ({ctypes.get_last_error()}); use the enrolling account and computer")
    try:
        return ctypes.string_at(outgoing.data, outgoing.length)
    finally:
        ctypes.memset(outgoing.data, 0, outgoing.length)
        kernel.LocalFree(outgoing.data)


def _mounted(root, provider):
    from . import keyfile_storage as files
    if provider!=_FILE_MARKERS.get(sys.platform):
        raise VaultError("this vault requires its original platform and independent mounted secret")
    if provider==MAC_MARKER:
        from .db import EncryptionRequired, macos_protection_method
        try:
            # Enrollment never uses the synthetic volume exemption. The
            # operator supplies a separate file, never a login keychain item.
            secret=files.mounted_key(root,explicit=True,check_volume=macos_protection_method)
        except EncryptionRequired as exc:
            raise VaultError("macOS vault requires verified encrypted storage for the profile and key") from exc
        return secret,b"Northstar-macOS-Keyfile-1\0"
    return files.mounted_key(root),files.KEY_HEADER


def _key(root, name=None):
    name = name or _marker(root)
    path = root/name
    if path.is_symlink() or not path.is_file() or path.stat().st_nlink != 1:
        raise VaultError("invalid linked or missing vault credential")
    with (root/name).open("rb") as file:
        data = file.read(32769)
    if len(data) > 32768:
        raise VaultError("invalid Northstar vault credential")
    provider=name.removesuffix(".pending")
    if provider in _FILE_MARKERS.values():
        from . import keyfile_storage as files
        mounted,header=_mounted(root,provider)
        key = files.envelope(mounted, data, header, decrypt=True)
    elif provider==MARKER and sys.platform=="win32" and data.startswith(KEY_HEADER):
        key = _dpapi(data[len(KEY_HEADER):], decrypt=True)
    else:
        raise VaultError("invalid Northstar vault credential")
    if len(key) != 32:
        raise VaultError("invalid Northstar vault key length")
    return key


def _literal(key):
    return f"\"x'{key.hex()}'\""


def _open(path, key, *, read_only=False, **kwargs):
    driver = _driver()
    target = path.resolve().as_uri()+"?mode=ro" if read_only else str(path)
    conn = driver.connect(target, uri=read_only, **kwargs)
    try:
        conn.execute("PRAGMA key = "+_literal(key))
        if not conn.execute("PRAGMA cipher_version").fetchone():
            raise VaultError("SQLCipher encryption is unavailable in the installed database driver")
        conn.execute("PRAGMA temp_store=MEMORY")
        conn.execute("SELECT count(*) FROM sqlite_master").fetchone()
        return conn
    except driver.Error as error:
        conn.close()
        raise VaultError(f"SQLCipher could not verify {path.name}; check the vault key and backup") from error
    except BaseException:
        conn.close()
        raise


def connect(path, *, root=None, read_only=False, **kwargs):
    """Use the enclosing profile's SQLCipher key, including for an explicitly named backup destination."""
    if str(path) == ":memory:":
        return sqlite3.connect(":memory:", **kwargs)
    path = Path(path)
    configured = paths.data_root().absolute()
    root = _root(root) if root is not None else (configured if path.absolute().is_relative_to(configured) else path.parent)
    if enrolled(root):
        return _open(path, _key(root), read_only=read_only, **kwargs)
    if sys.platform == "linux":
        from .db import require_encryption
        require_encryption(root)
    elif sys.platform == "darwin":
        from .db import require_encryption
        require_encryption(path)
    target = path.resolve().as_uri()+"?mode=ro" if read_only else str(path)
    return sqlite3.connect(target, uri=read_only, **kwargs)


def row_factory(conn):
    return sqlite3.Row if isinstance(conn, sqlite3.Connection) else _driver().Row


def attach(conn, root, path, alias):
    if not re.fullmatch("[A-Za-z][A-Za-z0-9_]*", alias):
        raise ValueError("invalid database alias")
    clause = " KEY "+_literal(_key(_root(root))) if enrolled(root) else ""
    if sys.platform == "darwin" and not clause:
        from .db import require_encryption
        require_encryption(Path(path))
    conn.execute(f"ATTACH DATABASE ? AS {alias}{clause}", (str(path),))


def _snapshot(root, data, provider, *, decrypt):
    from . import keyfile_storage as files
    header=b"Northstar-macOS-AESGCM-1\0" if provider==MAC_MARKER else files.BLOB_HEADER
    return files.envelope(files.snapshot_key(_key(root,provider),header=header),data,header,decrypt=decrypt)


def protect(root, data: bytes):
    root = _root(root)
    if not enrolled(root):
        if sys.platform in ("darwin","linux"):
            from .db import require_encryption
            require_encryption(root)
        return data
    if (provider:=_marker(root)) in _FILE_MARKERS.values():
        return _snapshot(root,data,provider,decrypt=False)
    return BLOB_HEADER + _dpapi(data, entropy=_key(root))


def unprotect(root, data: bytes):
    root = _root(root)
    if not enrolled(root):
        return data
    if (provider:=_marker(root)) in _FILE_MARKERS.values():
        return _snapshot(root,data,provider,decrypt=True)
    if not data.startswith(BLOB_HEADER):
        raise VaultError("missing protected snapshot envelope")
    return _dpapi(data[len(BLOB_HEADER):], decrypt=True, entropy=_key(root))


@contextmanager
def _enrollment_lock(root):
    if sys.platform in _FILE_MARKERS:
        import fcntl
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        lock = os.open(root, os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY)
        try:
            st = os.fstat(lock)
            if st.st_uid != os.geteuid() or st.st_mode & 0o022:
                raise VaultError("enrollment requires a current-user-owned data directory without group or other write access")
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise VaultError("another process is enrolling this profile") from exc
            yield
        finally:
            os.close(lock)
        return
    from ctypes import wintypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateMutexW.argtypes = [ctypes.c_void_p,wintypes.BOOL,wintypes.LPCWSTR]
    kernel.CreateMutexW.restype = wintypes.HANDLE
    kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE,wintypes.DWORD]
    kernel.WaitForSingleObject.restype = wintypes.DWORD
    kernel.ReleaseMutex.argtypes = kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    name = "Local\\NorthstarVault-"+hashlib.sha256(str(root.resolve()).casefold().encode()).hexdigest()
    handle = kernel.CreateMutexW(None, False, name)
    if not handle:
        raise VaultError("Windows could not lock the profile for enrollment")
    try:
        if kernel.WaitForSingleObject(handle,0) not in (0,128):
            raise VaultError("another process is enrolling this profile")
        try:
            yield
        finally:
            kernel.ReleaseMutex(handle)
    finally:
        kernel.CloseHandle(handle)


def _verify(conn):
    if conn.execute("PRAGMA cipher_integrity_check").fetchall() or conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
        raise VaultError("the encrypted database failed its integrity check")


def verify(root):
    root = _root(root)
    if not enrolled(root):
        raise VaultError("this profile does not have a vault")
    with closing(_open(root/"profile.db",_key(root),read_only=True)) as conn:
        _verify(conn)
        return conn.execute("PRAGMA cipher_version").fetchone()[0]


def enroll(root, *, create_key=False):
    """Convert only fresh registration metadata; a pending marker blocks app access until recovery finishes."""
    from .enrollment import _fresh_objects
    if sys.platform!="win32" and sys.platform not in _FILE_MARKERS:
        raise VaultError("vault enrollment requires Windows DPAPI or a supported mounted secret provider")
    if create_key and sys.platform != "linux":
        raise VaultError("--create-key is only available for a local Linux vault")
    root = _root(root).absolute()
    name = _FILE_MARKERS.get(sys.platform,MARKER)
    profile, marker, pending, stage = (root/item for item in ("profile.db",name,name+".pending",STAGE))
    if root != paths.data_root().absolute() or any(p.is_symlink() or (p/".git").exists() for p in (root,*root.parents)):
        raise VaultError("choose the configured private Northstar profile outside Git and linked directories")
    with _enrollment_lock(root):
        if any(os.path.lexists(root/other) or os.path.lexists(root/(other+".pending")) for other in MARKERS if other != name):
            raise VaultError("profile uses a different vault provider; use the enrolling operating system")
        if marker.exists() and not pending.exists():
            return verify(root)
        if marker.exists():
            raise VaultError("conflicting vault credentials; recover a verified backup")
        if pending.exists():
            key = _key(root, pending.name)
            _fresh_objects(root, pending_key=key)
        else:
            _fresh_objects(root)
            key = secrets.token_bytes(32)
            if sys.platform in _FILE_MARKERS:
                from . import keyfile_storage as files
                if create_key:
                    from . import linux_storage as linux
                    linux.provision_key(root)
                mounted,header=_mounted(root,name)
                credential = files.envelope(mounted, key, header)
                if files.envelope(mounted, credential, header, decrypt=True) != key:
                    raise VaultError("vault key failed the mounted secret round trip")
            else:
                wrapped = _dpapi(key)
                if _dpapi(wrapped,decrypt=True) != key:
                    raise VaultError("vault key failed the Windows DPAPI round trip")
                credential = KEY_HEADER+wrapped
            _driver()
            with pending.open("xb") as handle:
                handle.write(credential)
                handle.flush()
                os.fsync(handle.fileno())
        if not profile.exists() or _plain_header(profile):
            # Only an authenticated pending enrollment can own this dedicated staging path.
            if stage.exists():
                stage.unlink()
            stage.with_name(STAGE+"-journal").unlink(missing_ok=True)
            with closing(_open(stage,key,isolation_level=None)) as dest:
                if profile.exists():
                    dest.execute("ATTACH DATABASE ? AS registration KEY ''",(str(profile),))
                    dest.execute("BEGIN IMMEDIATE")
                    dest.execute("SELECT sqlcipher_export('main','registration')").fetchall()
                    version = dest.execute("PRAGMA registration.user_version").fetchone()[0]
                    dest.execute(f"PRAGMA user_version={int(version)}")
                    dest.execute("COMMIT")
                    dest.execute("DETACH registration")
                else:
                    dest.execute("PRAGMA user_version=0")
                _verify(dest)
            with closing(_open(stage,key,read_only=True)) as check:
                _verify(check)
            os.replace(stage,profile)
        with closing(_open(profile,key,read_only=True)) as check:
            _verify(check)
        os.replace(pending,marker)
        if sys.platform in _FILE_MARKERS:
            # Publish both renames durably before claiming success.
            directory = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
        return verify(root)
