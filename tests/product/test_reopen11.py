"""One task, separate executor lifetimes. Only independently observed files count."""
import json
from pathlib import Path
import subprocess
import sys

import pytest

from northstar_agent_memory import execution, outline, resumption


def check(arm,*,wire=False):
    entry=Path(__file__).resolve().parents[2]/"experiments"/"continuity"/"reopen11.py"
    proc=subprocess.run([sys.executable,"-I","-B","-X","utf8",str(entry),"--arm",arm,
                         *(["--wire"] if wire else [])],check=True,stdout=subprocess.PIPE)
    return json.loads(proc.stdout)


@pytest.fixture
def protected(monkeypatch):
    if sys.platform=="darwin":
        monkeypatch.setenv("NS_EXPERIMENT_MAC_VAULT","1")


def test_new_actor_recovers_the_task_and_reuses_verified_work(protected):
    out=check("full",wire=True)
    assert out["verified_prior"] and out["prior"]!=out["new_source"]
    assert "义卖" in out["goal"] and "捐赠号" in out["issue"]
    assert out["unchanged"] and [i["job"] for i in out["reused"]]==["存放处"]
    assert set(out["before_fill"])=={"材质","交接班次"}
    assert 0<out["first_file_s"]<=out["to_checkpoint_s"]
    assert out["initial"]["checkpoint"]["rows"]==[3]
    assert out["fill"]["question"]==out["initial"]["question"]
    assert out["fill"]["status"]=="complete"
    assert [i["job"] for i in out["created"][-2:]]==["捐赠号","完整索引包"]
    assert out["members_verified"]==4 and out["files"]==5


@pytest.mark.parametrize("arm",["latest","plan","changed","pause"])
def test_incomplete_evidence_does_not_create_new_files(protected,arm):
    out=check(arm)
    assert out["files"]==1 and out["unchanged"] and not out["before_fill"]
    assert out["initial"]["status"]==("conflict" if arm=="changed" else "silent")


def test_resume_is_a_request_not_an_object_or_a_question():
    for text in ("接着上次的工作做下去。","继续","Please pick up where we left off.","Resume my previous project"):
        assert resumption.requested(text)
    for text in ("继续把另一个方案写完","上次进展怎么样？","他说继续。","继续？","暂停一下。","Don't continue",
                 "Continue with a new task","Did we finish?","Resume memory access"):
        assert not resumption.requested(text)


def test_plan_and_worker_resolve_the_same_complete_object():
    steps=outline.parts("先画路线图，再制作分组名单，然后写家长通知，最后打包资料。")
    jobs=[execution.Job(label) for label in ("路线图","分组名单","家长通知","打包资料")]
    assert [execution._resolve(jobs,s) for s in steps]==[0,1,2,3]
    jobs=[execution.Job("木刻草图"),execution.Job("展签文案",frozenset({0}))]
    route=dict(status="return",steps=[dict(text="绘制木刻草图"),dict(text="撰写展签文案",requires=[0])],next=1)
    assert execution.next_action(jobs,set(),range(2),route=route) is None
    assert execution.next_action(jobs,{0},range(2),route=route)==1
    assert execution._resolve(jobs,"发布展签文案") is None
    assert execution._resolve(jobs,"不要写展签文案") is None
    assert execution._resolve(jobs,"写另一版展签文案") is None
    assert execution._resolve(jobs+[execution.Job("写展签文案")],"写展签文案") is None
    assert execution._resolve([execution.Job("map")],"Draw a map")==0
