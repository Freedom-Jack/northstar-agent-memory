"""Route a user's current task, without granting access to any material.

Only the live capture path issues receipts. A receipt names the latest
declaration for a binding + operation. Looking up that exact message again
is mandatory. No fall back to an older preference on revoke, edit or forget.
No transcript scan, model inference, or imported command can write a receipt.
"""
from __future__ import annotations

from contextlib import closing
import json
import os
from pathlib import Path

from . import history_use_intent as intent, memory_intent as speech, policy, read_access
from .core.ids import utc_now
from .core import vault

_REASONS = {
    "direct": "按本次明确要求处理历史读取。",
    "standing": "同类任务曾要求独立处理，本轮不取历史。",
    "exception": "这次明确要求核对，仍限已授权材料。",
    "preference": "同类任务曾要求回顾，仅查已授权材料。",
    "conflict": "读取偏好有冲突或无法核实，本轮先独立处理。",
    "fresh": "本轮需要独立判断，先不带入过去的内容。",
    "continuity": "本轮在续接或查证，只在授权范围内查找。",
    "verify": "先核对你指定的旧事实，再独立判断，不沿用旧结论。",
    "ordinary": "按当前问题处理，没有额外要求回顾。",
    "disabled": "未使用活动偏好，请核对读取开关和授权范围。",
}
_KEY = "history_use_v1"
_OVERRIDE = "history_local_v1"


def explain(basis):
    return _REASONS.get(basis, _REASONS["ordinary"])


def _enabled():
    return os.environ.get("NORTHSTAR_HISTORY_USE") != "0"


def metadata(text,reader):
    """For a freshly observed owner prompt only. This value alone has no effect."""
    if not _enabled() or not reader:
        return {}
    rules = intent.declarations(intent.request(text))
    if not rules:
        return {}
    return {_KEY: {"reader":intent.fingerprint(reader), "rules":rules}}


def _prefix(reader):
    return _KEY + ":" + intent.fingerprint(reader) + ":"


def _message(db,project,source,message,*,owner=False):
    # Only the receipt's own settings metadata is needed, never conversation text.
    extra=",m.text,COALESCE(m.occurred_at,m.recorded_at)" if owner else ""
    return db.execute(f"""
        SELECT m.seq, m.meta{extra} FROM message m JOIN source s
          ON m.tenant_id=s.tenant_id AND s.id=m.source_id
        WHERE m.tenant_id='local' AND s.scope=? AND s.id=? AND m.id=?
          AND m.speaker='user' AND m.origin='typed' AND m.fidelity='verbatim'
          AND s.kind='chat' AND s.sensitivity='normal'
          AND s.app IN ('codex','claude-code','codex-exec','northstar-desk')""",
        (project,source,message)).fetchone()


def register(root,project,reader,sid,mid,meta):
    """After committing a new typed prompt, never replayed on import or rebuild."""
    declaration = meta.get(_KEY) if meta else None
    if (not _enabled() or not reader or not declaration or policy.isolated(root)
            or declaration.get("reader") != intent.fingerprint(reader)):
        return False
    with closing(vault.connect(Path(root)/"history.db", root=root, read_only=True)) as db:
        row = _message(db,project,sid,mid)
        if not row or json.loads(row[1]).get(_KEY) != declaration:
            return False
    seq = row[0]
    changed = False
    with policy.settings(root) as db:
        db.execute("BEGIN IMMEDIATE")
        if not db.execute("SELECT 1 FROM project WHERE id=? AND capture=1 AND update_on=1",
                          (project,)).fetchone():
            return False
        for activity,spec in declaration["rules"].items():
            key = _prefix(reader) + activity
            old = db.execute("SELECT value FROM preferences WHERE project=? AND key=?",
                             (project,key)).fetchone()
            if old and json.loads(old[0])[0] >= seq:
                continue
            # No copy of the user's words or choice. Sequence is an immutable
            # capture watermark, so a late callback cannot reinstate an old rule.
            pointer = [seq,sid,mid,spec["named"]]
            if spec.get("operation"):
                pointer.append(intent.fingerprint(spec["operation"]))
            pointer = json.dumps(pointer)
            db.execute("INSERT OR REPLACE INTO preferences VALUES(?,?,?)",(project,key,pointer))
            changed = True
        if changed:
            policy.invalidate_reader(db,project,reader)
    return changed


