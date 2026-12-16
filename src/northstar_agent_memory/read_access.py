"""Reader exclusions. Only host lifecycle events and the local owner can change them.

A source or a tool argument is never a capability. An unbound reader takes
the union of exclusions. Native IDs and message bodies are not stored here.
"""
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime
import hashlib
import os
import secrets
import time

from . import policy

_binding = ContextVar("read_binding",default=None)
_PAIR = "project=? AND reader=?"
_THREAD = _PAIR+" AND source=?"
_MUTE = _PAIR+" AND native_session=?"
_PENDING, _UNCERTAIN, _BATCH = "!next", "!uncertain", "!batch"


def _digest(value):
    return hashlib.sha256(repr(value).encode("utf8")).hexdigest()


def pin(root,project,reader,source):
    """A dedicated process cannot inherit a future use of the same host ID."""
    with policy.settings(root) as db:
        row = db.execute(f"SELECT instance FROM read_conversation WHERE {_THREAD} AND ended=0",
                         (project,reader,source)).fetchone()
        return row[0] if row else ""


@contextmanager
def conversation(project,reader,source,instance=None):
    """Trusted host callback or launcher only. Never take this from message data."""
    token = _binding.set((project,reader,source,instance))
    try:
        yield
    finally:
        _binding.reset(token)


def _current(db,pair):
    bound = _binding.get()
    if bound and bound[:2]==pair and bound[2] is not None:
        row = db.execute(f"SELECT instance FROM read_conversation WHERE {_THREAD} AND ended=0",bound[:3]).fetchone()
        if row and (bound[3] is None or row[0]==bound[3]):
            return bound[2]
        return False
    return None


def thread_matches(project,reader,source):
    bound = _binding.get()
    if bound and bound[:2]==(project,reader) and bound[2]:
        return source==bound[2]
    return source==os.environ.get("NORTHSTAR_CURRENT_SOURCE")


def _restrictions(db,pair,source):
    # Unattributed exclusions (including pre-upgrade rows and a runner's
    # live lease) must not be bypassed by selecting a different conversation.
    if source is False:
        return [("",_UNCERTAIN)]
    sql = """SELECT m.native_session,m.turn,c.source FROM reader_mute m LEFT JOIN read_conversation c
              ON m.project=c.project AND m.reader=c.reader AND m.native_session=c.source AND c.ended=0
              WHERE m.project=? AND m.reader=?"""
    return [(s,t) for s,t,registered in db.execute(sql,pair)
            if not source or not registered or s==source]


def _muted(db,pair):
    return bool(db.execute("SELECT 1 FROM muted WHERE project=? AND session=?",pair).fetchone())


def blocked(db,project,reader):
    pair = project,reader
    return _muted(db,pair) or bool(_restrictions(db,pair,_current(db,pair)))


def live_submission(root,project,reader,host):
    """Compare a hook-driven tool call with its current trusted receipt.

    A dedicated process must match its pin. A shared hook launch needs
    one unambiguous submission. Never expose this stamp to the client.
    """
    pair=project,reader
    with policy.settings(root) as db:
        db.execute("BEGIN")
        source=_current(db,pair)
        if source is False or _muted(db,pair) or _restrictions(db,pair,source):
            return None
        rows=db.execute("""
            SELECT r.source,r.turn,c.instance,c.host,c.head,r.phase
              FROM read_receipt r JOIN read_conversation c USING(project,reader,source)
             WHERE r.project=? AND r.reader=? AND c.ended=0
               AND r.phase IN ('open','finishing') AND (? IS NULL OR r.source=?)
             LIMIT 2""",(*pair,source,source)).fetchall()
        if len(rows)!=1:
            return None
        sid,turn,instance,owner,head,phase=rows[0]
        if phase!="open" or turn!=head or (host and owner!=host):
            return None
        if (policy.isolated(root) or not db.execute("SELECT 1 FROM project WHERE id=? AND read_on=1",
                                                   (project,)).fetchone()):
            return None
        return sid,turn,instance,policy.versions_in(db,project,reader)


