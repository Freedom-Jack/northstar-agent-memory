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
from .core import vault

_REASONS = {
    "direct": "按本次明确要求处理历史读取。",
    "standing": "同类任务曾要求独立处理，本轮不取历史。",
    "exception": "这次明确要求核对，仍限已授权材料。",
    "preference": "同类任务曾要求回顾，仅查已授权材料。",
    "conflict": "读取偏好有冲突或无法核实，本轮先独立处理。",
    "fresh": "本轮需要独立判断，先不带入过去的内容。",
    "continuity": "本轮在续接或查证，只在授权范围内查找。",
    "ordinary": "按当前问题处理，没有额外要求回顾。",
    "disabled": "未使用活动偏好，请核对读取开关和授权范围。",
}
_KEY = "history_use_v1"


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


def _message(db,project,source,message):
    # Only the receipt's own settings metadata is needed, never conversation text.
    return db.execute("""
        SELECT m.seq, m.meta FROM message m JOIN source s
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
            pointer = json.dumps([seq,sid,mid,spec["named"]])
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


def _lookup(root,project,reader,source,text,activities):
    """Consult metadata only for matching operations under this same binding."""
    from .maintenance import gated_scope_held
    if not reader or policy.isolated(root):
        return {"disabled"}
    pair = project,reader
    prefix = _prefix(reader)
    with policy.settings(root) as db:
        db.execute("BEGIN")
        # The new trusted source need not have an entry in read_conversation
        # until begin(). Honor both its own prior restrictions and unbound ones.
        if (not db.execute("SELECT 1 FROM project WHERE id=? AND read_on=1",(project,)).fetchone()
                or read_access._muted(db,pair)
                or read_access._restrictions(db,pair,source or read_access._current(db,pair))):
            return {"disabled"}
        pointers = {k[len(prefix):]:json.loads(v) for k,v in db.execute(
            "SELECT key,value FROM preferences WHERE project=? AND key GLOB ?",(project,prefix+"*"))}
        if not pointers:
            return set()
        names = {intent.fingerprint(name) for name in ("all",*activities)}
        if any(p[3] for p in pointers.values()):
            names.update(intent.named_keys(text))
        applicable = names & pointers.keys()
        if not applicable:
            return set()
        allowed = policy.sources_in(db,project,reader)
        visible = {code:pointers[code] for code in applicable
                   if (allowed is None or pointers[code][1] in allowed)
                   and not db.execute("SELECT 1 FROM forgotten WHERE project=? AND source=?",
                                      (project,pointers[code][1])).fetchone()}
        if not visible:
            return {"disabled"}
        version = policy.versions_in(db,project,reader)
    if gated_scope_held(root,project):
        return {"disabled"}
    token = policy.delivery_token(root,project,reader)
    if version != token[0]:
        return {"conflict"}
    effects = set()
    book = Path(root)/"notebook.db"
    with closing(vault.connect(Path(root)/"history.db",root=root,read_only=True)) as history:
        notes = vault.connect(book,root=root,read_only=True) if book.is_file() else None
        try:
            for code,(seq,sid,mid,_) in visible.items():
                row = _message(history,project,sid,mid)
                if not row or row[0]!=seq or _revised(notes,project,sid,mid):
                    continue
                decl = json.loads(row[1]).get(_KEY,{})
                if decl.get("reader") == intent.fingerprint(reader):
                    effects.add(decl["rules"][code]["effect"])
        finally:
            if notes is not None:
                notes.close()
    if policy.delivery_token(root,project,reader)!=token:
        return {"conflict"}
    return effects - {"clear"}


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
    clean = intent.request(text)
    task = intent.task(clean)
    activities = intent.activity(task)
    review,fresh = intent.current(clean)
    if fresh:
        return result("independent","conflict" if review else "fresh","turn")
    effects = _lookup(root,project,reader,source,task,activities)
    if "disabled" in effects:
        return result("normal","disabled")
    if "conflict" in effects or len(effects)>1:
        return result("independent","conflict","turn")
    if "independent" in effects:
        if explicit and review and intent.exception(clean):
            return result("recall","exception")
        return result("independent","standing","turn")
    if review:
        return result("recall","continuity")
    if "recall" in effects:
        # The live receipt is written after routing. Never boost recall for
        # the very request withdrawing it.
        if any(spec["effect"]=="clear" for spec in intent.declarations(clean).values()):
            return result("normal","ordinary")
        return result("recall","preference")
    if intent.novel(clean):
        return result("independent","fresh","turn")
    return result("normal","ordinary")
