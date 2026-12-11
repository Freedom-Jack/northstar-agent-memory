from dataclasses import replace

from northstar_agent_memory.eval import report, runner
from northstar_agent_memory.eval.delivery import observed, retrieve
from northstar_agent_memory.eval.types import QAItem
from northstar_agent_memory.models.stub import StubModel
from northstar_agent_memory.transcript import Message, Source


def test_replay_prefix_discards_gold_and_future_turns():
    when = "2026-03-01T09:20:00+01:00"
    msg = Message("x", "s", 0, "user", "We chose dry paper.", when, meta={"has_answer": True})
    source = Source("s", started_at=when, meta={"lme_session_id": "answer-secret"},
                    messages=[msg, replace(msg,id="y",occurred_at="2026-03-01T09:00:00Z")])
    [clean] = observed([source], "2026-03-01T08:30:00Z")
    assert clean.meta == {} and [(m.id,m.meta) for m in clean.messages] == [("x",{})]
    assert source.messages[1].id == "y" and source.meta


def test_benchmark_arm_uses_product_and_host_scope_for_real():
    when = "2026-03-01T00:00:00Z"
    turn = Message("m1","s1",0,"user","I decided to use pine frames for the poster.",when)
    distractor = replace(turn, source_id="s2",id="m2",text="I decided to use violet frames for the poster.")
    sources = [Source("s2",project="other",started_at=when,messages=[distractor]),
               Source("s1",project="here",started_at=when,messages=[turn])]
    packet = retrieve(sources, "here", "Which frames did we choose for the poster?", mode="pull", read=True,budget=512)
    assert "pine" in packet.text and "violet" not in packet.text and packet.message_ids == ["m1"]
    assert sum(r["processed"] for r in packet.stats["maintenance"]) == 2
    q = QAItem("hidden","synthetic","Which poster frames did we choose?","SCORER_TOKEN","answer-secret",sources,
               evidence_message_ids=["NON_OBSERVABLE"],question_date=when)
    def check(request):
        text = request.messages[-1]["content"]
        assert "pine" in text and "SCORER_TOKEN" not in text and "NON_OBSERVABLE" not in text
        return {"answer":"pine","cited":["m1"]}
    result = runner.make_baseline("northstar", StubModel(check), "stub", 512).answer(q)
    assert result.cited_message_ids == ["m1"] and result.meta["context_message_ids"] == ["m1"]
    assert not retrieve(sources, "here", q.question, mode="pull", read=False,budget=512).text


def test_gap_uses_strongest_complete_baseline_and_handles_ceiling():
    ids = [str(i) for i in range(30)]
    scores = {s:{k:int(i < n) for i,k in enumerate(ids)}
              for s,n in (("none",0),("B1",10),("B2",21),("B4",17),("B3",30),("northstar",29))}
    gate = report.gap_closure(scores,ids,73,0.5)
    assert gate["baseline"] == "B2" and gate["decision"] == "pass"
    scores["B2"] = dict(scores["B3"])
    assert report.gap_closure(scores,ids,73,0.5)["decision"] == "fail"
    scores["northstar"] = dict(scores["B3"])
    assert report.gap_closure(scores,ids,73,0.5)["decision"] == "pass"
    del scores["B4"]["0"]
    assert report.gap_closure(scores,ids,73,0.5)["decision"] == "not-assessed"


def test_explicit_pull_raw_and_maintained_candidates_share_controls(tmp_path):
    from northstar_agent_memory import policy, product
    from northstar_agent_memory.core.history import SQLiteHistoryStore
    root = tmp_path / "profile" / "data"
    folder = tmp_path / "registered"
    folder.mkdir()
    project = product.register(root, folder)
    at = "2026-01-02T12:00:00Z"
    sources = [
        ("visible", "user", "The spare cabinet latch bears LAT-902."),
        ("hidden", "user", "Another spare cabinet latch bears LAT-231."),
        ("advice", "assistant", "You could order the spare cabinet latch LAT-603."),
        ("chosen", "user", "I decided to order cabinet latch LAT-381."),
    ]
    with SQLiteHistoryStore(root) as store:
        for sid,role,text in sources:
            origin = "typed" if role == "user" else "assistant_output"
            msg = Message(sid+":0", sid, 0, role, text, at, origin)
            store.add_source_from_transcript(Source(sid, started_at=at,messages=[msg]), scope=project)
    product.after_capture(root,project)
    def recall(text, **options):
        req = {"query":text, "mode":"pull", **options}
        return product.tool_call(root,project,"recall",req,session="audit")["items"]
    policy.select_sources(root,project,["visible","advice","chosen"])
    reply = recall("Look up the original wording about the cabinet latch.")
    assert {r["source_id"] for r in reply} == {"visible","chosen"}
    asked = recall("What did the assistant suggest about the cabinet latch?",include_assistant=True)
    assert {r["source_id"] for r in asked} <= {"visible","advice","chosen"}
    assert any(r["source_id"] == "advice" and r["attribution"] == "not_adopted" for r in asked)
    chosen = next(r for r in reply if r["source_id"] == "chosen")
    product.tool_call(root,project,"correct",{"item_id":chosen["id"],"action":"retract",
                      "reason":"The order is withdrawn","expected_version":chosen["version"]},session="audit")
    assert all("LAT-381" not in r["text"] for r in recall("Find original wording about LAT-381 and cabinet latch."))
    product.set_control(root,project,"read",False,session="audit")
    assert recall("What did the assistant suggest about the cabinet latch?",include_assistant=True) == []


def test_source_selection_after_cross_source_supersession_does_not_revive_old_decision(tmp_path):
    from northstar_agent_memory import policy, product, maintenance
    from northstar_agent_memory.core.history import SQLiteHistoryStore
    root = tmp_path / "profile" / "data"
    project = product.register(root,tmp_path)
    with SQLiteHistoryStore(root) as store:
        for ordinal,(sid,statement) in enumerate([("early","We decided to use cedar for decking."),
                ("update","We decided to use larch instead of cedar for decking.")],1):
            at = f"2026-03-0{ordinal}T09:00:00Z"
            m = Message(sid+":1",sid,0,"user",statement,at)
            store.add_source_from_transcript(Source(sid,started_at=at,title="Deck surface",messages=[m]),scope=project)
    product.after_capture(root,project)
    versions = maintenance.records(root,scopes=[project],include_history=True)
    assert any(r["source_id"]=="early" and r["status"]=="superseded" for r in versions)
    policy.select_sources(root,project,["early"])
    result = product.tool_call(root,project,"recall",{"query":"What did we decide to use for decking?","mode":"pull"})
    assert result["items"] == []
