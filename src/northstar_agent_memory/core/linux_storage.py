"""Linux storage protection for a mounted LUKS filesystem or an app-managed SQLCipher vault."""

import os
import secrets
import stat
import subprocess
from contextlib import contextmanager
from pathlib import Path


KEY_ENV = "NORTHSTAR_VAULT_KEY_FILE"
KEY_HEADER = b"Northstar-Keyfile-1\0"
BLOB_HEADER = b"Northstar-AESGCM-1\0"


def luks_device(path):
    """Accept a direct LUKS1/2 device-mapper filesystem identified by the kernel."""
    path = Path(path).resolve()
    while not path.exists() and path != path.parent:
        path = path.parent
    device = path.stat().st_dev
    dm = Path("/sys/dev/block") / f"{os.major(device)}:{os.minor(device)}" / "dm"
    try:
        uuid = (dm / "uuid").read_text(encoding="ascii").strip()
        if not uuid.startswith(("CRYPT-LUKS1-", "CRYPT-LUKS2-")) or (dm/"suspended").read_text().strip() != "0":
            return False
        mapper = Path("/dev/mapper")/(dm/"name").read_text().strip()
        if not mapper.is_block_device() or mapper.stat().st_rdev != device:
            return False
        # status reveals the active cipher and key size, never the volume key.
        status = subprocess.run(["/usr/sbin/cryptsetup", "status", str(mapper)], capture_output=True,
                                text=True, timeout=3, env={"LC_ALL":"C", "PATH":"/usr/sbin:/usr/bin:/sbin:/bin"})
        fields = dict(line.strip().split(":", 1) for line in status.stdout.splitlines() if ":" in line)
        cipher = fields.get("cipher","").strip().lower()
        key_bits = fields.get("keysize","").strip().split()
        return (status.returncode == 0 and fields.get("type","").strip() in ("LUKS1", "LUKS2") and
                cipher.startswith(("aes-xts-", "aes-cbc-", "serpent-xts-", "twofish-xts-")) and
                len(key_bits) == 2 and key_bits[1] == "bits" and int(key_bits[0]) >= 256)
    except (ValueError, OSError, subprocess.TimeoutExpired):
        return False


def _key_path(root):
    from .vault import VaultError
    configured = os.environ.get(KEY_ENV)
    if configured is None:
        service = os.environ.get("CREDENTIALS_DIRECTORY")
        xdg = Path(os.environ.get("XDG_CONFIG_HOME", ""))
        config = xdg if xdg.is_absolute() else Path.home()/".config"
        path = Path(service)/"northstar-vault.key" if service else config/"northstar"/"vault.key"
    else:
        path = Path(configured)
    if not path.is_absolute() or ".." in path.parts or len(path.parts) < 2:
        raise VaultError("set NORTHSTAR_VAULT_KEY_FILE to an absolute path to a separate 0400 secret")
    if path.is_relative_to(Path(root).resolve()):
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


def mounted_key(root):
    """Open each component relative to a pinned directory; never follow links or read special files."""
    from .vault import VaultError
    path = _key_path(root)
    with _key_parent(path) as parent:
        fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
        with os.fdopen(fd, "rb") as handle:
            info = os.fstat(handle.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_uid not in (0, os.geteuid())
                    or stat.S_IMODE(info.st_mode) != 0o400 or info.st_nlink != 1 or info.st_size != 32):
                raise VaultError("mounted secret must be a single regular, owner-read-only (0400), 32-byte file")
            secret = handle.read(33)
            if len(secret) != 32:
                raise VaultError("mounted secret changed while being read")
            return secret


def provision_key(root):
    """Create a new local user's recovery key only when its default destination is unused."""
    from .vault import VaultError
    if os.environ.get(KEY_ENV) is not None or os.environ.get("CREDENTIALS_DIRECTORY") is not None:
        raise VaultError("--create-key only provisions the local XDG config key; use --vault for an external secret")
    path = _key_path(root)
    with _key_parent(path, create=True) as parent:
        try:
            fd = os.open(path.name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o400, dir_fd=parent)
        except FileExistsError as exc:
            raise VaultError("the local key path already exists; use --vault to reuse the original secret") from exc
        with os.fdopen(fd, "wb") as handle:
            handle.write(secrets.token_bytes(32))
            handle.flush()
            os.fsync(handle.fileno())
        os.fsync(parent)


def envelope(key, payload, header, *, decrypt=False):
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from .vault import VaultError
    cipher = AESGCM(key)
    if not decrypt:
        nonce = secrets.token_bytes(12)
        return header + nonce + cipher.encrypt(nonce, payload, header)
    if not payload.startswith(header) or len(payload) < len(header) + 12 + 16:
        raise VaultError("missing or truncated authenticated Linux vault envelope")
    nonce = payload[len(header):len(header)+12]
    try:
        return cipher.decrypt(nonce, payload[len(header)+12:], header)
    except InvalidTag as exc:
        raise VaultError("Linux vault authentication failed; verify the mounted key and backup") from exc


def snapshot_key(profile_key):
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=BLOB_HEADER).derive(profile_key)
