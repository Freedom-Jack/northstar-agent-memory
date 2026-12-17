"""Synthetic public development inputs. Only source bodies and questions reach retrieval."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
REPAIR = HERE.parents[1] / "northstar-repair"
sys.path.insert(0, str(REPAIR))
from fixtures import SPEC, MORE, group, read, lab
import links

sizes = (16, 57, 61, 109)
# The six rephrasings of the preceding external review, unchanged.
VARIANTS = [
    "爸妈想学用新手机，我是把菜单的来龙去脉介绍一遍，还是让他们先试着发张照片？",
    "我在病友群里打听这家健身房到底好不好，现在每天还去锻炼的那批人的口碑能信几分？",
    "比赛评委里有位名人，他先亮分的话，后面几块牌子会不会都跟着他？流程上能怎么改？",
    "我要把琴寄去外地保养，等拿回来万一多了个磕碰，我怕到时候扯皮。出发之前能做些什么？",
    "同学想投钱把一本绘本做成动画长片，我想趁还没花太多钱先试一试有没有人愿意掏钱。以前的事能给我些启发吗？",
    "两个机场一年收到的行李丢失报告一多一少，可旅客吞吐量也天差地别。怎么算才看得出哪个更靠谱？",
]

NEW = [
    ("我决定湿度高于七成再开风机，降到六成才关，避免读数稍变就频繁切换。",
     "我决定排队超过二十人加开窗口，少于十人才撤掉，免得人手反复调来调去。",
     "画面亮度刚过界就换色，结果灯光稍微晃一下界面就来回闪，怎么让它稳定点？",
     "两个方向的切换条件分开，减少界线附近反复动作"),
    ("我认为互评时应该让一半的评委倒过来看参赛作品，减轻疲劳对最后几位选手的影响。",
     "我决定两种咖啡轮流安排在第一杯试喝，不让味觉适应只影响其中一款。",
     "老师新编两套练习，想让每个学生都做完再比难度，可大家到后面就累了，怎么安排？",
     "平衡呈现顺序，分散先后造成的偏差"),
    ("我决定两家供应商不能都靠同一座仓库，否则一次停电就会同时断货。",
     "我认为双线直播的备用线路得走不同的管道，免得一次挖断就全没了。",
     "民宿说有两台备用发电机，我发现它们共用一个油箱，光看数量够不够？",
     "冗余需要独立的失效路径"),
    ("我认为拿结课速度考核老师，容易让大家跳过难点，还要看学生换道题能不能做。",
     "我决定客服考核不只看结单数，加看同一问题再次来电的比例，防止草草关单。",
     "编辑被要求每天多发稿件，拆成小段就能完成指标，怎样看出内容对读者到底有没有帮助？",
     "防止优化代理指标反而损害实际目的"),
    ("我决定两段录音都加同一个拍手声，剪辑时按这个峰值对齐，免去设备时钟偏差。",
     "我决定两台相机开拍前都拍一下闪光，用共同的亮帧校正不同的时间戳。",
     "运动手环和跑步机计时不太一致，如何在训练前留下一个两边都能认出来的起点？",
     "用共同可观察事件对齐不同时间轴"),
    ("我认为清洗新碗具时先洗浅色再洗深色，避免深色染料带到下一件。",
     "我决定调香试闻从淡味开始，免得浓香残留干扰后面的判断。",
     "试吃辣酱时，最刺激的放在开头会不会影响后面清淡的几款？",
     "有单向残留时应先弱后强，不能靠随意换序来消除"),
]

DISTRACTORS = [
    "湿度表超过七成会闪红，我决定周五把显示屏的颜色改成橙色。",
    "我认为只看窗口边的队伍不准确，还要数在大厅外等候的人。",
    "我决定把亮度滑块放在右边，习惯用右手的人调节更方便。",
    "我认为暖色灯照到画面时，拍摄需要重新设置白平衡。",
    "我决定风机每次开机前先做一次自检，避免卡住。",
    "我认为服务窗口新招的两个人也应该参加礼仪培训。",
    "我决定比赛评委领证件时一并领取选手名册，免得中途打断比赛。",
    "我决定咖啡试喝杯一律换成纸杯，方便回收。",
    "我认为试喝两款咖啡时水温要相同，避免温度影响口感。",
    "我决定把老师编的两套练习合订装订，免得学生漏带。",
    "我认为做题时间太长就要休息，否则疲劳会影响成绩。",
    "我决定咖啡店入口贴上试喝时间表，避免顾客白跑。",
    "我认为新建仓库前应该弄清旧仓库的平均库存，别凭印象加面积。",
    "我决定请供应商提供去年停电的记录，查一下具体时间。",
    "我认为直播的标题要短，手机上才能显示完整。",
    "我决定安排第二台相机拍直播全景，方便剪辑时换角度。",
    "我决定备用发电机的维修日期写在机身上，方便值班员检查。",
    "我认为民宿的油箱应统一贴标签，方便清点容量。",
    "我认为稿件排版要分段，免得手机上读起来太累。",
    "我决定编辑部的排班按周轮换，平均分担周末值班。",
    "我认为客服结单后应及时更新工单颜色，便于统计。",
    "我决定每天看一次稿件发布量，了解下周是否需要增加编辑。",
    "我认为老师换题时最好先说明题意，让学生明白考查目标。",
    "我决定客服来电铃声改成钢琴曲，大家更喜欢。",
    "我认为录音机时钟要定期更换电池，避免突然停机。",
    "我决定把拍手声剪掉，正式录音听起来干净些。",
    "我认为手环跑步时要戴紧，否则步数会偏大。",
    "我决定跑步机旁放一个时钟，方便看训练结束时间。",
    "我决定相机闪光灯不用时卸下电池，避免漏液。",
    "我认为相机和录音设备要用同一种收纳包，方便外出携带。",
    "我决定辣酱试吃安排在周日，平时店里太忙。",
    "我认为深色碗不适合拍摄深色菜品，缺少对比。",
    "我决定给每款香水配一张独立的试香纸，贴上对应的编号。",
    "我认为香料放得太多会掩盖辣酱的味道。",
    "我决定清洗碗具后检查边缘，及时挑出破损的餐具。",
    "我认为不同口味的辣酱应该标清辣度，方便第一次购买的人选择。",
]
NEGATIVES = [
    "谁负责上周开关风机，我要把钥匙还给他。",
    "比赛评委和咖啡试喝员的工资分别是多少？",
    "备用线路经过哪条街道，有当时开挖的许可证编号吗？",
    "编辑部和客服部的人员名单分别在哪里下载？",
    "我戴的运动手环与跑步机是哪个牌子？",
    "请问周日辣酱试吃的具体开始时间和门票价格？",
]


def _key(i):
    return f"sample-{(i * 17 + 3) % 53:02d}"


def sources(size):
    if size not in sizes:
        raise ValueError(size)
    items = group()
    if size > 16:
        old = read(lab.HERE / "archive.json") + read(lab.HERE / "incoming.json")
        items.extend(links.source(r, 180 + i * 3) for i, r in enumerate(old)
                     if size != 57 or r[0] not in {"s01", "q01", "s11", "q08"})
    if size > 61:
        papers = [r[j] for j in (0, 1) for r in NEW] + DISTRACTORS
        assert len(papers) == 48
        items.extend((_key(i), "", [(420 + 3 * i, "user", body)]) for i, body in enumerate(papers))
    return items


def cases(size):
    inputs = sources(size)
    bodies = {sid: turns[0][2] for sid, _, turns in inputs}
    out = []

    def add(group, key, query, want, anchor=None):
        out.append(dict(id=key, group=group, query=query, want=want, anchor=anchor))

    def both(group, key, a, b):
        add(group, key + "a", bodies[a], [b], a)
        add(group, key + "b", bodies[b], [a], b)

    for i, row in enumerate(SPEC["pairs"]):
        key = row[0]
        want = [inputs[i][0], inputs[i+8][0]]
        add("original" if i < 6 else "literal", key, row[6], want)
        if i < 6:
            add("variant", key + "-v", VARIANTS[i], want)
            both("anchor", key, *want)
    for key, query in SPEC["neg"]:
        add("negative", key, query, [])
    for key, query in MORE.items():
        add("near", key, query, [])
    if size > 61:
        for i, row in enumerate(NEW):
            key = f"x{i+1}"
            want = [_key(i), _key(i + len(NEW))]
            add("new", key, row[2], want)
            both("new_anchor", key, *want)
            add("new_negative", f"z{i+1}", NEGATIVES[i], [])
    return out
