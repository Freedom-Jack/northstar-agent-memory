"""Disposable profiles only. Positive checks use the real OS and encrypted stores."""
from contextlib import closing
import os
from pathlib import Path
import secrets
import sqlite3
import sys

import pytest

from northstar_agent_memory import operations, paths, policy
from northstar_agent_memory.core import db, keyfile_storage, vault
from northstar_agent_memory.core.history import SQLiteHistoryStore


def test_09_mounted_vault_does_not_search_for_implicit_credentials(tmp_path,monkeypatch):
    monkeypatch.delenv(keyfile_storage.KEY_ENV,raising=False)
    with pytest.raises(vault.VaultError,match="explicitly"):
        keyfile_storage._key_path(tmp_path,explicit=True)
    monkeypatch.setenv(keyfile_storage.KEY_ENV,str(tmp_path/"inside"))
    with pytest.raises(vault.VaultError,match="outside"):
        keyfile_storage._key_path(tmp_path,explicit=True)
    other=vault.LINUX_MARKER if sys.platform=="darwin" else vault.MAC_MARKER
    (tmp_path/other).write_bytes(b"synthetic marker")
    with pytest.raises(vault.VaultError,match="original platform"):
        vault.connect(tmp_path/"profile.db",root=tmp_path)
    assert not (tmp_path/"profile.db").exists()


@pytest.fixture
def mac_profile(tmp_path,monkeypatch):
    if sys.platform!="darwin":
        pytest.skip("requires native macOS with verified encrypted storage")
    area=tmp_path.resolve()
    assert db._darwin_temp(area)
    monkeypatch.delenv(db.TEST_MARKER,raising=False)
    monkeypatch.setenv("NORTHSTAR_HOME",str(area/"home"))
    secret=area/"fixture.key"
    with os.fdopen(os.open(secret,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o400),"wb") as handle:
        handle.write(secrets.token_bytes(32))
    monkeypatch.setenv(keyfile_storage.KEY_ENV,str(secret))
    return paths.data_root(),secret


def test_09_macos_native_encrypted_profile_and_key_loss(mac_profile,monkeypatch):
    root,secret=mac_profile
    assert vault.enroll(root)==vault.verify(root)
    assert (root/vault.MAC_MARKER).is_file()
    work=secret.parent/"work"
    work.mkdir()
    policy.register(root,work)
    phrase=secrets.token_bytes(51)
    with SQLiteHistoryStore(root) as history:
        sha=history.put_blob(phrase)
        assert history.get_blob(sha)==phrase
    for path in root.glob("*.db"):
        assert not vault._plain_header(path)
        with closing(sqlite3.connect(path)) as plain,pytest.raises(sqlite3.DatabaseError):
            plain.execute("SELECT count(*) FROM sqlite_master").fetchone()
    sealed=db.blob_path(sha,root).read_bytes()
    assert phrase not in sealed
    with pytest.raises(vault.VaultError,match="authentication"):
        vault.unprotect(root,sealed[:-1]+bytes([sealed[-1]^1]))
    snapshot=secret.parent/"copy"
    operations.backup(root,snapshot)
    assert operations.verify(snapshot)["format"]==2
    restored=secret.parent/"restored"/"data"
    operations.restore(snapshot,restored)
    with SQLiteHistoryStore(restored) as history:
        assert history.get_blob(sha)==phrase
    assert not any(p.name==secret.name for p in snapshot.rglob("*"))
    monkeypatch.delenv(keyfile_storage.KEY_ENV)
    for read in (lambda:vault.verify(root),lambda:vault.unprotect(root,sealed),lambda:operations.verify(snapshot)):
        with pytest.raises(vault.VaultError):
            read()
    monkeypatch.setenv(keyfile_storage.KEY_ENV,str(secret))
    assert vault.unprotect(root,sealed)==phrase
    secret.chmod(0o600)
    with pytest.raises(vault.VaultError):
        vault.verify(root)
    secret.write_bytes(secrets.token_bytes(32))
    secret.chmod(0o400)
    with pytest.raises(vault.VaultError,match="authentication"):
        vault.verify(root)


def test_09_macos_interrupt_and_resume_at_same_credential(mac_profile,monkeypatch):
    root,secret=mac_profile
    replace=os.replace
    def interrupt(old,new):
        if Path(new)==root/vault.MAC_MARKER:
            raise OSError("interrupted")
        return replace(old,new)
    with monkeypatch.context() as patch:
        patch.setattr(os,"replace",interrupt)
        with pytest.raises(OSError,match="interrupted"):
            vault.enroll(root)
    with pytest.raises(vault.VaultError,match="interrupted"):
        vault.enrolled(root)
    assert vault.enroll(root)==vault.verify(root)
    assert secret.stat().st_mode & 0o777==0o400


def test_09_macos_refuses_unknown_volume_even_with_synthetic_marker(mac_profile,monkeypatch):
    root,_=mac_profile
    monkeypatch.setenv(db.TEST_MARKER,"1")
    monkeypatch.setattr(db,"_volume_info",lambda path:{})
    with pytest.raises(vault.VaultError,match="verified encrypted storage"):
        vault.enroll(root)
    assert not vault.enrolled(root) and not (root/"profile.db").exists()


def test_09_macos_refuses_a_case_alias_of_the_profile(mac_profile,monkeypatch):
    root,_=mac_profile
    root.mkdir(parents=True)
    alias=root.with_name(root.name.upper())
    if not alias.exists() or not alias.samefile(root):
        pytest.skip("a case-insensitive macOS volume is required")
    monkeypatch.setenv(keyfile_storage.KEY_ENV,str(alias/"inside.key"))
    with pytest.raises(vault.VaultError,match="outside"):
        keyfile_storage.mounted_key(root,explicit=True)
