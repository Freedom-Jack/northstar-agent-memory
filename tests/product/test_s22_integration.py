"""Regression cases at the boundary between retrieval and a temporary interpreter."""
from pathlib import Path

import pytest

from northstar_agent_memory import discovery as d


def rows(*actions):
    return [dict(text=t, message_id=i, attribution="archived_user_turn", recorded_at=None, occurred_at=None)
            for i,t in enumerate(actions)]


def test_no_splicing_contrary_or_conditional_advice():
    pair = rows("广播站不要先让主播读出结论，因为要减少从众压力。",
                "活动前先让参会者写出意见，因为要减少从众压力。")
    assert d.align("怎样减少从众压力？",pair) is None
    pair[0]["text"]="假如先公开候选名单，因为要减少从众压力。"
    assert d.align("怎样减少从众压力？",pair) is None


def test_bound_provider_is_ephemeral_and_cannot_replace_direct_evidence(monkeypatch):
    root=Path.cwd()
    key=(root,"synthetic","reader")
    monkeypatch.setattr(d.vault,"enrolled",lambda root:True)
    monkeypatch.setattr(d.policy,"enabled",lambda *args:True)
    seen=[]
    def provider(request):
        seen.append(request["data"])
        return {}
    pair=rows("先列装箱单再装车，因为要减少搬运次数。","先合并订单才去取货，因为要减少搬运次数。")
    def decide(*,guard=lambda:True,reader="reader",single=True):
        return d.decide(root,key[1],reader,"怎样减少搬运次数？",pair,None,guard,single_project=single)
    with d.local_judge(*key,provider):
        with pytest.raises(ValueError),d.local_judge(*key,provider):
            pass
        assert decide(guard=lambda:False)["status"]=="selection_changed"
        decide(reader="other")
        decide(single=False)
        assert not seen
        result = decide()
        assert result["basis"]=="shared_text" and result["items"]==pair
        assert set(seen[0])=={"q","mode","origin","rows"}
    decide()
    assert len(seen)==1


def test_provider_revoked_while_interpreting(monkeypatch):
    key=(Path.cwd(),"synthetic","reader")
    monkeypatch.setattr(d.vault,"enrolled",lambda root:True)
    monkeypatch.setattr(d.policy,"enabled",lambda *args:True)
    pair=rows("先按位置排序，因为要减少搬运次数。","先送较重的设备，因为要减少搬运次数。")
    def finish(_packet):
        binding.__exit__(None,None,None)
        return {}
    binding=d.local_judge(*key,finish)
    binding.__enter__()
    assert d.decide(*key,"怎样减少搬运次数？",pair,None,lambda:True,
                    single_project=True)["status"]=="selection_changed"

