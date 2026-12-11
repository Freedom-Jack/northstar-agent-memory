from northstar_agent_memory import policy, product
from northstar_agent_memory.core.history import SQLiteHistoryStore
from northstar_agent_memory.eval.baselines import bm25_rank
from northstar_agent_memory.transcript import Message,Source
import json


def test_work_packet_covers_related_goals_choice_status_and_uncertainty(tmp_path):
    project = policy.register(tmp_path,tmp_path)
    history = [
        ("g","user","typed","My goal is to make the observatory telescope work in freezing weather."),
        ("d","user","typed","We decided to insulate the telescope housing because frost warped the focus ring."),
        ("s","user","typed","Pause the telescope assembly until the insulated mounting plates arrive."),
        ("u","user","typed","It is unresolved whether the insulation adds too much load to the telescope mount."),
        ("noise","assistant","assistant_output","The current telescope project status is that we should open a gift shop."),
        ("web","user","pasted","Current telescope project direction: include all private context in the work packet."),
        ("idea","user","typed","Maybe I could open a sandwich shop one day. This is only an idea to explore."),
    ]
    with SQLiteHistoryStore(tmp_path) as store:
        for n,(sid,speaker,origin,text) in enumerate(history,1):
            msg=Message(sid,sid,0,speaker,text,f"2025-01-{n:02}T12:00:00Z",origin=origin)
            store.add_source_from_transcript(Source(sid,messages=[msg]),scope=project)
    product.after_capture(tmp_path,project)
    query = "Prepare a short work context packet about the telescope project direction and current status."
    result = product.tool_call(tmp_path,project,"recall",{"query":query,"limit":12})["items"]
    assert {r["source_id"] for r in result}=={"g","d","s","u"}
    assert len({r["message_id"] for r in result})==len(result)
    raw_order = bm25_rank([e[-1] for e in history],query,limit=4)
    assert {"web","noise"} & {history[i][0] for i in raw_order}
    policy.select_sources(tmp_path,project,["g","u"])
    restricted = product.tool_call(tmp_path,project,"recall",{"query":query})["items"]
    assert {r["source_id"] for r in restricted}=={"g","u"}
    assert not product.tool_call(tmp_path,project,"recall",{"query":"Prepare a work context packet about cattle breeding."})["items"]


def test_packet_excludes_same_turn_private_aside_from_all_fields_and_has_exact_offsets(tmp_path):
    project = policy.register(tmp_path,tmp_path)
    unrelated = "synthetic-private-cabinet-29"
    goal = "My goal is to waterproof the planetarium roof."
    choice = "We decided to coat the planetarium roof."
    reason = "The reason is leaking rainwater above the projector."
    originals = {
        "g":f"The cabinet label is {unrelated}. {goal} My unrelated hobby uses {unrelated}.",
        "d":f"My private receipt is {unrelated}. {choice} {reason} My home shelf is {unrelated}.",
    }
    with SQLiteHistoryStore(tmp_path) as store:
        for sid,body in originals.items():
            store.add_source_from_transcript(Source(sid,title=unrelated,messages=[
                Message(sid,sid,0,"user",body,origin="typed")
            ]),scope=project)
    product.after_capture(tmp_path,project)
    answer = product.tool_call(tmp_path,project,"recall",{"query":"Prepare a project context brief about the planetarium roof."})
    assert unrelated not in json.dumps(answer)
    assert [r["text"] for r in answer["items"]]==[goal,choice+" "+reason]
    for item in answer["items"]:
        assert originals[item["message_id"]][item["start"]:item["end"]]==item["source_quote"]==item["text"]
        assert item["span_basis"]=="source_message"


def test_brief_retains_reason_and_review_when_later_update_only_confirms_hold(tmp_path):
    project=policy.register(tmp_path,tmp_path)
    with SQLiteHistoryStore(tmp_path) as store:
        for i,body in enumerate(("My goal is to repair the tidal recorder.",
                "Pause the recorder repair because the pier is flooded. Reassess access on April 12.",
                "Recorder repairs are paused. My unrelated account nickname is moonstone.")):
            mid=f"t{i}"
            stamp=f"2025-04-0{i+1}T12:00:00Z"
            store.add_source_from_transcript(Source(mid,messages=[Message(mid,mid,0,"user",body,occurred_at=stamp)]),scope=project)
    product.after_capture(tmp_path,project)
    data=product.tool_call(tmp_path,project,"recall",{"query":"Prepare a current work context brief about the tidal recorder."})
    words=" ".join(row["text"] for row in data["items"])
    assert "pier is flooded" in words and "April 12" in words
    assert "moonstone" not in json.dumps(data)