def _deny(db,key,turn):
    # Even an already active exclusion can carry a *new* request. A stale
    # confirmation issued before it must no longer clear that exclusion.
    db.execute("INSERT OR IGNORE INTO reader_mute VALUES(?,?,?,?)",(*key,turn))
    policy.invalidate_reader(db,*key[:2])


def _release(db,key,turn=None):
    query = f"DELETE FROM reader_mute WHERE {_MUTE}"
    if turn is None:
        return db.execute(query,key).rowcount
    return db.execute(query+" AND turn=?",(*key,turn)).rowcount


def unknown(root,project,reader,host,source=None):
    """No matching completion can be proved. Only a human can clear this."""
    with policy.settings(root) as db:
        _deny(db,(project,reader,source or "!unknown-"+host),_UNCERTAIN)


def begin(root,project,reader,host,source,turn,restriction,*,prompt,route=None):
    """Atomically bind a trusted submission before any push, even without capture."""
    key = project,reader,source
    number = _digest(turn)
    rule = restriction if restriction in ("session","turn") else ""
    with policy.settings(root) as db:
        db.execute("BEGIN IMMEDIATE")
        live = db.execute(f"SELECT instance FROM read_conversation WHERE {_THREAD} AND ended=0",key).fetchone()
        instance = live[0] if live else secrets.token_hex(16)
        old = db.execute(f"SELECT phase,restriction FROM read_receipt WHERE {_THREAD} AND turn=?",
                         (*key,number)).fetchone()
        if old:
            # Suppress replays, including authorization-looking text. Conflicting
            # reuse of an ID or a completion before submission cannot grant access.
            salt = old[1].partition(".")[0]
            if rule and (old[0]=="orphan" or old[1].partition('/')[0]!=salt+"."+_digest((instance,salt,rule,prompt))):
                _deny(db,key,_UNCERTAIN)
            return False
        db.execute("""INSERT INTO read_conversation VALUES(?,?,?,?,?,?,0,?)
                      ON CONFLICT(project,reader,source) DO UPDATE SET
                      head=excluded.head,seen=excluded.seen,ended=0,
                      instance=CASE WHEN ended=1 THEN excluded.instance ELSE instance END""",
                   (*key,host,number,time.time(),instance))
        salt = secrets.token_hex(16)
        signature = salt+"."+_digest((instance,salt,rule,prompt)) if rule else ""
        # Non-authoritative route codes only, no prompt words or preference text.
        if route:
            signature += "/" + route["mode"] + "/" + route["basis"]
        db.execute("INSERT INTO read_receipt VALUES(?,?,?,?,?,?)",(*key,number,"open",signature))
        # Keep a negative control even when capture is off or text is later edited.
        # Only a new native submission in this instance may lift it.
        from . import task_scope
        task_scope.record(db,(*key,instance),prompt,overlap=len(_active(db,key))>1)
        pending = _release(db,key,_PENDING)
        if pending:
            _deny(db,key,_BATCH)
        # With no native sequence, the first arrival and another overlapping
        # submission can both be the turn the owner meant to protect.
        if rule=="turn" or db.execute(f"SELECT 1 FROM reader_mute WHERE {_MUTE} AND turn=?",
                                       (*key,_BATCH)).fetchone():
            _deny(db,key,number)
        if rule=="session":
            _deny(db,key,"")
        if not rule:
            from . import course_notice
            course_notice.reserve(db,key,number)
        return True


def completing(root,project,reader,source,turn):
    """Claim exactly one Stop or Interrupt. A duplicate cannot unlock a live Stop."""
    key = project,reader,source,_digest(turn)
    with policy.settings(root) as db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute(f"""UPDATE read_receipt SET phase='finishing'
                      WHERE {_THREAD} AND turn=? AND phase='open'""",key).rowcount:
            return True
        db.execute("INSERT OR IGNORE INTO read_receipt VALUES(?,?,?,?,'orphan','')",key)
        return False


