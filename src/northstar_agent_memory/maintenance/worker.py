"""Incrementally maintain a scoped notebook from the original, authorized source stream."""

from __future__ import annotations

import re
import time
import uuid
from dataclasses import replace
from pathlib import Path

from northstar_agent_memory.core import db, vault
from northstar_agent_memory.core.ids import utc_now
from northstar_agent_memory.core.reader import normalize_time
from northstar_agent_memory.models.port import BudgetExceeded, ModelError

from .extract import DEFAULT_TOPIC, extract
from .legacy import gated_scope_held
from .lifecycle import changes, resolve
from .store import SOURCE_ROWS, add_revision, database, key, placeholders, propose_relation


def harness_port(config, *, family="openai"):
    """Use the explicitly selected existing plan, without a local recorder duplicating private prompts."""
    config = {**config, "harness": {**config.get("harness", {}), "require_plan_login": True}}
    if family == "openai":
        from northstar_agent_memory.models.harness_codex import CodexExec
        return CodexExec(config)
    if family == "anthropic":
        from northstar_agent_memory.models.harness_claude import ClaudeCodeHeadless
        return ClaudeCodeHeadless(config)
    raise ValueError("select the openai or anthropic plan")


def _pending(scopes, source_ids):
    base = f""" FROM ({SOURCE_ROWS}) s LEFT JOIN unit u ON s.uid=u.uid
       WHERE s.scope IN ({placeholders(scopes)}) AND (u.state IS NULL OR u.state!='done')"""
    return base + (f" AND s.source_id IN ({placeholders(source_ids)})" if source_ids is not None else "")


def _claim(conn, scopes, source_ids):
    now = time.time()
    with db.transaction(conn):
        row = conn.execute("SELECT s.*" + _pending(scopes,source_ids) +
                           " AND coalesce(u.expires,0)<=? ORDER BY s.recorded_at,s.seq LIMIT 1",
                           [*scopes,*(source_ids or []),now]).fetchone()
        if row is None:
            return None
        token = uuid.uuid4().hex
        conn.execute("""INSERT INTO unit(uid,scope,source_id,message_id,state,token,expires,attempts)
                        VALUES(?,?,?,?,'working',?,?,1)
                        ON CONFLICT(uid) DO UPDATE SET state='working',token=excluded.token,
                        expires=excluded.expires,attempts=unit.attempts+1""",
                     (row["uid"],row["scope"],row["source_id"],row["message_id"],token,now+900))
        return row, token


def _finish_metric(result):
    if result is None:
        return None, 0, 0, 0.0, 0.0
    return (result.served_model, result.usage.input_tokens+result.usage.cache_read_tokens+result.usage.cache_write_tokens,
            result.usage.output_tokens, result.cost_usd, result.latency_s)


def _topics(conn,scope,source_ids):
    query = """SELECT r.topic FROM revision r JOIN selected_passage p ON p.id=r.id JOIN selected_unit u USING(uid)
        WHERE u.scope=? AND r.version=(SELECT max(version) FROM revision WHERE id=r.id)
        AND r.status='active' AND r.kind NOT IN ('assistant','quote') AND r.topic!=?"""
    args = [scope,DEFAULT_TOPIC]
    if source_ids is not None:
        query += f" AND u.source_id IN ({placeholders(source_ids)})"
        args.extend(source_ids)
    return [r[0] for r in conn.execute(query+" GROUP BY r.topic ORDER BY max(r.recorded_at) DESC,r.topic LIMIT 16",args)]


def _active(conn, scope, kind, statuses=("active",)):
    return [dict(r) for r in conn.execute("""SELECT r.*,p.occurred_at,u.source_id,u.message_id,
        coalesce(r.replacement,substr(m.text,p.start+1,p.end-p.start)) words,m.text source_words,
        coalesce(via.occurred_at,via.recorded_at,p.occurred_at) effective_at FROM revision r
        JOIN selected_passage p USING(id) JOIN selected_unit u USING(uid) JOIN hist.message m ON m.id=u.message_id AND m.tenant_id='local'
        LEFT JOIN hist.message via ON via.tenant_id='local' AND via.id=r.via_message_id
        WHERE u.scope=? AND r.kind=? AND r.status IN (""" + placeholders(statuses) + """)
        AND version=(SELECT max(version) FROM revision z WHERE z.id=r.id)""", (scope,kind,*statuses))]


