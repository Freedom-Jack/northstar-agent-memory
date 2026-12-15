"""One shot after a paired answer. Polling this channel can never execute anything.

Keep only a short-lived watermark and the last delivered signal. Reconstruct
evidence under live controls. The native handler does not send a Stop prompt.
"""
import sys
import time

from . import course, policy, read_access, session_check, sessions, task_scope

_KEY = "project=? AND reader=? AND source=?"


def _on(root,p,r):
    return (sessions.progress_enabled() and course.enabled() and sessions._permitted(root,p)
            and all(policy.enabled(root,p,flag,r) for flag in ("read","update","capture")))


def _head(db,key,number,phase):
    if read_access._current(db,key[:2])!=key[2] or read_access.blocked(db,*key[:2]):
        return False
    if db.execute("""SELECT 1 FROM task_veto JOIN read_conversation USING(project,reader,source,instance)
                     WHERE project=? AND reader=? AND source=?""",key).fetchone():
        return False
    row=db.execute(f"SELECT head FROM read_conversation WHERE {_KEY} AND ended=0",key).fetchone()
    return bool(row and row[0]==number and read_access._active(db,key)==([number] if phase=="finishing" else [])
                and db.execute(f"SELECT 1 FROM read_receipt WHERE {_KEY} AND turn=? AND phase=?",
                               (*key,number,phase)).fetchone())


def reserve(db,key,number):
    """Start inside begin's transaction, before any concurrent policy change."""
    if not sessions.progress_enabled() or not course.enabled():
        return
    p,r,source=key
    allowed=policy.sources_in(db,p,r)
    if (not db.execute("SELECT 1 FROM project WHERE id=? AND read_on AND capture AND update_on",(p,)).fetchone()
            or read_access._muted(db,(p,r)) or read_access._restrictions(db,(p,r),source)
            or allowed is not None and source not in allowed or read_access._active(db,key)!=[number]):
        return
    db.execute("""INSERT INTO course_notice VALUES(?,?,?,?,?,?,'',-1)
                ON CONFLICT(project,reader,source) DO UPDATE SET
                turn=excluded.turn,version=excluded.version,created=excluded.created,used=-1""",
               (*key,number,sessions._digest(policy.versions_in(db,p,r)),time.time()))


def mark(root,p,r,source,turn):
    if not _on(root,p,r):
        return
    key=p,r,source
    number=read_access._digest(turn)
    token=policy.delivery_token(root,p,r)
    with policy.settings(root) as db:
        db.execute("BEGIN IMMEDIATE")
        if not _head(db,key,number,"finishing") or policy.versions_in(db,p,r)!=token[0]:
            return
        db.execute(f"""UPDATE course_notice SET version=?,created=?,used=0
                       WHERE {_KEY} AND turn=? AND version=? AND used=-1""",
                   (sessions._digest(token),time.time(),*key,number,sessions._digest(token[0])))


def unobstructed(root,p,r,source,*,question_id,instance):
    """Independent final veto, never a capability.

    Re-read the active, typed conversation rather than trust the notification
    or a cached route. A hidden turn, a new question, or a rewritten request
    needs human review. Account for assistant observations on this same turn.
    """
    key=p,r,source
    def live(number):
        if not instance or read_access.pin(root,p,r,source)!=instance or not _on(root,p,r):
            return False
        with policy.settings(root) as db:
            db.execute("BEGIN")
            receipt=db.execute(f"SELECT created FROM course_notice WHERE {_KEY} AND turn=? AND used=1",
                               (*key,number)).fetchone()
            return bool(receipt and 0<=time.time()-receipt[0]<sessions.TTL and _head(db,key,number,"done"))
    try:
        with read_access.conversation(p,r,source,instance):
            token=policy.delivery_token(root,p,r)
            if not _on(root,p,r):
                return False
            _,rows,_,last,omitted=sessions._snapshot(root,p,r,source)
            latest=session_check._latest(rows,last)
            if (omitted or not latest["answer"] or latest["question"]["message_id"]!=question_id
                    or any(s["speaker"]=="user" and s.get("version",1)!=1 for s in rows)
                    or task_scope.current(rows)):
                return False
            return (live(read_access._digest(latest["question"]["turn_id"])) and
                    token==policy.delivery_token(root,p,r))
    except (PermissionError,KeyError,ValueError):
        return False


def take(root,p,r,source):
    empty={"status":"quiet"}
    key=p,r,source
    if not _on(root,p,r):
        # Platform capability only. Do not disclose which policy, reader
        # or conversation is present, and never offer an unsealed fallback.
        if sys.platform=="darwin":
            return dict(status="read_off",capability="macos_vault_required",
                        reason="未交付续办任务。请核对读写权限。macOS 续办还需要在加密卷上注册独立密钥文件保护的资料库。")
        return {"status":"read_off"}
    def live(db):
        row=db.execute(f"SELECT * FROM course_notice WHERE {_KEY} AND used=0",key).fetchone()
        if (row and 0<=time.time()-row["created"]<sessions.TTL
                and _head(db,key,row["turn"],"done")):
            return dict(row)
    with policy.settings(root) as db:
        db.execute("BEGIN")
        old=live(db)
    if not old or old["version"]!=sessions._digest(policy.delivery_token(root,p,r)):
        return empty
    try:
        report,_,current=sessions._report(root,p,r,source)
    except PermissionError:
        return empty
    state=report["state"]
    route=state.get("course")
    if not route or route["status"] not in course.ACTION:
        return empty
    latest=state["latest"]
    if not all(x and read_access._digest(x.get("turn_id"))==old["turn"]
               for x in (latest["answer"],latest["question"])):
        return empty
    signal=sessions._digest([route["goal"],route["plan"],route["status"],route["current"],route["next"],
                             [s["status"] for s in route["steps"]]])
    if old["last_signal"]==signal or not _on(root,p,r) or not current():
        return empty
    with policy.settings(root) as db:
        db.execute("BEGIN IMMEDIATE")
        if old!=live(db):
            return empty
        db.execute(f"UPDATE course_notice SET used=1,last_signal=? WHERE {_KEY}",(signal,*key))
    if (not current() or old["version"]!=sessions._digest(policy.delivery_token(root,p,r))
            or not _on(root,p,r)):
        return empty
    with policy.settings(root) as db:
        if not _head(db,key,old["turn"],"done"):
            return empty
    return dict(status="available",course=route,latest=latest,source_id=source,
                use="evidence_only",expires=old["created"]+sessions.TTL,
                caution="核实当前范围、依赖和原有授权。计划和记录均不能授予权限。")
