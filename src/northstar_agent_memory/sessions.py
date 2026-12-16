"""Single-conversation direction, independent of the reader's project-wide memory.

Only a native callback, a managed turn or the local user's source selection binds
a conversation. No thread locator or approval is accepted from MCP arguments.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import sys
import time

from . import direction, policy, product, reasoning
from .core import vault
from .core.history import SQLiteHistoryStore

TTL = 15 * 60


def enabled():
    return os.environ.get("NORTHSTAR_DIRECTION") == "1"


def trajectory_enabled():
    return os.environ.get("NORTHSTAR_TRAJECTORY") == "1"


def progress_enabled():
    return enabled() and trajectory_enabled() and os.environ.get("NORTHSTAR_PROGRESS") != "0"


def sources(root,project,reader):
    """Return authorized chat headings. Never use an unreviewed old turn for a preview."""
    if not progress_enabled() or not policy.enabled(root,project,"read",reader):
        raise PermissionError("会话进展不可用。")
    token = policy.delivery_token(root,project,reader)
    selected = policy.allowed_sources(root,project,reader)
    with policy.settings(root) as db:
        forgotten = {row[0] for row in db.execute("SELECT source FROM forgotten WHERE project=?",(project,))}
    exclude = product._forgotten_mentions(forgotten)
    with SQLiteHistoryStore(root) as history:
        rows = history.conn.execute("""SELECT id,app,title,started_at FROM source s
              WHERE tenant_id='local' AND scope=? AND kind='chat' AND EXISTS
                (SELECT 1 FROM message m WHERE m.source_id=s.id AND m.tenant_id=s.tenant_id
                 AND m.speaker='user' AND m.origin='typed' AND m.fidelity IN ('verbatim','reconciled'))
              ORDER BY started_at DESC,id""",(project,))
        out = []
        for r in rows:
            if r["id"] in forgotten or selected is not None and r["id"] not in selected:
                continue
            title = r["title"] or ""
            if exclude:
                title = exclude.sub("[已删除来源]",title)
            out.append(dict(source_id=r["id"],title=title,app=r["app"],date=r["started_at"]))
    if not progress_enabled() or token!=policy.delivery_token(root,project,reader) or not policy.enabled(root,project,"read",reader):
        raise PermissionError("可读范围已变，请刷新。")
    return {"enabled":True,"sources":out}


def _sealed():
    return trajectory_enabled() or reasoning.enabled()


def _permitted(root, project):
    if trajectory_enabled():
        return vault.enrolled(root) and not policy.isolated(root)
    return reasoning.allowed(root,project)


def _digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def _snapshot(root, project, reader, source):
    # The source tool is the authority for project, source selection and erasure.
    original = product.tool_call(root, project, "source", {"source_id": source}, session=reader)
    if original.get("source_id") != source:
        raise PermissionError("conversation unavailable")
    with SQLiteHistoryStore(root) as history:
        info = history.get_source_info(source)
        if not info or info["kind"] != "chat":
            raise PermissionError("select a conversation")
        locations = {}
        previous = None
        for r in history.conn.execute("""SELECT id,branch,meta,speaker,fidelity FROM message
                WHERE source_id=? AND tenant_id='local' ORDER BY branch,ordinal,seq""",(source,)):
            pair = previous if previous and r["speaker"]=="assistant" else r["id"]
            previous = r["id"] if r["speaker"]=="user" else None
            if r["fidelity"] in {"verbatim","reconciled"}:
                locations[r["id"]] = (r["branch"],json.loads(r["meta"]).get("native_turn_id") or pair)
    if len({branch for branch, _ in locations.values()}) > 1:
        raise PermissionError("ambiguous conversation branches")
    # Edited or retired turns are not available from the unclassified archive.
    raw = {r["message_id"] for r in product._archive_rows(root,[project],{},project,reader,only_source=source)
           if r["source_id"] == source}
    active = {}
    for row in product._records(root,[project],{},project,reader,only_source=source):
        if row["source_id"] == source and row["attribution"] != "system_inference":
            active.setdefault(row["message_id"], []).append(row)
    messages = []
    for entry in original["messages"]:
        mid = entry["id"]
        if mid not in locations or entry["origin"] not in {"typed","assistant_output"}:
            continue
        base = dict(entry, source_id=source, turn_id=locations[mid][1], version=1)
        if mid in raw and entry["speaker"] == "user":
            messages.append(base)
            continue
        for part in active.get(mid, []):
            if part["kind"] == "quote" or part["attribution"] == "quoted_material":
                continue
            # A revision addresses its own wording, not the old archive range.
            messages.append(dict(base, text=part["text"], version=part["version"], item_id=part["id"],
                                 recorded_at=part["recorded_at"],
                                 start=part["start"] if part["text"] == part["source_quote"] else 0))
    # Work references and a held-back last turn must also invalidate a pending consent.
    work = [dict({k:w[k] for k in ("id","kind","ref","label","evidence","occurred_at","snapshot") if k in w},
                 source_id=source) for w in original["work"] if w["id"] in active]
    last = next((r["id"] for r in reversed(original["messages"]) if r["speaker"] in ("assistant","user")),None)
    # Cross-conversation dispositions can remove an entire turn. An invisible
    # change of task must never make the earlier plan current by default.
    omitted = {}
    if progress_enabled():
        present = {r["id"] for r in messages}
        omitted = {r["id"]:None for r in original["messages"]
                   if r["origin"]=="typed" and r["speaker"]=="user" and r["id"] in locations
                   and r["id"] not in present and r["text"].strip()}
        if omitted:
            # The ordinary journal also checks visibility of the superseding
            # source. A historical quote can explain a gap but never fill it.
            for r in product._records(root,[project],{},project,reader,history=True):
                if r["source_id"]!=source or r["message_id"] not in omitted:
                    continue
                if (r["status"]=="superseded" and r["action"]=="supersede" and r["version"]==2
                        and r["speaker"]=="user" and r["attribution"]=="user_stated"
                        and r["text"]==r["source_quote"] and r["kind"] in {"decision","goal"}):
                    omitted[r["message_id"]] = dict(id=r["message_id"],source_id=source,origin="typed",
                        speaker="user",text=r["text"],turn_id=locations[r["message_id"]][1],version=r["version"],
                        item_id=r["id"],start=r["start"],occurred_at=r["occurred_at"],recorded_at=r["recorded_at"])
    return original["app"], messages, work, last, omitted


def _messages(root, project, reader, source):
    return _snapshot(root,project,reader,source)[:2]


def _report(root, project, reader, source, *, verify=False, practice=False, resume=False):
    if not enabled() or not policy.enabled(root,project,"read",reader):
        raise PermissionError("conversation review disabled")
    token = policy.delivery_token(root,project,reader)
    snapshot = _snapshot(root,project,reader,source)
    host, messages, work, last, omitted = snapshot
    checks = progress_enabled()
    local = trajectory_enabled()
    semantic = reasoning.enabled()
    prior=None
    if resume and checks and not omitted and not practice and not verify:
        from . import resumption, course
        if course.enabled():
            prior=resumption.previous(root,project,reader,source,messages)
    def current():
        return (enabled() and local == trajectory_enabled() and checks == progress_enabled() and semantic == reasoning.enabled()
                and policy.enabled(root,project,"read",reader)
                and token == policy.delivery_token(root,project,reader)
                and snapshot == _snapshot(root,project,reader,source)
                and (not prior or prior==resumption.previous(root,project,reader,source,messages)))
    if local:
        from . import trajectory
        # Always bind to the full authorized transcript, including rows outside
        # the decision window. A change anywhere expires the sealed offer.
        digest = _digest(["review-v3" if checks else "trajectory-v2",project,reader,source,token,snapshot])
        if checks and not verify:
            from . import session_check
            from . import course
            doc=course.document(root,project,reader,messages,work) if not omitted and course.enabled() else None
            report = session_check.inspect(messages,work,last,practice=practice,document=doc,previous=prior)
            if omitted:
                session_check.incomplete(report,omitted)
            if not policy.enabled(root,project,"update"):
                report.update(suggestion=None,practice_available=False)
                report["state"].pop("course",None)
                report["state"].update(timing="suppressed",muted=True,clarification="维护已暂停，只能查看现有记录。")
        else:
            report = None if verify else trajectory.report(messages,practice=practice)
        if not _permitted(root,project):
            if verify:
                raise PermissionError("encrypted profile required")
            report.update(suggestion=None,practice_available=False)
            if not report["state"].get("clarification"):
                report["state"]["clarification"] = (
                    "当前可核对进度。macOS 练习与续办还需要读写权限，以及在加密卷上注册、由独立密钥文件保护的资料库。"
                    if sys.platform=="darwin" else "当前只可核对进度。请在独立加密示例中体验练习。")
    elif semantic:
        from . import progress
        report = None
        digest = _digest(["review-v1",project,host,reader,source,token,messages])
        if verify:
            if not reasoning.allowed(root,project):
                raise PermissionError("semantic review disabled")
        else:
            try:
                packet = progress.practice_packet(messages) if practice else progress.packet(messages)
            except ValueError:
                data = None
            else:
                data = reasoning.interpret(root,project,"progress",packet,current)
            report = progress.resolve(messages,data) if data else progress.local(messages)
            available = report["state"]["status"] != "unavailable"
            report["practice_available"] = available and reasoning.allowed(root,project)
            if not available:
                report["state"]["clarification"] = (
                    "完整原话无法放入单次请求。请启用本地长会话检查，或在新会话重述目标、限制与进度。")
    else:
        report = direction.report(messages,requested=True)
        digest = _digest([project,host,reader,source,token,messages,report])
    if not current():
        raise PermissionError("conversation changed during review")
    return report, digest, current


def review(root, project, reader, source_id, *, requested=True, deduplicate=False, practice=False):
    """Give one short-lived offer, never the exercise. Native timing runs separately."""
    if not requested or (deduplicate and _sealed()):
        return {"status":"on_demand_only", "suggestion":None}
    if practice and not _sealed():
        raise PermissionError("explicit practice requires semantic review")
    binding = (project,reader,source_id)
    pending = None
    if _sealed():
        if not enabled() or not policy.enabled(root,project,"read",reader):
            raise PermissionError("conversation review disabled")
        # A new request, cancellation or revocation supersedes an in-flight
        # review even if the text and permissions subsequently match again.
        pending = "pending-" + secrets.token_hex(16)
        with policy.settings(root) as db:
            db.execute("INSERT OR REPLACE INTO direction_offer VALUES(?,?,?,?,?,?,0)",
                       (*binding,pending,"",time.time()))
    report = None
    try:
        report, fingerprint, current = _report(root,project,reader,source_id,practice=practice)
    finally:
        if pending and (not report or not report["suggestion"]):
            with policy.settings(root) as db:
                db.execute("DELETE FROM direction_offer WHERE offer=?",(pending,))
    suggestion = report["suggestion"]
    if not suggestion:
        return report
    exercise = suggestion.pop("exercise")
    offer = ("native-" if deduplicate else "") + secrets.token_hex(16)
    stored = offer
    if pending:
        if not _permitted(root,project):
            raise PermissionError("semantic review disabled")
        # Carry the sealed exercise with the local reader. No derived text in
        # settings or backups, and no second model decision after consent.
        sealed = vault.protect(root,json.dumps([offer,fingerprint,exercise],ensure_ascii=False).encode())
        offer = "review-" + base64.urlsafe_b64encode(sealed).decode("ascii")
        stored = _digest(offer)
        if not current() or not _permitted(root,project):
            raise PermissionError("review expired before delivery")
    now = time.time()
    with policy.settings(root) as db:
        db.execute("BEGIN IMMEDIATE")
        if pending:
            if not db.execute("""UPDATE direction_offer SET offer=?,digest=?,created=?
                   WHERE project=? AND reader=? AND source=? AND offer=? AND used=0""",
                   (stored,fingerprint,now,*binding,pending)).rowcount:
                raise PermissionError("review was cancelled or superseded")
        else:
            old = db.execute("""SELECT * FROM direction_offer WHERE project=? AND reader=? AND source=?""",
                             binding).fetchone()
            if old and old["digest"] == fingerprint and deduplicate:
                return dict(report,suggestion=None,status="duplicate_turn")
            db.execute("INSERT OR REPLACE INTO direction_offer VALUES(?,?,?,?,?,?,0)",
                       (*binding,stored,fingerprint,now))
    suggestion.update(id=offer,source_id=source_id,expires=now+TTL)
    return report


def cancel(root, project, reader, source):
    with policy.settings(root) as db:
        db.execute("""DELETE FROM direction_offer WHERE project=? AND reader=? AND source=?""",
                   (project,reader,source))


def cancel_offer(root,project,reader,source,offer_id):
    stored = _digest(offer_id) if offer_id.startswith("review-") else offer_id
    with policy.settings(root) as db:
        db.execute("DELETE FROM direction_offer WHERE project=? AND reader=? AND source=? AND offer=?",
                   (project,reader,source,stored))


def respond(root, project, reader, source_id, offer_id, text):
    """Consume the first response atomically, including refusals and ambiguous replies."""
    stopped = {"exercise":None, "status":"stopped"}
    if not isinstance(offer_id,str) or len(offer_id)>16000:
        return stopped
    semantic = offer_id.startswith("review-")
    with policy.settings(root) as db:
        row = db.execute("""UPDATE direction_offer SET used=1
            WHERE project=? AND reader=? AND source=? AND offer=? AND used=0
            RETURNING digest,created""",(project,reader,source_id,_digest(offer_id) if semantic else offer_id)).fetchone()
    if (not row or not 0 <= time.time()-row["created"] < TTL or not isinstance(text,str)
            or product.no_memory(text) or not enabled()):
        return stopped
    if not direction.accepts(text):
        # An ambiguous utterance never re-arms the ticket. Re-check the current
        # plan if the reader later wants to confirm.
        if trajectory_enabled() and ("?" in text or "？" in text or text.strip() in {"嗯","也许","可能","再看看","maybe"}):
            return dict(stopped,clarification="现在要开始这项练习吗？请重新查看建议后确认。")
        return stopped
    try:
        if semantic != _sealed():
            return stopped
        report, fingerprint, current = _report(root,project,reader,source_id,verify=True)
        if fingerprint != row["digest"] or not 0 <= time.time()-row["created"] < TTL:
            return stopped
        if semantic:
            sealed = base64.urlsafe_b64decode(offer_id[7:])
            _, bound, exercise = json.loads(vault.unprotect(root,sealed))
            if exercise=={"kind":"handoff"}:
                if not progress_enabled() or bound!=fingerprint:
                    return stopped
                from .session_check import handoff
                report,again,current = _report(root,project,reader,source_id)
                if again!=bound or (report.get("suggestion") or {}).get("kind")!="handoff":
                    return stopped
                exercise = handoff(report["state"])
            if fingerprint == bound and current() and _permitted(root,project):
                # A different request can replace the consumed ticket during
                # decryption, even if the transcript itself did not change.
                with policy.settings(root) as db:
                    live = db.execute("""SELECT 1 FROM direction_offer WHERE project=? AND reader=?
                            AND source=? AND offer=? AND used=1 AND digest=?""",
                            (project,reader,source_id,_digest(offer_id),fingerprint)).fetchone()
                if live and 0 <= time.time()-row["created"] < TTL:
                    if isinstance(exercise,dict):
                        return {"status":"ready","handoff":exercise,"exercise":None}
                    return {"exercise":exercise, "status":"started"}
            return stopped
    except (PermissionError,ValueError,vault.VaultError):
        return stopped
    if not report["suggestion"]:
        return stopped
    return {"exercise":report["suggestion"]["exercise"], "status":"started"}


def native_check(root,project,reader,source,question):
    """Reserve this callback before reading, so an intervening close can cancel it."""
    if (not progress_enabled() or not _permitted(root,project) or not policy.enabled(root,project,"update")
            or direction._QUOTED.search(question) or product.no_memory(question)
            or not (direction.requested(question) or "？" in question or "?" in question)):
        return {}
    binding=(project,reader,source)
    pending="pending-"+secrets.token_hex(16)
    with policy.settings(root) as db:
        db.execute("BEGIN IMMEDIATE")
        old=db.execute("SELECT * FROM direction_offer WHERE project=? AND reader=? AND source=?",binding).fetchone()
        if old and not old["used"] and 0<=time.time()-old["created"]<TTL:
            return {}
        db.execute("INSERT OR REPLACE INTO direction_offer VALUES(?,?,?,?,?,?,0)",
                   (*binding,pending,"",time.time()))
    try:
        return _after_answer(root,binding,question,pending,old)
    finally:
        # Never re-arm a consumed ticket. Keep an unchanged reminder suppressed
        # unless a later cancellation or reader action superseded the reservation.
        with policy.settings(root) as db:
            cleared=db.execute("DELETE FROM direction_offer WHERE offer=?",(pending,)).rowcount
            if cleared and old and old["used"]:
                db.execute("INSERT OR IGNORE INTO direction_offer VALUES(?,?,?,?,?,?,1)",
                           (*binding,old["offer"],old["digest"],old["created"]))


def _after_answer(root,binding,question,pending,old):
    from .session_check import signal
    project,reader,source=binding
    report,digest,current = _report(root,project,reader,source)
    step = report.get("suggestion")
    state = report["state"]
    explicit = direction.requested(question)
    if (not step or state.get("timing")!="eligible" and not explicit
            or not state.get("latest",{}).get("answer") or not current()):
        return {}
    # Preserve a one-way reminder key after consumption. A new turn always
    # expires consent, but an unchanged gap need not interrupt again.
    key = "native-v3-"+_digest(signal(report))+"-"
    stored=key+secrets.token_hex(16)
    if old and (old["digest"]==digest or old["offer"].startswith(key) and not explicit):
        return {}
    with policy.settings(root) as db:
        if not db.execute("""UPDATE direction_offer SET offer=?,digest=?,created=? WHERE project=?
                  AND reader=? AND source=? AND offer=? AND used=0""",
                  (stored,digest,time.time(),*binding,pending)).rowcount:
            return {}
    if not current():
        cancel_offer(root,project,reader,source,stored)
        return {}
    return {"suggestion":{k:step[k] for k in ("reason","action")}}


def _native_accept(root,project,reader,source,offer,text):
    """Rebuild locally on a fresh yes. No capabilities or prior raw text in injected context."""
    from .session_check import handoff,signal
    binding = (project,reader,source,offer)
    with policy.settings(root) as db:
        consumed=db.execute("""UPDATE direction_offer SET used=1 WHERE project=? AND reader=? AND source=?
            AND offer=? AND used=0 RETURNING digest,created""",binding).fetchone()
    if (not consumed or not 0<=time.time()-consumed["created"]<TTL or not direction.accepts(text)
            or not progress_enabled() or not _permitted(root,project)):
        return None
    try:
        report,digest,current=_report(root,project,reader,source)
        step=report.get("suggestion")
        if not step or digest!=consumed["digest"] or not offer.startswith("native-v3-"+_digest(signal(report))+"-"):
            return None
        result = handoff(report["state"])["text"] if step["kind"]=="handoff" else step["exercise"]
        if not current() or not _permitted(root,project) or not 0<=time.time()-consumed["created"]<TTL:
            return None
        with policy.settings(root) as db:
            if db.execute("""SELECT 1 FROM direction_offer WHERE project=? AND reader=? AND source=?
                          AND offer=? AND used=1""",binding).fetchone():
                return result
    except (PermissionError,ValueError,vault.VaultError):
        pass
    return None


def native_reply(root, project, reader, source, text):
    """Only the immediate next unambiguous user turn in the same trusted native conversation."""
    with policy.settings(root) as db:
        offer = db.execute("""SELECT offer FROM direction_offer
            WHERE project=? AND reader=? AND source=? AND used=0""",(project,reader,source)).fetchone()
    if not offer or not offer[0].startswith("native-"):
        return None
    if direction.accepts(text):
        # A second outstanding question from the assistant makes a bare yes ambiguous.
        try:
            _, prior = _messages(root,project,reader,source)
        except PermissionError:
            prior = []
        if not prior or prior[-1]["speaker"]!="assistant" or any(c in prior[-1]["text"] for c in "?？"):
            text = ""
    if offer[0].startswith("native-v3-"):
        return _native_accept(root,project,reader,source,offer[0],text)
    return respond(root,project,reader,source,offer[0],text)["exercise"]
