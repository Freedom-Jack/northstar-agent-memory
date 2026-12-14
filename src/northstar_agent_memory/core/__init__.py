"""Northstar's core: the stores, events and ports every part builds on (MEMORY-ARCHITECTURE §2, §3).

The core makes no model calls. Code decides; models only propose, through proposals the write gate checks.

What is exported here is what the parts above the core use: the ports and their records, the SQLite adapters, the write
gate with its projector, the invariants and the replay check. The submodules hold the rest.
"""

# The capture watchdog runs before the vault and scope checks. Keep importing
# core.vault independent of the projector, write gate and other SQLite adapters.
from importlib import import_module as _import_module

_EXPORTS = {
    "INVARIANTS": "invariants",
    "STORES": "db",
    "ApplyResult": "ports",
    "EncryptionRequired": "db",
    "EventEnvelope": "events",
    "EvidenceQuote": "ports",
    "GateResult": "gate",
    "HistoryConflict": "history",
    "HistoryStore": "ports",
    "IndexPort": "ports",
    "MemoryReader": "ports",
    "MemoryWriter": "ports",
    "ModelCall": "ports",
    "OverviewStore": "ports",
    "ProjectionError": "projector",
    "Projector": "projector",
    "ProjectorPort": "ports",
    "Proposal": "ports",
    "Rejection": "ports",
    "RunStore": "ports",
    "SQLiteHistoryStore": "history",
    "SQLiteIndexStore": "index_store",
    "SQLiteMemoryReader": "reader",
    "SQLiteOverviewStore": "overview_store",
    "SQLiteRunStore": "runs",
    "SQLiteWorkingStore": "working",
    "SearchHit": "ports",
    "SearchQuery": "ports",
    "UserAuthority": "gate",
    "Verdict": "ports",
    "Violation": "invariants",
    "WorkingStore": "ports",
    "WriteGate": "gate",
    "canonical_hash": "replay",
    "make_event": "events",
    "new_id": "ids",
    "open_store": "db",
    "rebuild": "replay",
    "sweep": "invariants",
    "transaction": "db",
    "utc_now": "ids",
    "validate": "events",
    "verify_replay": "replay",
}
_SUBMODULES = frozenset(_EXPORTS.values()) | {"vault"}
__all__ = list(_EXPORTS)


def __getattr__(name: str):
    if name in _SUBMODULES:
        return _import_module(f".{name}", __name__)
    module = _EXPORTS.get(name)
    if module is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    attribute = "Projector" if name == "ProjectorPort" else name
    value = getattr(_import_module(f".{module}", __name__), attribute)
    globals()[name] = value
    return value


def __dir__():
    return sorted(set(globals()) | _SUBMODULES | set(__all__))
