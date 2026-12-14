"""Reader decisions about which evidence belongs with a goal, never endorsements.

Unannotated turns have a maintenance unit but no passage. Keep the association
separate from the relation graph so that attaching a turn neither promotes it to
a statement nor makes the two endpoints a suggestion to other tools.
"""
from contextlib import closing
from pathlib import Path

from . import policy
from .core import db, vault
from .core.ids import utc_now
from .core.reader import normalize_time
from .maintenance.store import SOURCE_ROWS, database, key


_TABLE = """CREATE TABLE IF NOT EXISTS workspace_membership (
    seq INTEGER PRIMARY KEY, scope TEXT NOT NULL,
    goal_uid TEXT NOT NULL REFERENCES unit(uid) ON DELETE CASCADE,
    item_uid TEXT NOT NULL REFERENCES unit(uid) ON DELETE CASCADE,
    goal_id TEXT NOT NULL, item_id TEXT NOT NULL,
    goal_version INTEGER NOT NULL, item_version INTEGER NOT NULL,
    basis TEXT NOT NULL, action TEXT NOT NULL CHECK(action IN ('accept','exclude','reset')),
    recorded_at TEXT NOT NULL
)"""
_STALE = "目标、原话或可见范围已变化，请重新核对。"


def eligible(row, *, goal=False):
    """The workspace supplies classified, authorized rows before grouping or assessment."""
    role = row.get("role")
    if not role or (role=="goal")!=goal or role in {"other","prior","question"}:
        return False
    if row.get("kind") in {"retirement","status_change","needs_confirmation"}:
        return False
    source = row.get("attribution")
    if row.get("status")=="archive":
        return source=="archived_user_turn" and row.get("speaker")=="user"
    if row.get("status")!="active":
        return False
    if source in {"user_stated","user_corrected"}:
        return row.get("speaker")=="user"
    return not goal and source in {"work_event","adopted_assistant"}


def _basis(*rows):
    return key(*(key(r["id"], r["source_id"], r["message_id"], str(r["version"]),
                     r["text"], r["attribution"]) for r in rows))


def _visible(root, project, reader, rows):
    selected = policy.allowed_sources(root,project,reader)
    with policy.settings(root) as profile:
        forgotten = {s for s, in profile.execute("SELECT source FROM forgotten WHERE project=?", (project,))}
    return {r["id"]:r for r in rows if r["scope"]==project and r["source_id"] not in forgotten
            and (selected is None or r["source_id"] in selected)}


def read(root, project, reader, rows, as_of=None):
    """Apply the last decision by event sequence to visible, unchanged endpoints only."""
    path = Path(root)/"notebook.db"
    if not path.is_file():
        return {}
    cutoff = normalize_time(as_of) if as_of else None
    with closing(vault.connect(path,root=root,read_only=True)) as conn:
        conn.row_factory = vault.row_factory(conn)
        conn.execute("BEGIN")
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE name='workspace_membership'").fetchone():
            return {}
        if not policy.enabled(root,project,"read",reader):
            return {}
        visible = _visible(root,project,reader,rows)
        matched = {}
        events = conn.execute("""WITH heads AS (
            SELECT max(seq) seq FROM workspace_membership WHERE scope=?
            AND (? IS NULL OR julianday(recorded_at)<=julianday(?)) GROUP BY goal_id,item_id)
            SELECT m.* FROM workspace_membership m JOIN heads USING(seq)
            JOIN unit g ON g.uid=m.goal_uid AND g.scope=m.scope
            JOIN unit i ON i.uid=m.item_uid AND i.scope=m.scope
            WHERE m.action!='reset' AND g.state='done' AND i.state='done'
            AND NOT EXISTS (SELECT 1 FROM suppressed_turn WHERE uid IN (g.uid,i.uid))
            AND NOT EXISTS (SELECT 1 FROM revision r WHERE
                ((r.id=m.goal_id AND r.version>m.goal_version) OR
                 (r.id=m.item_id AND r.version>m.item_version))
                AND (? IS NULL OR julianday(r.recorded_at)<=julianday(?)))""",
            (project,cutoff,cutoff,cutoff,cutoff))
        for event in events:
            goal,item = visible.get(event["goal_id"]),visible.get(event["item_id"])
            if goal and item and eligible(goal,goal=True) and eligible(item) and _basis(goal,item)==event["basis"]:
                matched[goal["id"],item["id"]] = event["action"]
        return matched


