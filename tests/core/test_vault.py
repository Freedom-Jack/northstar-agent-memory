"""Exercise actual Windows current-user DPAPI, SQLCipher files, crashes and scoped database attachment."""

import os
import json
import sqlite3
import stat
import subprocess
import sys
from contextlib import closing
from pathlib import Path

import pytest

from northstar_agent_memory import policy
from northstar_agent_memory.core import db, vault
from northstar_agent_memory.core.history import SQLiteHistoryStore
from northstar_agent_memory.maintenance.store import database


pytestmark = pytest.mark.skipif(os.name != "nt",reason="the vault uses Windows current-user DPAPI")


def test_backup_restores_all_stores_and_searchable_fts(root):
    from northstar_agent_memory import operations
    vault.enroll(root)
    policy.register(root,root.parent)
    for name in db.STORES:
        with closing(db.open_store(name,root)) as conn:
            if name=="index":
                conn.execute("INSERT INTO keys(tenant_id,item_id,line) VALUES('local','x','violet tideclock')")
    with SQLiteHistoryStore(root) as history:
        blob=history.put_blob(b"synthetic art: tideclock")
    archive=root.parent/"backup"
    operations.backup(root,archive)
    restored=root.parent/"restored"/"data"
    operations.restore(archive,restored)
    with closing(db.open_store("index",restored)) as index:
        assert index.execute("SELECT item_id FROM keys WHERE keys MATCH 'tideclock'").fetchone()[0]=="x"
    with SQLiteHistoryStore(restored) as history:
        assert history.get_blob(blob)==b"synthetic art: tideclock"
    assert all(b"tideclock" not in p.read_bytes() for p in archive.rglob("*") if p.is_file())


@pytest.fixture
def root(tmp_path,monkeypatch):
    if any(p.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT for p in [tmp_path,*tmp_path.parents]):
        pytest.skip("real enrollment refuses linked profile ancestors; run this suite in a native Windows temp directory")
    monkeypatch.setenv("NORTHSTAR_HOME",str(tmp_path))
    return tmp_path/"data"


def test_vault_covers_stores_wal_snapshots_and_attachments(root):
    phrase = b"VLT-18939 synthetic retained registration and snapshot"
    project = policy.register(root,root.parent)
    with policy.settings(root) as original:
        original.execute("INSERT INTO preferences VALUES(?,?,?)",(project,"test",phrase.decode()))
    assert phrase in (root/"profile.db").read_bytes()
    assert vault.enroll(root)
    assert vault.enroll(root) == vault.verify(root)
    with policy.settings(root) as protected:
        assert protected.execute("SELECT value FROM preferences WHERE key='test'").fetchone()[0] == phrase.decode()
    with SQLiteHistoryStore(root) as history:
        sha = history.put_blob(phrase)
        assert history.get_blob(sha) == phrase
        with database(root) as notebook:
            assert notebook.execute("SELECT sha256 FROM hist.blob").fetchone()["sha256"] == sha
        for path in root.rglob("*"):
            if path.is_file():
                assert phrase not in path.read_bytes(), path.name
    for path in root.glob("*.db"):
        assert not vault._plain_header(path)
        with closing(sqlite3.connect(path)) as plain, pytest.raises(sqlite3.DatabaseError):
            plain.execute("SELECT count(*) FROM sqlite_master").fetchone()
    ciphertext = db.blob_path(sha,root).read_bytes()
    with pytest.raises(vault.VaultError):
        vault.unprotect(root,ciphertext[:-1]+bytes([ciphertext[-1]^1]))
    with pytest.raises(vault.VaultError,match="envelope"):
        vault.unprotect(root,phrase)
    marker = root/vault.MARKER
    saved = marker.read_bytes()
    marker.unlink()
    with pytest.raises(vault.VaultError,match="credential"):
        vault.connect(root/"new.db")
    assert not (root/"new.db").exists()
    marker.write_bytes(saved[:-1]+bytes([saved[-1]^1]))
    with pytest.raises(vault.VaultError):
        vault.connect(root/"history.db")


@pytest.mark.parametrize("destination",["profile.db",vault.MARKER])
def test_resume_if_enrollment_interrupted(root,monkeypatch,destination):
    project = policy.register(root,root.parent)
    original = os.replace
    def interrupt(src,dest):
        if dest.name == destination:
            raise OSError("synthetic recovery interruption")
        original(src,dest)
    with monkeypatch.context() as patch:
        patch.setattr(vault.os,"replace",interrupt)
        with pytest.raises(OSError,match="synthetic"):
            vault.enroll(root)
    with pytest.raises(vault.VaultError,match="interrupted"):
        policy.projects(root)
    vault.enroll(root)
    assert [entry["id"] for entry in policy.projects(root)] == [project]
    assert not (root/vault.STAGE).exists()
    assert not (root/vault.PENDING).exists()


def test_new_empty_profile_and_refusal_for_unrelated_contents(root):
    root.mkdir()
    unrelated = root/"unrelated.txt"
    unrelated.write_text("synthetic")
    with pytest.raises(ValueError,match="additional"):
        vault.enroll(root)
    assert unrelated.read_text() == "synthetic"
    unrelated.unlink()
    assert vault.enroll(root) == vault.verify(root)
    assert policy.projects(root) == []


def test_native_cli_register_enroll_capture_maintain_and_cited_read(root):
    command = Path(sys.executable).parent/"northstar.exe"
    def run(*args):
        return subprocess.run([str(command),*args],check=True,capture_output=True,text=True,timeout=30).stdout
    project = json.loads(run("desk","init",str(root.parent),"--model","local"))["project"]
    assert "SQLCipher" in run("capture","enroll","--vault")
    scope = ["--project",project]
    result = json.loads(run("desk","remember",*scope,"We decided to retain synthetic lichen lot LY-60."))
    assert result["maintenance"]["processed"] == 1
    assert json.loads(run("desk","maintain",*scope))["pending"]==0
    response = json.loads(run("desk","ask",*scope,"Which lichen lot?"))
    text = json.dumps(response)
    assert result["source_id"] in text and "LY-60" in text
    assert all(b"LY-60" not in p.read_bytes() for p in root.rglob("*") if p.is_file())
