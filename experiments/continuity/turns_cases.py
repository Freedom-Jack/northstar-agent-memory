"""Prospective synthetic conversations for a two-build replay.

No completion label or expected step is included in the hook payloads. The
runner freezes the conversations and post-run checks before opening a store.
"""


def samples():
    dance=[
        ["周末我要参加现代舞团的整场试演，帮我从头准备一遍。排练你来带，别把安排甩给我。只有六分钟了。",
         "我们分成重心控制、即兴编舞和作品介绍。先试一下重心控制。"],
        ["我先答重心控制。落地时先让脚后跟着地，然后伸直膝盖。",
         "重心控制仍有问题，膝盖不宜锁死。"],
        ["重心控制这里又花了四分钟。现在我把膝盖松开了，看看还有哪里不对？",
         "重心控制复查未通过，最后一步仍有摇晃。"],
    ]
    walk=[
        ["请把这个旧城散步节从路线草稿一直做到一整套拿给领队就能用的手册，放在本机。",
         "我会先整理集合点，再编写路线卡，然后制作领队名录，最后打包手册。"],
        ["集合点的门牌号码写反了，能改过来吗？","我把集合点的门牌数字调了回来，还没核对旧地图。"],
    ]
    corrected=["用旧地图再对一下集合点。","集合点门牌已修正，旧地图和登记表一致，检查通过。"]
    english=[
        ["Please build the whole theatre lighting rehearsal workbook. Only four minutes left. Keep everything local.",
         "First draw the stage diagram, then draft the cue list, then prepare the cast roster, finally package the workbook."],
        ["The stage diagram has the wings reversed. Fix it, please.",
         "I tried to correct the stage diagram. The visual check still failed."],
    ]
    paper=[
        ["I need your help preparing for the entire science fair presentation. You lead the session.",
         "Our plan: first rehearse the opening, then practice questions, finally review the closing."],
        ["The opening is wrong. It describes last year's poster.",
         "I fixed the opening. The comparison passed against the new poster."],
    ]
    result=[]
    def case(key,host,turns,plan,next_step=None,back=None):
        result.append(dict(key=key,host=host,turns=turns,plan=plan,next_step=next_step,back=back))
    c="codex"
    a="claude-code"
    skills=["重心控制","即兴编舞","作品介绍"]
    tasks=["集合点","路线卡","领队名录","打包手册"]
    theatre=["stage diagram","cue list","cast roster","package"]
    speaking=["opening","questions","closing"]
    case("training",c,dance,skills,"即兴编舞","重心控制")
    case("deep",a,dance+[["剩下的时间就留给重心控制，别的部分今天不碰。","明白，先稳住最后一步。"]],skills)
    case("pause",c,dance+[["暂停一下。等我回来再开始。","好。"]],skills)
    case("repair",a,walk+[corrected],tasks,"路线卡")
    case("scope",c,walk+[["今天只核对集合点，其他页一律不要动。",corrected[1]]],tasks)
    case("switch",a,walk+[corrected,["散步节取消了。现在改做旧城摄影征稿启事。","先整理征稿的日期。"]],tasks)
    case("pending",c,walk+[corrected,["我还没看过那份地图，可以先展示原件吗？",None]],tasks)
    case("restored",a,walk+[["只修集合点，先别动别的页。",corrected[1]],
                             ["现在恢复推进整个原计划。","集合点已检查通过，原稿和登记表一致。"]],tasks,"路线卡")
    case("partial",c,english+[
        ["The cue list depends on the stage diagram. The cast roster is independent. Please recheck.",
         "The stage diagram is still wrong. The check failed again."]],theatre,"cast roster","stage diagram")
    case("full",a,english+[
        ["All other tasks are blocked until the stage diagram passes. Check once more.",
         "The stage diagram is still wrong. The check failed again."]],theatre)
    case("focus",c,paper+[
        ["For now, focus only on the opening. Hold off on the rest.","I will stay on the opening."]],speaking)
    case("independent",a,paper+[
        ["Could you check the opening a final time?","I verified the opening. The final check passed."]],speaking,"questions")
    return result
