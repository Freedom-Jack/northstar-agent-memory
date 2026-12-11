from types import SimpleNamespace

from northstar_agent_memory import bilingual, policy, product
from northstar_agent_memory.runtime_cli import remember


def test_plan_expansion_is_query_only_scoped_and_source_bound(tmp_path,monkeypatch):
    root = tmp_path/"data"
    project = policy.register(root,tmp_path)
    good = remember(root,project,"We decided to coat the gyroscope bearings with ceramic.","one")["source_id"]
    remember(root,project,"We decided to store the gyroscope manual in drawer ZZ-22.","two")
    calls = []
    class QueryPlan:
        def __init__(self,*args):
            pass
        def complete(self,request):
            calls.append(request)
            return SimpleNamespace(parsed={"concepts":[{"aliases":["gyroscope"]},{"aliases":["bearing","bearings"]},
                                                       {"aliases":["surface coating","coat"]}]})
    monkeypatch.setattr(bilingual,"PlanPort",QueryPlan)
    query = "那个陀螺仪的轴承用了什么涂层？"
    def search(q=query,mode="pull"):
        return product.tool_call(root,project,"recall",{"query":q,"mode":mode})["items"]
    assert not search() and not calls
    with policy.settings(root) as conn:
        conn.execute("INSERT INTO preferences VALUES(?,'model','openai')",(project,))
    assert not search("不要使用记忆。"+query)
    assert not search(mode="push") and not calls
    policy.set_control(root,project,"read",False)
    assert not search() and not calls
    policy.set_control(root,project,"read",True)
    rows = search()
    assert {r["source_id"] for r in rows}=={good}
    assert all(r["source_quote"]==r["text"] and "ceramic" in r["text"] for r in rows)
    assert query in calls[0].messages[0]["content"]
    assert "ceramic" not in str(calls) and "drawer" not in str(calls)
    assert search()==rows and len(calls)==1
    assert not search(query+" 对应 ZZ-21。")
    assert len(calls)==1
    policy.select_sources(root,project,[])
    assert not search() and len(calls)==1
    assert query not in str(bilingual._CACHE) and "gyroscope" not in str(bilingual._CACHE)


def test_english_query_chinese_evidence_and_scoped_result_cache(tmp_path,monkeypatch):
    root = tmp_path/"data"
    class QueryPlan:
        calls = 0
        def __init__(self,*args):
            pass
        def complete(self,request):
            QueryPlan.calls+=1
            return SimpleNamespace(parsed={"concepts":[{"aliases":["渡船","轮渡"]},{"aliases":["备用电源"]}]})
    monkeypatch.setattr(bilingual,"PlanPort",QueryPlan)
    for name in ("a","b"):
        folder = tmp_path/name
        folder.mkdir()
        project = policy.register(root,folder)
        good = remember(root,project,"我们决定给轮渡装上独立的备用电源。","one")["source_id"]
        remember(root,project,"我们决定把渡船漆成蓝色。","two")
        with policy.settings(root) as conn:
            conn.execute("INSERT INTO preferences VALUES(?,'model','openai')",(project,))
        receipt = product.tool_call(root,project,"recall",{"query":"Which backup power did we choose for the ferry?"})
        assert {row["source_id"] for row in receipt["items"]}=={good}
        assert receipt["query_translation"]=="translated_query"
    assert QueryPlan.calls==2


def test_revoke_while_expansion_waits(tmp_path,monkeypatch):
    root = tmp_path/"data"
    project = policy.register(root,tmp_path)
    remember(root,project,"Our goal is to test the water filter.","one")
    with policy.settings(root) as conn:
        conn.execute("INSERT INTO preferences VALUES(?,'model','openai')",(project,))
    class Revoke:
        def __init__(self,*args):
            pass
        def complete(self,request):
            policy.set_control(root,project,"read",False)
            return SimpleNamespace(parsed={"concepts":[{"aliases":["water"]},{"aliases":["filter"]}]})
    monkeypatch.setattr(bilingual,"PlanPort",Revoke)
    assert not product.tool_call(root,project,"recall",{"query":"滤水器怎么样？"})["items"]
