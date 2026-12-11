from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Event, Thread

import pytest

from northstar_agent_memory.core.history import SQLiteHistoryStore
from northstar_agent_memory.maintenance import correct, decide_relation, maintain, purge_scope, purge_source, records, relations, resume_maintenance
from northstar_agent_memory.maintenance.store import database
from northstar_agent_memory.models.port import BudgetExceeded, ModelResult, Usage
from northstar_agent_memory.transcript import Message, Source


SCOPE = "project:fictional-lagoon"
OTHER = "project:fictional-cave"


def add(root, source_id, messages, scope=SCOPE, title="Survey", start=0):
    with SQLiteHistoryStore(root) as store:
        store.add_source(Source(source_id,title=title),scope=scope)
        for index,(speaker,origin,text) in enumerate(messages,start):
            store.append_message(Message(f"{source_id}:{index}",source_id,index,speaker,text,origin=origin,
                                         occurred_at=f"2025-09-01T08:{index:02d}:00Z"))


def read(root, **kwargs):
    return records(root,scopes=[SCOPE],**kwargs)


def test_scoped_incremental_processing_and_asof(tmp_path):
    add(tmp_path,"A",[("user","typed","My goal is to repair the sensor."),
                      ("assistant","assistant_output","Try a new battery.")])
    add(tmp_path,"B",[("user","typed","我的目标是换用无铅焊锡。")],OTHER)
    assert maintain(tmp_path,scopes=[SCOPE],limit=1)["pending"] == 1
    assert maintain(tmp_path,scopes=[SCOPE])["processed"] == 1
    assert maintain(tmp_path,scopes=[SCOPE])["processed"] == 0
    assert {r["attribution"] for r in read(tmp_path)} == {"user_stated","not_adopted"}
    assert records(tmp_path,scopes=[OTHER]) == []
    assert read(tmp_path,source_ids=[]) == []
    assert read(tmp_path,as_of="2025-09-02T00:00:00Z") == []
    assert len(read(tmp_path,as_of=(datetime.now(timezone.utc)+timedelta(seconds=2)).isoformat())) == 2
    assert maintain(tmp_path,scopes=[OTHER])["processed"] == 1
    assert records(tmp_path,scopes=[OTHER])[0]["kind"] == "goal"


def test_authorship_negatives_and_uncertainty(tmp_path):
    add(tmp_path,"A",[
        ("user","typed","According to Lee, we decided to paint the mesh."),
        ("user","pasted","I decided to publish the protocol."),
        ("user","typed","If we decide to drain the pond, someone might object."),
        ("user","typed","My plan is to inspect this on 2001-05-05."),
        ("assistant","assistant_output","I recommend a camera."),
        ("user","typed","What is a camera?"),
        ("northstar","northstar_injected","My goal is to deploy a camera."),
        ("user","model_reported","My goal is to deploy a camera."),
        ("tool","tool_output","I decided to deploy a camera."),
    ])
    maintain(tmp_path,scopes=[SCOPE])
    data = read(tmp_path)
    assert [(r["kind"],r["attribution"]) for r in data] == [
        ("quote","quoted_material"),("quote","quoted_material"),("hypothesis","user_stated"),
        ("plan","user_stated"),("assistant","not_adopted")]
    assert all(r["source_quote"] == r["text"] for r in data)


def test_goal_change_correction_and_undo(tmp_path):
    add(tmp_path,"A",[("user","typed","My goal is to repair the sensor."),
                      ("user","typed","My new goal is to map the wetland.")])
    maintain(tmp_path,scopes=[SCOPE])
    current, = read(tmp_path)
    assert current["text"] == "My new goal is to map the wetland."
    assert any(r["status"]=="superseded" and r["via_message_id"]=="A:1" for r in read(tmp_path,include_history=True))
    pid = current["id"]
    with pytest.raises(ValueError,match="scope"):
        correct(tmp_path,scope=OTHER,item_id=pid,action="retract")
    correct(tmp_path,scope=SCOPE,item_id=pid,action="replace",text="Map frog habitat.",expected_version=1)
    with pytest.raises(ValueError,match="version"):
        correct(tmp_path,scope=SCOPE,item_id=pid,action="retract",expected_version=1)
    assert read(tmp_path)[0]["text"] == "Map frog habitat."
    assert read(tmp_path)[0]["source_quote"] == current["source_quote"]
    correct(tmp_path,scope=SCOPE,item_id=pid,action="retract")
    assert read(tmp_path) == []
    assert maintain(tmp_path,scopes=[SCOPE])["processed"] == 0
    correct(tmp_path,scope=SCOPE,item_id=pid,action="undo")
    assert read(tmp_path)[0]["text"] == "Map frog habitat."


