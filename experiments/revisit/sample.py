"""Synthetic speech -> ordinary local entry points. No annotations or expected outcomes."""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys


def setup(area, package):
    for key in tuple(os.environ):
        if key.startswith(("NORTHSTAR_", "OPENAI_", "ANTHROPIC_")) or key == "CREDENTIALS_DIRECTORY":
            os.environ.pop(key)
    os.environ.update(NORTHSTAR_HOME=str(area / "home"), NORTHSTAR_COMPARE="1",
                      NORTHSTAR_DISCOVERY="1", XDG_CONFIG_HOME=str(area / "config"))
    sys.path.insert(0, str(package))
    import northstar_agent_memory as ns
    from northstar_agent_memory import paths
    from northstar_agent_memory.core import vault
    if not Path(ns.__file__).resolve().is_relative_to(package.resolve()):
        raise RuntimeError("unexpected source tree")
    root = paths.data_root()
    if root.exists() or root.resolve() != area / "home" / "data":
        raise RuntimeError("expected a fresh local profile")
    if sys.platform == "win32" or sys.platform.startswith("linux"):
        vault.enroll(root, create_key=sys.platform.startswith("linux"))
    elif sys.platform=="darwin" and os.environ.get("NS_EXPERIMENT_MAC_VAULT")=="1":
        # Only the disposable synthetic harness opts in. Never inherit a
        # credential path. The product still checks the actual OS volume.
        import secrets
        from northstar_agent_memory.core import db
        if not db._darwin_temp(area) or not area.is_dir() or area.resolve()!=area:
            raise RuntimeError("macOS vault probe requires a resolved disposable test directory")
        key=area/"disposable.key"
        with os.fdopen(os.open(key,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o400),"wb") as handle:
            handle.write(secrets.token_bytes(32))
        os.environ["NORTHSTAR_VAULT_KEY_FILE"]=str(key)
        if not vault.enroll(root) or not vault.enrolled(root):
            raise RuntimeError("no encrypted profile for the synthetic run")
    return root


def register(root, work):
    from northstar_agent_memory.runtime_cli import dispatch
    from argparse import Namespace
    work.mkdir()
    return dispatch(Namespace(desk_command="init", folder=work, model="local", daily_calls=0),root)["project"]


def stories():
    return json.loads(Path(__file__).with_name("stories.json").read_bytes())


def export_visit(story, index):
    """Encode in the two supported export formats, in UTC, with an explicit active branch."""
    cid = f'{story["slug"]}-{index}'
    rows = []
    for j, turn in enumerate(story["visits"][index]):
        text, role = (turn, "user") if isinstance(turn, str) else (turn["text"], turn["role"])
        at = f"2026-05-{index+1:02}T06:{j:02}:00Z"
        rows.append((str(j), text, role, at))
    if index % 2 == 0:
        mapping = {}
        prev = None
        for key,text,role,at in rows:
            mapping[key] = dict(parent=prev, message=dict(author=dict(role=role), create_time=at,
                                content=dict(content_type="text", parts=[text])))
            prev = key
        return "chatgpt-chat", cid, dict(conversation_id=cid,title=story["title"],mapping=mapping,current_node=prev)
    return "claude-chat", cid, dict(uuid=cid,name=story["title"],chat_messages=[
        dict(uuid=key,text=text,sender="human" if role=="user" else role,created_at=at)
        for key,text,role,at in rows])


def capture(root, project, area, story):
    from northstar_agent_memory.runtime_cli import remember
    from northstar_agent_memory.connectors.exports import import_chat
    received = []
    for idx in story.get("order",range(len(story["visits"]))):
        if story["medium"]=="desk":
            for line in story["visits"][idx]:
                received.append(remember(root,project,line,f"visit-{idx}"))
        else:
            host,cid,doc = export_visit(story,idx)
            path = area / (cid+".json")
            path.write_text(json.dumps(doc,ensure_ascii=False),encoding="utf8")
            received.append(import_chat(root,project,host,path,conversation_id=cid,session=f"visit-{idx}"))
    if any(row["maintenance"].get("calls") or row["maintenance"].get("errors")
           or row["maintenance"].get("pending") or row["maintenance"].get("status")!="ok" for row in received):
        raise RuntimeError(f"Unexpected maintenance result: {received}")
    return received
