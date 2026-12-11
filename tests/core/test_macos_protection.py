"""Exercise destination-bound macOS policy with synthetic Apple metadata on every test platform."""

from contextlib import closing
import json
import sqlite3
import sys

import pytest

from northstar_agent_memory import cli, legacy_storage, operations, policy
from northstar_agent_memory.capture import spool
from northstar_agent_memory.core import db, vault


@pytest.fixture
def volumes(tmp_path, monkeypatch):
    protected, plain = tmp_path/"encrypted-apfs", tmp_path/"plain-apfs"
    protected.mkdir()
    plain.mkdir()
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.delenv(db.TEST_MARKER, raising=False)
    monkeypatch.setenv("NORTHSTAR_HOME", str(plain))
    monkeypatch.setattr(db, "_fdesetup_status", lambda: "FileVault is On.")
    def status(path):
        encrypted = path.resolve().is_relative_to(protected.resolve())
        return {"FilesystemType":"apfs", "MountPoint":"/Volumes/Test", "Encryption":encrypted,
                "FileVault":encrypted, "CryptoMigrationOn":False, "Locked":False}
    monkeypatch.setattr(db, "_volume_info", status)
    return protected, plain


def test_production_database_creation_read_and_attachment_verify_actual_destination(volumes, monkeypatch):
    protected, plain = volumes
    for call in (lambda: db.open_store("history"), lambda: db.open_store("history", plain),
                 lambda: policy.register(plain, plain)):
        with pytest.raises(db.EncryptionRequired):
            call()
    assert not list(plain.rglob("*.db"))
    project = policy.register(protected, protected)
    assert policy.projects(protected)[0]["id"] == project
    foreign = plain/"fixture.db"
    with closing(sqlite3.connect(foreign)) as fixture:
        fixture.execute("CREATE TABLE old(x)")
    with pytest.raises(db.EncryptionRequired):
        vault.connect(foreign, root=protected, read_only=True)
    with closing(vault.connect(protected/"profile.db", root=protected)) as conn:
        with pytest.raises(db.EncryptionRequired):
            vault.attach(conn, protected, plain/"attachments.db", "attached")
    assert not (plain/"attachments.db").exists()
    assert cli.encryption_at_rest()[0] is False
    monkeypatch.setenv("NORTHSTAR_HOME", str(protected))
    assert cli.encryption_at_rest() == (True, "verified unlocked encrypted APFS volume")
    with closing(db.open_store("history")) as connection:
        assert db.current_version(connection,"history") == db.migration_files("history")[-1][0]


def test_plain_volume_rejected_by_backup_restore_and_legacy_outputs(volumes):
    protected, plain = volumes
    root = protected/"data"
    project = policy.register(root, protected)
    with pytest.raises(db.EncryptionRequired):
        operations.backup(root, plain/"archive")
    operations.backup(root, protected/"archive")
    with pytest.raises(db.EncryptionRequired):
        operations.restore(protected/"archive", plain/"restored")
    operations.restore(protected/"archive", protected/"restored")
    assert policy.projects(protected/"restored")[0]["id"] == project
    assert not (plain/"archive").exists() and not (plain/"restored").exists()
    with pytest.raises(db.EncryptionRequired):
        legacy_storage.eval_destination(plain/"personal-results")
    with pytest.raises(db.EncryptionRequired):
        legacy_storage.require_spool(root, destination=plain/"raw.jsonl")
    with pytest.raises(db.EncryptionRequired):
        spool.write_encryption_stamp(plain)


def test_stamp_cannot_outlive_device_protection_or_transfer_from_synthetic(volumes, monkeypatch):
    protected, _ = volumes
    path = spool.write_encryption_stamp(protected)
    assert spool.encryption_stamp(protected)[0]
    saved = json.loads(path.read_text(encoding="ascii"))
    for change in ({"checked_by":"synthetic-test"}, {"checked_by":"core.db.require_encryption"},
                   {"directory_id":-1}, {"checked_at":"2999-01-01T00:00:00Z"}):
        path.write_text(json.dumps({**saved, **change}), encoding="ascii")
        assert not spool.encryption_stamp(protected)[0]
    path.write_text(json.dumps(saved), encoding="ascii")
    monkeypatch.setattr(db,"_volume_info",lambda _: {"FilesystemType":"apfs","MountPoint":"/Volumes/Plain"})
    assert not spool.encryption_stamp(protected)[0]


@pytest.mark.parametrize("invalid", [{"FileVault":"true"}, {"FileVault":False}, {"Encryption":None},
                                      {"Locked":None}, {"CryptoMigrationOn":True}, {"FilesystemType":"hfs"}])
def test_incomplete_volume_evidence_is_never_an_encrypted_apfs_mount(volumes, monkeypatch, invalid):
    protected, _ = volumes
    report = db._volume_info(protected)
    monkeypatch.setattr(db,"_volume_info",lambda _: {**report, **invalid})
    with pytest.raises(db.EncryptionRequired):
        db.require_encryption(protected)
