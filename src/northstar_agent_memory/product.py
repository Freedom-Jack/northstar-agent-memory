"""Project-bound entry points shared by the CLI, MCP and desktop reader."""
from __future__ import annotations

import hashlib
import os
import re
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from . import decision_read, policy, workspace
from .policy import register, enabled, set_control, grant
from .retrieval import dated_plan, intent, no_memory, rank, tokens

_FACT = {"decision","result","conclusion"}
_STATE = _FACT | {"goal","goal_revision","question","constraint","plan","hypothesis","work","decision_change","needs_confirmation"}
_UNADOPTED = {"assistant","quote"}
_OWNERSHIP = re.compile(r"whose (?:ideas?|views?|thoughts?)|another person.s|which .{0,20}(?:are mine|did I adopt)|who (?:proposed|suggested|said)|哪些.{0,20}(?:我的|别人)|谁的(?:想法|观点|建议)|是谁(?:说|提出)",re.I)
_CURRENT_AND_PAST = re.compile(r"(?:current|present|today|now|现在|当前|如今|目前)",re.I)
_PAST = re.compile(r"\b(?:was|then|formerly|previously|used to|past|historical)\b|当时|过去|曾经|之前|原先",re.I)
_ERASURE = re.compile(r"(?:^|[.!?。！？]\s*)(?:please\s+)?(?:erase|forget|delete|purge|remove permanently)\b|(?:请)?(?:忘记|删除|清除)(?:记录|来源|笔记|私密|我的|有关)",re.I)
_PERSONAL_STATEMENT = re.compile(r"\b(?:I|we)\s+(?:prefer|believe|think|value|find|would rather|tend to)|\b(?:my|our)\s+(?:view|preference|opinion)|我(?:们)?(?:个人)?(?:更?喜欢|倾向|偏好|认为|觉得|主张)",re.I)


def _forgotten_mentions(ids):
    if not ids:
        return None
    return re.compile(r"(?<![A-Za-z0-9_])(?:"+"|".join(re.escape(v) for v in sorted(ids,key=len,reverse=True))+r")(?![A-Za-z0-9_])")


def _visible_passage(row, excluded):
    if not excluded:
        return row
    if _ERASURE.search(row["text"]) and excluded.search(row["text"]):
        return None
    if (context:=row.get("context_evidence")) and excluded.search(context["text"]):
        row = {k:v for k,v in row.items() if k!="context_evidence"}
    return {k:excluded.sub("[已删除来源]",v) if isinstance(v,str) and k in
            {"text","source_quote","reason","title","source_title","topic","display","work_label"} else v for k,v in row.items()}
_ASKS_ASSISTANT = re.compile(r"(?:assistant|model|AI|Claude|ChatGPT).{0,50}(?:suggest|recommend|propos|say|said|reply|answer|offer|建议|推荐|提过|说过)|(?:suggestion|proposal|advice|answer|建议|方案).{0,30}(?:assistant|model|AI|Claude|ChatGPT)|未采纳|没(?:有)?采纳|not adopt|didn.t adopt",re.I)


def after_capture(root, project):
    from . import maintenance
    if not enabled(root, project, "update"):
        return {"status":"paused"}
    family = policy.preference(root,project,"model","local")
    port = None
    if family in {"openai","anthropic"}:
        from .focus import PlanPort
        port = PlanPort(root,project,family)
    return maintenance.maintain(root, scopes=[project], source_ids=policy.allowed_sources(root,project),
                                port=port, family=family if port else "openai", limit=12 if port else 100,check_profile=True)


def notify_capture(root, project):
    """Never hold up host callbacks waiting for a model. Persisted source rows are the work queue."""
    from . import operations
    if not enabled(root,project,"update"):
        return {"status":"paused"}
    if policy.preference(root,project,"model","local") == "local":
        result = after_capture(root,project)
        if not result.get("pending"):
            return result
    operations.start(root)
    (Path(root)/"worker.wake").touch()
    return {"status":"queued"}


def _records(root, projects, args, bound, session, *, history=False, only_source=None):
    from .maintenance import records
    from .work_artifacts import annotate
    from .core.reader import normalize_time
    as_of = normalize_time(args["as_of"]) if args.get("as_of") else None
    result = []
    for p in projects:
        sources = policy.allowed_sources(root,p,session,bound=bound)
        if only_source is not None:
            sources = [only_source] if sources is None or only_source in sources else []
        if sources == []:
            continue
        with policy.settings(root) as db:
            forgotten = {r[0] for r in db.execute("SELECT source FROM forgotten WHERE project=?",(p,))}
        excluded = _forgotten_mentions(forgotten)
        authorized = records(root,scopes=[p],as_of=as_of,source_ids=sources,include_history=history)
        annotate(root,authorized)
        latest = {}
        for row in authorized:
            latest[row["id"]] = max(row["version"],latest.get(row["id"],0))
        for row in authorized:
            if row["source_id"] in forgotten or row.get("change_evidence",{}).get("source_id") in forgotten:
                continue
            if row.get("predecessor_evidence") and forgotten:
                row["predecessor_evidence"] = [ref for ref in row["predecessor_evidence"]
                                                if ref["source_id"] not in forgotten]
            if row.get("exception_evidence") and forgotten:
                row["exception_evidence"] = [ref for ref in row["exception_evidence"]
                                             if ref["source_id"] not in forgotten]
            if row["version"]!=latest[row["id"]] and row["status"]=="active":
                row = {**row,"status":"superseded"}
            if (visible:=_visible_passage(row,excluded)) is not None:
                result.append(decision_read.evidence(visible,as_of))
    # Preserve the source answer as context without labelling the entire
    # answer declined when an active subpassage was accepted by its owner.
    adopted={(r["scope"],r["source_id"],r["message_id"]) for r in result
             if r.get("attribution")=="adopted_assistant" and r["status"]=="active"}
    if adopted:
        for row in result:
            if (row.get("attribution")=="not_adopted" and row["status"]=="active"
                    and (row["scope"],row["source_id"],row["message_id"]) in adopted):
                row["adoption_status"]="partial"
    today=(as_of or datetime.now(timezone.utc).date().isoformat())[:10]
    return [dated_plan(r,today,result) for r in result]


