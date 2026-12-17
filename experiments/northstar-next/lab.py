"""Synthetic-source adapter. Every project and every source originates inside this process."""
from pathlib import Path
import os
import sys
import json
from datetime import datetime, timedelta, timezone
from time import perf_counter
from contextlib import contextmanager
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "src"))
sys.path.insert(0, str(HERE))
from northstar_agent_memory import product, policy
from northstar_agent_memory.core.history import SQLiteHistoryStore
from northstar_agent_memory.transcript import Source, Message


def stamp(n):
    return (datetime(2026, 8, 1, 10, tzinfo=timezone.utc) + timedelta(minutes=n)).isoformat()


@contextmanager
def temporary():
    with TemporaryDirectory(prefix="northstar-next-") as temp:
        folder = Path(temp)
        os.environ.update(NORTHSTAR_HOME=str(folder / "sandbox"), NORTHSTAR_TEST_MODE="1",
                          NORTHSTAR_NO_KEYCHAIN="1")
        yield folder


def project_at(folder):
    work = folder / "fictional"
    work.mkdir(parents=True)
    root = folder / "data"
    project = policy.register(root, work)
    assert policy.preference(root, project, "model", "local") == "local"
    return root, project, work


def ingest(root, project, sources):
    """Source entries are (ID, title, [(time index, speaker, content)...])."""
    with SQLiteHistoryStore(root) as db:
        for sid, title, turns in sources:
            messages = []
            for i, (number, actor, body) in enumerate(turns):
                speaker = "assistant" if actor == "assistant" else "user"
                origin = {"assistant":"assistant_output", "paste":"pasted"}.get(actor,"typed")
                messages.append(Message(f"{sid}-{i}", sid, i, speaker, body, stamp(number), origin=origin))
            db.add_source_from_transcript(Source(sid, app="codex", title=title,
                                          started_at=stamp(turns[0][0]), messages=messages), scope=project)
    info = product.after_capture(root, project)
    assert info["calls"] == info["pending"] == 0 and not info["errors"], info
    return info["processed"]


def call(root, project, name, session="owner", **args):
    return product.tool_call(root, project, name, args, session=session)


def active(overview):
    return [row for t in overview["topics"] for key in ("ideas","questions","contextual","passages")
            for row in t[key]]


def timed(times, label, fn, *args, **kwargs):
    start = perf_counter()
    result = fn(*args, **kwargs)
    times.setdefault(label, []).append(round((perf_counter()-start)*1000, 4))
    return result


def write(path, obj):
    with path.open("x", encoding="utf-8") as f:
        f.write(json.dumps(obj, indent=2, ensure_ascii=False) + "\n")