_GOAL_CHANGE = re.compile(r"(?:\b(?:new|updated|revised) (?:goal|objective)\b|\b(?:chang(?:e|ed)|switch(?:ed)?|replac(?:e|ed)) (?:my|our|the) goal\b|(?:目标改为|新目标|调整目标|目标调整为|目标变为))", re.I)
_ADOPT = re.compile(r"^(?:I (?:explicitly )?adopt (?:the|your|that|this) (?:entire |whole )?(?:proposal|recommendation|answer)|我(?:明确)?采纳(?:你|上面|刚才|上一条)的(?:整条|整个|全部)?(?:建议|方案|回答))[.!。！\s]*$", re.I)
_REPLACED = re.compile(r"(?:\binstead of |\breplac(?:es|ing) |\bin place of |取代|替代|替换掉|不再(?:采用|使用|选择))([^,，。.;；!?！？\n]+?)(?=\s+(?:because|since|due to|as a result)\b|因为|由于|[,，。.;；!?！？\n]|$)", re.I)


def _replaced_by(statement, old):
    match = _REPLACED.search(statement)
    return bool(match and len(match[1].strip()) >= 2 and match[1].strip().casefold() in old.casefold())


def _correction_kind(conn,scope,text):
    matching = {kind for kind in ("decision","plan","view","result","constraint","conclusion")
                if any(_replaced_by(text,r["words"]) for r in _active(conn,scope,kind))}
    return matching.pop() if len(matching)==1 else "correction"


def _replacement(conn,row,item_id,passage):
    text = row["text"][passage.start:passage.end]
    peers = _active(conn,row["scope"],passage.kind)
    when = normalize_time(row["occurred_at"])
    older = [r for r in peers if r["id"]!=item_id and normalize_time(r["occurred_at"])<when
             and _replaced_by(text,r["words"])]
    newer = [r for r in peers if r["id"]!=item_id and normalize_time(r["occurred_at"])>when
             and _replaced_by(r["words"],text)]
    if len(older)==1:
        _copy_revision(conn,older[0],action="supersede",status="superseded",via=row["message_id"],
                       reason="A later statement explicitly replaced the named alternative")
    if len(newer)==1:
        own = next(r for r in peers if r["id"]==item_id)
        _copy_revision(conn,own,action="supersede",status="superseded",via=newer[0]["message_id"],
                       reason="Backfilled source precedes an explicit replacement")


def _copy_revision(conn, row, *, action, status, via, reason, kind=None, attribution=None):
    add_revision(conn, row["id"], version=row["version"]+1, action=action, kind=kind or row["kind"],
                 topic=row["topic"], attribution=attribution or row["attribution"], status=status,
                 replacement=row["replacement"], reason=reason, via_message_id=via)


def _goal_change(conn, row, item_id, text, topic):
    candidates = [r for r in _active(conn,row["scope"],"goal") if r["id"] != item_id
                  and r["attribution"] in {"user_stated","user_corrected"}]
    # A backfilled or ambiguous announcement cannot retire a newer goal or unrelated parallel goals.
    if len(candidates) != 1:
        return
    other = candidates[0]
    when, other_when = normalize_time(row["occurred_at"]), normalize_time(other["occurred_at"])
    if _GOAL_CHANGE.search(text) and other_when < when:
        _copy_revision(conn,candidates[0],action="supersede",status="superseded",via=row["message_id"],
                       reason="User explicitly changed the goal in the linked message")
    elif other_when > when:
        evidence = conn.execute("""SELECT substr(m.text,p.start+1,p.end-p.start) FROM passage p
            JOIN unit u USING(uid) JOIN hist.message m ON m.id=u.message_id
            WHERE p.id=? AND m.source_id=u.source_id AND m.tenant_id='local'""",(other["id"],)).fetchone()
        if evidence and _GOAL_CHANGE.search(evidence[0]):
            own = conn.execute("SELECT * FROM revision WHERE id=? AND version=1",(item_id,)).fetchone()
            _copy_revision(conn,own,action="supersede",status="superseded",via=other["message_id"],
                           reason="A later recorded statement explicitly changed this goal")


def _adoption(conn, row):
    if row["speaker"] != "user" or row["origin"] != "typed" or not _ADOPT.fullmatch(row["text"].strip()):
        return
    previous = conn.execute("""SELECT m.id,m.speaker FROM hist.message m WHERE tenant_id='local'
        AND source_id=? AND branch=? AND ordinal<? ORDER BY ordinal DESC LIMIT 1""",
                            (row["source_id"],row["branch"],row["ordinal"])).fetchone()
    if not previous or previous["speaker"] != "assistant":
        return
    for record in _active(conn,row["scope"],"assistant"):
        if record["source_id"] == row["source_id"] and record["message_id"] == previous["id"] and record["attribution"] == "not_adopted":
            _copy_revision(conn,record,action="adopt",status="active",via=row["message_id"],
                           reason="Explicit adoption of the preceding answer",kind="conclusion",
                           attribution="adopted_assistant")