def _public_row(row, as_of):
    row = decision_read.evidence(row,as_of)
    if cues:=decision_read.reading_cues(row):
        row={**row,"reading_cues":cues}
    if row.get("version",1)>1 and row.get("source_quote") != row["text"]:
        # Original wording belongs to explicit source/history inspection only.
        row = {**row, "source_quote": None, "wording": "revision"}
    if row.get("attribution") in {"archived_paste","quoted_material"} and (label:=row.get("source_title") or row.get("title")):
        return {**row,"display":f"引用材料（来源标题：{label}）：{row['text']}"}
    return row if "temporal_status" in row else dated_plan(row, (as_of or datetime.now(timezone.utc).date().isoformat())[:10])


def _archive_rows(root, scopes, args, bound, session, *, only_source=None):
    """Explicit pull may expand to unannotated original user turns, with their own provenance.

    Suppress a whole turn when any of its annotations was edited or retired. For active single-version
    annotations the original can supply a missing clause. The original remains explicitly attributed.
    """
    from .core.history import SQLiteHistoryStore
    from .core.reader import normalize_time
    cutoff = normalize_time(args["as_of"]) if args.get("as_of") else None
    from .maintenance.store import database, placeholders
    from .maintenance.legacy import gated_records
    if not scopes:
        return []
    with database(root) as notebook:
        # Selection limits returned content. Retirement of an allowed turn still applies when
        # the evidence which retired it comes from a deselected source. Only read IDs here.
        query = f"""SELECT DISTINCT u.message_id FROM unit u JOIN passage p USING(uid)
                    JOIN revision r ON r.id=p.id WHERE u.scope IN ({placeholders(scopes)})
                    AND (r.version>1 OR r.status!='active' OR r.action='legacy_gate' OR r.kind='decision_change')"""
        params = list(scopes)
        if cutoff:
            query += " AND julianday(r.recorded_at)<=julianday(?)"
            params.append(cutoff)
        seen = {r[0] for r in notebook.execute(query,params)}
        # A disputed replacement can itself be an untouched, first-version
        # decision. A raw fallback must not make it a second, affirmative hit.
        query = f"""SELECT r.via_message_id FROM revision r JOIN passage p USING(id)
                    JOIN unit u USING(uid) WHERE u.scope IN ({placeholders(scopes)})
                    AND r.status='disputed' AND r.via_message_id IS NOT NULL"""
        if cutoff:
            query += " AND julianday(r.recorded_at)<=julianday(?)"
        seen.update(r[0] for r in notebook.execute(query,params))
        seen.update(r[0] for r in notebook.execute(
            "SELECT message_id FROM unit JOIN suppressed_turn USING(uid)"))
        _, owned, held = gated_records(root,notebook,scopes,cutoff=cutoff)
        seen.update(owned)
    archive = []
    with SQLiteHistoryStore(root) as store:
        for scope in scopes:
            if scope in held:
                continue
            # Read both filters from the same short snapshot. Release the
            # profile before scanning text so a concurrent revoke can commit.
            with policy.settings(root) as profile:
                profile.execute("BEGIN")
                selected = policy.sources_in(profile,scope,session,bound=bound)
                removed = {r[0] for r in profile.execute("SELECT source FROM forgotten WHERE project=?", (scope,))}
            if only_source is not None:
                selected = [only_source] if selected is None or only_source in selected else []
            if selected == []:
                continue
            excluded = _forgotten_mentions(removed)
            query = """SELECT s.id source_id, m.id message_id, m.text, m.occurred_at, m.recorded_at,
                    m.speaker,m.origin,s.title FROM source s JOIN message m ON s.id=m.source_id AND s.tenant_id=m.tenant_id
                    WHERE s.tenant_id='local' AND s.scope=? AND s.kind!='northstar_output' AND m.speaker='user'
                    AND m.origin IN ('typed','pasted') AND m.fidelity IN ('verbatim','reconciled')"""
            if selected is not None:
                query += f" AND s.id IN ({placeholders(selected)})"
            rows = store.conn.execute(query,[scope,*(selected or [])])
            for row in rows:
                if row["message_id"] in seen or row["source_id"] in removed:
                    continue
                if cutoff and any(normalize_time(t)>cutoff for t in (row["recorded_at"],row["occurred_at"]) if t):
                    continue
                passage = _visible_passage({**dict(row),"scope":scope,"id":"raw:"+row["message_id"],"kind":"source_passage",
                                "attribution":"archived_paste" if row["origin"]=="pasted" else "archived_user_turn","topic":row["title"] or "","version":1,"status":"archive",
                                "source_quote":row["text"],"action":"read_source"},excluded)
                if passage is not None:
                    archive.append(passage)
    return archive