def finish(root,project,reader,source,turn):
    key = project,reader,source
    number = _digest(turn)
    with policy.settings(root) as db:
        if db.execute(f"""UPDATE read_receipt SET phase='done'
                      WHERE {_THREAD} AND turn=? AND phase='finishing'""",(*key,number)).rowcount:
            if _release(db,key,number):
                if not _active(db,key):
                    _release(db,key,_BATCH)
                policy.invalidate_reader(db,project,reader)


def _active(db,key):
    return [r[0] for r in db.execute(f"""SELECT turn FROM read_receipt WHERE {_THREAD}
                        AND phase IN ('open','finishing') ORDER BY turn""",key)]


def end(root,project,reader,source,turn):
    """A stale SessionEnd, or one racing a different open turn, has no authority."""
    key = project,reader,source
    with policy.settings(root) as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(f"SELECT head FROM read_conversation WHERE {_THREAD} AND ended=0",key).fetchone()
        if not row or not turn or row[0]!=_digest(turn):
            return False
        # A host can omit an earlier ordinary Stop (e.g. a paste). The latest
        # completed turn can close the conversation, but cannot release a
        # concurrent restricted turn or race an answer still being processed.
        if db.execute(f"""SELECT 1 FROM read_receipt WHERE {_THREAD} AND
               (phase='finishing' OR (phase='open' AND turn=?))""",
                      (*key,row[0])).fetchone():
            return False
        if db.execute(f"""SELECT 1 FROM reader_mute WHERE {_MUTE} AND turn NOT IN ('',?)""",
                      (*key,_PENDING)).fetchone():
            return False
        db.execute(f"UPDATE read_receipt SET phase='done' WHERE {_THREAD} AND phase='open'",key)
        db.execute(f"UPDATE read_conversation SET ended=1 WHERE {_THREAD}",key)
        if _release(db,key,"") + _release(db,key,_PENDING):
            policy.invalidate_reader(db,project,reader)
        return True


def _scope(turns):
    if _UNCERTAIN in turns:
        return "unresolved"
    if "" in turns:
        return "session"
    if _PENDING in turns:
        return "pending"
    return "turn" if turns else "allowed"


def revision(root,project,reader):
    return _digest(policy.reader_versions(root,project,reader))


def permitted_revision(root,project,reader):
    """The browser has no thread binding. Check visibility and version together."""
    from .maintenance import gated_scope_held
    if policy.isolated(root) or gated_scope_held(root,project):
        return None
    with policy.settings(root) as db:
        db.execute("BEGIN")
        pair=project,reader
        # A delivery needs exactly the same whole-reader veto as _status,
        # without building labels or enumerating every active conversation.
        if (not db.execute("SELECT 1 FROM project WHERE id=? AND read_on=1",(project,)).fetchone()
                or _muted(db,pair) or _restrictions(db,pair,None)):
            return None
        return _digest(policy.versions_in(db,*pair))


def _targets(db,pair):
    """Local controls only. Never expose a conversation list to the assistant."""
    data = {}
    for s,t in _restrictions(db,pair,None):
        data.setdefault(s,[]).append(t)
    targets = [{"id":"*","label":"整个读取绑定","scope":"session" if _muted(db,pair) else "allowed","active":False}]
    identities = {}
    for source,host,seen in db.execute(f"""SELECT source,host,seen FROM read_conversation
            WHERE {_PAIR} AND ended=0 ORDER BY seen DESC""",pair):
        when = datetime.fromtimestamp(seen).strftime("%m-%d %H:%M")
        active = _active(db,(*pair,source))
        identities[source]=source
        targets.append(dict(id=source,label=f"{host} · {when} · {source[5:13]}",
                            scope=_scope(data.pop(source,[])),active=bool(active),
                            checkpoint=_digest((seen,active))))
    for source in sorted(data):
        # Legacy, missing identity, or an interrupted standalone runner.
        alias = "unbound-"+_digest(source)
        identities[alias]=source
        targets.append(dict(id=alias,label="身份待核 · "+alias[8:16],scope="unresolved",active=False))
    return targets,identities