def _revised(db,project,source,message):
    if db is None:
        return False
    # An edit, suppression or retraction invalidates the entire declaration.
    # A maintenance worker need not have indexed a fresh live prompt yet.
    return bool(db.execute("""
        SELECT 1 FROM unit u LEFT JOIN suppressed_turn t ON t.uid=u.uid
        LEFT JOIN passage p ON p.uid=u.uid LEFT JOIN revision r ON r.id=p.id
        WHERE u.scope=? AND u.source_id=? AND u.message_id=?
          AND (t.uid IS NOT NULL OR r.version>1 OR r.status!='active' OR r.action='legacy_gate')
        LIMIT 1""",(project,source,message)).fetchone())


def _local_key(reader,code):
    return _OVERRIDE+":"+intent.fingerprint(reader)+":"+code


def _permitted(db,project,reader,source):
    pair=project,reader
    return (db.execute("SELECT 1 FROM project WHERE id=? AND read_on=1",(project,)).fetchone()
            and not read_access._muted(db,pair)
            and not read_access._restrictions(db,pair,source or read_access._current(db,pair)))


def _owner_labels(text,code,spec):
    """Describe an old opaque key without assigning new authority to it."""
    parsed=intent.declarations(intent.request(text),describe=True)
    if code in parsed:
        return parsed[code]
    if spec.get("operation") and len(parsed)==1:
        candidate=next(iter(parsed.values()))
        if (candidate.get("operation")==spec["operation"] and candidate["effect"]==spec["effect"]
                and candidate.get("output")==spec.get("output") and candidate.get("target")):
            return dict(activity=candidate["activity"],scope=candidate["scope"]+"（按原话推定，请核对）")
    return {}


