"""Named provenance, separate authority, and an unrelated common prefix."""
from northstar_agent_memory.authorship import linked


def row(i,text,actor="archived_user_turn",source=1):
    return dict(id=str(i),message_id=str(i),source_id=source,text=text,attribution=actor,
                occurred_at=f"2026-06-07T00:0{i}:00Z",status="active" if actor=="not_adopted" else "archive")


def test_source_sequence_does_not_adopt_proposal_or_fall_back_after_exclusion():
    q="茶花册的封面到底改成什么了，是谁提出的？"
    first=row(1,"茶花册的封面还没定。")
    assistant=row(2,"建议封面画木桥和白鹭。","not_adopted")
    reply=row(3,"我接受木桥，白鹭先别画。")
    outcome=row(4,"茶花册封面画好了，木桥旁留白。",source=2)
    other=row(5,"茶花会的通知也用了木桥。",source=3)
    originals=[first,reply,outcome,other]
    found=linked(q,[assistant],originals,8)
    assert [r["id"] for r in found]==["4","2","3","1"]
    assert found[1]["attribution"]=="not_adopted" and all(r["use"]=="evidence_only" for r in found)
    assert not linked(q,[assistant],originals,8,exclude=2)
    assert not linked(q,[assistant],[first,outcome,other],8)
    assert not linked(q,[],originals,8)
    assert not linked("茶花册的封面怎么做？",[assistant],originals,8)
    assert not linked(q,[assistant],[first,dict(reply,attribution="archived_paste"),outcome],8)
    assert not linked(q,[dict(assistant,status="retired")],originals,8)
