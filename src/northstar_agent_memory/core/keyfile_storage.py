"""Independent POSIX key files and authenticated envelopes for SQLCipher profiles."""

import os
import secrets
import stat
from contextlib import contextmanager
from pathlib import Path


KEY_ENV = "NORTHSTAR_VAULT_KEY_FILE"
KEY_HEADER = b"Northstar-Keyfile-1\0"
BLOB_HEADER = b"Northstar-AESGCM-1\0"


def _key_path(root, *, explicit=False):
    from .vault import VaultError
    configured = os.environ.get(KEY_ENV)
    if explicit and not configured:
        raise VaultError("this vault needs an explicitly mounted NORTHSTAR_VAULT_KEY_FILE")
    if configured is None:
        service = os.environ.get("CREDENTIALS_DIRECTORY")
        xdg = Path(os.environ.get("XDG_CONFIG_HOME", ""))
        config = xdg if xdg.is_absolute() else Path.home()/".config"
        path = Path(service)/"northstar-vault.key" if service else config/"northstar"/"vault.key"
    else:
        path = Path(configured)
    if not path.is_absolute() or ".." in path.parts or len(path.parts) < 2:
        raise VaultError("set NORTHSTAR_VAULT_KEY_FILE to an absolute path to a separate 0400 secret")
    base=Path(root).resolve()
    if path.is_relative_to(base) or path.resolve().is_relative_to(base):
        raise VaultError("the mounted vault secret must be outside the data or backup directory")
    if any((p/".git").exists() for p in path.parents):
        raise VaultError("keep the independent mounted vault secret outside version control")
    return path


@contextmanager
def _key_parent(path, *, create=False):
    from .vault import VaultError
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    try:
        parent = os.open("/", flags)
        try:
            for name in path.parts[1:-1]:
                if create:
                    try:
                        os.mkdir(name, 0o700, dir_fd=parent)
                    except FileExistsError:
                        pass
                new = os.open(name, flags, dir_fd=parent)
                os.close(parent)
                parent = new
                info = os.fstat(parent)
                if (info.st_uid not in (0, os.geteuid()) or
                        (info.st_mode & 0o022 and not (info.st_uid == 0 and info.st_mode & stat.S_ISVTX))):
                    raise VaultError("mounted secret has an unsafe parent directory")
            yield parent
        finally:
            os.close(parent)
    except OSError as exc:
        raise VaultError("cannot open the independent mounted vault secret; verify its path and permissions") from exc


def mounted_key(root, *, explicit=False, check_volume=None):
    """Open each component relative to a pinned directory; never follow links or read special files."""
    from .vault import VaultError
    path = _key_path(root, explicit=explicit)
    with _key_parent(path) as parent:
        if explicit:
            # POSIX spelling alone cannot establish separation on a
            # case-insensitive volume. Compare actual directory identities.
            profile=Path(root).stat()
            if any(os.path.samestat(profile,p.stat(follow_symlinks=False)) for p in path.parents):
                raise VaultError("the mounted vault secret must be outside the data or backup directory")
        fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
        with os.fdopen(fd, "rb") as handle:
            info = os.fstat(handle.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_uid not in (0, os.geteuid())
                    or stat.S_IMODE(info.st_mode) != 0o400 or info.st_nlink != 1 or info.st_size != 32):
                raise VaultError("mounted secret must be a single regular, owner-read-only (0400), 32-byte file")
            if check_volume:
                check_volume(root)
                if info.st_dev != Path(root).stat().st_dev:
                    check_volume(path)
                if not os.path.samestat(info, path.stat(follow_symlinks=False)):
                    raise VaultError("mounted secret changed during volume verification")
            secret = handle.read(33)
            if len(secret) != 32:
                raise VaultError("mounted secret changed while being read")
            return secret


def envelope(key, payload, header, *, decrypt=False):
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from .vault import VaultError
    cipher = AESGCM(key)
    if not decrypt:
        nonce = secrets.token_bytes(12)
        return header + nonce + cipher.encrypt(nonce, payload, header)
    if not payload.startswith(header) or len(payload) < len(header) + 12 + 16:
        raise VaultError("missing or truncated authenticated vault envelope")
    nonce = payload[len(header):len(header)+12]
    try:
        return cipher.decrypt(nonce, payload[len(header)+12:], header)
    except InvalidTag as exc:
        raise VaultError("vault authentication failed; verify the mounted key and backup") from exc


def snapshot_key(profile_key, *, header=BLOB_HEADER):
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=header).derive(profile_key)
