"""Every test runs against a throwaway data root, never the real one, and never starts a vendor's program."""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def isolated_home(tmp_path, monkeypatch):
    monkeypatch.setenv("NORTHSTAR_HOME", str(tmp_path / "northstar-home"))
    monkeypatch.setenv("NORTHSTAR_TEST_MODE", "1")
    if sys.platform == "linux":
        monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path/"linux-user-config"))
    # Tests never make live model calls: no keys reach them.
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("NORTHSTAR_VAULT_KEY_FILE", raising=False)
    monkeypatch.delenv("CREDENTIALS_DIRECTORY", raising=False)
    monkeypatch.delenv("NS_EXPERIMENT_MAC_VAULT", raising=False)
    monkeypatch.setenv("NORTHSTAR_NO_KEYCHAIN", "1")
    from northstar_agent_memory import config

    config.defaults.cache_clear()
    yield tmp_path / "northstar-home"


@pytest.fixture(autouse=True)
def no_vendor_programs(tmp_path, monkeypatch):
    """The harness route runs Claude Code and Codex, which are on the machine that runs the tests: no test may
    start them, find them, or read their login. A test that needs a run fakes `harness.run_process` and names a
    program in settings; one that needs a lookup patches the lookup (see tests/models/test_model_harness_*.py)."""
    from northstar_agent_memory.models import harness, harness_claude, harness_codex

    def refuse(argv, **kwargs):
        raise AssertionError("a test tried to start a program: fake harness.run_process")

    monkeypatch.setattr(harness, "run_process", refuse)
    monkeypatch.setattr(harness_claude, "bundled_copies", lambda: [])
    monkeypatch.setattr(harness_codex, "CODEX_APP_BINARY", tmp_path / "no-chatgpt-app" / "codex")
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "no-codex-home"))
    real_which = shutil.which
    monkeypatch.setattr(shutil, "which", lambda cmd, *a, **k: None if cmd in ("claude", "claude.exe", "codex", "codex.exe") else real_which(cmd, *a, **k))

@pytest.hookimpl(tryfirst=True)
def pytest_configure(config):
    if sys.platform != "win32":
        return
    from northstar_agent_memory import paths

    parent = paths.windows_test_parent()
    parent.mkdir(parents=True, exist_ok=True)
    run = tempfile.TemporaryDirectory(dir=parent, prefix="run-")
    config.add_cleanup(run.cleanup)
    patch = pytest.MonkeyPatch()
    config.add_cleanup(patch.undo)
    for key in ("TEMP", "TMP", "TMPDIR"):
        patch.setenv(key, run.name)
    patch.setattr(tempfile, "tempdir", run.name)
    # Never pass a caller's arbitrary directory to pytest for recursive clearing.
    config.option.basetemp = str(Path(run.name) / "pytest")