def _status(db,pair,disabled,local):
    current = None if local else _current(db,pair)
    turns = _restrictions(db,pair,current)
    muted = _muted(db,pair)
    project = db.execute("SELECT read_on FROM project WHERE id=?",(pair[0],)).fetchone()
    scope = ("disabled" if disabled or not project or not project[0] else
             "session" if muted else _scope([t for s,t in turns]))
    selected = policy.sources_in(db,*pair)
    result = dict(scope=scope,readable=scope=="allowed",
                  sources="all" if selected is None else "limited" if selected else "none")
    if not disabled and current is not False:
        condition = " AND source=?" if current else ""
        live = db.execute(f"""SELECT restriction FROM read_receipt WHERE {_PAIR}
                           AND phase IN ('open','finishing'){condition} LIMIT 2""",
                          (*pair,current) if current else pair).fetchall()
        if len(live)==1 and live[0][0].count("/")==2:
            from .history_use import explain
            _,mode,basis=live[0][0].split("/")
            result["route"]=dict(mode=mode,basis=basis,reason=explain(basis),when="submission",authority="none")
    if local:
        targets,_ = _targets(db,pair)
        result.update(revision=_digest(policy.versions_in(db,*pair)),reader=pair[1],targets=targets)
    else:
        result.update(binding="unavailable" if current is False else "conversation" if current else "shared_reader",
                      conversation=current[5:13] if current else None,
                      recovery="Only the local owner can explicitly resume. No tool argument can grant access.",
                      limits="Read permission only. No control over host caches. Without a host callback, a query opt-out applies to that request only.",
                      expiry={"session":"owner" if muted else "matching SessionEnd or owner",
                              "pending":"matching next completion or owner","turn":"matching Stop, StopFailure or Interrupt, or owner",
                              "unresolved":"owner","disabled":"separate controls","allowed":None}[scope])
        if current is False:
            result.update(recovery="This dedicated connection has no matching live conversation. Check the local launcher.",
                          expiry="matching live conversation required")
    return result


def status(root,project,reader,*,local=False,disabled=False):
    from .maintenance import gated_scope_held
    disabled = disabled or policy.isolated(root) or gated_scope_held(root,project)
    with policy.settings(root) as db:
        db.execute("BEGIN")
        return _status(db,(project,reader),disabled,local)


def control(root,project,reader,*,target,action,expected_revision,checkpoint=None):
    """Local owner only. Compare and apply in one write transaction, never from MCP."""
    pair = project,reader
    if action not in ("turn","session","resume") or policy.isolated(root):
        raise ValueError("此操作不可用。")
    with policy.settings(root) as db:
        db.execute("BEGIN IMMEDIATE")
        if not db.execute("SELECT 1 FROM project WHERE id=?",(project,)).fetchone():
            raise ValueError("项目不可用。")
        targets,identities = _targets(db,pair)
        row = next((r for r in targets if r["id"]==target),None)
        if (not row or expected_revision!=_digest(policy.versions_in(db,*pair))
                or row.get("checkpoint")!=checkpoint):
            raise ValueError("读取范围或轮次已变，请核对最新状态再操作。")
        if target=="*":
            if action=="turn":
                raise ValueError("请先选择已登记的会话。")
            if action=="session":
                db.execute("INSERT OR IGNORE INTO muted VALUES(?,?)",pair)
            else:
                db.execute("DELETE FROM muted WHERE project=? AND session=?",pair)
        else:
            key = *pair,identities[target]
            if not row["active"] and action!="resume":
                # A SessionEnd for a previously completed turn cannot cancel
                # a *new* restriction armed while that session was idle.
                db.execute(f"UPDATE read_conversation SET head='' WHERE {_THREAD}",key)
            if action=="resume":
                _release(db,key)
            elif row["scope"]=="unresolved":
                raise ValueError("无法确定会话，请核对绑定。")
            elif action=="session":
                _deny(db,key,"")
            else:
                for number in _active(db,key) or [_PENDING]:
                    _deny(db,key,number)
        policy.invalidate_reader(db,*pair)
    return status(root,*pair,local=True)