def _endpoint(conn, project, row):
    """Verify against the locked source and revision, including unannotated turns."""
    uid = ("w:" if row["speaker"]=="work" else "m:")+row["message_id"]
    source = conn.execute(f"""SELECT s.text,s.speaker,s.origin FROM unit u
        JOIN ({SOURCE_ROWS}) s ON s.uid=u.uid AND s.scope=u.scope AND s.source_id=u.source_id
        WHERE u.uid=? AND u.scope=? AND u.source_id=? AND u.state='done'
        AND NOT EXISTS (SELECT 1 FROM suppressed_turn WHERE uid=u.uid)""",
        (uid,project,row["source_id"])).fetchone()
    if not source or source["speaker"]!=row["speaker"]:
        raise ValueError(_STALE)
    if row["status"]=="archive":
        if (row["version"]!=1 or row["id"]!="raw:"+row["message_id"] or source["origin"]!="typed"
                or row["text"]!=source["text"] or conn.execute("SELECT 1 FROM passage WHERE uid=?",(uid,)).fetchone()):
            raise ValueError(_STALE)
    else:
        head = conn.execute("""SELECT r.version,r.status,r.attribution,p.start,p.end,r.replacement
            FROM passage p JOIN revision r USING(id) WHERE p.id=? AND p.uid=?
            ORDER BY r.version DESC LIMIT 1""",(row["id"],uid)).fetchone()
        if (not head or head["status"]!="active" or head["version"]!=row["version"]
                or head["attribution"]!=row["attribution"] or row["text"]!=(
                    head["replacement"] if head["replacement"] is not None
                    else source["text"][head["start"]:head["end"]])):
            raise ValueError(_STALE)
    return uid


def write(root, project, reader, args, rows, prior):
    """A human grouping decision. Reset restores automatic evaluation, without erasing history."""
    if args.get("as_of") or not policy.enabled(root,project,"read",reader) or not policy.enabled(root,project,"update"):
        raise PermissionError("仅可修改当前获准查看和维护的记录。")
    action = args.get("action")
    if action not in ("accept","exclude","reset"):
        raise ValueError("请选择确认归属、排除或恢复自动判断。")
    visible = _visible(root,project,reader,rows)
    selected = []
    for part in ("goal","item"):
        pid,version = args.get(part+"_id"),args.get(part+"_version")
        row = visible.get(pid) if isinstance(pid,str) else None
        if not row or type(version) is not int or row["version"]!=version or not eligible(row,goal=part=="goal"):
            raise ValueError(_STALE)
        selected.append(row)
    goal,item = selected
    basis = _basis(goal,item)
    with database(root) as conn:
        # Reserve all three writers before checking for a revoke/re-grant, a
        # correction, or another reader's membership change during the request.
        vault.attach(conn,root,Path(root)/"profile.db","cfg")
        with db.transaction(conn):
            if policy.delivery_token(root,project,reader)!=prior or policy.isolated(root):
                raise PermissionError(_STALE)
            left,right = _endpoint(conn,project,goal),_endpoint(conn,project,item)
            conn.execute(_TABLE)
            conn.execute("""CREATE INDEX IF NOT EXISTS workspace_membership_order
                ON workspace_membership(scope,goal_id,item_id,seq)""")
            pair = (project,goal["id"],item["id"])
            latest = conn.execute("""SELECT action,basis,recorded_at FROM workspace_membership
                WHERE scope=? AND goal_id=? AND item_id=? ORDER BY seq DESC LIMIT 1""",pair).fetchone()
            # An intervening edit to this association can predate the new
            # request's delivery token, e.g. a second reader changed it.
            current = (latest["action"] if latest and latest["basis"]==basis
                       and latest["action"]!="reset" else "auto")
            if "expected" in args and args["expected"]!=current:
                raise ValueError("这条记录的归属已被更改，请刷新后再核对。")
            if action=="reset" and (not latest or latest["basis"]!=basis):
                raise ValueError(_STALE)
            if not latest or (latest["action"],latest["basis"])!=(action,basis):
                stamp = max(utc_now(), latest["recorded_at"] if latest else "")
                conn.execute("""INSERT INTO workspace_membership(scope,goal_uid,item_uid,goal_id,item_id,
                    goal_version,item_version,basis,action,recorded_at) VALUES(?,?,?,?,?,?,?,?,?,?)""",
                    (project,left,right,goal["id"],item["id"],goal["version"],item["version"],basis,action,stamp))
                conn.execute("""INSERT INTO revision_epoch VALUES(?,1)
                    ON CONFLICT(scope) DO UPDATE SET generation=generation+1""",(project,))
    return {"status":"ok"}
