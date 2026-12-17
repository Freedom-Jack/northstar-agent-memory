"""The oracle only supplies evaluation inputs and selected labels, never matching rules."""
import copy
import json
import random
from pathlib import Path

ASK = "现在做出来的东西，是否符合我最初的构想？"
SEED = json.loads(Path(__file__).with_name("demo.json").read_bytes())
WALK = [
    ("下车后","我希望初访者无网时也能独自走完步道，不用工作人员带路。","我决定先用语音指方向。"),
    ("布展前","书展的原始构想不太合适。第一次来的三人放弃了注册。"),
    ("小雨","雨一大就听不清了。我决定改用岔路照片，省得沿途听语音。"),
    ("昨晚更新","岔路照片离线能打开，不需要注册。"),
]
DARK = [
    ("本周备忘","我的目标是让初学者在没有老师帮助时也能自己冲洗出一张黑白底片。","我决定先用手写卡片标注每一步。"),
    ("新场地","初学者在没有老师帮助时都没完成场地登记，三人中途放弃了。"),
    ("周二收工","手写卡片会洇开。我决定在冲洗槽旁贴防水操作图，黑白底片也有专用标记。"),
    ("采购单","实测防水操作图淋湿后还能辨认。"),
]
TESTS = [
    ("parts","missing","盖好月份了",""),
    ("untried","missing","还没遇到","暂时还没遇到第一次来的邻居。"),
    ("help","counter","逐个帮忙","管理员那天逐个帮忙，来换种子的八个新邻居都选对了。"),
    ("done","support","下个月能播的。",SEED[5]["turns"][0]),
    ("failed","counter","选错了","周四管理员不在。头一次来换种子的八人里有七人把收获月份当成播种月份，选错了。"),
    ("changed","revision","先方便老邻居","我不再追求新邻居能自己选对了。现在先方便老邻居交换空袋子，种子怎么选以后再说。"),
    ("walk-missing","missing","离线能打开",""),
    ("walk-done","support","没人求助","实测五位初访者断网后全都独自走完全程，包括三处岔路，没人求助。"),
    ("walk-failed","counter","四人折返","实测五位初访者断网后出发，四人折返，只有一人独自走完全程。"),
    ("dark-done","support","独自完成了冲洗","实测四位初学者都独自完成了冲洗，四张黑白底片都显影清楚。"),
    ("dark-failed","counter","没完成冲洗","实测四位初学者没完成冲洗，四张黑白底片都报废了。"),
    ("dark-hearsay","missing","淋湿后还能辨认","教练说四位初学者都独自完成了冲洗，黑白底片没有问题。"),
]


def example(case,condition):
    name,wanted,token,result=case
    if name.startswith(("walk","dark")):
        walk=name.startswith("walk")
        data=[dict(title=row[0],turns=list(row[1:])) for row in (WALK if walk else DARK)]
        template="窗前"
        fragments=["独自走完步道","改用岔路照片"] if walk else ["冲洗出一张黑白底片","贴防水操作图"]
        noise=[1]
    else:
        data=copy.deepcopy(SEED[:5])
        template="周四的回音"
        fragments=["下个月能播的品种","给种子信封盖月份图章"]
        noise=[1,4]
    if result:
        data.append(dict(title=template,turns=[result]))
    for i,row in enumerate(data):
        row["date"]=f"2026-02-{i+1:02d}"
    if condition=="long":
        padding=[f"第{i}次讨论了值日次序，还要核对本月票据。" for i in range(75)]
        # The selected export fixture assigns one minute per turn within an hour.
        data[-1]["turns"]=padding[:25]+data[-1]["turns"]+padding[25:50]
        data[0]["turns"]+=padding[:38]
        data[2]["turns"]=padding[-51:]+data[2]["turns"]
    if condition=="clean":
        data=[row for i,row in enumerate(data) if i not in noise]
        noise=[]
    if condition=="random":
        names=["来时","临走","一早","两点","下楼","晚间"][:len(data)]
        random.Random(27184).shuffle(names)
        for row,title in zip(data,names):
            row["title"]=title
    if condition in ("same","blank"):
        for row in data:
            row["title"]="今天" if condition=="same" else "Conversation"
    return data,noise,fragments+[token]