def test_adoption_requires_positive_evidence(tmp_path):
    add(tmp_path,"A",[("assistant","assistant_output","Choose cedar for the frame."),
                      ("user","typed","Interesting, can you expand?"),
                      ("assistant","assistant_output","Use a gasket around the opening."),
                      ("user","typed","I adopt your recommendation.")])
    maintain(tmp_path,scopes=[SCOPE])
    a,b = read(tmp_path)
    assert (a["attribution"],b["attribution"],b["via_message_id"]) == ("not_adopted","adopted_assistant","A:3")


def test_private_relations_and_cascade(tmp_path):
    add(tmp_path,"A",[("user","typed","I decided to compare two lake sites.")])
    add(tmp_path,"B",[("user","typed","My goal is to compare rainfall in both lakes.")])
    assert maintain(tmp_path,scopes=[SCOPE],source_ids=["B"])["processed"] == 1
    assert maintain(tmp_path,scopes=[SCOPE])["processed"] == 1
    assert not relations(tmp_path,scope=SCOPE)
    candidate, = relations(tmp_path,scope=SCOPE,candidates=True)
    with pytest.raises(ValueError,match="scope"):
        decide_relation(tmp_path,scope=OTHER,relation_id=candidate["id"],confirm=True)
    decide_relation(tmp_path,scope=SCOPE,relation_id=candidate["id"],confirm=True)
    assert len(relations(tmp_path,scope=SCOPE)) == 1
    assert purge_source(tmp_path,scope=SCOPE,source_id="B") == 1
    assert not relations(tmp_path,scope=SCOPE)
    assert purge_scope(tmp_path,scope=SCOPE) == 1
    assert not read(tmp_path)


@pytest.fixture
def dated_candidate(tmp_path,monkeypatch):
    from northstar_agent_memory.maintenance import store, worker
    def day(number):
        stamp = f"2090-01-{number:02}T12:00:00.000Z"
        monkeypatch.setattr(store,"utc_now",lambda:stamp)
        monkeypatch.setattr(worker,"utc_now",lambda:stamp)
    day(2)
    add(tmp_path,"A",[("user","typed","I decided to photograph the reeds.")])
    add(tmp_path,"B",[("user","typed","My goal is to survey the reeds.")])
    maintain(tmp_path,scopes=[SCOPE])
    candidate, = relations(tmp_path,scope=SCOPE,candidates=True)
    return day,candidate


def test_relation_history_tracks_decisions_retries_and_endpoint_changes(tmp_path,dated_candidate):
    day,candidate = dated_candidate
    rid = candidate["id"]
    def at(date,**opts):
        return relations(tmp_path,scope=SCOPE,as_of=f"2090-01-{date:02}",**opts)
    day(3)
    decide_relation(tmp_path,scope=SCOPE,relation_id=rid,confirm=True)
    day(4)
    decide_relation(tmp_path,scope=SCOPE,relation_id=rid,confirm=True)
    decide_relation(tmp_path,scope=SCOPE,relation_id=rid,confirm=False)
    day(5)
    decide_relation(tmp_path,scope=SCOPE,relation_id=rid,confirm=True)
    assert not at(1,candidates=True) and not at(2)
    assert at(2,candidates=True) == [candidate]
    assert at(3)[0]["recorded_at"]=="2090-01-03T12:00:00.000Z"
    assert not at(3,candidates=True) and not at(4) and not at(4,candidates=True)
    assert [r["id"] for r in at(5,source_ids=["A","B"])] == [rid]
    assert not at(5,source_ids=["A"]) and not at(5,source_ids=[])
    assert not relations(tmp_path,scope=OTHER,as_of="2090-01-05")
    with database(tmp_path) as conn:
        assert [r[0] for r in conn.execute("SELECT status FROM relation_state ORDER BY seq")] == [
            "candidate","confirmed","rejected","confirmed"]
    day(6)
    correct(tmp_path,scope=SCOPE,item_id=candidate["left_id"],action="retract")
    day(7)
    correct(tmp_path,scope=SCOPE,item_id=candidate["left_id"],action="undo")
    assert at(5) and not at(6) and at(7)
    purge_source(tmp_path,scope=SCOPE,source_id="B")
    assert not at(5)
    with database(tmp_path) as conn:
        assert conn.execute("SELECT count(*) FROM relation_state").fetchone()[0]==0


