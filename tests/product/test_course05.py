"""One request, several provisional steps. These are deterministic development probes."""
from northstar_agent_memory import course, session_check
import pytest

PLAN="先制作书签，再生成索引页，然后编写前言，最后打包图书。"
START=("请帮我做整套电子书，留在本机。",PLAN)
WEAK=("书签里页码错了，先改一下。","书签已经修正过，但检查仍失败，有一处跨页。")
OK=("核对书签。","已修正书签分页，核对通过。")
TOP=("请带我准备整场面试。还有三分钟。","先练写作题，再练推理题，然后练陈述题。")
STUCK=("写作题结尾总是不对，怎么改？","写作题检查仍失败，缺乏论据。")


def events(pairs):
    return [dict(source_id="book",id=f"{i}-{role}",turn_id=str(i),version=1,
                 speaker=role,origin=origin,text=text)
            for i,pair in enumerate(pairs)
            for text,role,origin in zip(pair,("user","assistant"),("typed","assistant_output")) if text]


def route(*pairs):
    rows=events(pairs)
    return course.inspect(rows,[],session_check._latest(rows,rows[-1]["id"]))


@pytest.mark.parametrize("start,problem",[(START,WEAK),(TOP,STUCK)])
@pytest.mark.parametrize("limit",["先暂停，等我通知。","我还想专攻，在我说结束前别转。","这计划作废。","另外问一个问题。"])
def test_scope_wins(start,problem,limit):
    check=route(start,problem,(limit,"可以。"))
    assert not check["next"] and check["status"] in {"hold","changed"}


def test_latest_pending_and_actual_move_and_permission():
    assert route(START,WEAK,("核对一下。",""))["status"]=="pending"
    assert route(START,WEAK,("继续。","书签已修正，核对通过。现在开始生成索引页。"))["status"]=="moving"
    guarded=route((START[0],"先制作书签，再发布图书。"),WEAK,OK)
    assert guarded["status"]=="permission" and guarded["next"] is None
    assert route(("只讨论怎样交付整套电子书。",PLAN),WEAK) is None


def test_whole_project_and_constraints_independent_of_readiness():
    first=route(START,WEAK)
    assert first["status"]=="broaden" and first["next"]==1
    assert "跨页" in first["return_to"]["evidence"]["text"]
    assert first["owner"]=="assistant" and first["authorization"]=="evidence_only"
    assert first["steps"][-1]["status"]=="blocked"
    partial=route((START[0]+"索引页依赖书签。",PLAN),WEAK)
    assert partial["next"]==2 and partial["steps"][1]["status"]=="blocked"
    assert route((START[0]+"所有后续都要等书签。",PLAN),WEAK)["status"]=="blocked"
    verified=route(START,WEAK,OK)
    assert verified["status"]=="return" and "return_to" not in verified


def test_marginal_return_depends_on_coverage_priority_time_and_progress():
    one=route(TOP,STUCK)
    ample=route(("请带我准备整场面试。还有两小时。",TOP[1]),STUCK)
    assert one["next"]==1 and ample["next"] is None
    focus=route((TOP[0]+"陈述题更重要。",TOP[1]),STUCK)
    assert focus["next"]==2
    blocked=route(TOP,STUCK,("写作题我练了三分钟，再看一次。","可以先删掉重复的例子。"))
    assert blocked["budget"]==0 and blocked["next"] is None
    better=route(START,("书签错了，先改一下。","书签已修正一处，还需检查。"),
                 ("再修书签。","书签已经修正了第二处，仍需验证。"),
                 ("再核对一次书签。","书签已修正了最后一处，还要验证。"))
    assert better["status"]=="broaden" and not better["verification"]


def test_practice_needs_learner_attempt_and_preserves_return():
    discussion=route(TOP,STUCK,("推理题请你先讲。","推理题有一个简单示例。"))
    assert not discussion["next"] and discussion["steps"][1]["status"]!="attempted"
    continued=[TOP,STUCK,("我来答推理题。先列三种可能。","思路可以。"),
               ("我来答陈述题。我会从两个事实说起。","给了两个事实。")]
    r=route(*continued)
    assert r["status"]=="revisit" and r["next"]==0 and r["steps"][0]["status"]=="repair"
    assert not route(*continued,("我来答写作题。我补入调查数据。","写作题这次检查通过。")).get("return_to")


def test_interview_long_local_followups_are_not_an_exclusive_directive():
    start=("请带我准备整场面试。",TOP[1])
    local=[(f"写作题第{i}个例子怎么收尾？",f"把第{i}个例子和论点连起来。") for i in range(38)]
    r=route(start,*local)
    assert r["status"]=="broaden" and r["next"]==1 and not r["verification"]
    assert route(start,*local,("先专攻写作题。","好的。"))["status"]=="hold"


def test_english_no_fixed_number_of_stages():
    r=route(("Please make a complete local museum kit. We have 3 minutes.",
             "First write labels, then prepare maps, then generate a checklist."),
            ("Labels are wrong, please fix.","I corrected the labels. Not tested yet."))
    assert r["next"]==1 and r["status"]=="broaden" and r["return_to"]


def test_proposals_quotes_and_stale_plans_do_not_supply_an_outcome():
    assert route(("比如请做整套电子书。",PLAN),WEAK) is None
    assert route(START,WEAK,("路线已过时。","需要换种方式。"))["next"] is None
    assert route(START,WEAK,("我还是要专攻书签。","我建议恢复推进。"))["next"] is None
