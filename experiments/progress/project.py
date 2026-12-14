"""Only temporary, user-supplied synthetic turns. No outcomes, scoring or model."""
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "threads"))
import feed


def setup(area, package):
    root = feed.setup(area, package)
    os.environ.update(NORTHSTAR_DIRECTION="1", NORTHSTAR_TRAJECTORY="1")
    return root


def examples():
    visits = json.loads((HERE / "demo.json").read_bytes())
    # Expand a conversation past the 60-message boundary with distinct local questions.
    scenarios = ("刚发版", "早高峰", "副本延迟", "跨区部署", "网络波动", "库存改变")
    details = [
        ("缓存应该何时更新", "可以在写成功后通知读取端失效。"),
        ("缓存多久算太久", "先从业务允许的旧数据窗口反推。"),
        ("缓存过期会影响多少人", "先估算有多少读取落在这些键上。"),
        ("缓存如果不更新怎么办", "先检查通知是否成功和旧值的存活上限。"),
        ("缓存过期策略还能解释得细一点吗", "区分主动通知和过期后第一次读取。"),
    ]
    visits[1]["turns"][3:3] = [[scene + "时，" + q + "？", a] for scene in scenarios for q,a in details]
    return visits


def add(root, project, area, visits):
    from northstar_agent_memory.connectors.exports import import_chat
    from northstar_agent_memory.core.history import SQLiteHistoryStore
    from northstar_agent_memory.core.ports import WorkEvent
    from northstar_agent_memory import product
    sources = []
    for i, visit in enumerate(visits):
        turns = [dict(role=role, text=text) for pair in visit["turns"]
                 for role,text in zip(("user","assistant"),pair,strict=True) if text]
        cid = project.split(":")[-1]+"-conversation-"+str(i)
        story = dict(slug=cid, title=visit["title"], visits=[turns,turns])
        host, key, doc = feed.sample.export_visit(story, i%2)
        start = datetime(2026,6,28,tzinfo=timezone.utc) - timedelta(days=i)
        def stamp(n):
            return (start + timedelta(minutes=n)).isoformat().replace("+00:00","Z")
        if "mapping" in doc:
            for n, row in enumerate(doc["mapping"].values()):
                row["message"]["create_time"] = stamp(n)
        else:
            for n, row in enumerate(doc["chat_messages"]):
                row["created_at"] = stamp(n)
        path = area/(key+".json")
        path.write_text(json.dumps(doc,ensure_ascii=False),encoding="utf8")
        result = import_chat(root,project,host,path,conversation_id=key,session="import-"+str(i))
        sid = result["source_id"]
        status = result["maintenance"]
        if "snapshot" in visit:
            snap = visit["snapshot"]
            with SQLiteHistoryStore(root) as db:
                sha = db.put_blob(snap["text"].encode("utf8"),"text/plain")
                db.append_work_event(WorkEvent("file:"+key,sid,"file_version",snap["name"],"strong",sha,
                                               occurred_at=stamp(len(turns))))
            status = product.after_capture(root, project)
        if status["status"]!="ok" or status.get("calls") or status.get("pending") or status.get("errors"):
            raise RuntimeError("local maintenance incomplete")
        sources.append(sid)
    return sources


def bound(package, root, project, source, name="session_progress", args=None):
    before = os.environ.get("NORTHSTAR_CURRENT_SOURCE")
    try:
        os.environ["NORTHSTAR_CURRENT_SOURCE"] = source
        return feed.call(package,root,project,{"result":(name,args or {})})["result"]
    finally:
        if before is None:
            os.environ.pop("NORTHSTAR_CURRENT_SOURCE",None)
        else:
            os.environ["NORTHSTAR_CURRENT_SOURCE"] = before