@pytest.mark.parametrize("snapshot",["candidate","confirmed","rejected"])
def test_migrate_only_the_last_dated_relationship_state(tmp_path,dated_candidate,snapshot):
    _,candidate = dated_candidate
    with database(tmp_path) as conn:
        # The v2 layout contains one mutable row per link, no old decisions.
        conn.execute("DROP TABLE relation_state")
        conn.execute("UPDATE relation SET status=?,recorded_at='2090-01-07T12:00:00.000Z'",(snapshot,))
        conn.execute("PRAGMA user_version=2")
    for pending in (True,False):
        assert not relations(tmp_path,scope=SCOPE,as_of="2090-01-06",candidates=pending)
        visible = relations(tmp_path,scope=SCOPE,as_of="2090-01-07",candidates=pending)
        expected = snapshot==("candidate" if pending else "confirmed")
        assert [r["id"] for r in visible]==([candidate["id"]] if expected else [])
    with database(tmp_path) as conn:
        assert [tuple(r) for r in conn.execute("SELECT status,recorded_at,origin FROM relation_state")]==[
            (snapshot,"2090-01-07T12:00:00.000Z","legacy_snapshot")]
        assert conn.execute("PRAGMA foreign_key_check").fetchall()==[]


def test_relation_projection_and_journal_roll_back_together(tmp_path,dated_candidate):
    import sqlite3
    day,candidate = dated_candidate
    with database(tmp_path) as conn:
        conn.execute("""CREATE TRIGGER interrupt BEFORE INSERT ON relation_state BEGIN
                        SELECT RAISE(ABORT,'synthetic interrupted decision'); END""")
    day(3)
    with pytest.raises(sqlite3.IntegrityError,match="interrupted decision"):
        decide_relation(tmp_path,scope=SCOPE,relation_id=candidate["id"],confirm=True)
    with database(tmp_path) as conn:
        assert conn.execute("SELECT status FROM relation").fetchone()[0]=="candidate"
        assert conn.execute("SELECT count(*) FROM relation_state").fetchone()[0]==1
        conn.execute("DROP TRIGGER interrupt")
    decide_relation(tmp_path,scope=SCOPE,relation_id=candidate["id"],confirm=True)
    assert relations(tmp_path,scope=SCOPE,as_of="2090-01-03")[0]["id"]==candidate["id"]


def test_future_source_change_does_not_withdraw_an_earlier_link(tmp_path,dated_candidate):
    day,candidate = dated_candidate
    day(3)
    decide_relation(tmp_path,scope=SCOPE,relation_id=candidate["id"],confirm=True)
    with SQLiteHistoryStore(tmp_path) as history:
        history.add_source(Source("C",title="Fresh plan"),scope=SCOPE)
        history.append_message(Message("C:0","C",0,"user","My new goal is to sample the delta.",
                                       origin="typed",occurred_at="2090-01-07T12:00:00Z"))
    day(4)
    maintain(tmp_path,scopes=[SCOPE])
    assert relations(tmp_path,scope=SCOPE,as_of="2090-01-06",source_ids=["A","B"])[0]["id"]==candidate["id"]
    assert not relations(tmp_path,scope=SCOPE,as_of="2090-01-07",source_ids=["A","B"])
    assert not relations(tmp_path,scope=SCOPE,as_of="2090-01-07")


