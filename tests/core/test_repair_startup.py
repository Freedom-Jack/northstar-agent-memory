"""Cold-import boundaries and compatibility of the public core re-exports."""

from importlib import import_module
from pathlib import Path
import subprocess
import sys

import pytest

from northstar_agent_memory import core


LEGACY_EXPORTS = {
    "db": "STORES EncryptionRequired open_store transaction",
    "events": "EventEnvelope make_event validate",
    "gate": "GateResult UserAuthority WriteGate",
    "history": "HistoryConflict SQLiteHistoryStore",
    "ids": "new_id utc_now",
    "index_store": "SQLiteIndexStore",
    "invariants": "INVARIANTS Violation sweep",
    "overview_store": "SQLiteOverviewStore",
    "ports": (
        "ApplyResult EvidenceQuote HistoryStore IndexPort MemoryReader MemoryWriter ModelCall "
        "OverviewStore ProjectorPort Proposal Rejection RunStore SearchHit SearchQuery Verdict WorkingStore"
    ),
    "projector": "ProjectionError Projector",
    "reader": "SQLiteMemoryReader",
    "replay": "canonical_hash rebuild verify_replay",
    "runs": "SQLiteRunStore",
    "working": "SQLiteWorkingStore",
}


def test_existing_exports_and_modules_resolve_to_the_same_objects():
    names = [name for exports in LEGACY_EXPORTS.values() for name in exports.split()]
    assert sorted(core.__all__) == sorted(names)
    assert set(names) | set(LEGACY_EXPORTS) | {"vault"} <= set(dir(core))
    for submodule, exports in LEGACY_EXPORTS.items():
        module = getattr(core, submodule)
        assert module is import_module(f"{core.__name__}.{submodule}")
        for name in exports.split():
            original = "Projector" if name == "ProjectorPort" else name
            assert getattr(core, name) is getattr(module, original)
    with pytest.raises(AttributeError):
        getattr(core, "unknown_export")


def test_capture_startup_does_not_import_unrelated_stores(tmp_path):
    # A new interpreter avoids modules imported by pytest collection. Test the
    # dependency boundary here. Elapsed time belongs in the paired experiment.
    program = """
import sys
sys.path.insert(0, sys.argv[1])
from northstar_agent_memory.capture import hook
from northstar_agent_memory import core
assert hook.cap_for(["UserPromptSubmit"]) == 1
assert "ProjectorPort" in dir(core)
from northstar_agent_memory.core import vault, db
assert db.vault is vault
for mod in ("gate", "history", "projector", "reader", "replay", "working"):
    assert f"{core.__name__}.{mod}" not in sys.modules, mod
from northstar_agent_memory.core import *
assert all(name in globals() for name in core.__all__)
assert Projector is core.projector.Projector
assert ProjectorPort is core.ports.Projector
assert Projector is not ProjectorPort
"""
    src = Path(core.__file__).resolve().parents[2]
    subprocess.run(
        [sys.executable, "-I", "-B", "-c", program, str(src)],
        cwd=tmp_path,
        check=True,
        timeout=30,
    )
