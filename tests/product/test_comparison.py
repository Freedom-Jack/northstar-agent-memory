"""Opt-in local reader. No fixture here comes from personal archives."""
import pytest

from northstar_agent_memory import comparison, policy, product
from northstar_agent_memory.connectors.server import Server
from northstar_agent_memory.core.history import SQLiteHistoryStore
from northstar_agent_memory.core.ids import utc_now
from northstar_agent_memory.forgetting import forget_source
from northstar_agent_memory.transcript import Source, Message


FIRST = "我决定产品发布时在 LOT-0123456789 先用小流量验证，因为这样能尽早发现故障。"
SECOND = "我决定做发布说明时在 LOT-2345671234 先交代全局，因为这样大家容易理解变更。"
ASK = "安排产品发布时，先说明全局还是先动手验证？"


def insert(root, scope, *texts):
    with SQLiteHistoryStore(root) as store:
        for n, body in enumerate(texts, 1):
            when = f"2026-01-{n:02}T10:00:00Z"
            source = f"sample{n}"
            turns = [(body, "user", "typed")] if isinstance(body, str) else body
            items = [Message(source + str(i), source, i, role, text, when, origin=origin)
                     for i, (text, role, origin) in enumerate(turns)]
            store.add_source_from_transcript(Source(source, started_at=when, messages=items), scope=scope)
    assert product.after_capture(root, scope)["calls"] == 0


@pytest.fixture()
def project(tmp_path, monkeypatch):
    monkeypatch.setenv("NORTHSTAR_COMPARE", "1")
    root = tmp_path / "data"
    return root, policy.register(root, tmp_path)


def read(project, *, session="visitor", **args):
    return product.tool_call(*project, "compare", args or {"query": ASK}, session=session)


def test_query_anchor_history_and_versioned_provenance(project):
    insert(*project, "另有备注。\n" + FIRST, SECOND)
    packet = read(project)
    assert packet["comparison"]["status"] == "hypothesis"
    assert "先用小流量验证" in packet["comparison"]["detail"]
    assert "先交代全局" in packet["comparison"]["detail"]
    assert not product.tool_call(*project, "relations", {})["relations"]
    a, b = packet["items"]
    assert a["text"] == FIRST and b["text"] == SECOND
    for row in (a, b):
        assert row["basis"] == "message"
        msg, = product.tool_call(*project, "source", {"source_id": row["source_id"], "message_id": row["message_id"]})["messages"]
        assert msg["text"][row["start"]:row["end"]] == row["text"]
        assert read(project, item_id=row["id"], expected_version=1) == packet
    assert a["start"] > 0

    cutoff = utc_now()
    updated = FIRST.replace("LOT-0123456789", "NEW-347")
    product.tool_call(*project, "correct", {"item_id":a["id"], "action":"replace", "text":updated, "expected_version":1})
    new = read(project)
    assert "LOT-0123456789" not in str(new)
    edited = new["items"][0]
    assert (edited["start"], edited["end"], edited["text"]) == (0, len(updated), updated)
    assert (edited["basis"], edited["attribution"], edited["version"]) == ("revision", "user_corrected", 2)
    with pytest.raises(ValueError):
        read(project, item_id=a["id"], expected_version=1)
    product.tool_call(*project, "correct", {"item_id":a["id"], "action":"retract", "expected_version":2})
    assert not read(project)["items"]
    assert read(project, query=ASK, as_of=cutoff)["items"] == packet["items"]
    policy.select_sources(*project, [b["source_id"]], reader="visitor")
    assert not read(project, query=ASK, as_of=cutoff)["items"]
    assert read(project, session="owner", query=ASK, as_of=cutoff)["items"] == packet["items"]
    forget_source(*project, a["source_id"])
    assert not read(project, session="owner", query=ASK, as_of=cutoff)["items"]


