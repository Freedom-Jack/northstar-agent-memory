"""Real Linux filesystem permissions, kernel locking, SQLCipher and authenticated snapshots."""

from contextlib import closing
import os
import json
from pathlib import Path
import secrets
import shutil
import sqlite3
import subprocess
import sys

import pytest

from northstar_agent_memory import legacy_storage, operations, paths, policy
from northstar_agent_memory.capture import spool
from northstar_agent_memory.core import db, linux_storage, vault
from northstar_agent_memory.core.history import SQLiteHistoryStore


pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="real Linux file modes and mounted key provider")


@pytest.fixture
def protected(tmp_path, monkeypatch):
    monkeypatch.delenv(db.TEST_MARKER, raising=False)
    secret = tmp_path / "credentials" / "northstar-key"
    secret.parent.mkdir(mode=0o700)
    secret.write_bytes(secrets.token_bytes(32))
    secret.chmod(0o400)
    monkeypatch.setenv(linux_storage.KEY_ENV, str(secret))
    return paths.data_root(), secret


def test_stores_snapshots_and_portable_offline_recovery(protected, tmp_path, monkeypatch):
    root, secret = protected
    assert vault.enroll(root) == vault.verify(root)
    project = policy.register(root, tmp_path)
    phrase = ("synthetic Linux observation " + secrets.token_hex(12)).encode()
    with SQLiteHistoryStore(root) as history:
        sha = history.put_blob(phrase)
        assert history.get_blob(sha) == phrase
    for path in root.glob("*.db"):
        assert not vault._plain_header(path)
        with closing(sqlite3.connect(path)) as plain, pytest.raises(sqlite3.DatabaseError):
            plain.execute("SELECT count(*) FROM sqlite_master").fetchone()
    with pytest.raises(ValueError, match="volume protection"):
        legacy_storage.require_spool(root)
    encrypted = db.blob_path(sha, root).read_bytes()
    with pytest.raises(vault.VaultError, match="authentication"):
        vault.unprotect(root, encrypted[:-1] + bytes([encrypted[-1] ^ 1]))
    snapshot = tmp_path / "snapshot"
    operations.backup(root, snapshot)
    assert operations.verify(snapshot)["format"] == 2
    key_bytes = secret.read_bytes()
    assert len(key_bytes) == 32
    assert all(phrase not in data and key_bytes not in data for folder in (root, snapshot)
               for f in folder.rglob("*") if f.is_file() for data in (f.read_bytes(),))
    # Another data root and a newly mounted secret path, with neither original profile nor original key path accessible.
    shutil.rmtree(root)
    new_secret = tmp_path / "mounted-elsewhere"
    secret.rename(new_secret)
    with pytest.raises(vault.VaultError, match="secret"):
        operations.verify(snapshot)
    monkeypatch.setenv(linux_storage.KEY_ENV, str(new_secret))
    restored = tmp_path / "second-home" / "data"
    operations.restore(snapshot, restored)
    assert [row["id"] for row in policy.projects(restored)] == [project]
    with SQLiteHistoryStore(restored) as history:
        assert history.get_blob(sha) == phrase
    new_secret.chmod(0o600)
    new_secret.write_bytes(secrets.token_bytes(32))
    new_secret.chmod(0o400)
    with pytest.raises(vault.VaultError, match="authentication"):
        operations.verify(snapshot)
    with pytest.raises(vault.VaultError):
        vault.connect(restored/"wrong-key.db", root=restored)
    assert not (restored/"wrong-key.db").exists()


@pytest.mark.parametrize("fault", ["unconfigured", "writable", "group-readable", "short", "linked", "hardlink",
                                    "symlink-dir", "unsafe-dir", "in-profile", "fifo"])
def test_reject_invalid_mount_before_wrapping(protected, tmp_path, monkeypatch, fault):
    root, secret = protected
    if fault == "unconfigured":
        monkeypatch.delenv(linux_storage.KEY_ENV)
    elif fault == "writable":
        secret.chmod(0o600)
    elif fault == "group-readable":
        secret.chmod(0o440)
    elif fault == "short":
        secret.chmod(0o600)
        secret.write_bytes(b"x" * 31)
        secret.chmod(0o400)
    elif fault in ("linked", "hardlink"):
        link = tmp_path/"link"
        (link.symlink_to if fault == "linked" else link.hardlink_to)(secret)
        monkeypatch.setenv(linux_storage.KEY_ENV, str(link))
    elif fault == "symlink-dir":
        link = tmp_path/"linked-directory"
        link.symlink_to(secret.parent, target_is_directory=True)
        monkeypatch.setenv(linux_storage.KEY_ENV, str(link/secret.name))
    elif fault == "unsafe-dir":
        secret.parent.chmod(0o777)
    elif fault == "in-profile":
        root.mkdir(parents=True)
        secret.rename(root/"secret")
        monkeypatch.setenv(linux_storage.KEY_ENV, str(root/"secret"))
    else:
        fifo = tmp_path/"pipe"
        os.mkfifo(fifo, 0o400)
        monkeypatch.setenv(linux_storage.KEY_ENV, str(fifo))
    with pytest.raises(ValueError):
        vault.enroll(root)
    assert not (root/vault.LINUX_MARKER).exists()
    assert not (root/"profile.db").exists()


