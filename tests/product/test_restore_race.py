"""Restore must not publish live data using a stale authorization snapshot."""
from contextlib import closing
from pathlib import Path

import pytest

from northstar_agent_memory import operations, policy, product
from northstar_agent_memory.core import vault
from northstar_agent_memory.runtime_cli import remember


@pytest.fixture
def saved(tmp_path):
    root = tmp_path / "data"
    project = policy.register(root, tmp_path)
    remember(root, project, "我决定潮位计使用编号 WAVE-321，方便器材盘点。", "owner")
    backup = tmp_path / "snapshot"
    operations.backup(root, backup)
    return root, project, backup, tmp_path / "restored"


def test_reader_revoked_between_profile_and_notebook_checks(saved, monkeypatch):
    root, project, backup, dest = saved
    connect = vault.connect
    revoked = False

    def intervene(path, *args, **kwargs):
        nonlocal revoked
        if Path(path) == root / "notebook.db" and kwargs.get("read_only") and not revoked:
            revoked = True
            policy.set_control(root, project, "read", False, session="reader")
        return connect(path, *args, **kwargs)

    monkeypatch.setattr(vault, "connect", intervene)
    restored = operations.restore(backup, dest, current=root)
    assert revoked and restored["quarantined"]
    for data in (root, dest):
        reply = product.tool_call(data, project, "overview", {}, session="reader")
        assert reply["status"] == "read_off" and "WAVE-321" not in str(reply)


def test_pending_writer_during_restore_cannot_publish_live_copy(saved):
    root, project, backup, dest = saved
    with closing(vault.connect(root / "profile.db", root=root)) as writer:
        writer.execute("BEGIN IMMEDIATE")
        assert operations.restore(backup, dest, current=root)["quarantined"]
    # Failed reservations must release every database. An unchanged retry is safe.
    retry = dest.with_name("retry")
    assert not operations.restore(backup, retry, current=root)["quarantined"]
    assert "WAVE-321" in str(product.tool_call(retry, project, "overview", {}, session="reader"))


def test_authority_reserved_until_publication(saved, monkeypatch):
    root, _, backup, dest = saved
    rename = Path.rename
    blocked = []

    def check_locks(path, target):
        if target == dest:
            for db in ("profile.db", "notebook.db", "history.db"):
                with closing(vault.connect(root / db, root=root, timeout=0)) as other:
                    with pytest.raises(other.OperationalError, match="locked"):
                        other.execute("BEGIN IMMEDIATE")
                    blocked.append(db)
        return rename(path, target)

    monkeypatch.setattr(Path, "rename", check_locks)
    assert not operations.restore(backup, dest, current=root)["quarantined"]
    assert len(blocked) == 3
    for db in blocked:
        with closing(vault.connect(root / db, root=root, timeout=0)) as other:
            other.execute("BEGIN IMMEDIATE")
