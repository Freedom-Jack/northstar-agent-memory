"""Practice and feedback in a single authorized chat, using synthetic records."""
import pytest

from northstar_agent_memory import trajectory


GOAL = "我想准备整场技术面试，想练架构、评估和故障处理。"
FIRST = ("我先回答架构。请求从网关进来，服务先查缓存，未命中再读主库。",
         "架构的主要读路径清楚了。")
SHOW = ("请你示范如何讲评估。","我示范一下，用旧系统作对照，观察错误率和 P95 延迟。")
TRY = ("我来回答评估问题。我会用旧系统作对照，统计每千次请求的错误率和 P95 延迟。",
       "说明了对照和指标，但还缺样本如何分组。")
AGAIN = ("我重新回答评估。先随机分组，保持两边的样本来自同一批请求。","这次补上了样本分组。")
DETAIL = [("缓存热点如何分散？","让热点分散到多个副本。"),
          ("缓存同时过期有什么影响？","瞬间回源会给主库带来压力。"),
          ("缓存过期加点随机性呢？","可以错开失效时间。")]
LAST = ("能再解释一下缓存过期的取舍吗？","时间长可以减少回源，也会更晚看到更新。")


def thread(*turns):
    rows = []
    for i,pair in enumerate(turns):
        for j,text in enumerate([pair] if isinstance(pair,str) else pair):
            rows.append(dict(source_id="rehearsal",turn_id=f"t{i}",id=f"m{len(rows)}",
                             origin="assistant_output" if j else "typed",text=text,
                             start=0,version=1,speaker="assistant" if j else "user"))
    return rows


def check(*middle, **kwargs):
    return trajectory.report(thread(GOAL,FIRST,*middle,*DETAIL,LAST),**kwargs)


@pytest.mark.parametrize("middle,level,next_topic",[
    ([], "unseen","评估"),
    ([("评估怎么做？","先考虑基线。")],"discussed","评估"),
    ([SHOW],"demonstrated","评估"),
    ([SHOW,TRY],"critique","故障处理"),
    ([SHOW,TRY,AGAIN],"revised","故障处理"),
    ([("评估我自己答。把旧数据作为对照，随机比较。","好。")],"attempted","故障处理"),
    ([("评估我已经练过三回，得分为八十分。","好的。")],"measured","故障处理"),
])
def test_different_actions_same_final_question(middle,level,next_topic):
    result = check(*middle,requested=False)
    state = result["state"]
    assert state["training"] and state["plan"]==["架构","评估","故障处理"]
    assert state["coverage"]["架构"]["level"]=="attempted"
    assert state["coverage"]["评估"]["level"]==level
    assert state["coverage"]["故障处理"]["level"]=="unseen"
    assert state["timing"]=="eligible" and state["focus_detail"].startswith("缓存")
    offer = result["suggestion"]
    assert offer["target"]==next_topic
    assert offer["action"].count("？")==1 and offer["reason"].count("。")==1
    if next_topic=="故障处理":
        assert "超时" in offer["exercise"]


def test_repeated_work_does_not_erase_a_critique():
    tail = [("讨论第几页的附件？","等看完这一章，再核对下一个附件。"*4)]*175
    rows = thread(GOAL,FIRST,SHOW,("评估前先讲一下指标。","先找一个基准。"),TRY,AGAIN,*tail,*DETAIL,LAST)
    tracker = trajectory.Tracker()
    report = tracker.report(rows)
    assert report["state"]["diagnostics"]["mode"]=="evidence"
    item = report["state"]["coverage"]["评估"]
    assert item["level"]=="revised" and "未独立验证" in item["summary"]
    assert [r["role"] for r in item["evidence"]]==["提问","助手示范","本人尝试","答复指出","本人修订","反馈"]
    for ref in item["evidence"]:
        row = next(row for row in rows if row["id"]==ref["message_id"])
        assert row["text"][ref["start"]:ref["end"]]==ref["text"]
        assert row["speaker"]==ref["speaker"]
    remove = {row["id"] for row in rows if row["text"] in TRY}
    edited = [row for row in rows if row["id"] not in remove]
    next_report = tracker.report(edited)
    assert next_report==trajectory.report(edited)
    assert next_report["state"]["coverage"]["评估"]["level"]=="attempted"
    assert not any(ref["id"] in remove for ref in next_report["state"]["coverage"]["评估"]["evidence"])


@pytest.mark.parametrize("text",[
    "我自己想在缓存这块多挖一会儿，在我说结束前先不转到别的内容。",
    "先不转到别的内容。","今天只查键盘顺序。","今天先暂停练习。","算了，不想练别的。",
    "现在改给校刊写缓存科普，先不面试了。","先不练习。","I want to dig deeper until I say otherwise.",
])
def test_no_offer_during_user_constraint(text):
    for mode in ({},{"practice":True},{"requested":False}):
        result = check(SHOW,text,**mode)
        assert not result["suggestion"] and result["state"]["timing"]=="suppressed"