class SyntheticPort:
    def __init__(self, passages):
        self.passages = passages
        self.calls = 0

    def complete(self, request):
        self.calls += 1
        if self.passages is None:
            raise BudgetExceeded("synthetic cap")
        return ModelResult("",{"passages":self.passages},Usage(20,8),0.0,0.01,
                           "openai","synthetic","synthetic","stop")


def test_model_constraints_and_budget_resume(tmp_path):
    add(tmp_path,"A",[("user","typed","The recorder rattles under the canopy.")])
    refusal = maintain(tmp_path,scopes=[SCOPE],port=SyntheticPort(None))
    assert (refusal["status"],refusal["pending"]) == ("paused",1)
    port = SyntheticPort([{"kind":"result","quote":"It is proven.","topic":"Sound"},
                          {"kind":"result","quote":"The recorder rattles under the canopy.","topic":"Sound / Wind"}])
    assert maintain(tmp_path,scopes=[SCOPE],port=port)["status"] == "paused"
    assert port.calls == 0
    resume_maintenance(tmp_path,scope=SCOPE)
    stats = maintain(tmp_path,scopes=[SCOPE],port=port)
    only, = read(tmp_path)
    assert (stats["calls"],stats["input_tokens"],stats["pending"]) == (1,20,0)
    assert only["attribution"] == "system_inference"
    assert only["topic"] == "Sound / Wind"
    assert only["text"] == "The recorder rattles under the canopy."


def test_expired_lease_and_concurrent_claims(tmp_path):
    add(tmp_path,"A",[("user","typed","My goal is to inspect marsh life.")])
    started, release = Event(),Event()

    class BlockingPort(SyntheticPort):
        def complete(self,request):
            started.set()
            assert release.wait(10)
            return super().complete(request)

    port = BlockingPort([])
    result = []
    thread = Thread(target=lambda: result.append(maintain(tmp_path,scopes=[SCOPE],port=port)))
    thread.start()
    try:
        assert started.wait(10)
        assert maintain(tmp_path,scopes=[SCOPE],port=port)["processed"] == 0
        with database(tmp_path) as conn:
            conn.execute("UPDATE unit SET expires=0")
        assert maintain(tmp_path,scopes=[SCOPE])["processed"] == 1
    finally:
        release.set()
        thread.join(10)
    assert len(read(tmp_path)) == 1
    assert result[0]["items"] == 0


def test_late_arrival_keeps_replaced_decision_historical(tmp_path):
    add(tmp_path,"B",[("user","typed","We decided to use larch instead of cedar for decking.")],start=2)
    maintain(tmp_path,scopes=[SCOPE])
    add(tmp_path,"A",[("user","typed","We decided to use cedar for decking.")])
    maintain(tmp_path,scopes=[SCOPE])
    current, = read(tmp_path)
    assert "larch" in current["text"]
    assert any(r["status"]=="superseded" and r["via_message_id"]=="B:2" for r in read(tmp_path,include_history=True))
    assert read(tmp_path,source_ids=["A"]) == []
    purge_source(tmp_path,scope=SCOPE,source_id="B")
    # The lower-authority old interpretation is withdrawn with its dependency.
    assert read(tmp_path,source_ids=["A"],include_history=True) == []


def test_reconciled_original_and_no_echo(tmp_path):
    with SQLiteHistoryStore(tmp_path) as store:
        store.add_source(Source("A"),scope=SCOPE)
        store.append_message(Message("A:0","A",0,"user","My goal is to weigh driftwood.",origin="typed"),fidelity="reconciled")
        store.append_message(Message("A:1","A",1,"user","We decided to drain the bay.",origin="model_reported"),fidelity="model_reported")
    assert maintain(tmp_path,scopes=[SCOPE])["processed"] == 1
    assert read(tmp_path)[0]["message_id"] == "A:0"