def _state(rows):
    groups = defaultdict(list)
    current = {r["id"]:r for r in sorted(rows,key=lambda r:r["version"])}
    for row in sorted(current.values(),key=lambda r:(r.get("occurred_at") or "",r.get("recorded_at") or ""),reverse=True):
        if row["status"] != "active":
            continue
        if row["kind"] in _STATE and row.get("attribution") not in {"not_adopted","system_inference"}:
            groups[row["kind"]].append(row)
    return {key:values[:6] for key,values in groups.items()}


def _thread_goals(root, scopes, args, bound, session, rows, archive=None):
    """Reconcile scoped goal cards with the conversation at this read.

    Never feed this projection back into the transcript: replay needs the
    original objective and subsequent controls, even while a hold is live.
    """
    if workspace.enabled() and any(r["kind"]=="goal" and r["status"]=="active" for r in rows):
        if archive is None:
            archive = _archive_rows(root,scopes,args,bound,session)
        if bound in scopes:
            workspace.goal_changes(root,bound,args,session,rows,archive)
    if (os.environ.get("NORTHSTAR_TRAJECTORY") != "1"
            or os.environ.get("NORTHSTAR_DIRECTION") != "1" or args.get("as_of")):
        return rows
    heads = {r["id"]:r for r in sorted(rows,key=lambda r:r["version"])}
    goals = [r for r in heads.values() if r["kind"]=="goal" and r["status"]=="active"
             and r["attribution"] in {"user_stated","user_corrected"}]
    if not goals:
        return rows
    from . import trajectory
    if archive is None:
        archive = _archive_rows(root,scopes,args,bound,session)
    by_source = defaultdict(list)
    for r in archive:
        if r["origin"]=="typed":
            by_source[r["source_id"]].append(dict(r,id=r["message_id"]))
    for r in heads.values():
        if r["status"]=="active" and r["attribution"]=="user_corrected" and r["speaker"]=="user":
            by_source[r["source_id"]].append(dict(r,id=r["message_id"],start=0))
    retired = set()
    for sid in {r["source_id"] for r in goals}:
        messages = sorted(by_source[sid],key=lambda m:(m["occurred_at"] or m["recorded_at"]))
        try:
            state, *_ = trajectory._record_controls(messages)
        except ValueError:
            state = {"history":[], "goal":None}
            for r in goals:
                if r["source_id"]==sid:
                    r.update(status="disputed",reason="目标变化无法完整核对，请在原会话确认")
                    retired.add(r["message_id"])
        changes = {v["goal"]["message_id"]:(v["status"],v["ended_by"]) for v in state["history"]}
        current = state["goal"]
        if current and state["status"] in {"paused","uncertain","declined"}:
            holds = [v for v in state["constraints"] if not v.get("ended_by")]
            if holds:
                changes[current["message_id"]] = (state["status"], holds[-1])
        for r in goals:
            if r["source_id"] != sid or r["message_id"] not in changes:
                continue
            status, ref = changes[r["message_id"]]
            r.update(status=status,reason="会话方向已变化，请核对变更依据",
                     change_evidence={"source_id":sid,"message_id":ref["message_id"]})
            retired.add(r["message_id"])
    if retired:
        archive[:] = [r for r in archive if r["message_id"] not in retired]
    return rows


