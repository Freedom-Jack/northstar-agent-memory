"""Independent read-path regressions for source chronology and authenticated work downloads."""

import base64
import hashlib

import pytest

from northstar_agent_memory import policy, product
from northstar_agent_memory.core import db
from northstar_agent_memory.core.history import SQLiteHistoryStore
from northstar_agent_memory.core.ports import WorkEvent
from northstar_agent_memory.transcript import Source
from northstar_agent_memory.work_artifacts import CHUNK


def test_source_title_and_locator_obey_knowledge_cutoff(tmp_path):
    root = tmp_path / "profile"
    project = product.register(root, tmp_path)
    with SQLiteHistoryStore(root) as history:
        history.add_source(Source("s", title="Outcome revealed later", started_at="2018-01-01T00:00:00Z",
                                  app="chatgpt-chat", meta={"native_id":"65d00345-db39-434b-8935-735941345474"}),
                           scope=project)
    with pytest.raises(PermissionError, match="unavailable"):
        product.tool_call(root, project, "source", {"source_id":"s","as_of":"2020-01-01T00:00:00Z"})


def test_source_returns_authorized_integrity_checked_work_bytes(tmp_path):
    workspace = tmp_path / "atlas"
    workspace.mkdir()
    root, data = tmp_path / "profile", b"cedar\x00trail" * 8000
    project = product.register(root, workspace)
    other = product.register(root, tmp_path)
    with SQLiteHistoryStore(root) as history:
        history.add_source(Source("s", title="Synthetic plan"), scope=project)
        sha = history.put_blob(data, "application/octet-stream")
        history.append_work_event(WorkEvent("w", "s", "diagram", "trail.bin", "strong", sha))
        commit = "a"*40
        history.append_work_event(WorkEvent("c", "s", "commit", commit, "strong", meta={"repo":"demo","label":"Chart ready"}))
    product.after_capture(root,project)
    overview = product.tool_call(root, project, "overview", {})
    artifact = next(row for topic in overview["topics"] for row in topic["ideas"] if row["message_id"]=="w")
    source = {"source_id":artifact["source_id"],"message_id":artifact["message_id"]}
    chunk = lambda offset: product.tool_call(root, project, "source", {**source,"snapshot_offset":offset})["work"][0]["snapshot"]["chunk"]
    assert "chunk" not in product.tool_call(root,project,"source",source)["work"][0]["snapshot"]
    first, second = chunk(0), chunk(CHUNK)
    assert first["next"]==CHUNK and second["next"] is None
    recovered = base64.b64decode(first["data"]) + base64.b64decode(second["data"])
    assert hashlib.sha256(recovered).hexdigest()==sha and recovered==data
    item = product.tool_call(root,project,"source",{"source_id":"s","message_id":"c"})["work"][0]
    assert item["git"]["command_in_project"]=="git show --stat "+commit+" --" and item["label"]=="Chart ready"
    with pytest.raises(PermissionError):
        product.tool_call(root,other,"source",{**source,"snapshot_offset":0})
    with pytest.raises(ValueError):
        chunk(len(data)+1)
    policy.select_sources(root,project,[])
    with pytest.raises(PermissionError):
        chunk(0)
    policy.select_sources(root,project,None)
    path = db.blob_path(sha,root)
    path.write_bytes(b"x"*len(data))
    with pytest.raises(ValueError,match="SHA-256"):
        chunk(0)