def test_source_filter_cannot_see_later_dependency_or_rewrite_earlier_view(tmp_path):
    add(tmp_path,"A",[("user","typed","My goal is to map the shoreline.")])
    maintain(tmp_path,scopes=[SCOPE])
    early, = read(tmp_path)
    add(tmp_path,"B",[("user","typed","My new goal is to map the reed bed.")],start=7)
    maintain(tmp_path,scopes=[SCOPE])
    with database(tmp_path) as conn:
        # Synthetic journal timestamps give the query a precise, repeatable historical cutoff.
        conn.execute("UPDATE revision SET recorded_at='2099-01-01T00:00:00Z' WHERE version>1")
    assert read(tmp_path,source_ids=["A"],include_history=True) == []
    historical, = read(tmp_path,source_ids=["A"],as_of="2090-01-01T00:00:00Z")
    assert historical["id"] == early["id"] and historical["via_message_id"] is None
    assert read(tmp_path,source_ids=["B"])[0]["message_id"]=="B:7"


def test_replacement_in_second_clause_and_informal_open_question(tmp_path):
    add(tmp_path,"A",[("user","typed","We decided on the moss-trap design R-81.")])
    add(tmp_path,"B",[("user","typed","An update after the trial: the team chose R-91. It replaces R-81."),
                      ("user","typed","还没定的是，谁来检查南岸样品？批号 LA-52。")],start=4)
    maintain(tmp_path,scopes=[SCOPE])
    current = read(tmp_path)
    assert not any(r["message_id"]=="A:0" for r in current)
    assert any("R-91" in r["text"] and r["kind"]=="decision" for r in current)
    assert any("LA-52" in r["text"] and r["kind"]=="question" for r in current)


def test_goal_about_a_constraint_keeps_the_users_stated_intent(tmp_path):
    add(tmp_path,"A",[("user","typed","My objective is to help residents who cannot drive receive groceries.")])
    maintain(tmp_path,scopes=[SCOPE])
    assert read(tmp_path)[0]["kind"] == "goal"


def test_model_size_boundary_and_long_source_fallback_are_observable(tmp_path):
    marker = "My goal is to inspect the tail of the sediment core."
    long_text = "x"*12001+"\n"+marker
    add(tmp_path,"long",[("user","typed",long_text)])
    add(tmp_path,"at-limit",[("user","typed","y"*12000)])
    port = SyntheticPort([])
    stats = maintain(tmp_path,scopes=[SCOPE],port=port)
    assert stats["processed"]==2 and stats["calls"]==1 and port.calls==1 and stats["pending"]==0
    item, = read(tmp_path)
    assert item["source_quote"]==marker and item["start"]==12002
    with SQLiteHistoryStore(tmp_path) as history:
        assert history.get_source("long").messages[0].text==long_text
    with database(tmp_path) as conn:
        long_unit = conn.execute("SELECT state,model,input_tokens,output_tokens FROM unit WHERE source_id='long'").fetchone()
    assert tuple(long_unit)==("done",None,0,0)


@pytest.mark.parametrize("change",["pause","select","model"])
def test_control_changed_during_model_call_fences_commit_and_next_send(tmp_path,monkeypatch,change):
    from northstar_agent_memory import focus,policy,product

    root = tmp_path/"data"
    project = policy.register(root,tmp_path)
    add(root,"A",[("user","typed","Our goal is to check the inlet seal.")],scope=project)
    add(root,"B",[("user","typed","We decided to weigh the seedlings.")],scope=project)
    with policy.settings(root) as conn:
        conn.execute("INSERT INTO preferences VALUES(?,'model','openai')",(project,))
    class ControlledPlan(SyntheticPort):
        def complete(self,request):
            if change=="pause":
                policy.set_control(root,project,"update",False)
            elif change=="select":
                policy.select_sources(root,project,["B"])
            else:
                with policy.settings(root) as conn:
                    conn.execute("UPDATE preferences SET value='local' WHERE project=? AND key='model'",(project,))
            return super().complete(request)
    plan = ControlledPlan([])
    monkeypatch.setattr(focus,"PlanPort",lambda *args:plan)
    result = product.after_capture(root,project)
    assert result["status"]=="configuration_changed" and result["processed"]==0
    assert result["calls"]==plan.calls==1 and result["pending"]==2
    assert records(root,scopes=[project])==[]
    with policy.settings(root) as conn:
        conn.execute("UPDATE preferences SET value='local' WHERE project=? AND key='model'",(project,))
    policy.set_control(root,project,"update",True)
    selected = policy.allowed_sources(root,project)
    assert product.after_capture(root,project)["processed"]==(len(selected) if selected is not None else 2)