def _recall(root, project, args, session, thread_source=None, *, owner_prompt=None):
    from . import bilingual, draft_review
    query = str(args.get("query","")).strip()
    mode = args.get("mode","pull")
    if mode not in {"push","pull","resume"}:
        raise ValueError("unknown recall mode")
    requested = args.get("scopes") or [project]
    if not isinstance(requested,list) or (mode != "pull" and requested != [project]):
        raise PermissionError("additional projects require an explicit pull")
    scopes = policy.authorized(root,project,requested,session)
    if no_memory(query):
        return {"items":[]}
    if mode=="push":
        from . import history_use, read_access
        route=read_access.status(root,project,session).get("route")
        # The single-turn launcher has no callback receipt. Only its original
        # typed prompt can request a fresh exception, never a tool argument.
        live=bool(owner_prompt and query==owner_prompt.strip())
        if not route or route["basis"]=="preference" or live:
            route=history_use.decide(root,project,session,query,source=thread_source,explicit=live)
        if route["mode"]=="independent" or (intent(query)=="ordinary" and route["mode"]!="recall"):
            return {"items":[]}
    inspect_work = (mode=="pull" and scopes==[project] and not args.get("plain") and workspace.enabled()
                    and (workspace.requested(query) or args.get("trace_goal") and workspace.followup(query))
                    and not args.get("include_assistant") and not _ASKS_ASSISTANT.search(query))
    if inspect_work and (workspace.outcomes.requested(query) or
                         args.get("trace_goal") and workspace.followup(query)):
        return workspace.pull(root,project,args,session)
    rows = _records(root,scopes,args,project,session)
    push_kinds = _FACT | ({"needs_confirmation","decision_change"} if intent(query)=="personal" else set())
    if mode == "push" and (thread_source or os.environ.get("NORTHSTAR_DIRECTION")=="1"):
        rows = [r for r in rows if r["kind"] in push_kinds or r["source_id"] == thread_source]
    archive = _archive_rows(root,scopes,args,project,session) if mode=="pull" else []
    concepts = ()
    translation_status = None
    if mode=="pull" and policy.preference(root,project,"model","local") in {"openai","anthropic"}:
        rows = bilingual.identifier_matches(query,rows)
        archive = bilingual.identifier_matches(query,archive)
        concepts,translation_status = bilingual.concepts(root,project,scopes,query,[*rows,*archive])
    if translation_status:
        # A plan call can outlive a source erasure, permission change, or a record correction.
        scopes = policy.authorized(root,project,requested,session)
        rows = bilingual.identifier_matches(query,_records(root,scopes,args,project,session))
        archive = bilingual.identifier_matches(query,_archive_rows(root,scopes,args,project,session))
    rows = _thread_goals(root,scopes,args,project,session,rows,archive if mode=="pull" else None)
    rows = [r for r in rows if r["status"]=="active"]
    visible = rows
    history = None
    asks_origin = bool(_ASKS_ASSISTANT.search(query) or _OWNERSHIP.search(query) or draft_review.requested(query))
    if mode=="pull" and not asks_origin:
        # Avoid widening a typed quotation or a machine-categorized proposal
        # to an apparently standalone recommendation in an ordinary pull.
        guarded = {r["message_id"] for r in rows if r["kind"] in _UNADOPTED
                   or r["kind"] in {"needs_confirmation","decision_change"}
                   or r.get("predecessor_evidence")}
        archive = [r for r in archive if r["message_id"] not in guarded]
    limit = max(1,min(30,int(args.get("limit",8))))
    if mode == "resume" or (mode == "push" and intent(query) == "resume"):
        groups = _state(rows)
        # Reserve one place per type so that prolific decisions cannot crowd out the active goal.
        ordered = [groups[k][0] for k in ("needs_confirmation","goal_revision","goal","constraint","decision","decision_change","question","plan","result","conclusion","hypothesis","work") if groups.get(k)]
        tail = [r for values in groups.values() for r in values if r not in ordered]
        queue = ordered+tail
        if ordered and ordered[0]["kind"] in {"decision","conclusion"}:
            queue = decision_read.ordered(query,queue)
        found = queue[:limit]
    else:
        if mode == "push":
            rows = [r for r in rows if r["kind"] in push_kinds and r.get("attribution") not in {"not_adopted","system_inference"}]
        elif not args.get("include_assistant") and not asks_origin:
            rows = [r for r in rows if r["kind"] not in _UNADOPTED and r.get("attribution") != "not_adopted"]
        reference = datetime.fromisoformat(args["as_of"]).date() if args.get("as_of") else None
        ranked = bilingual.ranked(query,rows,concepts,today=reference)
        if not asks_origin:
            ranked = decision_read.ordered(query,ranked)
        found = ranked[:limit]
        if mode == "push" and intent(query) == "work":
            found = [r for r in found if len(tokens(query)&tokens(r["text"]))>=2]
        if mode == "pull" and _ASKS_ASSISTANT.search(query):
            assistant = [r for r in rows if r.get("attribution")=="not_adopted"]
            cited = rank(query,assistant,today=reference) or sorted(assistant,key=lambda r:r.get("occurred_at") or "",reverse=True)
            found = (cited[:2]+[r for r in found if r not in cited[:2]])[:limit]
        if mode == "pull":
            from . import authorship
            extra = bilingual.ranked(query,archive,concepts,today=reference)
            # Give original wording a bounded share of the evidence budget. Preserve additional clauses
            # from the same turn, without counting a verbatim duplicate as independent support.
            extra = [r for r in extra if not any(r["text"].strip()==v["text"].strip() and r["message_id"]==v["message_id"] for v in found)]
            slots = max(1,limit//3)
            first = found[:max(1,limit-min(slots,len(extra)))]
            found = (first+extra[:slots]+found[len(first):]+extra[slots:])[:limit]
            if _OWNERSHIP.search(query):
                groups = ({"quoted_material","archived_paste"},{"not_adopted"},{"user_stated","user_corrected"})
                pool = [*rows,*archive]
                samples = []
                for attrs in groups:
                    subset = [r for r in pool if r.get("attribution") in attrs]
                    if "quoted_material" in attrs:
                        # For ownership, an actual person's expressed outlook is stronger evidence
                        # than an imperative in a copied document sharing the query's vocabulary.
                        opinions = [r for r in subset if _PERSONAL_STATEMENT.search(r["text"])]
                        subset = opinions or subset
                    ordered = rank(query,subset,today=reference) or sorted(subset,key=lambda r:r.get("occurred_at") or "",reverse=True)
                    samples.extend(ordered[:1])
                hypotheses = [r for r in rows if r["kind"]=="hypothesis"]
                samples.extend((rank(query,hypotheses,today=reference) or hypotheses)[:1])
                found = (samples+[r for r in found if r not in samples])[:limit]
                if (workspace.enabled() and os.environ.get("NORTHSTAR_TRACE")!="0"
                        and not args.get("plain") and scopes==[project] and not args.get("include_assistant")):
                    found=authorship.linked(query,rows,archive,limit,args.get("_exclude_source")) or found
            if _CURRENT_AND_PAST.search(query) and _PAST.search(query):
                from .retrieval import historical_comparison
                history=_records(root,scopes,args,project,session,history=True)
                found=historical_comparison(query,history,found,limit)
                if (scopes==[project] and not args.get("as_of") and not args.get("include_assistant")
                        and not asks_origin and not args.get("plain")):
                    from . import prior_choice
                    found=prior_choice.recover(query,history,found,limit,exclude=args.get("_exclude_source"))
            if draft_review.requested(query):
                found = draft_review.evidence(query,rows,archive,found,limit)
            from . import contextual
            if contextual.requested(query) and not _OWNERSHIP.search(query) and not _PAST.search(query):
                found = contextual.packet(root,query,rows,archive,limit)
            if (not (_CURRENT_AND_PAST.search(query) and _PAST.search(query))
                    and (adopted:=authorship.accepted(query,ranked,rows))):
                found=(adopted[:2]+[r for r in found if r not in adopted[:2]])[:limit]
            if not asks_origin and not args.get("plain") and not args.get("include_assistant"):
                from .retrieval import specific_attribute
                found=specific_attribute(query,found)
            if (scopes==[project] and not args.get("as_of") and not args.get("include_assistant")
                    and not args.get("plain") and not draft_review.requested(query)
                    and not (_CURRENT_AND_PAST.search(query) and _PAST.search(query))
                    and len(subject:=authorship.choice_subject(query))>=2):
                from . import prior_choice
                exclude=args.get("_exclude_source")
                if _PAST.search(query) or re.search(r"当初|最初|\boriginally\b",query,re.I):
                    history=_records(root,scopes,args,project,session,history=True)
                    found=prior_choice.recover(query,history,found,limit,exclude=exclude,
                                               endpoints=[*visible,*archive],subject=subject)
                if not any(r.get("disposition") for r in found):
                    found=prior_choice.explain(query,subject,visible,archive,found,limit,exclude=exclude)
    policy.signal(root,project,"delivered" if found else "abstained")
    result = {"items":[_public_row(row,args.get("as_of")) for row in found],"scopes":scopes}
    if (args.get("_review") and args.get("check_editions") is True and mode=="pull"
            and scopes==[project] and not inspect_work and not args.get("as_of")
            and not args.get("plain") and not args.get("include_assistant")):
        editions=decision_read.linked_editions(result["items"],history if history is not None else visible)
        if editions:
            result["checked_editions"]=editions
    if inspect_work:
        result["workspace"] = workspace.read(root,project,args,session)
    if (mode=="pull" and scopes==[project] and not args.get("as_of")
            and os.environ.get("NORTHSTAR_COMPARE")==os.environ.get("NORTHSTAR_DISCOVERY")=="1"
            and any(r.get("attribution")=="archived_user_turn" for r in found)):
        from .fragments import evidence_pool
        cards = evidence_pool(root,project,args,session)
        for row in result["items"]:
            if row.get("attribution")=="archived_user_turn":
                # Never hand a whole mixed message to the comparator. Let the
                # reader choose an eligible range, re-resolved on every click.
                row["anchors"] = [{k:c[k] for k in ("start","end","id","version")}
                                  for c in cards if c["message_id"]==row["message_id"]
                                  and c["basis"]=="message"][:8]
                row["stance"] = "unconfirmed"
    if translation_status:
        result["query_translation"] = translation_status
    return result


def _overview(root,project,args,session):
    rows = _records(root,[project],args,project,session,history=True)
    _thread_goals(root,[project],args,project,session,rows)
    latest = {r["id"]:r["version"] for r in sorted(rows,key=lambda r:r["version"])}
    topics = defaultdict(lambda: {"ideas":[], "questions":[], "changes":[], "contextual":[], "passages":[]})
    for row in rows:
        if row["kind"] in _UNADOPTED or row.get("attribution") == "not_adopted":
            continue
        topic = row.get("topic") or "General"
        if args.get("topic") and args["topic"] != topic:
            continue
        if row["status"] != "active" or row["version"] != latest[row["id"]]:
            key = "changes"
        elif row["kind"] == "needs_confirmation":
            key = "questions"
        elif row["kind"] == "decision_change":
            key = "changes"
        elif row.get("attribution") == "system_inference":
            key = "passages"
        elif re.search(r"\b(?:however|contradicts|except when|unlike|only if|in contrast)\b|但(?:是|在)|仅当|例外|冲突|相反",row["text"],re.I):
            key = "contextual"
        else:
            key = "questions" if row["kind"] == "question" else "ideas"
        topics[topic][key].append(_public_row(row,args.get("as_of")))
    ids = {r["id"] for data in topics.values() for section,items in data.items() if section != "changes" for r in items}
    links = _relations(root,project,ids,False,session,args.get("as_of"))
    tree = {}
    for label in topics:
        branch = tree
        for part in label.split("/"):
            branch = branch.setdefault(part.strip(),{})
    result = {"topics":[{"topic":topic,**sections} for topic,sections in topics.items()],"tree":tree,"relations":links}
    if workspace.enabled():
        result["workspace_enabled"] = True
        result["workspace_home"] = (os.environ.get("NORTHSTAR_WORKSPACE")=="1"
            or any(r["kind"] in {"goal","goal_revision","work"} and r["status"]=="active" for r in rows)
            or (len(topics)>1 and not any(r.get("predecessor_evidence") or r["kind"] in {
                "decision_change","needs_confirmation"} for r in rows)))
    if os.environ.get("NORTHSTAR_COMPARE") == "1":
        result["compare_enabled"] = True
        if os.environ.get("NORTHSTAR_DISCOVERY") == "1":
            result["discovery_enabled"] = True
            result["compare_enabled"] = not args.get("as_of")
    if os.environ.get("NORTHSTAR_DIRECTION") == "1" and not args.get("as_of"):
        result["direction_enabled"] = True
    return result


def _relations(root,project,ids,candidates,session,as_of):
    from .maintenance import relations
    if not ids:
        return []
    selected = policy.allowed_sources(root,project,session)
    rows = relations(root,scope=project,candidates=candidates,as_of=as_of or None,source_ids=selected)
    return [r for r in rows if r["left_id"] in ids and r["right_id"] in ids]


def _source(root,project,args,session):
    from .core.history import SQLiteHistoryStore
    from .core.reader import normalize_time
    from .work_artifacts import describe
    scopes = policy.authorized(root,project,args.get("scopes") or [project],session)
    source = args["source_id"]
    cutoff = normalize_time(args["as_of"]) if args.get("as_of") else None
    with SQLiteHistoryStore(root) as history:
        info = history.get_source_info(source)
        if not info or info["scope"] not in scopes:
            raise PermissionError("source unavailable in this scope")
        selected = policy.allowed_sources(root,info["scope"],session,bound=project)
        if selected is not None and source not in selected:
            raise PermissionError("source unavailable in this scope")
        if cutoff and any(normalize_time(t) > cutoff for t in (info["created_at"], info["started_at"]) if t):
            raise PermissionError("source unavailable at this time")
        with policy.settings(root) as db:
            forgotten = {r[0] for r in db.execute("SELECT source FROM forgotten WHERE project=?",(info["scope"],))}
            if source in forgotten:
                raise PermissionError("source was forgotten")
            workspace = db.execute("SELECT path FROM project WHERE id=?", (info["scope"],)).fetchone()[0]
        target = args.get("message_id")
        rows = history.conn.execute("""SELECT id,speaker,origin,text,occurred_at,recorded_at FROM message
                    WHERE tenant_id='local' AND source_id=? AND (? IS NULL OR id=?) ORDER BY branch,ordinal""",
                    (source,target,target))
        messages = [dict(r) for r in rows if
                    not cutoff or all(normalize_time(t) <= cutoff for t in (r["recorded_at"],r["occurred_at"]) if t)]
        excluded = _forgotten_mentions(forgotten)
        if excluded:
            for row in messages:
                row["text"],count = excluded.subn("[已删除来源]",row["text"])
                if count:
                    row["redacted_references"] = count
        offset = args.get("snapshot_offset")
        if offset is not None and not target:
            raise ValueError("choose one work event to read its snapshot")
        work = []
        for row in history.conn.execute("""SELECT w.*,b.size AS byte_size,b.media_type FROM work_event w
                LEFT JOIN blob b ON b.sha256=w.snapshot_sha256 AND b.tenant_id=w.tenant_id
                WHERE w.tenant_id='local' AND w.source_id=? AND (? IS NULL OR w.id=?)""",
                (source,target,target)):
            if not cutoff or all(normalize_time(t) <= cutoff for t in (row["recorded_at"],row["occurred_at"]) if t):
                work.append(describe(row, root, workspace, offset))
        if offset is not None and not work:
            raise PermissionError("work snapshot unavailable in this scope and time")
        from .connectors.exports import source_locator
        return {"source_id":source,"scope":info["scope"],"app":info["app"],"title":info["title"],"messages":messages,"work":work,
                "use":"evidence_only","validity":"original",
                "locator":source_locator(info["app"],info["meta"])}


def _focus(root,project,args,session,rows,prior,thread_source=None):
    """Compare the actual answer with the user's recorded constraints. Suggestions never execute a restart."""
    if thread_source:
        own = [r for r in rows if r["source_id"]==thread_source]
        # A single deliberately saved desk goal may be inspected on an explicit
        # missing-goal request. Never import a goal from a parallel chat.
        if not _state(own).get("goal") and re.search(r"original goal|重述.{0,6}目标",str(args.get("answer","")),re.I):
            saved = [r for r in rows if r["source_id"].startswith("note:") and r["kind"]=="goal"]
            if len(_state(saved).get("goal",[]))==1:
                own.extend(saved)
        rows = own
    groups = _state(rows)
    goal = next(iter(groups.get("goal",[])),None)
    request, answer = str(args.get("request","")), str(args.get("answer",""))
    state = {"goal":goal,"constraints":groups.get("constraint",[]),"questions":groups.get("question",[])}
    report = {"suggestion":None,"state":state}
    if not thread_source and (os.environ.get("NORTHSTAR_DIRECTION")=="1"
                              or len({g["source_id"] for g in groups.get("goal",[])})>1):
        return {"status":"select_conversation","suggestion":None,
                "state":{"goal":None,"constraints":[],"questions":[]}}
    if not goal or not answer or re.search(r"explore|brainstorm|what if|暂时|探索|假设|改(?:变)?目标|change (?:the |our )?goal",request,re.I):
        return report
    basis = None
    if re.search(r"(?:what|which) (?:was|is) (?:the |our |your )?(?:original )?goal|不知道.{0,8}目标|请.{0,5}重述.{0,6}目标|lost (?:the |our )?context",answer,re.I):
        basis, why = goal,"missing_goal"
    else:
        for constraint in state["constraints"]:
            # Require the constrained expression in an affirmative proposed action.
            match = re.search(r"(?:never|must not|do not|avoid|without|不得|禁止|不要)\s+(.+?)(?:[.;。]|$)",constraint["text"],re.I)
            if not match:
                match = re.search(r"(?:不得|禁止|不要)([^。；]+)",constraint["text"])
            if match:
                target = tokens(match[1]) - {"use","using","any","the","a"}
                for sentence in re.split(r"[.!?。！？\n]",answer):
                    if target and target <= tokens(sentence) and not re.search(r"\b(?:not|never|avoid|without|no|cannot)\b|禁止|不|避免",sentence,re.I):
                        basis,why = constraint,"constraint_conflict"
                        break
            if basis:
                break
        if not basis:
            latest = {r["id"]:r for r in sorted(rows,key=lambda row:row["version"])}
            for old in (r for r in rows if r["status"] in {"retracted","superseded"}
                        or latest[r["id"]]["version"]>r["version"] and latest[r["id"]]["text"] != r["text"]):
                span = answer.casefold().find(old["text"].casefold())
                preceding = answer[max(0,span-125):span]
                following = answer[span+len(old["text"]):span+len(old["text"])+65]
                acknowledged = re.search(r"\b(?:rejected|retracted|wrong|incorrect|superseded|obsolete|mistake|used to)\b|已撤回|曾经|有误|纠正|否定",preceding,re.I) or re.match(r"\s*['\"”’]?\s*(?:is|was|为|是)\s*(?:wrong|obsolete|incorrect|错误|旧)",following,re.I)
                if len(old["text"]) >= 12 and span>=0 and not acknowledged:
                    basis,why = old,"superseded_assumption"
                    break
    detail = quote = None
    if not basis:
        from .focus import assess
        family = policy.preference(root,project,"model","local")
        if policy.reader_versions(root,project,session)!=prior or not enabled(root,project,"read",session):
            return {"items":[],"status":"selection_changed"}
        assessment = assess(root,project,request,answer,rows)
        if family in {"openai","anthropic"}:
            if not enabled(root,project,"read",session):
                return {"items":[],"status":"read_off"}
            if policy.reader_versions(root,project,session)!=prior:
                return {"items":[],"status":"selection_changed"}
            current = _records(root,[project],args,project,session,history=True)
            if thread_source:
                current = [r for r in current if r["source_id"]==thread_source]
            if {(r["id"],r["version"]) for r in rows}!={(r["id"],r["version"]) for r in current} or policy.preference(root,project,"model","local")!=family:
                fresh = _state(current)
                return {"suggestion":None,"state":{"goal":next(iter(fresh.get("goal",[])),None),
                        "constraints":fresh.get("constraint",[]),"questions":fresh.get("question",[])}}
        if not assessment or assessment.get("unavailable"):
            if assessment:
                report["assessment"] = "model_unavailable"
            return report
        basis,why,detail,quote = (assessment[k] for k in ("basis","why","detail","quote"))
    from secrets import token_hex
    # The daily reminder key is predictable. A later reminder about the
    # same goal must never accept a pending reply to an earlier one.
    reminder = hashlib.sha256(f"{thread_source}/{why}/{basis['id']}/{goal['id']}/{goal.get('version')}".encode()).hexdigest()[:20]
    current = policy.delivery_token(root,project,session)
    if current[0] != prior or not enabled(root,project,"read",session):
        return {"items":[],"status":"selection_changed"}
    prefix = _focus_prefix(current) + reminder + "."
    key = prefix + token_hex(16)
    with policy.settings(root) as db:
        db.execute("BEGIN IMMEDIATE")
        if policy.versions_in(db,project,session) != prior:
            return {"items":[],"status":"selection_changed"}
        now = time.time()
        db.execute("DELETE FROM notice WHERE project=? AND session=? AND created<=?", (project,session,now-86400))
        if db.execute("SELECT 1 FROM notice WHERE project=? AND session=? AND id GLOB ? AND created<=?",
                      (project,session,prefix+"*",now)).fetchone():
            return report
        db.execute("INSERT INTO notice VALUES(?,?,?,?,0)",(project,session,key,now))
    report["suggestion"] = {"id":key,"kind":why,"reason":detail or basis["text"],"source_id":basis["source_id"],"evidence":basis["text"],"answer_quote":quote,"action":"Review the cited goal or constraint. Prepare a handoff if you wish to restart."}
    return report


def tool_call(root:Path, project:str, name:str, args:dict, *, session="default", thread_source=None,
              owner_prompt=None):
    if (no_memory(str(args.get("request",args.get("query",args.get("topic","")))))
            or not enabled(root,project,"read",session)):
        return {"items":[],"status":"read_off"}
    prior, revisions = policy.delivery_token(root,project,session)
    if name in {"handoff","recall","overview","compare","focus","candidates","relations","workspace"}:
        requested = args.get("scopes") if name in {"recall","compare"} else None
        if requested and (not isinstance(requested,list) or not all(isinstance(p,str) for p in requested)):
            raise ValueError("expected a list of project scopes")
        scopes = policy.authorized(root,project,requested,session) if requested else [project]
        if decision_read.pending(root,scopes,project,session,args.get("as_of")):
            return {"status":"maintenance_pending","items":[],"state":{},"topics":[],"relations":[],
                    "comparison":None,"suggestion":None}
    result = _read_tool(root,project,name,args,session,prior,thread_source,owner_prompt=owner_prompt)
    if args.get("as_of") and name in {"handoff","recall","overview","compare","workspace"}:
        from .core.reader import normalize_time
        result = {**result,"as_of":normalize_time(args["as_of"]),"validity":"historical","use":"evidence_only"}
    if not enabled(root,project,"read",session):
        return {"items":[],"status":"read_off"}
    current, latest = policy.delivery_token(root,project,session)
    if current != prior or (name != "correct" and revisions != latest):
        return {"items":[],"status":"selection_changed"}
    return result


def _read_tool(root,project,name,args,session,prior,thread_source=None,*,owner_prompt=None):
    from . import maintenance
    if name == "session_progress":
        from . import sessions
        from . import read_access
        if (args or not thread_source or not sessions.enabled() or not sessions.trajectory_enabled()
                or not read_access.thread_matches(project,session,thread_source)):
            raise PermissionError("progress requires a bound conversation")
        # Read-only. Do not issue, supersede, accept or return a capability.
        report, _, current = sessions._report(root,project,session,thread_source,resume=True)
        if not current() or not sessions.trajectory_enabled():
            raise PermissionError("conversation changed during review")
        offer = report.get("suggestion")
        state=report["state"]
        if sessions.progress_enabled():
            from .session_check import for_assistant
            state=for_assistant(state)
        return {"state":state, "suggestion":(
            {k:offer[k] for k in ("target","action","reason") if k in offer} if offer else None)}
    if name in {"correct","focus"} and args.get("as_of"):
        raise ValueError("historical views are read-only")
    if name == "recall":
        return _recall(root,project,args,session,thread_source,owner_prompt=owner_prompt)
    if name=="workspace":
        return workspace.read(root,project,args,session)
    if name=="handoff" and (args.get("work_id") or workspace.requested(args.get("query","")) or
                            workspace.enabled() and args.get("trace_goal") and workspace.followup(args.get("query",""))):
        data = workspace.read(root,project,args,session)
        active = [r for r in (data.get("detail") or {}).get("rows",[]) if r["role"] not in {
            "other","prior","question","gap"} and r["status"]=="active"]
        state = _state(active)
        if (data.get("detail") or {}).get("assessment")=="revision":
            state.pop("goal",None)
            state["goal_revision"] = [r for r in data["detail"]["rows"] if r["role"]=="revision"][-1:]
        return {"scope":project,"state":state,"workspace":data}
    if name=="handoff" and args.get("trace_goal"):
        return {"scope":project,"state":{},"status":"choose_work",
                "message":"没有沿用上次选中的工作。请点明要核对的工作或重新查找。"}
    if name == "compare" and os.environ.get("NORTHSTAR_COMPARE") == "1":
        from .comparison import compare
        return compare(root,project,args,session)
    if name == "overview":
        return _overview(root,project,args,session)
    if name == "source":
        return _source(root,project,args,session)
    rows = [_public_row(row,args.get("as_of")) for row in _records(root,[project],args,project,session,history=name in {"correct","focus"})]
    ids = {r["id"] for r in rows}
    if name in {"relations","candidates"}:
        return {"relations":_relations(root,project,ids,name=="candidates",session,args.get("as_of"))}
    if name == "correct":
        if not enabled(root,project,"update") or args["item_id"] not in ids or policy.reader_versions(root,project,session)!=prior:
            raise PermissionError("item is outside the editable scope")
        edited = maintenance.correct(root,scope=project,**{k:args[k] for k in ("item_id","action","text","reason","expected_version") if k in args})
        policy.signal(root,project,"correction")
        return {"item":edited}
    if name == "focus":
        return _focus(root,project,args,session,rows,prior,thread_source)
    if name == "handoff":
        _thread_goals(root,[project],args,project,session,rows)
        return {"state":_state(rows),"scope":project}
    raise ValueError("unknown tool")


def _focus_prefix(token):
    # Mutable revisions and reader grants invalidate old IDs, including
    # those issued before one-shot notices were introduced.
    return "f2." + hashlib.sha256(repr(token).encode()).hexdigest()[:24] + "."


def _claim_focus(root,project,session,notice_id,*,consume):
    """Claim approval or restart atomically before preparing any new host."""
    from .sessions import TTL
    token = policy.delivery_token(root,project,session)
    if not enabled(root,project,"read",session):
        raise PermissionError("reading is off")
    if not isinstance(notice_id,str) or not notice_id.startswith(_focus_prefix(token)):
        raise PermissionError("focus suggestion unavailable or expired")
    # 0 proposed, 1 approved, 2 consumed. Do not re-arm after a failed
    # delivery or race an approval with a second copy of the same command.
    with policy.settings(root) as db:
        db.execute("BEGIN IMMEDIATE")
        now = time.time()
        updated = db.execute("""UPDATE notice SET accepted=accepted+1
            WHERE project=? AND session=? AND id=? AND accepted=? AND created<=? AND created>?
            RETURNING created""", (project,session,notice_id,int(consume),now,now-TTL)).fetchone()
        if not updated:
            raise PermissionError("focus suggestion unavailable or expired")
    return token,updated[0]


def _focus_packet(root,project,session,claim):
    """Check again after processing the current request and before delivery."""
    from .sessions import TTL
    token,issued = claim
    def valid():
        return (enabled(root,project,"read",session) and policy.delivery_token(root,project,session)==token
                and 0 <= time.time()-issued < TTL)
    if not valid():
        raise PermissionError("focus suggestion expired")
    packet = tool_call(root,project,"handoff",{},session=session)
    if packet.get("scope") != project or not valid():
        raise PermissionError("focus suggestion changed before delivery")
    return packet


def accept_focus(root,project,session,notice_id):
    """An explicit local approval permits at most one follow-up restart."""
    claim = _claim_focus(root,project,session,notice_id,consume=False)
    delivered = False
    try:
        packet = _focus_packet(root,project,session,claim)
        policy.signal(root,project,"accepted_handoff")
        delivered = True
        return packet
    finally:
        if not delivered:
            with policy.settings(root) as db:
                db.execute("DELETE FROM notice WHERE project=? AND session=? AND id=?",(project,session,notice_id))