def _visible(root,project,reader,source,text,activities,*,owner=False,restrict_only=False):
    """Resolve live settings, optionally including evidence for the local owner.

    Even a scoped index only names possible candidates. Neither the index
    nor a local correction is useful without the exact, still-visible
    declaration. Do not touch old message bodies when deciding for the host.
    """
    from .maintenance import gated_scope_held
    unavailable=("read_off",[],None)
    if not reader or policy.isolated(root):
        return unavailable
    prefix=_prefix(reader)
    with policy.settings(root) as db:
        db.execute("BEGIN")
        if not _permitted(db,project,reader,source):
            return unavailable
        pointers={k[len(prefix):]:json.loads(v) for k,v in db.execute(
            "SELECT key,value FROM preferences WHERE project=? AND key GLOB ?",(project,prefix+"*"))}
        names={intent.fingerprint(name) for name in ("all",*activities)}
        if any(p[3] for p in pointers.values()):
            names.update(intent.named_keys(text))
        candidates={code for code,p in pointers.items() if
                    owner or code in names or len(p)>4 and p[4] in names}
        if not candidates and not owner:
            return "ok",[],None
        allowed=policy.sources_in(db,project,reader)
        visible={code:pointers[code] for code in candidates
                 if (allowed is None or pointers[code][1] in allowed)
                 and not db.execute("SELECT 1 FROM forgotten WHERE project=? AND source=?",
                                    (project,pointers[code][1])).fetchone()}
        if not visible and candidates and not owner:
            return unavailable
        edits={}
        for code in visible:
            prior=db.execute("SELECT value FROM preferences WHERE project=? AND key=?",
                             (project,_local_key(reader,code))).fetchone()
            if prior:
                edits[code]=json.loads(prior[0])
        version=policy.versions_in(db,project,reader)
    if gated_scope_held(root,project):
        return unavailable
    token=policy.delivery_token(root,project,reader)
    if version!=token[0]:
        return "conflict",[],None
    if not visible:
        return "ok",[],token
    book=Path(root)/"notebook.db"
    rows=[]
    with closing(vault.connect(Path(root)/"history.db",root=root,read_only=True)) as history:
        notes=vault.connect(book,root=root,read_only=True) if book.is_file() else None
        try:
            for code,pointer in visible.items():
                seq,sid,mid=pointer[:3]
                row=_message(history,project,sid,mid,owner=owner)
                if not row or row[0]!=seq or _revised(notes,project,sid,mid):
                    continue
                decl=json.loads(row[1]).get(_KEY,{})
                if decl.get("reader")!=intent.fingerprint(reader):
                    continue
                spec=decl["rules"][code]
                # A newly spoken withdrawal supersedes the old key but is
                # not itself a setting the owner can switch back on.
                if owner and spec["effect"]=="clear":
                    continue
                prior=edits.get(code)
                edited=bool(prior and prior[0]==seq)
                effect=prior[1] if edited else spec["effect"]
                basis=(intent.scope.match_basis(dict(spec,effect=effect),text,activities,intent._PATTERNS)
                       if "operation" in spec else "exact" if code in names else None)
                matched=bool(basis) and not (effect=="recall" and restrict_only)
                if not owner and not matched:
                    continue
                # A purpose alone ("recruiting copy") is broader than
                # the same purpose for a particular beneficiary. A
                # different operation must never cancel its restriction.
                priority=2*bool(spec.get("target"))+bool(spec.get("output"))
                if (spec.get("medium") or basis=="purpose") and not spec.get("entity"):
                    priority-=1
                operation=intent.fingerprint(spec["operation"]) if spec.get("operation") else code
                item=dict(effect=effect,matched=matched,priority=priority,operation=operation)
                if owner:
                    labels=_owner_labels(row[2],code,spec)
                    item.update(id=code,seq=seq,source_id=sid,message_id=mid,text=row[2],occurred_at=row[3],
                                match_basis=basis,
                                activity=labels.get("activity","指定活动"),scope=labels.get("scope","请核对原话"),
                                editable=True,override=edited,original_effect=spec["effect"],
                                changed_at=prior[2] if edited else None)
                rows.append(item)
        finally:
            if notes is not None:
                notes.close()
    if policy.delivery_token(root,project,reader)!=token:
        return "conflict",[],None
    # A narrower statement applies to its exact object only. Incompatible
    # statements at equal specificity remain a conflict for the person to resolve.
    # A cleared narrow preference has no vote. In particular it cannot
    # mask a wider refusal still in force for the same operation.
    highest=max((r["priority"] for r in rows if r["matched"] and r["effect"]!="clear"),default=0)
    exceptions={r["operation"] for r in rows if r["matched"] and r["effect"]=="recall"
                and r["priority"]==highest}
    for item in rows:
        independent=(exceptions and item["effect"] in {"independent","conflict"}
                     and item["operation"]!=intent.fingerprint("all") and exceptions!={item["operation"]})
        item["matched"]=bool(item["matched"] and item["effect"]!="clear"
                             and (item["priority"]==highest or independent))
        item.pop("operation")
    return "ok",rows,token


def _lookup(root,project,reader,source,text,activities,*,restrict_only=False):
    status,rows,_=_visible(root,project,reader,source,text,activities,restrict_only=restrict_only)
    if status!="ok":
        return {"conflict" if status=="conflict" else "disabled"}
    return {r["effect"] for r in rows if r["matched"]}-{"clear"}


def _revision(token,rows):
    stamps=sorted((r["id"],r["seq"],r["effect"],r["changed_at"]) for r in rows)
    return intent.fingerprint(repr((token,stamps)))


