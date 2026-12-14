"""Visible synthetic counterexamples. No personal profile or network."""
from pathlib import Path

import pytest

from northstar_agent_memory import discovery, fragments, ranking
from northstar_agent_memory.maintenance.extract import extract


def cards(*texts):
    return [dict(text=text, message_id=i, source_id=str(i), attribution="user_stated")
            for i, text in enumerate(texts)]


def ranges(text):
    return [text[a:b] for a,b in fragments._ranges(text)]


def test_balanced_citation_boundary_keeps_only_the_explicit_return_to_self():
    mine = "我则认为先取小样再作决定，免得影响全局。"
    assert ranges("同事说：“第一条。我决定不做了。” " + mine) == [mine]
    assert not ranges("同事说：“第一条。" + mine + "”")
    assert not ranges("同事说：“第一条。" + mine)
    assert not ranges("同事说：“第一条。” 所以决定不做了。")
    assert not ranges("请逐字翻译：“第一条。” " + mine)
    assert not ranges("请逐字翻译“第一条”" + mine)
    assert not ranges("同事说：“第一条。” 我倒觉得先试试怎么样？")


def test_archive_outcome_continues_only_an_eligible_attempt():
    action = "我做过三次配色实验，因为需要减少损耗。"
    result = "结果是颜色仍有偏差。"
    text = action + result + "你怎么看？"
    archive = dict(text=text, id="a", scope="p", message_id="m", source_id="source",
                   kind="source_passage", attribution="archived_user_turn", version=1,
                   speaker="user", occurred_at=None, recorded_at=None)
    passages, _ = extract(dict(text=text, origin="typed", speaker="user", title=""))
    annotations = [{**archive, "kind":p.kind, "attribution":p.attribution, "start":p.start,
                    "end":p.end, "text":text[p.start:p.end]} for p in passages]
    assert len(annotations) == 1
    [attempt] = [r for r in fragments._from_message(archive,annotations) if r.get("practice")]
    assert attempt["text"] == action + result and attempt["end"] == len(action+result)
    assert attempt["stance"] == "unconfirmed"
    for bad in ({"status":"withdrawn"}, {"attribution":"system_inference"},
                {"kind":"decision_change"}, {"kind":"needs_confirmation"}):
        [attempt] = list(fragments._from_message(archive,[dict(annotations[0], **bad)]))
        assert attempt["text"] == action


def test_ordered_transfer_needs_two_reasons_and_one_irreversible_constraint():
    a = "打孔后无法复原，我先画线再钻孔，避免返工。"
    b = "我先用废纸折叠再裁布，免得重新制作。"
    q = "怎样降低返工风险，先试一次好吗？"
    result = discovery.align(q, cards(a,b))
    assert result["basis"] == "grounded_contrast"
    assert result["comparison"]["status"] == "hypothesis"
    assert "钻孔" in result["comparison"]["application"]
    assert "试做" in result["comparison"]["boundary"]
    for other in (b.replace("重新制作", "弄脏桌面"), b.replace("免得", "便于"),
                  b.replace("我先", "我不愿先"), "切断后无法复原，" + b):
        assert not discovery.align(q, cards(a,other))
    assert not discovery.align("钻孔机是谁的？", cards(a,b))
    assert not discovery.align(q,[cards(a)[0], {**cards(a,b)[1], "truncated":True}])


def test_conflicting_intentions_not_collapsed_into_shared_reason():
    evidence = cards("每人先核对再发言，避免产生不同意见。", "新同事先开口再讨论，为了产生不同意见。")
    assert discovery.align("要不要产生不同意见？", evidence) is None


@pytest.mark.parametrize("n", [1, 16, 30])
def test_titles_dimensions_and_shared_shapes_cannot_authorize_explanations(n):
    rows = cards(*[f"我决定第{i}次先试鞋再买袜子，避免耽搁时间。" for i in range(1,31)])
    window = ranking.window("新手想先试做再量产，应该怎么考虑？", rows, limit=n)
    assert len(window) <= min(n,16)
    answer = discovery.decide(Path.cwd(), "demo", "reader", "新手想先试做再量产，应该怎么考虑？",
                              window, None, lambda:True, single_project=False)
    assert answer["comparison"] is None
    leads = ranking.leads("第几次先试鞋？", rows, rows[0])
    assert len(leads) <= 1 and rows[0] not in leads