def test_goal_and_supporting_plan_retired_with_qualified_history(tmp_path):
    add(tmp_path,"A",[("user","typed","My goal is to survey the Cedar creek."),
                      ("user","typed","My plan is a rotating gauge schedule."),
                      ("user","typed","A second station is an idea to explore, not a commitment or a current goal.")])
    add(tmp_path,"B",[("user","typed","The bridge closed, so I am retiring the Cedar creek goal and ending the rotating gauge schedule.")],start=5)
    maintain(tmp_path,scopes=[SCOPE])
    assert not any(r["kind"] in {"goal","plan"} for r in read(tmp_path))
    changed = [r for r in read(tmp_path,include_history=True) if r["status"]=="retired"]
    assert {r["message_id"] for r in changed} == {"A:0","A:1"}
    assert all(r["via_message_id"]=="B:5" and r["version"]==2 for r in changed)
    assert any(r["kind"]=="retirement" for r in read(tmp_path))


def test_retirement_respects_ambiguous_old_goals_pauses_and_other_projects(tmp_path):
    add(tmp_path,"A",[("user","typed","我的目标是修复东岸水闸。"),("user","typed","我的目标是清理东岸湿地。")])
    add(tmp_path,"B",[("user","typed","暂时暂停维修。"),("user","typed","我结束东岸目标。"),
                      ("user","pasted","我取消修复东岸水闸的目标。")],start=3)
    add(tmp_path,"C",[("user","typed","我结束修复东岸水闸的目标。")],scope=OTHER,start=7)
    maintain(tmp_path,scopes=[SCOPE,OTHER])
    assert len([r for r in read(tmp_path) if r["kind"]=="goal"])==2
    add(tmp_path,"D",[("user","typed","我决定终止修复东岸水闸目标。")],start=9)
    maintain(tmp_path,scopes=[SCOPE])
    goal, = [r for r in read(tmp_path) if r["kind"]=="goal"]
    assert "湿地" in goal["text"]


def test_pause_is_reversible_only_after_explicit_resumption(tmp_path):
    add(tmp_path,"A",[("user","typed","Our goal is to survey the tide pool.")])
    add(tmp_path,"B",[("user","typed","I am pausing the tide pool goal until 2001-04-12.")],start=2)
    maintain(tmp_path,scopes=[SCOPE])
    assert not any(r["kind"]=="goal" for r in read(tmp_path))
    assert any(r["status"]=="paused" and r["via_message_id"]=="B:2" for r in read(tmp_path,include_history=True))
    add(tmp_path,"C",[("user","typed","I am resuming the tide pool goal.")],start=4)
    maintain(tmp_path,scopes=[SCOPE])
    goal, = [r for r in read(tmp_path) if r["kind"]=="goal"]
    assert goal["action"]=="resume" and goal["via_message_id"]=="C:4"


def test_bilingual_local_context_pending_issue_and_coherent_replacement(tmp_path):
    add(tmp_path,"A",[
        ("user","typed","我决定把鹭鸟观察点设在北岸，代号 BR-11。North bank is the matching English map label."),
        ("user","typed","未解决的问题：新天线由谁保管？索引号 AZ-55。"),
    ])
    add(tmp_path,"B",[
        ("user","typed","Correction: the survey now uses BR-22 instead of BR-11 because of flood damage."),
        ("user","typed","我认为保留两种季节性的测量方法有意义。"),
    ],start=3,title="Different session title")
    maintain(tmp_path,scopes=[SCOPE])
    current = read(tmp_path)
    assert any("AZ-55" in r["text"] and r["kind"]=="question" for r in current)
    assert any(r["kind"]=="decision" and "BR-22" in r["text"] for r in current)
    assert not any(r["message_id"]=="A:0" for r in current)
    assert any("North bank" in r["source_quote"] and r["status"]=="superseded" for r in read(tmp_path,include_history=True))
