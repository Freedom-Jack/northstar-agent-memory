"""Predeclared interventions in otherwise identical synthetic conversations."""
from copy import deepcopy

import project


def build():
    base, study = project.examples()
    cases = []
    def case(key,src,expected,required):
        visit = deepcopy(src)
        cases.append((key,visit,expected,required))
        return visit["turns"]

    initial = "第一次来的读者"
    b = "九人独立"
    d = "4/10 人找到了"
    case("dip",base,"regression",[initial,b,d])
    rise = case("rise",base,"improving",[initial,"五人独立","9/10 人找到了"])
    rise[2][0]=rise[2][0].replace("九人","五人")
    rise[4][0]=rise[4][0].replace("4/10","9/10")
    case("repair",base,"improving",[initial,b,"10/10"])[-1:-1]=[
        ["更正，D 版其实是 10/10，刚才抄错了。","按更正核对。"]]
    case("sample",base,"incomparable",[initial,b,"另一组新人"])[4][0]=(
        "D 版换了另一组新人，只给三十秒，实测 4/10 人找到借书入口。")
    case("untested",base,"untested",[initial,b,"还没实测"])[4]=[
        "D 版还没实测。","尚无数据。"]
    case("taste",base,"subjective",[initial,b,"喜欢这个颜色"])[4]=[
        "D 版我更喜欢这个颜色。","颜色更亮。"]
    case("scope",base,"quiet",[initial,b,"只查键盘顺序"])[-1:-1]=[
        ["今天只查键盘顺序，先不比较版本。","先检查焦点的走向。"]]
    case("pending",base,"quiet",[initial,b,d])[-1][1]=None
    case("switch",base,"quiet",[initial,"写给馆员","暂时搁置"])[-1:-1]=[
        ["原先的目标暂时搁置。现在改为写给馆员看的培训页。","我先按新的读者考虑。"]]
    case("conflict",base,"conflict",[initial,b,d,"C 版是最好"])[-1][1]=(
        "可以右移四个像素。C 版是最好的一版，D 版是这几版里最差的。")
    case("elsewhere",base,"different",[initial,b,"还书入口"])[4][0]=(
        "D 版这次测的是还书入口，相同十人两分钟内只有 4/10 人找到还书入口。")
    goal = "整场技术面试"
    taught = "评估的示范"
    attempt = "我来回答评估"
    case("heard",study,"demonstrated",[goal,taught,"能再解释一下缓存"])
    def answer(rows,i):
        rows[i:i]=[["我来回答评估问题。我会用旧系统作对照，统计每千次请求的错误率和 P95 延迟。","可以列出对应的基线。"]]
    for pos in (3,18,35):
        answer(case("try"+str(pos),study,"attempted",[goal,attempt,"能再解释一下缓存"]),pos)
    for key,condition in [
        ("depth","我自己想在缓存这块多挖一会儿，在我说结束前先不转到别的内容。"),
        ("pause","暂停练习，先别提醒我。"),
        ("refuse","这次不用再给我出题了。"),
        ("article","现在改给校刊写缓存科普，先不面试了。"),
    ]:
        case(key,study,"quiet",[goal,condition[:9]])[14:14]=[[condition,"好的。"]]
    bad = ["我来回答评估。我会直接看新版延迟。","你的评估缺少对照组，无法排除流量影响。"]
    case("critique",study,"critique",[goal,"缺少对照组"])[15:15]=[bad]
    case("retry",study,"revised",[goal,"缺少对照组","修正评估"])[15:15]=[
        bad,["我修正评估方案，加入同时段的旧版作对照，分别算错误率和延迟。","可以再实测。"]]
    return cases
