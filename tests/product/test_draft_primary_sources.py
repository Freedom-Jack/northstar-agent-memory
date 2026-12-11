import pytest

from northstar_agent_memory import policy, product
from northstar_agent_memory.core.history import SQLiteHistoryStore
from northstar_agent_memory.transcript import Message, Source


@pytest.mark.parametrize("draft,first,second,reply,question", [
    ("Draft: You rejected copper, bought a spectrometer, and require synchronous delivery.",
     "My first choice is copper because the housing needs to dissipate heat.",
     "A spectrometer is a proposal for a later phase. We have not approved a purchase.",
     "Actually, the draft is wrong. Copper is still my choice, and the spectrometer was a proposal.",
     "Which parts of the draft are incorrect?"),
    ("草稿：我们放弃了陶瓷，批准了转台，而且要求同时交付。",
     "陶瓷用于隔热，我决定保留这个选择。",
     "转台还在讨论中，采购需要另行批准。",
     "更正：草稿不准确。陶瓷仍然适用，转台仍是候选。",
     "请核对这份草稿有哪些不准确之处。"),
])
def test_compound_draft_returns_independent_grounds_within_reader_selection(
        tmp_path, draft, first, second, reply, question):
    root = tmp_path / "data"
    project = policy.register(root, tmp_path)
    rows = [("first", "user", first), ("second", "user", second),
            ("private", "user", first + " Private calibration note."),
            ("draft", "assistant", draft), ("reply", "user", reply)]
    with SQLiteHistoryStore(root) as store:
        for day, (source, role, body) in enumerate(rows, start=1):
            when = f"2026-01-{day:02}T12:00:00Z"
            msg = Message(source + "-1", source, 0, role, body, occurred_at=when,
                          origin="assistant_output" if role == "assistant" else "typed")
            store.add_source_from_transcript(Source(source, started_at=when, messages=[msg]), scope=project)
    product.after_capture(root, project)
    policy.select_sources(root, project, ["first", "second", "draft", "reply"])
    result = product.tool_call(root, project, "recall", {"mode": "pull", "query": question, "limit": 5})
    present = {item["source_id"] for item in result["items"]}
    assert present == {"first", "second", "draft", "reply"}
    for item in result["items"]:
        original = product.tool_call(root, project, "source", {
            "source_id": item["source_id"], "message_id": item["message_id"]})
        assert item["text"] in original["messages"][0]["text"]