@pytest.mark.parametrize("pivot",["现在改给校刊写缓存科普，先不面试了。","先不面试了，现在改给校刊写缓存科普。"])
def test_pivot_keeps_previous_goal_as_history_and_suppresses_prior_agenda(pivot):
    state = check(SHOW,pivot)["state"]
    assert state["task_only"] and not state["training"] and state["coverage"]=={}
    assert "校刊" in state["goal"]["text"]
    assert state["history"][-1]["goal"]["text"]==GOAL and state["history"][-1]["status"]=="paused"
    assert check("暂时先不转到别的内容。","请恢复练习。",SHOW)["suggestion"]["target"]=="评估"
    assert check("暂时先不转到别的内容。","如果我说恢复练习。",SHOW)["suggestion"] is None


def test_unanswered_unrelated_or_new_information_suppress_proactive_suggestion():
    prior = thread(GOAL,FIRST,SHOW,*DETAIL,LAST)
    assert trajectory.report(prior,requested=False)["suggestion"]
    for tail in [[], [("顺便帮我给店铺写一则公告。","公告草稿见下。")],
                 [("缓存连接池选哪种？","这次有明显改善。")],
                 [("我重新回答架构。现在加一层缓存，允许回退到上一个响应。","好的。")]]:
        rows=prior[:-1] if not tail else prior+thread(*tail)
        result = trajectory.report(rows,requested=False)
        assert result["suggestion"] is None
        assert result["state"]["answer_pending"] == (not tail)


def test_last_correction_invalidates_feedback_and_practice_offer():
    rows = thread(GOAL,FIRST,SHOW,TRY)
    rows[-2].update(text="我来回答评估问题。对照的两组选同样的请求。",version=2)
    report = trajectory.report(rows)
    assert report["state"]["answer_pending"] and not report["suggestion"]
    assert report["state"]["coverage"]["评估"]["level"]=="attempted"


def test_selected_priority_and_mute_survive_local_dialogue():
    result = check(SHOW,"下一题先练故障处理。")
    assert result["suggestion"]["target"]=="故障处理"
    assert result["state"]["priority"]==["故障处理"]
    assert not check(SHOW,"不要主动提醒我。",requested=False)["suggestion"]
    assert check(SHOW,"不要主动提醒我。")["suggestion"]


@pytest.mark.parametrize("prompt",[
    "请你示范我怎么回答评估。","同事说我练过评估。","假如我回答过评估。","我没练过评估。",
    "下次我准备回答评估问题。", "我只听过评估示范。","我来回答评估问题。",
])
def test_reports_promises_and_context_are_not_an_attempt(prompt):
    result = check((prompt,"评估示范完毕，你答得很好，验收结果通过。"))
    assert result["state"]["coverage"]["评估"]["level"] in {"unseen","discussed","demonstrated"}
    assert result["suggestion"]["target"]=="评估"


def test_personal_practice_but_not_a_measured_result_or_a_success_from_generic_praise():
    result = check(TRY,("我重新回答评估。预期错误率降到5%，用旧版作对照。","精彩！"))
    assert result["state"]["coverage"]["评估"]["level"]=="attempted"


def test_stated_natural_goal_does_not_trigger_a_suggested_training_syllabus():
    goal = "我要让第一次来图书馆的人在两分钟内独自找到借书入口。设定为同一组十个人测试。"
    result = trajectory.report(thread(goal,("入口是否移到顶部？","先测一下。")))
    assert result["state"]["goal"]["text"]==goal
    assert not result["state"]["training"] and not result["suggestion"]


def test_untaught_fields_in_a_new_subject_and_a_different_language():
    goal = "我想准备整场公开辩论，想练立论、举证和反驳。"
    trial = ("我先回答立论。公共空间应该更多留给行人，因为放学时人行道过于拥挤。","好的。")
    show = ("举证你能先示范一次吗？","示范一个例子，核对路口的计数记录。")
    report = trajectory.report(thread(goal,trial,show,("路口怎么选？","先查记录。")))
    assert report["state"]["coverage"]["立论"]["level"]=="attempted"
    assert report["state"]["coverage"]["举证"]["level"]=="demonstrated"
    assert report["suggestion"]["target"]=="举证"
    goal = "My goal is to prepare for a talk. Let's rehearse pacing, examples and questions."
    report = trajectory.report(thread(goal,("I practiced pacing twice.","OK."),("Show me examples.","An example is a real sample from last month."),("What next?","Let's check.")))
    assert report["state"]["coverage"]["pacing"]["level"]=="attempted"
    assert report["state"]["coverage"]["examples"]["level"]=="demonstrated"
    assert report["suggestion"]["target"]=="examples"
