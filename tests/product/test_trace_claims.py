"""Local role detection operates only on current authorized text."""
import pytest

from northstar_agent_memory.trace_claims import extract


def claims(text,**overrides):
    return extract({"text":text,"speaker":"user",**overrides})


@pytest.mark.parametrize("text, roles",[
    ("后院陶片修复，我希望新手不看讲义也能独自把断口拼好。还要留下原来釉面的颜色。",
     ["goal","goal"]),
    ("因为胶带会粘掉釉，我决定陶片修复改用软夹。",["reason","approach"]),
    ("陶片修复周四试了软夹。八个人都独自拼对了，三人的釉面掉色。",
     ["observation","observation","observation"]),
    ("下次陶片修复只试不同尺寸的软夹，尚未测试。",["plan","gap"]),
    ("旧海报上的数字作废。",["withdrawal"]),
    ("我不再追求一次通过。现阶段只想让大家敢于尝试。",["revision","revision"]),
    ("目标没有改变。我改用木夹。",["note","approach"]),
    ("有人说过这次没一个人通过，我实测有两人通过。",["other","observation"]),
    ("同事说：“五位新手都通过了。连我都没想到。”我还没测试。",["other","gap"]),
    ("AI建议加一节课。我只采纳了其中的例题。评分这条没采纳。",["other","approach","note"]),
    ("如果实测有八个人通过，我就改用它。",["plan"]),
    ("我决定启用提醒。现在已经上线。最终效果还不知道。",["approach","implementation","gap"]),
    ("Our aim was to let new operators identify the fault, and to restore normal operation without help.",
     ["goal","goal"]),
    ("The screen was too bright, so I switched to a paper strip.",["reason","approach"]),
    ("In the trial, 4 of 6 participants isolated the fault and three needed prompts.",
     ["observation","observation"]),
    ("An instructor says everyone succeeded. I haven't tested it yet.",["other","gap"]),
    ("A technician said, “All six passed.” I saw three fail.",["other","observation"]),
    ("We shipped the new landing page, but have not measured completion.",["implementation","gap"]),
    ("I plan to change the steps next time. We have not changed our goal.",["plan","note"]),
    ("We no longer require anyone to finish unassisted.",["revision"]),
    ("Is the result good enough? Suppose half of the group finished independently.",["question","plan"]),
])
def test_roles_and_exact_offsets(text,roles):
    result=claims(text)
    assert [r["role"] for r in result]==roles
    assert all(text[r["start"]:r["end"]]==r["text"] for r in result)
    assert all(a["end"]<=b["start"] for a,b in zip(result,result[1:]))


@pytest.mark.parametrize("text",[
    "原记十人通过，回看录像更正为只有三人通过，另七人有人帮助。",
    "I originally recorded 7 out of 8 as independent. Correction: only two did it independently. Five followed others.",
])
def test_first_count_is_historical_only_when_corrected(text):
    first,correction,detail=claims(text)
    assert first["obsolete"] and correction["replacement"]
    assert correction["role"]=="correction" and detail["role"]=="observation"
    assert not claims("我撤回了昨天的记录。")[0].get("replacement")


@pytest.mark.parametrize("authority,actor,role",[
    ({"origin":"pasted"},"quoted","other"),
    ({"attribution":"quoted_material"},"quoted","other"),
    ({"attribution":"adopted_assistant","speaker":"assistant"},"adopted","approach"),
    ({"attribution":"assistant_suggested"},"assistant","other"),
    ({"speaker":"assistant"},"assistant","other"),
    ({"attribution":"work_event"},"artifact","implementation"),
    ({"attribution":"system_inference"},"unknown","other"),
])
def test_authorship_precedes_payload(authority,actor,role):
    result=claims("我希望人人都能完成。实测全员通过。",**authority)
    assert result and all(r["actor"]==actor and r["role"]==role for r in result)


def test_current_edition_and_controls():
    current="山前雪场，我希望大家可以独自取板。"
    assert not claims(current,status="revoked")
    assert claims(current,status="superseded")[0]["obsolete"]
    assert len(claims(current,kind="goal"))==1
    assert claims("还要保证不会拿错。")[0]["continuation"]
    assert claims("我看到新闻里写着七个人都选对了。")[0]["actor"]=="reported"
    assert claims("我听说全都通过了。")[0]["actor"]=="reported"
    assert claims("“我希望大家可以独立。”")[0]["actor"]=="quoted"


def test_long_text_does_not_reconstruct_versions_or_treat_inline_quote_as_goal():
    text=("制作方法已归档。" * 80 + "交换角，我希望大家能自己找到联系人。"
          "说明里写着“我希望人人参加。”实测五人找到联系人。")
    result=claims(text,attribution="user_corrected",trace_text="我希望完全相反。")
    assert len([r for r in result if r["role"]=="goal"])==1
    assert all(text[r["start"]:r["end"]]==r["text"] for r in result)
