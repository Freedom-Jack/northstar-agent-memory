"""Import one explicitly chosen conversation, without extracting account exports to disk."""

import hashlib
import json
import re
import zipfile
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from uuid import UUID

from ..capture.secrets import scrub
from ..core.history import HistoryConflict, SQLiteHistoryStore
from ..transcript import Message, Source

HOSTS = ("chatgpt-chat", "claude-chat")
MAX_BYTES = 256 * 1024 * 1024


def identity(*parts: str) -> str:
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False).encode()).hexdigest()


def source_locator(app, meta):
    """Link a provider-issued conversation identifier only to its known native destination."""
    try:
        native = str(UUID(meta["native_id"]))
    except (KeyError, TypeError, AttributeError, ValueError):
        return None
    if app == "chatgpt-chat":
        return {"kind": "url", "value": "https://chatgpt.com/c/" + native}
    if app == "claude-chat":
        return {"kind": "url", "value": "https://claude.ai/chat/" + native}
    if app in ("codex", "claude-code"):
        prefix = "codex resume " if app == "codex" else "claude --resume "
        return {"kind": "command", "value": prefix + native}
    return None


def instant(value) -> str | None:
    if value is None:
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        dt = datetime.fromtimestamp(value, UTC)
    elif isinstance(value, str):
        dt = datetime.fromisoformat(value)
    else:
        raise ValueError("invalid timestamp")
    if dt.tzinfo is None:
        raise ValueError("source timestamp has no time zone")
    return dt.astimezone(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _documents(path: Path):
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as archive:
            members = [m for m in archive.infolist()
                       if re.fullmatch(r"conversations(?:[-_]\d+)?\.json", PurePosixPath(m.filename).name)]
            if not members:
                raise ValueError("export does not contain conversations JSON")
            if sum(m.file_size for m in members) > MAX_BYTES:
                raise ValueError("export too large; supply one selected conversation JSON")
            for member in members:
                with archive.open(member) as f:
                    yield json.load(f)
    else:
        if path.stat().st_size > MAX_BYTES:
            raise ValueError("export too large; supply one selected conversation JSON")
        with path.open(encoding="utf-8-sig") as f:
            yield json.load(f)


def _chats(host: str, path: Path):
    if host not in HOSTS:
        raise ValueError("expected chatgpt-chat or claude-chat")
    for payload in _documents(path):
        for chat in payload if isinstance(payload, list) else [payload]:
            if not isinstance(chat, dict):
                raise ValueError("invalid conversation record")
            native_id = chat.get("uuid") if host == "claude-chat" else chat.get("conversation_id") or chat.get("id")
            if not isinstance(native_id, str) or not native_id:
                raise ValueError("missing conversation identifier for selected host")
            yield native_id, chat


def list_chats(host, path):
    return [{"id": cid, "title": c.get("name") or c.get("title")} for cid, c in _chats(host, path)]


def _chatgpt(chat):
    # Exclude abandoned response branches and hidden/system/tool turns. A branch replacement
    # conflicts with a previous import so two incompatible histories never silently combine.
    mapping = chat.get("mapping")
    key = chat.get("current_node")
    if not isinstance(mapping, dict) or key not in mapping:
        raise ValueError("missing current ChatGPT export branch")
    seen, chain = set(), []
    while key is not None:
        if key in seen or key not in mapping:
            raise ValueError("incomplete or cyclic export branch")
        seen.add(key)
        node = mapping[key]
        chain.append((key, node.get("message")))
        key = node.get("parent")
    for key, msg in reversed(chain):
        if not isinstance(msg, dict):
            continue
        role = msg.get("author", {}).get("role")
        data = msg.get("content", {})
        if (role not in ("user", "assistant") or msg.get("metadata", {}).get("is_visually_hidden_from_conversation")
                or msg.get("recipient", "all") not in ("all", None)
                or data.get("content_type") not in ("text", "multimodal_text")):
            continue
        words = "\n".join(p for p in data.get("parts", []) if isinstance(p, str))
        if words.strip():
            yield str(key), role, words, instant(msg.get("create_time"))


def _claude(chat):
    rows = chat.get("chat_messages")
    if not isinstance(rows, list):
        raise ValueError("missing Claude chat_messages")
    parents = [r.get("parent_message_uuid") for r in rows if r.get("parent_message_uuid")]
    if len(set(parents)) != len(parents):
        raise ValueError("Claude export has alternative branches; provide the selected conversation branch")
    for row in rows:
        role = {"human": "user", "assistant": "assistant"}.get(row.get("sender"))
        if role is None:
            continue
        words = row.get("text") or "\n".join(b["text"] for b in row.get("content", [])
                                             if b.get("type") == "text" and isinstance(b.get("text"), str))
        if words.strip():
            if not row.get("uuid"):
                raise ValueError("missing Claude message identifier")
            yield row["uuid"], role, words, instant(row.get("created_at"))


def import_chat(root: Path, project: str, host: str, path: Path, *, conversation_id: str, session="default") -> dict:
    from .. import product

    if not product.enabled(root, project, "capture", session=session):
        return {"captured": 0, "status": "capture-off"}
    if not conversation_id:
        raise ValueError("select a conversation id")
    matches = [c for cid, c in _chats(host, path) if cid == conversation_id]
    if len(matches) != 1:
        raise ValueError("conversation must occur exactly once in the export")
    chat = matches[0]
    sid = "export-" + identity(project, host, conversation_id)
    turns = list((_chatgpt if host == "chatgpt-chat" else _claude)(chat))
    if not turns:
        raise ValueError("selected conversation has no supported visible text turns")
    source = Source(id=sid, project=project, app=host, title=scrub(chat.get("title") or chat.get("name") or "")[0],
                    started_at=turns[0][3], meta={"native_id": conversation_id, "capture": "selected-export"})
    ids = []
    for i, (key, role, words, at) in enumerate(turns):
        mid = "msg-" + identity(sid, key)
        ids.append(mid)
        source.messages.append(Message(mid, sid, i, role, scrub(words)[0], occurred_at=at, agent=host,
                                       origin="typed" if role == "user" else "assistant_output",
                                       model_family=("openai" if host == "chatgpt-chat" else "anthropic")
                                       if role == "assistant" else None,
                                       meta={"native_id": key}))
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate native message identity")
    with SQLiteHistoryStore(root) as store, store.batch():
        old = [m.message.id for m in store.messages_for_source(sid)]
        if ids[:len(old)] != old:
            raise HistoryConflict("selected branch was replaced or shortened; existing memory has been preserved")
        _, count = store.add_source_from_transcript(source, scope=project)
    maintenance = product.notify_capture(root, project)
    return {"captured": count, "source_id": sid, "visible_turns": len(turns), "maintenance": maintenance}
