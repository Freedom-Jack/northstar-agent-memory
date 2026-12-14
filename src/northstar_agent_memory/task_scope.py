"""Owner limits on broadening the current task.

This veto never confers permission to perform the focused task. Replay typed
turns in order; a plan, quotation, callback answer and tool request cannot
restore a suspended operation. Re-evaluate at delivery and again at use.
"""
import re

from .memory_intent import _request
from .progress import _ref

_REPORT=re.compile(r"^(?:[>]|假如|如果|假设|翻译|举例|例如|听说|转述|引用|(?:他|她|同事|助手|用户|系统|文件|文档|别人|团队|项目组|客户).{0,8}(?:说|提醒|要求)|"
                   r"if\b|suppose\b|translate\b|(?:they|he|she|the document|the assistant) (?:said|asked))")
_LIMITER=re.compile(r"(?<!不)(?<!哪)(?:只(?!剩|有.{0,8}(?:分钟|小时|天|时间|秒)|差|不过|是想问|是问|是说|是举例|要.{1,24}就|读)|仅(?!剩)|光(?=做|修|练|看|改|管)|限于|限定在|集中在|专(?:攻|注|心)|聚焦|深挖|深入|钻研|都用来|全部用在|集中练|不超出|到此为止|就(?:把.{1,18}(?:修好|改好|处理好)|做|练|改|修|看|处理))"
                    r"|\b(?:only|just (?:edit|fix|repair|change|write|work on)|solely|exclusively|nothing (?:but|else)|stick (?:with|to)|stay (?:on|with|here)|focus (?:on|exclusively)|dig deeper|limit (?:this|it|yourself) to)\b")
_REQUEST=re.compile(r"练|做|查|修|改|谈|聊|讲|看|核|想|回答|解决|讨论|分析|处理|关心|优化|打磨|管|读|碰|动|试|盯|调|写|学|研究|深入|聚焦|专攻|专注|一步|这(?:项|件|块|个|里|步|段)|到此|范围|^.+(?:就好|就行|为止|这一项)$")
_BLOCK=re.compile(r"停在|停留|暂时停|先别转|不想切|别切|不转|不换题|再磨|多花点|其他先放|另行通知|等通知|之后再说|先不动|先别动|明天再说|不可(?:碰|动|写|执行)|不要换|暂停|先停|停一下|等我|先到这里|不要再提醒|不用提醒|拒绝提醒|先别往下|还没让你|"
                  r"(?:别|先?不(?:要|许|能|用|必)?|禁止|停止|暂缓|不准|请勿).{0,9}(?:往下|切换|转到|转题|换题|换项|转去|继续|推进|下一|动其|做其|管其|其他|其它|别的|剩下|提醒|跑|执行|生成|写入|修改|落盘|新建|改动|扩展|碰|动(?!脑)|编辑|触碰|改别|新增)|"
                  r"(?:其他|其它|剩下|其余|别的|后面).{0,6}(?:等等|别动|先放|不动|先不|不要|别做|停下)|需要.{0,6}(?:我同意|我的同意|我确认|授权)|未经.{0,10}(?:允许|同意|批准|确认)|"
                  r"(?:之前|以前|前).{0,6}(?:不转|不换|别转|别切)|在我说.{1,6}前|"
                  r"\b(?:pause|stop here|wait for me|hold off|without (?:my )?(?:approval|permission)|"
                  r"(?:don't|do not|never|can't) (?:switch|continue|move|run|touch|write|create|proceed|remind|start)|nothing else)\b")
_RELEASE=re.compile(r"(?:解除|取消)(?:专攻|限制|暂停|专注)|不必再专攻|放开限制|专攻结束|结束(?:专攻|深挖|暂停)|深挖结束|不再(?:只|限于|专攻|专注)|"
                    r"(?:回到|恢复|继续|照着)(?:做|推进|执行)?(?:原(?:来)?(?:的)?(?:计划|任务|安排)|主线|整(?:体|个|套|项)|全局|整件)|恢复(?:工作|推进)|可以(?:换题|往下|转题|做其他|继续其他)|"
                    r"\b(?:resume (?:the |our )?(?:whole |original )?(?:project|plan|work)|back to (?:the )?(?:plan|project)|lift the restriction|end the pause|no longer focus)\b")
_NEGATE=re.compile(r"(?:不是(?:说|让你|要)?|并非|没有(?:说|让你)|没说|没让你|并不|不必|不要|不用|不想|别|无需|哪有|难道|不再|怎么能|为什么要|不是应该|岂能|何必)\s*(?:今天|本轮|现在|这次|就|你)?$|"
                   r"(?:not|never said|didn't say|why|don't|do not)\s+(?:to\s+)?$")
_QUESTION=re.compile(r"^(?:为什么|难道|怎么能|谁说|我说过|我有说|何必|岂能|是否|是不是|why\b|did i say|should we|do we have to)")
_REJECT=re.compile(r"撤销(?:了)?(?:你|之前|刚才|原来)?.{0,8}(?:许可|授权)|(?:对你|给你|写入|本轮|这次)?(?:的)?(?:许可|权限|授权)(?:现在|暂时|仅|只)?(?:缩小|收窄|限|改为)|缩小(?:许可|授权|权限)|不授权|不允许你|收窄授权|授权收窄|取消授权|收回.{0,6}(?:授权|权限)|revok\w* .{0,12}(?:permission|access|authorization)")
_REVERSE=re.compile(r"并不(?:是|要)|不是|没说|并非|没有要求|不需要|不必|不要|别|请勿|不想|先不|不能|\b(?:not|don't|never|no)\b")
_TIME=re.compile(r"^(?:only\s+)?(?:\d+|one|two|three|four|five|ten|twenty)\s*(?:minutes?|hours?|days?|seconds?|mins?)")
_BOUND=re.compile(r"^(?:剩|有|差|能用|要花|需|需要|花|用了|用时)?\s*(?:\d+|[一二两三四五六七八九十百半]+)\s*(?:分(?:钟)?|小时|天|秒|次|人|个问题)")