def preferences(root,project,reader,*,text=""):
    """Local owner only. Optional preview never changes the active turn."""
    hidden=dict(status="disabled",items=[],revision="",route=None)
    if not _enabled():
        return hidden
    _,task,limited=intent.work_request(text)
    status,rows,token=_visible(root,project,reader,None,task,intent.activity(task),owner=True,restrict_only=limited)
    if status!="ok":
        return dict(hidden,status="read_off")
    route=decide(root,project,reader,text,explicit=True) if text.strip() else None
    if token!=policy.delivery_token(root,project,reader):
        return dict(hidden,status="read_off")
    revision=_revision(token,rows)
    rows.sort(key=lambda item:(item["matched"],item["seq"]),reverse=True)
    for item in rows:
        item.pop("priority")
        item.pop("seq")
        if not text.strip():
            item["matched"]=False
    return dict(status="ok",revision=revision,route=route,items=rows)


def correct(root,project,reader,*,id,expected_revision,action):
    """Local owner only. Corrections cannot restore controls or replace an original."""
    from .maintenance.store import epochs
    if action not in ("clear","restore","independent","recall"):
        raise ValueError("unknown preference correction")
    stale="偏好或可见范围已变化，请重新查看。"
    if not _enabled():
        raise PermissionError(stale)
    status,rows,token=_visible(root,project,reader,None,"",[],owner=True)
    selected=next((r for r in rows if r["id"]==id),None)
    if status!="ok" or not selected or _revision(token,rows)!=expected_revision:
        raise PermissionError(stale)
    with policy.settings(root) as db:
        db.execute("BEGIN IMMEDIATE")
        if (not _permitted(db,project,reader,None) or policy.isolated(root)
                or policy.versions_in(db,project,reader)!=token[0] or epochs(root,token[0][0])!=token[1]):
            raise PermissionError(stale)
        key=_local_key(reader,id)
        if action=="restore":
            db.execute("DELETE FROM preferences WHERE project=? AND key=?",(project,key))
        else:
            value=json.dumps([selected["seq"],action,utc_now()])
            db.execute("INSERT OR REPLACE INTO preferences VALUES(?,?,?)",(project,key,value))
        policy.invalidate_reader(db,project,reader)
    return preferences(root,project,reader)


def decide(root,project,reader,text,*,source=None,explicit=False):
    """Return a recommendation and, when needed, a *narrowing* lifecycle rule.

    explicit means the caller observed the user's actual live words. It is
    never inferred from an RPC argument or the contents of an old source.
    Every caller must still enforce current access, source and lifecycle checks.
    """
    def result(mode,basis,rule=None):
        return dict(mode=mode,basis=basis,reason=explain(basis),rule=rule,
                    activity=activities[0] if len(activities)==1 else None)

    activities = []
    rule = speech.directive(text)
    if rule in ("turn","session"):
        return result("independent","direct",rule)
    if rule=="resume":
        return result("normal","direct",rule if explicit else None)
    if not _enabled():
        return result("normal","disabled")
    clean,task,limited = intent.work_request(text)
    activities = intent.activity(task)
    if intent.deferred_read(clean):
        return result("independent","direct","turn")
    authority=intent.task(clean) if limited else task
    review,fresh = intent.current(authority)
    verify = intent.fact_check(authority)
    if fresh and not verify:
        return result("independent","conflict" if review else "fresh","turn")
    effects = _lookup(root,project,reader,source,task,activities,restrict_only=limited)
    if "disabled" in effects:
        return result("normal","disabled")
    if "conflict" in effects or len(effects)>1:
        return result("independent","conflict","turn")
    if "independent" in effects:
        if (explicit and not limited and (verify or review and intent.exception(task))
                and intent.single_task(task,activities)):
            return result("recall","verify" if fresh else "exception")
        return result("independent","standing","turn")
    if verify and fresh:
        return result("recall","verify")
    if review or verify:
        return result("recall","continuity")
    if "recall" in effects:
        # The live receipt is written after routing. Never boost recall for
        # the very request withdrawing it.
        if any(spec["effect"]=="clear" for spec in intent.declarations(clean).values()):
            return result("normal","ordinary")
        return result("recall","preference")
    if intent.novel(task):
        return result("independent","fresh","turn")
    return result("normal","ordinary")
