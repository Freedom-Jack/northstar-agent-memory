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

from . import adoption, decisions
from .extract import DEFAULT_TOPIC, extract, speech_in_reason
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
        coalesce(r.replacement,substr(m.text,p.start+1,p.end-p.start)) words,m.text source_words,p.start,
        CASE WHEN r.action='adopt' THEN coalesce(via.ordinal,m.ordinal) ELSE m.ordinal END ordinal,m.branch,
        coalesce(via.occurred_at,via.recorded_at,p.occurred_at) effective_at FROM revision r
        JOIN selected_passage p USING(id) JOIN selected_unit u USING(uid) JOIN hist.message m ON m.id=u.message_id AND m.tenant_id='local'
        LEFT JOIN hist.message via ON via.tenant_id='local' AND via.id=r.via_message_id
        WHERE u.scope=? AND r.kind=? AND r.status IN (""" + placeholders(statuses) + """)
        AND version=(SELECT max(version) FROM revision z WHERE z.id=r.id)""", (scope,kind,*statuses))]


_GOAL_CHANGE = re.compile(r"(?:\b(?:new|updated|revised) (?:goal|objective)\b|\b(?:chang(?:e|ed)|switch(?:ed)?|replac(?:e|ed)) (?:my|our|the) goal\b|(?:目标改为|新目标|调整目标|目标调整为|目标变为))", re.I)
_ADOPT = re.compile(
    r"^(?:(?:好(?:的)?|行|可以|OK)[,，。!！\s]*)?(?:"
    r"I (?:explicitly |have )?(?:adopt(?:ed)?|accept(?:ed)?) (?:the|your|that|this) (?:entire |whole )?"
    r"(?:proposal|recommendation|answer|suggestion)|"
    r"我(?:明确|决定|已经|就|正式)?(?:采纳|接受)(?:了)?(?:你(?:刚才|上面|刚刚|之前)?|上面|刚才|上一条)"
    r"的(?:整条|整个|全部|这个|这条|那条)?(?:建议|方案|回答))"
    r"[了吧.!。！\s]*$", re.I)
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


def _copy_revision(conn, row, *, action, status, via, reason, kind=None, attribution=None, origin_id=None):
    add_revision(conn, row["id"], version=row["version"]+1, action=action, kind=kind or row["kind"],
                 topic=row["topic"], attribution=attribution or row["attribution"], status=status,
                 replacement=row["replacement"], reason=reason, via_message_id=via)
    if origin_id is not None:
        conn.execute("INSERT INTO decision_binding VALUES(?,?,?)",(row["id"],row["version"]+1,origin_id))


def _goal_change(conn, row, item_id, text, topic):
    candidates = [r for r in _active(conn,row["scope"],"goal") if r["id"] != item_id
                  and _same_goal_context(row["source_id"],r["source_id"])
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
    if row["speaker"] != "user" or row["origin"] != "typed":
        return
    words = row["text"].strip()
    named = re.fullmatch(r"我(?:决定|已经|明确|正式)?采纳(?:了)?你(?:之前|刚才|先前)?(?:提出|提过|建议)?的[「“]?([^」”。！？\n]{3,80}?)[」”]?(?:这条|这个)?(?:建议|方案)[了。！]*", words)
    immediate = _ADOPT.fullmatch(words)
    choice=adoption.restated(words)
    if not immediate and not named and not choice:
        return
    prior = conn.execute("""SELECT m.id,m.speaker,m.text,m.origin FROM hist.message m WHERE tenant_id='local'
        AND source_id=? AND branch=? AND ordinal<? ORDER BY ordinal DESC""",
                         (row["source_id"],row["branch"],row["ordinal"]))
    matches = [next(prior,None)] if immediate or choice else [
        m for m in prior if m["speaker"] == "assistant" and named[1] == m["text"].strip(" 。.!！")]
    if (len(matches) != 1 or not (previous := matches[0]) or
            previous["speaker"]!="assistant" or previous["origin"] != "assistant_output"):
        return
    selected=adoption.selected_span(previous["text"],choice) if choice else None
    if choice and not selected:
        return
    if (immediate and not re.search(r"整条|整个|全部|\b(?:whole|entire)\b",words,re.I)
            and adoption.multiple_suggestions(previous["text"])):
        return
    for record in _active(conn,row["scope"],"assistant"):
        if (record["source_id"] == row["source_id"] and record["message_id"] == previous["id"]
                and record["attribution"] == "not_adopted" and record["version"] == 1
                and record["words"]==previous["text"]
                and normalize_time(record["occurred_at"]) <= normalize_time(row["occurred_at"])):
            if selected and selected!=(0,len(previous["text"])):
                # A separate bounded edition can be withdrawn or corrected
                # without changing the rest of the original answer. Only
                # offsets enter the journal. Never copy the source text.
                start,end=selected
                uid=conn.execute("SELECT uid FROM passage WHERE id=?",(record["id"],)).fetchone()[0]
                pid=key(row["scope"],uid,str(start),str(end))
                if conn.execute("SELECT 1 FROM passage WHERE id=?",(pid,)).fetchone():
                    return
                stamp=utc_now()
                conn.execute("INSERT INTO passage VALUES(?,?,?,?,?,?,?)",
                             (pid,uid,start,end,"assistant",record["occurred_at"],stamp))
                add_revision(conn,pid,action="extract",kind="assistant",topic=record["topic"],
                             attribution="not_adopted",stamp=stamp)
                record=dict(record,id=pid)
            _copy_revision(conn,record,action="adopt",status="active",via=row["message_id"],
                           reason="本人明确采纳了这条助手建议，尚无实践证明",kind="conclusion",
                           attribution="adopted_assistant")
            _later_decisions(conn,row,record["id"])
            return


def _decision_change(conn, scope, event, origin, *, backfill=None, rechecking=False):
    """Resolve against authorized predecessors in the current transaction."""
    restoring = event.action == "reinstate"
    states = ("retracted","disputed") if restoring else (
        ("active","retracted","disputed","superseded") if backfill else ("active",))
    when = normalize_time(origin["occurred_at"])
    peers = []
    for kind in ("decision", "conclusion"):
        for r in _active(conn, scope, kind, states):
            if kind == "conclusion" and r["attribution"] != "adopted_assistant":
                continue
            if r["attribution"] not in {"user_stated", "user_corrected", "adopted_assistant"}:
                continue
            if rechecking and r["version"]>1 and conn.execute("""SELECT 1 FROM revision WHERE id=?
                    AND (action IN ('replace','undo','retract','retopic')
                        OR (action='adopt' AND via_message_id IS NULL))""",(r["id"],)).fetchone():
                continue
            if restoring and r["action"] not in {"natural_withdraw", "dispute"}:
                continue
            # Include an earlier binding in a late-arrival tie. An event that
            # was unambiguous when first processed may now have two targets.
            already = not restoring and r["status"]!="active"
            if already and (r["via_message_id"]!=origin["message_id"] or r["action"] not in
                            {"supersede","natural_withdraw","dispute"}):
                continue
            if r["action"] in {"undo","replace"} or (r["action"]=="adopt" and not r["via_message_id"]):
                # A source imported today cannot overrule a subsequent manual decision.
                r["effective_at"] = r["recorded_at"]
            if already:
                r["effective_at"] = r["occurred_at"]
            if normalize_time(r["effective_at"]) > when or r["id"] == origin["id"]:
                continue
            if r["source_id"]==origin["source_id"] and r["branch"]!=origin["branch"]:
                continue
            if r["message_id"] == origin["message_id"] and r["start"] >= origin["start"]:
                continue
            if (r["message_id"] != origin["message_id"] and r["source_id"] == origin["source_id"]
                    and normalize_time(r["effective_at"]) == when and r["ordinal"] >= origin["ordinal"]):
                continue
            peers.append(r)
    targets, ambiguous = decisions.resolve(event, peers)
    if backfill and not any(r["id"] == backfill for r in targets):
        return
    for peer in targets:
        if ambiguous or (normalize_time(peer["effective_at"]) == when
                         and peer["source_id"] != origin["source_id"]):
            action, status, reason = "dispute", "disputed", "变更可能指向多条记录或次序不明，请确认适用范围"
        else:
            action, status, reason = {
                "withdraw": ("natural_withdraw","retracted","本人在后续发言中撤回了这项决定"),
                "supersede": ("supersede","superseded","已变更，请核对后续原话中的适用条件"),
                "reinstate": ("reinstate","active","本人在后续发言中明确恢复了原决定"),
            }[event.action]
        if not (peer["status"]==status and peer["via_message_id"]==origin["message_id"]):
            _copy_revision(conn,peer,action=action,status=status,via=origin["message_id"],reason=reason,
                           origin_id=origin["id"])


def _decision_journal(conn, row, pid, passage, selection=None, *, reviewing=False):
    scope = row["scope"]
    event = decisions.decision_event(row["text"][passage.start:passage.end],previous=row["text"][:passage.start])
    if event:
        _decision_change(conn,scope,event,dict(row,id=pid,start=passage.start),rechecking=reviewing)
        if selection is not None and not _already_bound(conn,pid):
            conn.execute("INSERT INTO decision_scope_v1 VALUES(?,?)",(pid,selection))
    if passage.kind != "decision":
        return
    _later_decisions(conn,row,pid,reviewing=reviewing)


def _later_decisions(conn,row,pid,*,reviewing=False):
    # Late imports can predate a processed change. Replay only transitions
    # that can affect this new predecessor, in event order.
    scope = row["scope"]
    later = [r for kind in ("decision_change","decision") for r in
             _active(conn,scope,kind,("active","retracted","superseded","disputed"))
             if r["attribution"]=="user_stated" and r["id"] != pid
             and r["action"] not in {"retract","replace"}
             and normalize_time(r["occurred_at"]) >= normalize_time(row["occurred_at"])]
    for origin in sorted(later,key=lambda r:(normalize_time(r["occurred_at"]),r["ordinal"],r["start"])):
        if change := decisions.decision_event(origin["words"],previous=origin["source_words"][:origin["start"]]):
            _decision_change(conn,scope,change,origin,backfill=pid,rechecking=reviewing)


def _already_bound(conn,pid):
    return conn.execute("SELECT 1 FROM decision_binding WHERE origin_id=? LIMIT 1",(pid,)).fetchone() is not None


def _selection_views(conn,source_ids,check_profile):
    """Use the same live authority and dependency checks for ingestion and reconciliation."""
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
    conn.execute("""CREATE TABLE IF NOT EXISTS decision_scope_v1(
        id TEXT PRIMARY KEY REFERENCES passage(id) ON DELETE CASCADE, selection TEXT NOT NULL)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS decision_scan_v1(
        uid TEXT PRIMARY KEY REFERENCES unit(uid) ON DELETE CASCADE)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS decision_scan_v2(
        uid TEXT PRIMARY KEY REFERENCES unit(uid) ON DELETE CASCADE)""")
    return None if source_ids is None else key(*sorted(set(source_ids)))


def _reconcile_selected(conn,scopes,selection,permission):
    """Only reconsider unbound events whose original authority was narrower.

    The queue carries no text or hidden source IDs. Re-fetch the selected
    spans in the writing transaction. Manual changes always take priority.
    """
    checked = 0
    with db.transaction(conn):
        rows = conn.execute(f"""SELECT p.id,p.start,p.occurred_at,u.scope,u.message_id,u.source_id,
                m.branch,m.ordinal,m.text AS source_words,substr(m.text,p.start+1,p.end-p.start) AS words
            FROM decision_scope_v1 w JOIN selected_passage p USING(id) JOIN selected_unit u USING(uid)
            JOIN hist.message m ON m.tenant_id='local' AND m.source_id=u.source_id AND m.id=u.message_id
            JOIN hist.source s ON s.tenant_id=m.tenant_id AND s.id=m.source_id AND s.scope=u.scope
            WHERE u.scope IN ({placeholders(scopes)}) AND w.selection IS NOT ?
              AND m.speaker='user' AND m.origin='typed' AND m.fidelity IN ('verbatim','reconciled')
              AND NOT EXISTS(SELECT 1 FROM suppressed_turn st WHERE st.uid=u.uid)
              AND NOT EXISTS(SELECT 1 FROM revision r WHERE r.id=w.id AND r.version>1 AND r.action!='review')
            ORDER BY julianday(p.occurred_at),u.source_id,m.ordinal,p.start""",[*scopes,selection]).fetchall()
        for row in rows:
            if permission and not permission(row):
                continue
            if decisions.guarded_kind(row["words"])=="quote":
                _repair_false_retirement(conn,row)
                checked += 1
            elif event := decisions.decision_event(row["words"],previous=row["source_words"][:row["start"]]):
                if _already_bound(conn,row["id"]):
                    _repair_false_retirement(conn,row,event=event)
                else:
                    _decision_change(conn,row["scope"],event,row,rechecking=True)
                checked += 1
            if selection is None:
                conn.execute("DELETE FROM decision_scope_v1 WHERE id=?",(row["id"],))
            else:
                conn.execute("UPDATE decision_scope_v1 SET selection=? WHERE id=?",(selection,row["id"]))
    return checked


def reconcile_selection(root,*,scope):
    """Local-only recheck after committing a project source filter. Never run from reads."""
    from .. import policy
    root = Path(root)
    if (not (root/"notebook.db").is_file() or not (root/"history.db").is_file() or policy.isolated(root)
            or gated_scope_held(root,scope) or not policy.enabled(root,scope,"update")):
        return 0
    source_ids = policy.allowed_sources(root,scope)
    if source_ids==[]:
        return 0
    with database(root) as conn:
        vault.attach(conn,root,root/"profile.db","cfg")
        selection = _selection_views(conn,source_ids,True)
        def permission(row):
            if not conn.execute("SELECT 1 FROM cfg.project WHERE id=? AND update_on=1",(scope,)).fetchone():
                return False
            restricted = conn.execute("""SELECT 1 FROM cfg.preferences
                WHERE project=? AND key='source_filter' AND value='1'""",(scope,)).fetchone()
            actual = sorted(r[0] for r in conn.execute("SELECT source FROM cfg.selected WHERE project=?",(scope,))) if restricted else None
            return actual==source_ids and not gated_scope_held(root,scope)
        # A previously hidden 3B turn may never have entered the binding
        # queue. Use the local classifier under the committed project filter.
        # Both helpers own their transactions. The normal worker drains any
        # remaining unmarked units after this one bounded pass.
        scanned,_,_ = _recover_unclassified(conn,[scope],100,permission,selection)
        return scanned + _reconcile_selected(conn,[scope],selection,permission)


def _same_goal_context(source, other):
    # Connector conversations are independent even when their reader and project match.
    conversations = ("hook-", "export-")
    return source == other or not (source.startswith(conversations) or other.startswith(conversations))


def _change_status(conn,scope,text,stamp,message_id):
    source = conn.execute("SELECT source_id FROM selected_unit WHERE message_id=?",(message_id,)).fetchone()
    for kind,anchor,status in changes(text):
        eligible = {"retired":("active","paused"),"paused":("active",),"active":("paused",)}[status]
        peers = [r for r in _active(conn,scope,kind,eligible) if r["attribution"] in {"user_stated","user_corrected"}
                 and (kind!="goal" or source and _same_goal_context(source[0],r["source_id"]))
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


def _repair_false_retirement(conn,origin,*,event=None):
    """Undo only a direct misattribution or a demonstrated scope mismatch.

    The old revision and its original dependency remain inspectable. No
    correction, second transition, alternative passage or gated item is reset.
    """
    if conn.execute("""SELECT count(*) FROM passage p JOIN unit u USING(uid)
        WHERE u.message_id=? AND u.scope=?""",(origin["message_id"],origin["scope"])).fetchone()[0]!=1:
        return
    peers = conn.execute("""SELECT r.*,u.message_id,u.source_id,u.scope,p.start,p.occurred_at,m.ordinal,m.branch,
            substr(m.text,p.start+1,p.end-p.start) AS words
        FROM revision r JOIN selected_passage p USING(id) JOIN selected_unit u USING(uid)
        JOIN hist.message m ON m.tenant_id='local' AND m.id=u.message_id AND m.source_id=u.source_id
        JOIN revision first ON first.id=r.id AND first.version=1
        WHERE u.scope=? AND r.via_message_id=? AND r.version=2 AND r.kind='decision'
          AND r.action IN ('supersede','natural_withdraw','dispute')
          AND first.action='extract' AND first.attribution='user_stated' AND first.status='active'
          AND m.speaker='user' AND m.origin='typed' AND m.fidelity IN ('verbatim','reconciled')
          AND NOT EXISTS(SELECT 1 FROM revision edit WHERE edit.id=r.id AND edit.version>2)
          AND NOT EXISTS(SELECT 1 FROM suppressed_turn st WHERE st.uid=u.uid)""",
        (origin["scope"],origin["message_id"])).fetchall()
    for peer in peers:
        if normalize_time(peer["occurred_at"])>=normalize_time(origin["occurred_at"]):
            continue
        reason = "原来的撤销依据是他人转述，未见本人授权这次变更"
        if event:
            if not decisions.conflicts_with_target(event,peer["words"]) and not decisions.is_exception(
                    event,peer["words"]):
                continue
            reason = "原变更的对象、动作或适用时间与先前决定不符，保留先前做法"
        _copy_revision(conn,peer,action="review",status="active",via=None,
                       reason=reason)
        _later_decisions(conn,peer,peer["id"],reviewing=True)


def _review_classification(conn,row,old,passages,selection):
    """Compare local classifications against the original spans. Append revisions only."""
    if any(r["version"]!=1 or r["action"]!="extract" or r["status"]!="active" for r in old):
        return 0
    if any(r["attribution"]!="user_stated" for r in old):
        # The source must be typed and the old and new classifications
        # must cover exactly the same sole span. Pasted and reported speech,
        # annotations and edits can never be promoted by this check.
        if len(old)==len(passages)==1:
            prior, new = old[0],passages[0]
            if (prior["kind"]=="quote" and prior["attribution"]=="quoted_material"
                    and new.kind=="decision" and new.attribution=="user_stated"
                    and (prior["start"],prior["end"])==(new.start,new.end)
                    and speech_in_reason(row["text"][new.start:new.end])):
                _copy_revision(conn,prior,action="review",status="active",via=None,kind=new.kind,
                               attribution=new.attribution,reason="本人明确作出决定，理由中提及他人说话的方式")
                _decision_journal(conn,row,prior["id"],new,selection,reviewing=True)
                return 1
        return 0
    added = 0
    for prior in old:
        matched = [p for p in passages if prior["start"]<p.end and p.start<prior["end"]]
        if not matched or matched[0].start!=prior["start"]:
            continue
        # The old parser could append a plain follow-up to a quoted
        # withdrawal while the stricter parser stops at its first sentence.
        if matched[-1].end!=prior["end"] and not (
                len(matched)==1 and matched[0].kind=="quote" and matched[0].end<prior["end"]):
            continue
        if len(matched)==1:
            new = matched[0]
            if prior["kind"]==new.kind:
                if len(old)==1 and new.kind in {"decision_change","decision"} and _already_bound(conn,prior["id"]):
                    words = row["text"][new.start:new.end]
                    if event := decisions.classify(words):
                        _repair_false_retirement(conn,row,event=event)
                        if selection is not None:
                            conn.execute("INSERT OR IGNORE INTO decision_scope_v1 VALUES(?,?)",(prior["id"],selection))
                continue
            if prior["kind"] in {"decision","decision_change"} and new.kind in {"quote","hypothesis","question"}:
                _copy_revision(conn,prior,action="review",status="active",via=None,kind=new.kind,
                               attribution=new.attribution,reason="原话不支持把转述、设想或疑问当作本人决定")
                if new.kind=="quote" and len(old)==1:
                    _repair_false_retirement(conn,row)
                    if selection is not None:
                        conn.execute("INSERT OR IGNORE INTO decision_scope_v1 VALUES(?,?)",(prior["id"],selection))
                added += 1
            elif (prior["kind"] in {"constraint","correction","result"} and new.kind in {"decision","decision_change"}
                  and new.attribution=="user_stated"):
                _copy_revision(conn,prior,action="review",status="active",via=None,kind=new.kind,
                               reason="按本人原话重新区分决定和解释中的约束")
                _decision_journal(conn,row,prior["id"],new,selection,reviewing=True)
                added += 1
        elif (prior["kind"]=="result" and matched[0].kind=="result"
                and all(p.kind in {"decision","decision_change"} for p in matched[1:])
                and all(p.attribution=="user_stated" for p in matched)
                and all(not row["text"][a.end:b.start].strip() for a,b in zip(matched,matched[1:]))):
            # Keep the full prior span in history. It cannot remain a live
            # retrieval route around a later correction of either new part.
            _copy_revision(conn,prior,action="review",status="superseded",via=None,
                           reason="这段原话含独立的观察与决定，已拆分并分别标明出处")
            for part in matched:
                pid = key(row["scope"],row["uid"],str(part.start),str(part.end))
                stamp = utc_now()
                conn.execute("INSERT INTO passage VALUES(?,?,?,?,?,?,?)",
                             (pid,row["uid"],part.start,part.end,row["speaker"],row["occurred_at"],stamp))
                add_revision(conn,pid,action="review",kind=part.kind,topic=prior["topic"],attribution=part.attribution,
                             stamp=stamp,reason="从原先的复合记录分出这段原话")
                if part.kind in {"decision","decision_change"}:
                    _decision_journal(conn,row,pid,part,selection,reviewing=True)
                added += 1
    return added


def _recover_unclassified(conn, scopes, limit, permission, selection):
    """Upgrade unreviewed typed turns without reprocessing their whole conversation.

    No vendor calls, no migration of revoked or forgotten turns. A side table
    records which v4 units were already checked under these local rules.
    """
    query = f""" FROM selected_unit u JOIN ({SOURCE_ROWS}) s ON s.uid=u.uid AND s.scope=u.scope
        AND s.source_id=u.source_id AND s.message_id=u.message_id
        WHERE u.scope IN ({placeholders(scopes)}) AND u.state='done' AND s.speaker='user' AND s.origin='typed'
        AND NOT EXISTS(SELECT 1 FROM suppressed_turn sup WHERE sup.uid=u.uid)
        AND NOT EXISTS(SELECT 1 FROM decision_scan_v2 d WHERE d.uid=u.uid)"""
    scanned = added = 0
    if limit<=0 or not scopes:
        return 0,0,0
    with db.transaction(conn):
        turns = conn.execute("SELECT s.*"+query+" ORDER BY s.recorded_at,s.seq LIMIT ?",[*scopes,limit]).fetchall()
        for row in turns:
            if permission is not None and not permission(row):
                break
            old = conn.execute("""SELECT p.start,p.end,r.* FROM passage p JOIN revision r USING(id)
                WHERE p.uid=? AND r.version=(SELECT max(version) FROM revision WHERE id=p.id)""",
                (row["uid"],)).fetchall()
            passages = extract(row)[0]
            if old:
                added += _review_classification(conn,row,old,passages,selection)
            for passage in (() if old else passages):
                if passage.kind not in {"decision","decision_change"} or passage.attribution!="user_stated":
                    continue
                if not decisions.classify(row["text"][passage.start:passage.end]):
                    continue
                pid = key(row["scope"],row["uid"],str(passage.start),str(passage.end))
                stamp = utc_now()
                conn.execute("INSERT INTO passage VALUES(?,?,?,?,?,?,?)",
                             (pid,row["uid"],passage.start,passage.end,row["speaker"],row["occurred_at"],stamp))
                add_revision(conn,pid,action="extract",kind=passage.kind,topic=passage.topic,
                             attribution=passage.attribution,stamp=stamp)
                _decision_journal(conn,row,pid,passage,selection,reviewing=True)
                added += 1
            scanned += 1
            conn.execute("INSERT OR IGNORE INTO decision_scan_v1 VALUES(?)",(row["uid"],))
            conn.execute("INSERT INTO decision_scan_v2 VALUES(?)",(row["uid"],))
        pending = conn.execute("SELECT COUNT(*)"+query,scopes).fetchone()[0] if scanned==limit else 0
    return scanned,added,pending


def _commit(conn, row, token, passages, result, permission=None, selection=None):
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
        if row["speaker"]=="user" and row["origin"]=="typed":
            conn.execute("INSERT OR IGNORE INTO decision_scan_v1 VALUES(?)",(row["uid"],))
            conn.execute("INSERT OR IGNORE INTO decision_scan_v2 VALUES(?)",(row["uid"],))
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
            if (passage.kind in {"decision","conclusion","view","principle","constraint","plan","result"}
                    and passage.attribution == "user_stated" and not (passage.kind=="decision"
                    and decisions.classify(row["text"][passage.start:passage.end]))):
                _replacement(conn,row,pid,passage)
            if passage.kind in {"decision","decision_change"} and passage.attribution == "user_stated":
                _decision_journal(conn,row,pid,passage,selection)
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
    from ..policy import isolated
    if isolated(root):
        return dict(totals,status="quarantined")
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
        selection = _selection_views(conn,source_ids,check_profile)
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
            count = _commit(conn,row,token,passages,result,permission,selection)
            if count is None:
                totals["status"] = "configuration_changed"
                break
            totals["processed"] += 1
            totals["items"] += count
        totals["pending"] = conn.execute("SELECT COUNT(*)"+_pending(requested,source_ids),
                                         [*requested,*(source_ids or [])]).fetchone()[0]
        if totals["status"]=="ok":
            scanned,added,pending = _recover_unclassified(conn,scopes,limit,permission,selection)
            if scanned:
                totals["rechecked"] = scanned
                totals["items"] += added
                totals["pending"] += pending
            if limit and scopes and (checked:=_reconcile_selected(conn,scopes,selection,permission)):
                totals["reconciled"] = checked
    return totals
