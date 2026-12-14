"""Ordinary proposal grammar and its boundaries, before planning or permissions."""
import pytest

from northstar_agent_memory import outline


def rows(*pairs):
    return [dict(id=f"{turn}-{speaker}",speaker=speaker,turn_id=str(turn),
                 source_id="visit",origin=origin,text=text,version=1)
            for turn,pair in enumerate(pairs)
            for speaker,origin,text in zip(("user","assistant"),("typed","assistant_output"),pair)
            if text]


@pytest.mark.parametrize("goal",[
    "下周是我的后端开发面试，帮我准备好整场。你来主持练习，别让我自己排流程。",
    "请带我准备整场面试，别让我自己排流程，只剩五分钟。",
    "我需要完成整场面试训练，练习你来带，流程也由你决定。"
])
def test_handoff_language_does_not_turn_into_a_user_syllabus(goal):
    assert outline.find(rows((goal,"好。"))) is None
    reply="安排是笔试、上机编程和系统架构。先从上机编程开始，做一道滑窗。"
    start,proposal,steps,author,ref=outline.find(rows((goal,reply)))
    assert (start,proposal,steps,author)==(0,1,["笔试","上机编程","系统架构"],"assistant")
    assert ref["message_id"]=="0-assistant" and ref["text"]==reply
    assert ref["speaker"]==author


@pytest.mark.parametrize(("text","steps"),[
    ("先校对姓名、楼层和日期，再盖章。",["校对姓名、楼层和日期","盖章"]),
    ("我会先清点材料，再剪裁纸样、装订手册，最后核对页数。",["清点材料","剪裁纸样","装订手册","核对页数"]),
    ("我打算先做布样再染色最后装裱。",["做布样","染色","装裱"]),
    ("步骤：先扫描→再校色→最后归档。",["扫描","校色","归档"]),
    ("计划：1）整理封面；2）检查页码；3）生成样书。进度：已核对 6 页。",["整理封面","检查页码","生成样书"]),
    ("# 现场说明\n## 阶段一：勘查\n雨天慎行。\n## 阶段二：测绘\n## 状态\n- 已落实",["勘查","测绘"]),
    ("I’ll start with the demos, move on to moderation and wrap up with editing.",["the demos","moderation","editing"]),
    ("First, record the voiceover. Then, mix the track. Finally, export it. Still untested.",
     ["record the voiceover","mix the track","export it"]),
    ("I'll cover these parts: tuning, scales and sight reading.",["tuning","scales","sight reading"]),
    ("Plan:\n- inspect artifacts\n- draft labels\n- bind the book\nDependencies:\n- labels require artifacts",
     ["inspect artifacts","draft labels","bind the book"]),
    ("好的。想练读谱、指法和节拍。还有十分钟。",["读谱","指法","节拍"]),
    ("步骤：\n一、收集素材\n二、制作样稿\n三、校对人名\n进度：\n纸张没有到。",["收集素材","制作样稿","校对人名"]),
])
def test_only_work_labels_are_steps(text,steps):
    result=outline.parts(text)
    assert result==steps
    assert all(label in text for label in result)


def test_after_clarification_still_names_the_original_request():
    messages=rows(("请把手绘图稿做成一整套可离线查阅的图册。","语言确定了吗？"),
                  ("中文。","正文的纸张呢？"),("米白。","封底呢？"),
                  ("和封面一样。","计划如下：先清理原稿，再统一配色，最后导出图册。"))
    n,j,steps,owner,ref=outline.find(messages)
    assert (n,j,owner)==(0,7,"assistant")
    assert steps==["清理原稿","统一配色","导出图册"]
    assert ref["message_id"]==messages[7]["id"]


@pytest.mark.parametrize("text",[
    "你推荐我做整套离线展牌吗？", "请只讨论这套完整图册的制作步骤。",
    "隔壁同学说她要做完整套展牌。", "这是个例子，请翻译“请帮我做整套离线展牌”。",
    "我想知道整个展览是怎么整理的。", "假如请你准备整场展览，你会怎么做？",
    "准备整场展览的技巧有哪些？", "我只是在转述：请帮我做完整图册。",
    "“请把素材做成整套展牌。”", "Please explain how to make the entire display.",
    "What if we build a complete display?", "They said they would make the complete kit.",
    "Translate the sentence 'Please make the complete kit'.",
])
def test_a_question_or_quote_cannot_supply_an_assignment(text):
    assert outline.find(rows((text,"我来安排。先收集资料，再制作标签，最后导出。"))) is None


def test_origin_and_task_switch_do_not_supply_a_new_plan():
    messages=rows(("请把本地素材做成一整套可交付的图册。","先收集资料，再制作标签，最后导出。"))
    messages[0]["origin"]="pasted"
    assert outline.find(messages) is None
    messages[0]["origin"]="typed"
    messages[1]["source_id"]="other"
    assert outline.find(messages) is None
    messages[1].update(source_id="visit",origin="pasted")
    assert outline.find(messages) is None
    assert outline.find(rows(("请帮我准备整场答辩。","明白。"),
                             ("换个话题，我想学做窗花。","先做纸样，再剪裁，最后装裱。"))) is None


def test_user_and_document_are_distinct():
    doc=dict(kind="document",source_id="visit",message_id="file-2",ref="简报.md",
             text="# 计划\n1. 勘查\n2. 制作标牌\n3. 演练\n## 依赖\n- 演练依赖标牌")
    messages=rows(("请按简报.md 把露营活动做成整套筹备资料。","我看到了。"))
    assert outline.find(messages,doc)==(0,0,["勘查","制作标牌","演练"],"document",doc)
    assert outline.find(messages,{**doc,"source_id":"another"}) is None
    assert outline.find(rows(("请做成整套筹备资料，别按简报.md 做。","好的。")),doc) is None
    assert outline.find(rows(("请帮我准备整场比赛，想练即兴、找词和接龙。","好。")),doc)[2:4]==(
        ["即兴","找词","接龙"],"user")