def _change_status(conn,scope,text,stamp,message_id):
    for kind,anchor,status in changes(text):
        eligible = {"retired":("active","paused"),"paused":("active",),"active":("paused",)}[status]
        peers = [r for r in _active(conn,scope,kind,eligible) if r["attribution"] in {"user_stated","user_corrected"}
                 and normalize_time(r["effective_at"])<normalize_time(stamp)]
        target = resolve(anchor,peers)
        if target is not None:
            action = {"retired":"retire","paused":"pause","active":"resume"}[status]
            _copy_revision(conn,target,action=action,status=status,via=message_id,
                           reason=f"The linked user statement changed the named {kind} to {status}")


def _link_candidate(conn, row, item_id, topic, stamp):
    if topic == DEFAULT_TOPIC:
        return
    # A shared, named subject across conversations can suggest a work connection.
    # No candidate is delivered or placed in the human graph without a separate decision.
    neighbors = conn.execute("""SELECT p.id FROM selected_passage p JOIN selected_unit u USING(uid) JOIN revision r ON r.id=p.id
        WHERE u.scope=? AND u.source_id!=? AND r.topic=? COLLATE NOCASE AND r.status='active'
        AND r.kind NOT IN ('assistant','quote','hypothesis') AND r.version=(SELECT MAX(version) FROM revision WHERE id=p.id)
        ORDER BY p.recorded_at DESC,p.id LIMIT 2""", (row["scope"],row["source_id"],topic))
    for neighbor in neighbors:
        left, right = sorted([item_id,neighbor["id"]])
        propose_relation(conn,row["scope"],left,right,"Shared subject across sources",stamp)


def _release(conn,uid,token):
    conn.execute("UPDATE unit SET state='retry',token=NULL,expires=0 WHERE uid=? AND token=?",(uid,token))


def _commit(conn, row, token, passages, result, permission=None):
    model, inp, out, cost, elapsed = _finish_metric(result)
    stamp = utc_now()
    with db.transaction(conn):
        if permission is not None and not permission(row):
            _release(conn,row["uid"],token)
            return None
        # A purge or a resumed worker can cancel this lease during a remote call.
        changed = conn.execute("""UPDATE unit SET state='done',token=NULL,expires=0,error=NULL,model=?,
                 input_tokens=?,output_tokens=?,cost_usd=?,latency_s=? WHERE uid=? AND token=?
                 AND EXISTS(SELECT 1 FROM hist.source WHERE tenant_id='local' AND id=? AND scope=?)""",
                 (model,inp,out,cost,elapsed,row["uid"],token,row["source_id"],row["scope"])).rowcount
        if not changed:
            return 0
        for passage in passages:
            if passage.kind == "correction" and passage.attribution == "user_stated":
                passage = replace(passage,kind=_correction_kind(conn,row["scope"],row["text"][passage.start:passage.end]))
            pid = key(row["scope"],row["uid"],str(passage.start),str(passage.end))
            conn.execute("INSERT INTO passage VALUES(?,?,?,?,?,?,?)",
                         (pid,row["uid"],passage.start,passage.end,row["speaker"],row["occurred_at"],stamp))
            add_revision(conn, pid, action="extract", kind=passage.kind, topic=passage.topic,
                         attribution=passage.attribution, stamp=stamp)
            if passage.kind == "goal" and passage.attribution == "user_stated":
                _goal_change(conn,row,pid,row["text"][passage.start:passage.end],passage.topic)
            if passage.kind in {"retirement","status_change"} and passage.attribution == "user_stated":
                _change_status(conn,row["scope"],row["text"][passage.start:passage.end],row["occurred_at"],row["message_id"])
            elif passage.kind in {"goal","plan"} and passage.attribution == "user_stated":
                transitions = _active(conn,row["scope"],"retirement")+_active(conn,row["scope"],"status_change")
                for later in sorted(transitions,key=lambda r:normalize_time(r["occurred_at"])):
                    if normalize_time(later["occurred_at"])>normalize_time(row["occurred_at"]):
                        _change_status(conn,row["scope"],later["words"],later["occurred_at"],later["message_id"])
            if passage.kind in {"decision","conclusion","view","principle","constraint","plan","result"} and passage.attribution == "user_stated":
                _replacement(conn,row,pid,passage)
            if passage.kind not in {"assistant","quote","hypothesis"}:
                _link_candidate(conn,row,pid,passage.topic,stamp)
        _adoption(conn,row)
        return len(passages)


