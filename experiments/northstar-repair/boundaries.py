"""Offline Windows fault injection. Temporary encrypted profiles, no real inputs or provider."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from measure import *
from northstar_agent_memory import operations
from northstar_agent_memory.forgetting import forget_source
from northstar_agent_memory.models.port import NoCredentials


def checks(tmp):
    out={}
    def mark(key,value):
        assert value,key
        out[key]=True
    root,p,_=setup(tmp/"practice",[conversation(goals()["m2"])])
    def view():
        return sessions.review(root,p,"r","main")["suggestion"]
    def respond(ticket,where=root):
        return sessions.respond(where,p,"r","main",ticket["id"],"好")["status"]
    with patch.object(CodexExec,"complete",recorded):
        offer=view()
        mark("no_unsealed_exercise_in_ticket_or_db","exercise" not in offer)
        with policy.settings(root) as db:
            mark("settings_contain_digests_only",all(len(s)==64 for s in db.execute(
                "SELECT offer,digest FROM direction_offer").fetchone()))
        mark("permission_epoch",vault.verify(root))
        backup=tmp/"with-offer"
        operations.backup(root,backup)
        mark("encrypted_backup",operations.verify(backup)["format"]==2)
        exact=tmp/"matched"/"data"
        mark("matching_authority",not operations.restore(backup,exact,current=root)["quarantined"])
        mark("approval_never_restored",respond(offer,exact)=="stopped")
        mark("offer_bound_to_reader",sessions.respond(root,p,"else","main",offer["id"],"好")["status"]=="stopped")
        policy.select_sources(root,p,[],reader="r")
        policy.select_sources(root,p,None,reader="r")
        mark("deny_regrant_consumes_offer",respond(offer)=="stopped")
        offer=view()
        with policy.settings(root) as db:
            db.execute("UPDATE direction_offer SET created=0")
        mark("expired",respond(offer)=="stopped")
        offer=view()
        reasoning.configure(root,p,"off")
        mark("opt_out",respond(offer)=="stopped" and view() is None)
        stale=tmp/"stale"/"data"
        mark("opted_out_backup_quarantined",operations.restore(backup,stale,current=root)["quarantined"]
             and not reasoning.allowed(stale,p) and not policy.enabled(stale,p,"read","r"))
        reasoning.configure(root,p,"openai")
        offer=view()
        forget_source(root,p,"main")
        mark("forget_cancels",respond(offer)=="stopped" and not comparison.evidence_pool(root,p,{},"r"))
    root,p,_=setup(tmp/"knowledge",group())
    query=SPEC["pairs"][2][6]
    def compare():
        return lab.call(root,p,"compare",query=query)
    with patch.object(CodexExec,"complete",recorded):
        before=lab.call(root,p,"relations")
        result=compare()
        mark("real_sources",result["status"]=="compared" and all(
            lab.call(root,p,"source",source_id=row["source_id"])["messages"][0]["text"]==row["text"]
            for row in result["items"]))
        mark("no_promotion",lab.call(root,p,"relations")==before)
    with patch.object(CodexExec,"complete",side_effect=NoCredentials("synthetic offline")):
        mark("offline",compare()["status"]=="source_only")
    row=result["items"][0]
    sid=row["source_id"]
    def card():
        return [v for v in comparison.evidence_pool(root,p,{},"owner") if v["source_id"]==sid]
    def modify(action,v,**kwargs):
        lab.call(root,p,"correct",action=action,item_id=row["id"],expected_version=v,**kwargs)
    def change_during_request(port,req):
        res=recorded(port,req)
        modify("replace",1,text="当时的估算资料已无法独立核实。")
        return res
    with patch.object(CodexExec,"complete",change_during_request):
        try:
            compare()
        except PermissionError:
            out["edited_in_flight"]=True
        else:
            raise AssertionError("stale delivery")
    mark("effective_version_only",len(card())==1 and card()[0]["version"]==2 and card()[0]["text"]!=row["text"])
    mark("prior_only_by_opening_original",lab.call(root,p,"source",source_id=sid)["messages"][0]["text"]==row["text"])
    modify("retract",2)
    mark("no_archive_reappearance",not card())
    modify("undo",3)
    mark("undo_recovers_only_previous_revision",card()[0]["version"]==4 and card()[0]["text"]!=row["text"])
    forget_source(root,p,sid)
    mark("no_forgotten_clue",not card())
    return out


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path)
    options=parser.parse_args()
    if sys.platform!="win32" or not __debug__:
        parser.error("requires Windows and assertions")
    with tempfile.TemporaryDirectory(prefix="ns-bounds-") as folder:
        result=checks(Path(folder))
    if options.out:
        dump(options.out,result)
    else:
        assert result==read(HERE/"boundaries.json")
    print(result)
