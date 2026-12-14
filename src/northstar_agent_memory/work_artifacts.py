"""Open a work snapshot already selected by an authorized source read."""

import base64
import hashlib
import json
import os
import re
import sys
from functools import lru_cache
from pathlib import Path

from .core import db, vault

CHUNK = 48 * 1024
MAX_VAULT_SNAPSHOT = 64 * 1024 * 1024


def annotate(root, rows):
    """Resolve labels only for authorized, already time-checked events. Never open files here."""
    from .core.history import SQLiteHistoryStore
    events = {r["message_id"]:r["source_id"] for r in rows if r["speaker"]=="work" and r["kind"]=="work"}
    if not events:
        return
    labels = {}
    ids = list(events)
    with SQLiteHistoryStore(root) as history:
        for start in range(0,len(ids),300):
            batch = ids[start:start+300]
            marks = ",".join("?" for _ in batch)
            for record in history.conn.execute(f"""SELECT id,source_id,kind,evidence,ref,meta FROM work_event
                    WHERE tenant_id='local' AND id IN ({marks})""",batch):
                if events[record["id"]]!=record["source_id"]:
                    continue
                metadata = json.loads(record["meta"])
                label = metadata.get("label") if isinstance(metadata,dict) else None
                label = " ".join(label.split())[:180] if isinstance(label,str) else ""
                ref = record["ref"]
                if record["kind"]=="commit":
                    text = label or "一次代码提交"
                else:
                    stem = Path(ref.replace("\\","/")).stem
                    text = label or ("工作文件 · "+stem[:120] if stem else "保存的工作记录")
                labels[record["id"]] = dict(work_label=label,display=text,work_kind=record["kind"],
                    evidence_strength=record["evidence"],use="evidence_only")
    for row in rows:
        if row["speaker"]=="work" and row["message_id"] in labels and row.get("attribution")=="work_event":
            row.update(labels[row["message_id"]])


@lru_cache(maxsize=64)
def _verified(path, signature, expected):
    # Cache only integrity metadata. Replacing or modifying the file invalidates this key.
    with path.open("rb") as f:
        if signature != _signature(os.fstat(f.fileno())):
            raise ValueError("work snapshot changed during verification")
        if hashlib.file_digest(f, "sha256").hexdigest() != expected:
            raise ValueError("work snapshot failed its SHA-256 check; restore a verified backup")
    return True


def _signature(st):
    return st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns


def snapshot_chunk(root, sha, size, offset):
    if type(offset) is not int or not 0 <= offset <= size:
        raise ValueError("invalid snapshot byte offset")
    store = Path(root).resolve() / "blobs"
    path = db.blob_path(sha, root)
    if path.is_symlink() or not path.resolve().is_relative_to(store):
        raise ValueError("work snapshot is outside the content-addressed store")
    if sys.platform == "darwin":
        db.require_encryption(path)
    try:
        with path.open("rb") as f:
            st = os.fstat(f.fileno())
            encrypted = vault.enrolled(root)
            if encrypted:
                if size > MAX_VAULT_SNAPSHOT or st.st_size > MAX_VAULT_SNAPSHOT + 1024*1024:
                    raise ValueError("vault snapshot exceeds the 64 MiB reader limit")
                raw = vault.unprotect(root, f.read())
                if len(raw) != size or hashlib.sha256(raw).hexdigest() != sha:
                    raise ValueError("work snapshot failed its SHA-256 check; restore a verified backup")
                content = raw[offset:offset+CHUNK]
            elif st.st_size != size:
                raise ValueError("work snapshot length differs from its stored record")
            else:
                _verified(path, _signature(st), sha)
                f.seek(offset)
                content = f.read(CHUNK)
            if _signature(st) != _signature(os.fstat(f.fileno())):
                raise ValueError("work snapshot changed during reading")
    except FileNotFoundError as exc:
        raise ValueError("work snapshot is missing; restore a verified backup") from exc
    end = offset + len(content)
    return {"offset": offset, "next": end if end < size else None, "encoding": "base64",
            "data": base64.b64encode(content).decode("ascii")}


def describe(row, root, workspace, offset):
    result = {k: row[k] for k in ("id","kind","ref","evidence","occurred_at","recorded_at")}
    meta = json.loads(row["meta"])
    if not isinstance(meta, dict):
        meta = {}
    if isinstance(meta.get("label"), str):
        result["label"] = meta["label"]
    if row["kind"] == "commit" and re.fullmatch(r"[0-9a-fA-F]{40}|[0-9a-fA-F]{64}", row["ref"]):
        result["git"] = {"commit": row["ref"], "repo_id": meta.get("repo"), "project_folder": workspace,
                         "command_in_project": "git show --stat " + row["ref"] + " --"}
    sha = row["snapshot_sha256"]
    if sha is not None:
        if row["byte_size"] is None:
            raise ValueError("missing work snapshot metadata")
        result["snapshot"] = {"sha256": sha, "size": row["byte_size"], "media_type": row["media_type"]}
        if offset is not None:
            result["snapshot"]["chunk"] = snapshot_chunk(root, sha, row["byte_size"], offset)
    elif offset is not None:
        raise ValueError("this work item has no saved snapshot")
    return result
