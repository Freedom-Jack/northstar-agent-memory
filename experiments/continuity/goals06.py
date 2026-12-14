"""06 synthetic speech and scoring key. Do not pass annotations to the importer."""
from pathlib import Path
import json

HERE=Path(__file__).resolve().parent


def visit(title,*turns):
    return dict(title=title,turns=turns)


ORIGIN=visit("夜班交接",
    ["我想让第一次值夜班的人不用问人就能独立找对寄存的画筒。还要保证同一个画筒不会被拿走两次。","这件工作打算叫什么名字？"],
    ["白露寄存架。","我建议夜里锁上柜门。"])
OTHER=visit("夜班交接",
    ["白露展陈架，我希望第一次来的观众自己认出画家的笔名。","给他们看样画吧。"],
    ["白露展陈架实测六位观众全都说对了笔名。","知道了。"])
TRIAL=visit("值班本",
    ["白露寄存架改用挂签，因为粉笔字一擦就没了。","试了吗？"],
    ["白露寄存架实测，六人都独自找对了画筒。","真不错。"])
CORRECTED=visit("再看一遍",
    ["白露寄存架那次回看录像，更正为只有四人独自找对画筒，另两人跟着我走。还有一个画筒被拿走了两次。","明白。"])


def cases():
    same=dict(question="白露寄存架符合一开始的构想吗？",must=["独立找对寄存的画筒","同一个画筒不会被拿走两次",
              "白露寄存架。","粉笔字一擦就没了","只有四人独自找对画筒","被拿走了两次"])
    return [
        dict(name="G01",visits=[ORIGIN,TRIAL,CORRECTED],avoid=[],**same),
        dict(name="G02",visits=[ORIGIN,OTHER,TRIAL,CORRECTED],avoid=["说对了笔名"],**same),
        dict(name="G03",question="纸鸢夜游做出来的东西，是否符合最初的构想？",visits=[
            visit("下班路上",["纸鸢夜游，我希望初来的人不用举起手机，也能独自走到下一处摊位。不能把前一个摊主的最后一句话打断。","希望看什么迹象？"]),
            visit("晚场",["纸鸢夜游实测七人独自走到下一个摊位，三人没有听清摊主的最后一句话。","收到。"]),
            visit("晚场",["纸鸢夜市的缴费终端实测七人都扫错码。","收到。"])],
             must=["不用举起手机","也能独自走到下一处摊位","最后一句话打断","七人独自走到","三人没有听清"],avoid=["扫错码"]),
        dict(name="G04",question="Does June Ledger match the original idea?",visits=[
            visit("Plan",["I want a new clerk to locate a parcel without asking. They must also leave the seal intact.","What would you like to call this project?"],
                        ["June Ledger.","I suggest printing a red arrow."]),
            visit("After closing",["June Ledger: I observed five clerks find the parcel unassisted. Two broke the seal.","Thanks."]),
            visit("Plan",["June Lantern: I saw five visitors find the lamps.","Noted."])],
             must=["to locate a parcel","leave the seal intact","June Ledger.","five clerks find the parcel","Two broke the seal"],avoid=["find the lamps"]),
        dict(name="G05",question="落花点名簿是不是符合我的构想？",visits=[
            visit("未命名",["我希望参与者自己交回表格。","不妨叫落花点名簿。"],
                        ["名字以后再定。","记下了。"]),
            visit("未命名",["落花点名簿那次三人独自找对了领队。","明白。"])],
             must=[],avoid=["三人独自找对了领队"]),
        dict(name="G06",question="白露寄存架做得符合最初的构想吗？",visits=[
            ORIGIN,visit("另个场馆",["我想让新人自己测量画框长度。","打算取什么名字？"],["白露寄存架。","好。"]),TRIAL],
             must=[],avoid=["六人都独自找对了画筒"]),
    ]


if __name__=="__main__":
    print(json.dumps(cases(),ensure_ascii=False,indent=2))