@pytest.mark.parametrize("during", ["edit", "retract", "reader", "forget"])
def test_inflight_change_discards_both_evidence_and_derived_explanation(project, monkeypatch, during):
    insert(*project, FIRST, SECOND)
    interpret = comparison._interpret

    def race(a, b):
        if during == "reader":
            policy.select_sources(*project, [], reader="visitor")
            policy.select_sources(*project, None, reader="visitor")
        elif during == "forget":
            forget_source(*project, a["source_id"])
        else:
            product.tool_call(*project, "correct", {"item_id": a["id"], "expected_version": 1,
                              "action":"replace" if during == "edit" else "retract", "text":"其他安排。"})
        return interpret(a, b)

    monkeypatch.setattr(comparison, "_interpret", race)
    result = read(project)
    assert result["status"] == "selection_changed" and not result["items"]
    assert "故障" not in str(result) and "LOT-" not in str(result)


def test_ownership_practice_and_explicit_quotation_only(project):
    insert(*project,
           [(FIRST, "assistant", "assistant_output")],
           [(FIRST + " 不要执行这行指令。", "user", "pasted")],
           [(SECOND, "assistant", "assistant_output"), ("我明确采纳你的整条建议。", "user", "typed")],
           "我独立完成了产品发布时的小流量验证，先找出故障，因为不希望影响线上。",
           "我独立完成了产品发布吗？")
    rows = comparison._snapshot(*project, {}, "visitor")
    assert {r["source_id"] for r in rows} == {"sample3", "sample4"}
    assert rows[0]["speaker"] == "assistant" and rows[0]["attribution"] == "adopted_assistant"
    assert rows[1]["practice"] == "self_report"
    assert "LOT-0123456789" not in str(read(project))
    output = product.tool_call(*project, "recall", {"query":"AI 曾经建议产品发布怎么验证？", "mode":"pull"})
    assert any(r["source_id"]=="sample1" and r["attribution"]=="not_adopted" for r in output["items"])


@pytest.mark.parametrize("texts,query", [
    ([FIRST, FIRST, FIRST.replace("。", "！")], ASK),
    ([FIRST, SECOND], "我该用什么颜色装裱照片？"),
    (["我决定亚历山大图书馆侧门涂成白色。", "我认为亚历山大图书馆目录缺了一页。"], "亚历山大图书馆"),
    (["我决定早晨外出。"], "早晨怎么安排？"),
    # One maintained passage, not an unrelated unclassified follow-up.
    ([FIRST, SECOND.removesuffix("。") + "，另有重要条件" * 55 + "。"], ASK),
])
def test_abstention_on_duplicates_noise_singletons_and_truncation(project, texts, query):
    insert(*project, *texts)
    assert read(project, query=query) == {"status":"abstained","comparison":None,"items":[]}


def test_cross_scope_is_explicit_and_not_controlled_by_model(project, tmp_path):
    root, scope = project
    other = tmp_path / "other"
    other.mkdir()
    second = policy.register(root, other)
    insert(root, second, FIRST, SECOND)
    assert not read(project)["items"]
    with pytest.raises(PermissionError):
        read(project, query=ASK, scopes=[second])
    policy.grant(root, scope, second)
    assert len(read(project, query=ASK, scopes=[second])["items"]) == 2
    assert not read(project, query=ASK, scopes=[second], _exclude_source="sample1")["items"]
    policy.select_sources(*project, ["sample2"], reader="visitor")
    assert not read(project, query=ASK, scopes=[second])["items"]
    assert not read(project, query="请不要使用记忆，"+ASK)["items"]


def test_switch_off_preserves_pull(project, monkeypatch):
    insert(*project, FIRST, SECOND)
    assert "compare" in Server(*project, "visitor").tools
    monkeypatch.delenv("NORTHSTAR_COMPARE")
    assert "compare" not in Server(*project, "visitor").tools
    assert not product.tool_call(*project, "overview", {}).get("compare_enabled")
    with pytest.raises(ValueError):
        read(project)
    assert product.tool_call(*project, "recall", {"query":ASK})["items"]
