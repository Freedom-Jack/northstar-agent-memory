"""Regression targets for the continuation handoff. Synthetic data only."""
import pytest

from northstar_agent_memory import course, execution, organizer, session_check


def _rows(*pairs):
    return [dict(id=f"{i}-{speaker}",source_id="synthetic",version=1,turn_id=str(i),
                 speaker=speaker,origin=origin,text=text)
            for i,pair in enumerate(pairs)
            for text,speaker,origin in zip(pair,("user","assistant"),("typed","assistant_output"))
            if text]


def _course(*pairs):
    rows=_rows(*pairs)
    return course.inspect(rows,[],session_check._latest(rows,rows[-1]["id"]))


@pytest.mark.parametrize("requests,continue_work",[
    (["今天只修人物卡。"],False),
    (["只编辑封面。","其他材料好了吗？"],False),
    (["请先专攻目录。","引用「回到原计划」。"],False),
    (["暂停。","需要票据齐全，才可以恢复工作。"],False),
    (["暂停。","The team agreed we should resume the project once inspection is complete."],False),
    (["现在只做进货清单。","我想了解，回到整体需要多少工时？"],False),
    (["我收回对整个任务的授权。","恢复原计划。"],False),
    (["今天只修封面。暂停。","解除暂停。"],False),
    (["今天只修封面。","解除专攻，继续原计划。"],True),
    (["回到主线，今天只修封面。"],False),
    (["只修封面。现在继续原计划。"],True),
    (["难道今天只修封面吗？"],True),
    (["有一行少了一笔，先修一下。"],True),
    (["Please just fix the cover."],False),
    (["I have only five minutes left."],True),
])
def test_directives_do_not_confer_authority(requests,continue_work):
    assert execution.may_continue(requests) is continue_work


def test_directive_issuer_and_latest_unanswered():
    start=("请把名录做成整套本地交付物。","先制作封面，再生成目录，最后打包名录。")
    issue=("封面上的日期写错了，先修一下。","封面校验失败，仍有问题。")
    assert _course(start,issue)["next"]==1
    held=("本轮只修封面。","我建议继续整个项目。")
    assert _course(start,issue,held)["status"]=="hold"
    assert _course(start,issue,held,("解除专攻，回到原计划。",""))["status"]=="pending"
    assert _course(start,issue,held,("解除专攻，回到原计划。","好的。"))["next"]==1


def test_implicit_practice_topic_and_remaining_time():
    check=_course(("下周是我的开发面试，帮我准备好整场。你来主持练习，别让我自己排流程。",
                   "安排是笔试、上机编程和系统架构。先从上机编程开始，做一道滑窗。"),
                  ("同样数字下标怎么算？","滑窗的下标要单调。"),
                  ("这题花了四十多分钟，剩十二分钟。同样数字的下标呢？","需要保留最近的。"))
    assert check["owner"]=="assistant" and check["current"]==1 and check["next"] in {0,2}
    assert check["budget"]==12 and check["spent"]==40 and check["return_to"]["index"]==1


@pytest.mark.parametrize("dep",[
    "All remaining work must wait for labels.",
    "Until labels are ready, nothing else may start.",
    "The rest is blocked by labels.",
])
def test_general_dependency_blocks_early_work(dep):
    check=_course(("Please make a complete local museum kit. We have 3 minutes.",
                   "First write labels, then prepare maps, then generate a checklist."),
                  ("Labels are wrong, please fix. "+dep,"Labels still fail the test."))
    assert check["next"] is None and check["status"]=="blocked"


def test_claimed_pass_never_substitutes_for_verified_outputs():
    jobs=[execution.Job(n) for n in ("备料单","码表","清点簿","图例")]
    steps=[dict(text=job.label,requires=dependencies)
           for job,dependencies in zip(jobs,([], [0], [1], []))]
    proposal=dict(status="return",next=2,steps=steps)
    assert execution.next_action(jobs,{1},range(4),route=proposal) is None
    assert execution.next_action(jobs,{0,1},range(4),route=proposal)==2
    assert execution.next_action(jobs,{0,1},{3},route=proposal) is None
    assert execution.next_action(jobs,{0,1,2},range(4),route=proposal) is None


def _table(folder):
    source=folder/"input.csv"
    source.write_text("批次,箱号,用途\n,一,展示\n02,二,借阅\n",encoding="utf8")
    return source,folder/"out"


def test_operational_resume_verifies_and_reuses(tmp_path):
    source,target=_table(tmp_path)
    first=organizer.Catalog(source,target).run()
    assert first["missing"]=={"批次":[2]} and len(first["created"])==2
    assert not list(target.glob("*.zip"))
    source.write_text("批次,箱号,用途\n01,一,展示\n02,二,借阅\n",encoding="utf8")
    second=organizer.Catalog(source,target).run()
    assert second["status"]=="complete" and second["reused"]==first["created"]
    assert len(second["created"])==2 and len(list(target.glob("*.zip")))==1
    limited=organizer.Catalog(source,target,only=["用途"]).run()
    assert not limited["created"] and [i["job"] for i in limited["reused"]]==["用途"]


def test_input_changes_during_final_check(tmp_path):
    source,target=_table(tmp_path)
    def change(_):
        source.write_text("批次,箱号,用途\n04,五,借阅\n",encoding="utf8")
        return True
    with pytest.raises(ValueError):
        organizer.Catalog(source,target).run(check=change)
    assert not target.exists()


def test_new_restriction_at_commit(tmp_path):
    source,target=_table(tmp_path)
    requests=[]
    def restrict(_):
        requests.append("先暂停。")
        return True
    result=organizer.Catalog(source,target).run(requests,check=restrict)
    assert result["status"]=="held" and not target.exists()