def maintain(root, *, scopes, port=None, family="openai", limit=100, source_ids=None, check_profile=False):
    """Drain up to limit authorized history units. Work survives crashes; expired leases are retried.

    With a supplied model, a refused/failed call does not silently become a successful local extraction.
    The caller chooses scopes before sending any text to the authorized harness.
    """
    root = Path(root)
    totals = dict(status="ok",processed=0,items=0,pending=0,calls=0,input_tokens=0,output_tokens=0,
                  cost_usd=0.0,latency_s=0.0,errors=[])
    scopes = [scope for scope in scopes if not gated_scope_held(root,scope)]
    if not scopes or source_ids is not None and not source_ids:
        return totals
    if limit < 0:
        raise ValueError("limit must be nonnegative")
    with database(root) as conn:
        requested = scopes
        permission = None
        if check_profile:
            vault.attach(conn,root,root/"profile.db","cfg")
            chosen = None if source_ids is None else set(source_ids)
            def permission(row):
                state = conn.execute("""SELECT p.update_on, coalesce(f.value,'local'), coalesce(s.value,'0')
                    FROM cfg.project p LEFT JOIN cfg.preferences f ON p.id=f.project AND f.key='model'
                    LEFT JOIN cfg.preferences s ON p.id=s.project AND s.key='source_filter'
                    WHERE p.id=? AND NOT EXISTS (SELECT 1 FROM cfg.forgotten x
                    WHERE x.project=p.id AND x.source=?)""",(row["scope"],row["source_id"])).fetchone()
                if not state or not state[0] or state[1]!=(family if port is not None else "local"):
                    return False
                actual = None if state[2]!="1" else {s[0] for s in conn.execute(
                    "SELECT source FROM cfg.selected WHERE project=?",(row["scope"],))}
                return actual==chosen and not gated_scope_held(root,row["scope"])
        if port is not None:
            paused = {r[0] for r in conn.execute("SELECT scope FROM budget_pause WHERE family=? AND until>?",
                                                 (family,time.time()))}
            if paused.intersection(scopes):
                totals["status"] = "paused"
                scopes = [s for s in scopes if s not in paused]
        visible_units = "SELECT u.* FROM main.unit u"
        if source_ids is not None:
            conn.execute("CREATE TEMP TABLE chosen_source(id TEXT PRIMARY KEY)")
            conn.executemany("INSERT OR IGNORE INTO chosen_source VALUES(?)",[(sid,) for sid in source_ids])
            visible_units += " JOIN chosen_source s ON u.source_id=s.id"
        if check_profile:
            visible_units += " WHERE NOT EXISTS(SELECT 1 FROM cfg.forgotten f WHERE f.project=u.scope AND f.source=u.source_id)"
        conn.execute("CREATE TEMP VIEW selected_unit AS "+visible_units)
        conn.execute("""CREATE TEMP VIEW selected_passage AS SELECT p.* FROM passage p JOIN selected_unit u USING(uid)
            WHERE NOT EXISTS(SELECT 1 FROM revision dep WHERE dep.id=p.id AND dep.via_message_id IS NOT NULL
            AND NOT EXISTS(SELECT 1 FROM selected_unit d JOIN hist.message m ON m.tenant_id='local'
            AND m.id=d.message_id JOIN hist.source s ON s.id=m.source_id AND s.tenant_id=m.tenant_id
            WHERE d.message_id=dep.via_message_id AND d.source_id=m.source_id AND s.scope=u.scope))""")
        for _ in range(limit):
            if not scopes:
                break
            claimed = _claim(conn,scopes,source_ids)
            if claimed is None:
                break
            row,token = claimed
            try:
                topics = _topics(conn,row["scope"],source_ids) if port and row["speaker"]=="user" else ()
                if permission is not None and not permission(row):
                    with db.transaction(conn):
                        _release(conn,row["uid"],token)
                    totals["status"] = "configuration_changed"
                    break
                passages,result = extract(row,port=port,family=family,topics=topics)
            except (BudgetExceeded, ModelError, ValueError, OSError, TimeoutError) as err:
                # Store only exception classes: provider errors may echo prompts or account data.
                paused = isinstance(err,BudgetExceeded)
                with db.transaction(conn):
                    if paused:
                        conn.execute("INSERT OR REPLACE INTO budget_pause VALUES(?,?,?,?)",
                                     (row["scope"],family,time.time()+1800,type(err).__name__))
                    conn.execute("UPDATE unit SET state='retry',error=?,token=NULL,expires=? WHERE uid=? AND token=?",
                                 (type(err).__name__,0 if paused else time.time()+30,row["uid"],token))
                totals["status"] = "paused" if paused else "retry"
                totals["errors"].append(type(err).__name__)
                if paused:
                    scopes = [s for s in scopes if s!=row["scope"]]
                continue
            if result is not None:
                _,inp,out,cost,elapsed = _finish_metric(result)
                totals["calls"] += 1
                totals["input_tokens"] += inp
                totals["output_tokens"] += out
                totals["cost_usd"] += cost
                totals["latency_s"] += elapsed
            count = _commit(conn,row,token,passages,result,permission)
            if count is None:
                totals["status"] = "configuration_changed"
                break
            totals["processed"] += 1
            totals["items"] += count
        totals["pending"] = conn.execute("SELECT COUNT(*)"+_pending(requested,source_ids),
                                         [*requested,*(source_ids or [])]).fetchone()[0]
    return totals