def test_refuse_unmeasured_production_or_forged_old_stamp(protected, monkeypatch):
    root, _ = protected
    monkeypatch.setattr(linux_storage, "luks_device", lambda _: False)
    with pytest.raises(db.EncryptionRequired, match="Linux storage protection"):
        policy.projects(root)
    assert not (root/"profile.db").exists()
    with pytest.raises(db.EncryptionRequired):
        spool.write_encryption_stamp(root)
    monkeypatch.setenv(db.TEST_MARKER, "1")
    assert db._is_test_run(root)
    assert not db._is_test_run(Path("/var/lib/northstar"))
    spool.write_encryption_stamp(root)
    assert spool.encryption_stamp(root)[0]
    monkeypatch.delenv(db.TEST_MARKER)
    assert not spool.encryption_stamp(root)[0]
    with pytest.raises(db.EncryptionRequired):
        vault.connect(root/"outside.db", root=root)


@pytest.mark.parametrize("replace_target", ["profile.db", vault.LINUX_MARKER])
def test_enrollment_crash_and_concurrent_lock(protected, monkeypatch, replace_target):
    import fcntl
    root, _ = protected
    root.mkdir(mode=0o700, parents=True)
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        with pytest.raises(vault.VaultError, match="another process"):
            vault.enroll(root)
    finally:
        os.close(fd)
    replace = os.replace
    def interrupt(old, new):
        if new.name == replace_target:
            raise OSError("fixture crash")
        return replace(old, new)
    with monkeypatch.context() as patch:
        patch.setattr(os, "replace", interrupt)
        with pytest.raises(OSError, match="fixture crash"):
            vault.enroll(root)
    with pytest.raises(vault.VaultError, match="interrupted"):
        policy.projects(root)
    vault.enroll(root)
    assert vault.verify(root)


def test_real_cli_refusal_first_run_and_portable_restore_without_original(tmp_path, monkeypatch):
    for name in ("NORTHSTAR_TEST_MODE", "NORTHSTAR_HOME", linux_storage.KEY_ENV, "CREDENTIALS_DIRECTORY"):
        monkeypatch.delenv(name, raising=False)
    home = tmp_path/"user"
    home.mkdir(mode=0o700)
    for key, path in {"HOME":home, "XDG_DATA_HOME":home/"data", "XDG_CONFIG_HOME":home/"config",
                      "XDG_STATE_HOME":home/"state"}.items():
        monkeypatch.setenv(key, str(path))
    binary = Path(sys.executable).parent/"northstar"
    def run(*args, ok=True):
        result = subprocess.run([str(binary), *map(str, args)], capture_output=True, text=True, timeout=30)
        assert (result.returncode == 0) == ok, result.stderr
        return result.stdout if ok else result.stderr
    assert "--create-key" in run("desk", "init", tmp_path, "--model", "local", ok=False)
    assert "SQLCipher" in run("capture", "enroll", "--vault", "--create-key")
    key = home/"config"/"northstar"/"vault.key"
    assert key.stat().st_mode & 0o777 == 0o400 and key.stat().st_size == 32
    before = key.read_bytes()
    run("capture", "enroll", "--vault", "--create-key")
    assert key.read_bytes() == before
    project = json.loads(run("desk", "init", tmp_path, "--model", "local"))["project"]
    note = "We decided to retain synthetic survey lot " + secrets.token_hex(8) + "."
    saved = json.loads(run("desk", "remember", "--project", project, note))
    backup = tmp_path/"portable-backup"
    operations.backup(paths.data_root(), backup)
    state = paths.state_root(paths.data_root())
    state.mkdir(parents=True, mode=0o700)
    (state/"worker.status.json").write_text("{}")
    (state/"keep.txt").write_text("unrelated")
    operations.forget(paths.data_root(), "ERASE-NORTHSTAR")
    assert (state/"keep.txt").is_file() and not (state/"worker.status.json").exists()
    assert key.read_bytes() == before
    new_key = tmp_path/"remounted-recovery-key"
    key.rename(new_key)
    assert not key.exists()
    monkeypatch.setenv(linux_storage.KEY_ENV, str(new_key))
    monkeypatch.setenv("NORTHSTAR_HOME", str(tmp_path/"restored"))
    assert operations.restore(backup, paths.data_root())["quarantined"]
    # Offline decryption still works after key remount. With the authoritative
    # profile erased, this snapshot has no current grant or erasure checkpoint.
    with closing(vault.connect(paths.data_root()/"history.db",root=paths.data_root(),read_only=True)) as db:
        row = db.execute("SELECT text FROM message WHERE source_id=?",(saved["source_id"],)).fetchone()
        assert row[0] == note
    recalled = run("desk", "ask", "--project", project, "Which synthetic survey lot did we retain?")
    assert json.loads(recalled)["status"] == "read_off"
    assert saved["source_id"] not in recalled and note not in recalled
