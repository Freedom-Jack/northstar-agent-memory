import sys
import tempfile
from pathlib import Path

import pytest

from northstar_agent_memory import paths
from northstar_agent_memory.core import db

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows storage")


def test_managed_tmp_is_private_to_tests(tmp_path, monkeypatch):
    parent = paths.windows_test_parent()
    assert parent in tmp_path.resolve().parents
    assert parent in Path(tempfile.gettempdir()).resolve().parents
    assert db._is_test_run(tmp_path)
    assert not db._is_test_run(parent)
    other = parent.parent / "personal"
    monkeypatch.setenv("TEMP", str(other))
    monkeypatch.setenv("DEV_DATA_ROOT", str(other))
    assert not db._is_test_run(other / "data")
    monkeypatch.delenv("NORTHSTAR_TEST_MODE")
    assert not db._is_test_run(tmp_path)


def test_profile_precedence(tmp_path, monkeypatch):
    monkeypatch.delenv("NORTHSTAR_HOME")
    monkeypatch.setenv("DEV_DATA_ROOT", str(tmp_path))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    assert paths.data_root() == tmp_path / "projects/northstar-agent-memory/data"
    monkeypatch.setenv("DEV_DATA_ROOT", str(tmp_path / "offline"))
    with pytest.raises(ValueError):
        paths.data_root()
    monkeypatch.setenv("DEV_DATA_ROOT", str(tmp_path))
    original = tmp_path / "local/Northstar/data"
    original.mkdir(parents=True)
    (original / "profile.db").touch()
    with pytest.raises(ValueError):
        paths.data_root()
    monkeypatch.setenv("NORTHSTAR_HOME", str(tmp_path / "custom"))
    assert paths.data_root() == tmp_path / "custom/data"
