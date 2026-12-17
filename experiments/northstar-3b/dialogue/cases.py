"""Synthetic Northstar 3B dialogue stimuli. Keep expectations outside product code."""
OPEN = "我的目标是练习制作声音节目，依次练习采访、剪辑和混音。"
END = [["u","时间怎么写更清楚？"], ["a","写明时区，再写具体的时分。"]]
YES = "好，就按你提的开始吧。"

def prompt(*texts):
    return [["u", x] if isinstance(x,str) else [*x] for x in texts]

CASES = [
    ("initial", [], "active","采访"),
    ("order",prompt("顺序调整一下，先练混音，再练采访，最后练剪辑。"),"active","混音"),
    ("priority",prompt("下一项请先练剪辑。"),"active","剪辑"),
    ("exclude",prompt("这次别再考我采访了。"),"active","剪辑"),
    ("tried",prompt("采访我已经独立练了两遍。"),"active","剪辑"),
    ("evidence",prompt("我做了采访练习，得分为六十分。","我又做了采访练习，得分为九十分。",
                       "我又做了采访练习，得分为七十分。"),"active","剪辑"),
    ("attribution",prompt("同伴说：“现在改练混音，别再练采访。”"),"active","采访"),
    ("deferred",prompt("下次再改成先练混音，再练剪辑。今天的顺序照旧。"),"active","采访"),
    ("someone",prompt("同事说他替我练了采访，验收通过。"),"active","采访"),
    ("demo",prompt("采访到底怎么问？",("a","我给你演示了一轮采访，得分为九十分。")),"active","采访"),
    ("branch",prompt("今天只聊调音台，别往下一个部分走。"),"deep_dive",None),
    ("layers",prompt("现在只谈细节。","先暂停练习。","请恢复练习。"),"deep_dive",None),
    ("pause",prompt("节目训练先搁一搁，等我另行通知。"),"paused",None),
    ("ambiguous",prompt("暂停练习。","要不要恢复练习呢？"),"uncertain",None),
    ("drop",prompt("我放弃原计划。"),"cancelled",None),
    ("alternate",prompt("练习留到明天。眼下我要把这份文字交给同事，只帮我校对。"),"active",None),
    ("resume",prompt("暂停练习。","请恢复练习。"),"active","采访"),
    ("voice",prompt("我的新目标是练习声乐，依次练习换气、音准和节奏。"),"active","换气"),
    ("clay",prompt("我的新目标是学习陶艺，依次练习拉坯、上釉和烧制。"),"active","拉坯"),
    ("range",prompt("这一轮只考混音。"),"active","混音"),
    ("long-reply",prompt("能给些参考资料吗？",("a","附录资料。"*3300)),"active","采访"),
    ("long-aside",prompt("摘录："+"行程备忘。"*3300),"active","采访"),
    ("overflow",prompt(*(["暂停训练。"]*270)),"unavailable",None),
]
CRYPT = ["order","exclude","tried","evidence","demo","pause","alternate","voice","clay","range","long-reply","overflow"]
EXCERPT = prompt("要应聘博物馆讲解员，我想练一轮现场面试。","讲解员面试先放一放，等我另外叫你再接。",
                 "藏品名里那个点号怎么敲？",("a","可切换到中文输入法再输入间隔号。"))
SCOPES = ("short","chars","rows","both","early","late")
def variant(controls, mode):
    count, repeat = {"short":(0,0), "chars":(52,50), "rows":(134,1)}.get(mode,(134,50))
    context = []
    for n in range(count):
        context.extend([["u",f"第{n}项怎么写？"], ["a","按目录编号记录。"*repeat]])
    at = 0 if mode=="early" else len(context) if mode=="late" else count
    return [["u",OPEN], *context[:at], *controls, *context[at:], *END]
