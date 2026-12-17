"""Actual Northstar lifecycle, then a controlled SQLite microbenchmark. Only synthetic folders."""
import json
from contextlib import ExitStack, closing
import sqlite3
from time import sleep
from lab import project_at, ingest, call, active, timed
from northstar_agent_memory import policy, maintenance, forgetting, operations
from northstar_agent_memory.core.ids import utc_now


def lifecycle(tmp,times):
    root,p,_ = project_at(tmp/"real")
    sid = "violet"
    old = "我决定潮位计使用标记 WAVE-321，方便器材盘点。"
    new = "我决定订书机使用标记 BIND-456，方便器材盘点。"
    ingest(root,p,[(sid,"器材",[(1,"user",old)]),
                   ("dock","器材",[(2,"user","我认为潮位计盘点时应先核对铭牌。")])])
    candidate, = call(root,p,"candidates")["relations"]
    before = call(root,p,"overview")
    item, = [r for r in active(before) if r["source_id"]==sid]
    assert not before["relations"]
    maintenance.decide_relation(root,scope=p,relation_id=candidate["id"],confirm=True)
    cutoff = utc_now()
    sleep(0.02)

    def check(profile, session="owner", as_of=None):
        opts = {"as_of":as_of} if as_of else {}
        visible = call(profile,p,"overview",session,**opts)
        chosen = [r for r in active(visible) if r["source_id"]==sid]
        pull = call(profile,p,"recall",session,query="器材盘点 WAVE-321 BIND-456",mode="pull",**opts)
        try:
            source = call(profile,p,"source",session,source_id=sid,**opts)
            original = any(old==m["text"] for m in source["messages"])
        except PermissionError:
            original = False
        return dict(map=[r["text"] for r in chosen],pull=[r["text"] for r in pull["items"] if r["source_id"]==sid],
                    original_access=original,confirmed_edges=len(visible["relations"]))
    def edit(op,v):
        return call(root,p,"correct",action=op,item_id=item["id"],text=new if op=="correct" else "",
                    expected_version=v)
    report = {"before":check(root)}
    timed(times,"actual_edit",edit,"correct",1)
    report["after"] = check(root)
    try:
        edit("correct",1)
    except ValueError:
        report["stale_edit_blocked"] = True
    report["history"] = check(root,as_of=cutoff)
    policy.select_sources(root,p,["dock"],reader="guest")
    report["guest"] = check(root,"guest")
    report["guest_history"] = check(root,"guest",cutoff)
    policy.set_control(root,p,"read",False,session="other")
    report["muted"] = call(root,p,"recall","other",query="器材盘点")
    snapshot = tmp/"snapshot"
    timed(times,"actual_backup",operations.backup,root,snapshot)
    edit("withdraw",2)
    report["withdraw"] = check(root)
    edit("undo",3)
    report["undo"] = check(root)
    timed(times,"actual_forget",forgetting.forget_source,root,p,sid)
    report["forgotten"] = check(root)
    report["forgotten_history"] = check(root,as_of=cutoff)
    timed(times,"actual_restore",operations.restore,snapshot,tmp/"restored")
    report["restore_pre_delete"] = check(tmp/"restored")
    report["restore_guest"] = check(tmp/"restored","guest")
    fresh = tmp/"after_delete"
    operations.backup(root,fresh)
    operations.restore(fresh,tmp/"cleared")
    report["restore_post_delete"] = check(tmp/"cleared")
    report["active_db_names"] = sorted(f.name for f in root.glob("*.db"))
    return report


def micro(tmp,times,count):
    # No journal-mode or caching asymmetry. Both consumer reads request the same columns.
    base = tmp / f"copies-{count}"
    base.mkdir()
    prefix = f"{count}_"
    with ExitStack() as stack:
        def connect(name):
            con = stack.enter_context(closing(sqlite3.connect(base/name)))
            assert con.execute("PRAGMA journal_mode=DELETE").fetchone()[0]=="delete"
            con.execute("PRAGMA synchronous=FULL")
            return con
        dbs = [connect(f"side{i}.db") for i in range(count)]
        for db in dbs:
            with db:
                db.execute("CREATE TABLE note(id INTEGER PRIMARY KEY, rev INTEGER, body TEXT)")
                db.executemany("INSERT INTO note VALUES (?,1,?)",
                               ((i,"样例"+str(i)+"：每个操作标识只结算一次。"*8) for i in range(1000)))
        def read(db,i):
            return db.execute("SELECT rev,body FROM note WHERE id=?",(i,)).fetchone()
        def update(dbs,op,i):
            for db in dbs:
                with db:
                    if op=="correct":
                        db.execute("UPDATE note SET rev=rev+1,body=? WHERE id=?",("新版"+str(i),i))
                    else:
                        db.execute("DELETE FROM note WHERE id=?",(i,))
        def pair(i):
            return read(dbs[0],i),read(dbs[-1],i)
        def vetted(i):
            a,b = pair(i)
            return b if a and b and a[0]==b[0] else None
        def batch():
            for i in range(100):
                a,b = pair(i)
                assert a==b
        for _ in range(15):
            timed(times,prefix+"100_pair_reads",batch)
        out = {"active_bytes":sum(f.stat().st_size for f in base.glob("side*.db")),
               "copies":count,"commits_per_change":count}
        for op,start in [("correct",0),("delete",100)]:
            for i in range(start,start+20):
                timed(times,prefix+op,update,dbs,op,i)
                a,b = pair(i)
                assert a==b and (a==(2,"新版"+str(i)) if op=="correct" else a is None)
        # Save an older, mutually consistent snapshot, not a rollback of the live data.
        snapshots = [connect(f"saved{i}.db") for i in range(count)]
        def copy(src,dest):
            for a,b in zip(src,dest):
                a.backup(b)
        timed(times,prefix+"snapshot",copy,dbs,snapshots)
        for op,i in [("correct",333),("delete",444)]:
            update(dbs[:1],op,i)
            a,b = pair(i)
            out[op+"_interrupted"] = {"stale":a!=b,"read_after_version_check":vetted(i) is not None}
            if count>1:
                timed(times,prefix+"repair_"+op,update,dbs[1:],op,i)
            assert pair(i)[0]==pair(i)[1]
        # A partial restore from an older backup, followed by consistent restore to separate DBs.
        target = [connect(f"recovered{i}.db") for i in range(count)]
        copy(dbs,target)
        copy(snapshots[:1],target[:1])
        out["mixed_restore_disagrees"] = read(target[0],444)!=read(target[-1],444)
        for _ in range(5):
            timed(times,prefix+"restore",copy,snapshots,target)
        out["full_old_restore_reintroduces_deleted"] = all(read(db,444) is not None for db in target)
        return out


def run(tmp,times):
    return {"product":lifecycle(tmp,times),"single":micro(tmp,times,1),"dual":micro(tmp,times,2)}