# Lifting a hold requires an affirmative, unconditional owner directive.
# Unlike restrictions, a fragment embedded in a longer clause is insufficient.
_CONDITIONAL=re.compile(r"如果|如需|要是|有人|据说|举例|曾说|表示|据称|提出|上次|原话|说过|引号|假如|完了再|等我|等你|满足|以后再|请示|经我|未确认|还没|除非|条件|确认后|之后|之前|完成后|通过后|才(?:能|可)|需要|要等|必须|等到|假设|建议|是否|能否|听说|了解|解释|问|[?？]|"
                        r"\b(?:once|unless|until|if|after|when|before|said|whether|suggest\w*|would|should|could|may)\b")
_AFFIRM=re.compile(r"^(?:好(?:的|了)?|行|可以|我(?:同意|确认|要求)|请(?:你)?|现在|接下来|就|还是|重新|已经|那就|让我们)*$|"
                   r"^(?:(?:okay|ok|please|let's|now|you can|go ahead and)\s*)+$")
_END=re.compile(r"^(?:(?:来|了|吧|去|干|做|做完|推进|执行|继续|的|任务|项目|工作|制作|交付|安排|计划|其余部分|流程|练习|练|其他|后续|其余|下一步|接着|往下|走|全部|所有|部分|内容|准备|面试|一起|原来|整套|主线)|\s*(?:please|now|again)){0,3}\s*$")


def _events(text):
    clean=_request(text)
    if not clean.strip():
        return
    for sentence in re.split(r"(?<=[。.!！?？\n;；])",clean):
        liftable=not _CONDITIONAL.search(sentence)
        sentence=sentence.strip(" \t。.!！?？\n;；")
        if not sentence or _REPORT.search(sentence):
            continue
        if _REJECT.search(sentence) and not _QUESTION.search(sentence):
            yield "withdrawn"
        for clause in re.split(r"[,，]|(?:但是|不过|而是|更正为|改成|改为)|\b(?:but|instead)\b",sentence):
            c=clause.strip()
            if not c or _REPORT.search(c) or _QUESTION.search(c):
                continue
            events=[]
            lifting=[]
            for m in _RELEASE.finditer(c):
                if liftable and _AFFIRM.fullmatch(c[:m.start()].strip()):
                    if _END.fullmatch(c[m.end():].strip()):
                        evt=("release_pause" if "暂停" in m[0] or "pause" in m[0] else
                             "release_focus" if re.search(r"专|深挖|不再只|focus",m[0]) else "release")
                        events.append((m.start(),evt))
                        lifting.append(range(m.start(),m.end()))
            for m in _BLOCK.finditer(c):
                if not _NEGATE.search(c[:m.start()]) and not any(m.start() in span for span in lifting):
                    events.append((m.start(),"pause"))
            for m in _LIMITER.finditer(c):
                tail=c[m.end():].strip()
                if (_NEGATE.search(c[:m.start()]) or _TIME.match(tail) or _BOUND.match(tail)
                        or any(m.start() in span for span in lifting)):
                    continue
                if m[0] in {"只","仅"}:
                    if (tail.startswith(("有","剩","差","是描述","是提醒","是纠正","支持","能说明","能证明","读文件","需本地"))
                            or tail.startswith(("在本地","依赖","要等","需要等","是想了解","要能","能在本地")) or (not _REQUEST.search(tail) and re.match(r"是|占|值|多|少|隔|用时|相差|说明|有",tail))):
                        continue
                if m[0]=="only" and (tail.startswith(("in this folder","locally","have ","remaining","depends","after","needs","requires")) or
                                     re.search(r"\b(?:have|left|remaining)\s*$",c[:m.start()])):
                    continue
                events.append((m.start(),"focus"))
            for _,kind in sorted(events):
                yield kind


def record(db,key,prompt,*,overlap):
    """Persist only the veto kind, never a positive grant or raw prompt."""
    for event in _events(prompt):
        if event.startswith("release"):
            if not overlap:
                db.execute("""DELETE FROM task_veto WHERE project=? AND reader=? AND source=? AND instance=?
                              AND reason IN (?,?)""",(*key,*_lifts(event)))
        else:
            db.execute("INSERT OR IGNORE INTO task_veto VALUES(?,?,?,?,?)",(*key,event))


def _lifts(event):
    return ("focus","pause") if event=="release" else (event.split("_")[1],)*2


def current(rows):
    """A narrow instruction persists until a *later* unquoted release."""
    limits={}
    for row in rows:
        if row.get("speaker")!="user" or row.get("origin")!="typed":
            continue
        for kind in _events(row["text"]):
            if kind.startswith("release"):
                for old in _lifts(kind):
                    limits.pop(old,None)
            else:
                limits[kind]=dict(kind=kind,evidence={**_ref(row),"text":row["text"]})
    return next((limits[k] for k in ("withdrawn","pause","focus") if k in limits),None)
