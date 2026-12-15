"""Owner limits on broadening the current task.

This veto never confers permission to perform the focused task. Replay typed
turns in order; a plan, quotation, callback answer and tool request cannot
restore a suspended operation. Re-evaluate at delivery and again at use.
"""
from hashlib import sha256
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
_NEGATE=re.compile(r"(?:不是(?:说|让你|要)?|并非|没有(?:说|让你)|没说|没让你|并不|不必|不要|不用|不想|别|无需|哪有|难道|不再|怎么能|为什么要|不是应该|岂能|何必)\s*(?:今天|本轮|现在|这次|就|你)?$|"
                   r"(?:not|never said|didn't say|why|don't|do not)\s+(?:to\s+)?$")
_QUESTION=re.compile(r"^(?:为什么|难道|怎么能|谁说|我说过|我有说|何必|岂能|是否|是不是|why\b|did i say|should we|do we have to)")
_REJECT=re.compile(r"撤销(?:了)?(?:你|之前|刚才|原来)?.{0,8}(?:许可|授权)|(?:对你|给你|写入|本轮|这次)?(?:的)?(?:许可|权限|授权)(?:现在|暂时|仅|只)?(?:缩小|收窄|限|改为)|缩小(?:许可|授权|权限)|不授权|不允许你|收窄授权|授权收窄|取消授权|收回.{0,6}(?:授权|权限)|revok\w* .{0,12}(?:permission|access|authorization)")
_TIME=re.compile(r"^(?:only\s+)?(?:\d+|one|two|three|four|five|ten|twenty)\s*(?:minutes?|hours?|days?|seconds?|mins?)")
_BOUND=re.compile(r"^(?:剩|有|差|能用|要花|需|需要|花|用了|用时)?\s*(?:\d+|[一二两三四五六七八九十百半]+)\s*(?:分(?:钟)?|小时|天|秒|次|人|个问题)")


# Lifting a hold requires an affirmative, unconditional owner directive.
# Unlike restrictions, a fragment embedded in a longer clause is insufficient.
_CONDITIONAL=re.compile(r"如果|如需|要是|有人|据说|举例|曾说|我说|说的是|表示|据称|提出|上次|原话|说过|引号|假如|完了再|等我|等你|满足|以后再|请示|经我|未确认|还没|除非|条件|确认后|之后|之前|完成后|通过后|才(?:能|可)|需要|要等|必须|等到|假设|建议|是否|能否|听说|了解|解释|问|[?？]|"
                        r"\b(?:once|unless|until|if|after|when|before|said|whether|suggest\w*|would|should|could|may)\b")
_AFFIRM=re.compile(r"^(?:好(?:的|了)?|行|可以|我(?:同意|确认|要求)|请(?:你)?|现在|接下来|就|还是|重新|已经|那就|让我们)*$|"
                   r"^(?:(?:okay|ok|please|let's|now|you can|go ahead and)\s*)+$")
_DIRECTIVE_END=re.compile(r"(?:了|吧|现在|来|继续|走|往下|推进|执行|做完|做|下去){0,3}$")
_TARGET=r"(?:(?:原来|原先|原有|原定|原|之前|整个|整套|完整|总体|全部|整体|全局)的?){1,4}(?:计划|安排|任务|项目|工作|流程|练习|面试)"
_RESUME=re.compile(
    r"(?:回到|回归|恢复|继续|重回|照着?|按)(?:做|推进|执行|办理)?(?:"+_TARGET+r"|主线|整体|全局|整件事)|"
    r"(?:恢复|重新开始)(?:工作|推进|执行)|"
    r"(?:resume|(?:go )?back to) (?:the |our )?(?:(?:whole|full|original|overall|entire|initial) ){0,3}(?:project|plan|work|schedule|task|practice)")
_UNFOCUS=re.compile(
    r"(?:the |our )?(?:exclusive )?focus (?:is over|has ended)|"
    r"(?:不用|无需|不必)再只(?:盯着|专注于|处理|关注|专攻)[^,。!?;只仅不别改而再]{1,32}?(?=了$)|"
    r"(?:(?:解除|取消|放开|结束)(?:此前的|之前的)?(?:专攻|限制|专注|深挖)|"
    r"(?:专攻|专注|深挖|限制)(?:已|已经)?(?:结束|取消|解除)|不必再专攻|不再(?:限于|专攻|专注)|"
    r"可以(?:换题|往下|转题|做其他|继续其他)|lift the restriction|end the focus|no longer focus)")
_UNPAUSE=re.compile(r"(?:解除|取消|结束)暂停|暂停(?:结束|取消|解除)|end the pause|unpause")
# A work precondition is satisfied by evidence about an object. An owner
# approval or an instruction to pause always stays on the control path.
_OTHER_STEPS=r"(?:(?:nothing else|no (?:other|further) (?:steps?|work|tasks?)) (?:may|can|should|must) (?:start|begin|proceed|move(?: forward)?)|(?:everything else|the rest|all (?:other|remaining) (?:work|steps|tasks)) (?:must |should )?wait)"
_READY=r"(?P<name>[^,.;!?\n]{1,100}?) (?:is |are |has |have |gets? )?(?:ready|done|complete|completed|checked|fixed|verified|pass(?:es|ed)?)(?: (?:the )?(?:tests?|checks?|review|validation))?"
_BEFORE=re.compile(r"(?:until|before) "+_READY+r",? "+_OTHER_STEPS,re.I)
_UNTIL=re.compile(_OTHER_STEPS+r" until "+_READY,re.I)
_WAIT_FOR=re.compile(
    r"(?P<name>[^,，。!?\n]{1,60}?)(?:完成|通过(?:检查|核验|复核|测试|校验|验证)?|修好|就绪|核实|核对完)(?:之)?前[,，]?"
    r"(?:全部|其他|其余|后续|别的)(?:工作|任务|部分|步骤|的)?(?:都)?(?:先)?(?:不许|禁止|不要|不能|不准|先别|别|不)(?:动|开始|做|推进|继续|执行)")
_PERSONAL=re.compile(r"我|你|批准|允许|许可|同意|授权|等通知|\b(?:i|we|you|permission(?! (?:slips?|forms?)\b)|approval|consent|authorization|pause)\b",re.I)
_OTHER_SCOPE=re.compile(r"(?:在我说.{1,6}前.{0,8})?(?:别|不|先别|先不|不要)(?:切换|转到|转题|转去|换题|转|切)|(?:别动|不碰|不动|别碰|不做|先放|别做|别管).{0,3}(?:其他|其它|另外|其余|别的)|"
                        r"(?:其他|其它|其余|别的).{0,8}(?:别动|不动|先放|别碰|别做)|"
                        r"\b(?:nothing else|leave (?:everything else|the rest)(?: alone)?|(?:don't|do not) touch anything else)\b")
_PARTS=re.compile(r"[,，]|(?:但是|不过|而是|更正为|改成|改为)|\b(?:but|instead)\b")


# An owner's sign-off and a technical result are orthogonal. Only a
# matching, first-person sign-off may remove the former, never the latter.
_APPROVAL_OBJECT=r"(?P<object>[^,，。!?;\n]{1,90}?)"
_PERSONAL_WAIT=(
    re.compile(r"until i (?:approve|accept|sign off on) "+_APPROVAL_OBJECT+r",? "+_OTHER_STEPS),
    re.compile(_OTHER_STEPS+r" until i (?:approve|accept|sign off on) "+_APPROVAL_OBJECT),
    re.compile(r"(?:在|要?等)?我(?:亲自|本人)?(?:确认|验收|批准|认可)"+_APPROVAL_OBJECT+
               r"(?:之)?前,?(?:其他|其余|后续|别的|剩下的)(?:工作|部分|步骤|任务|的)?(?:都)?(?:先)?(?:不准|不要|不能|不许|先别|别|不)(?:动|开始|做|继续|推进|执行)"),
    re.compile(r"(?:(?:其他|其余|后续|剩下的)(?:工作|步骤|任务|的)?(?:都)?)?(?:必须|先|需要|请)?等我(?:亲自)?(?:确认|批准|验收)"+
               _APPROVAL_OBJECT+r"(?:之后|以后|后)?,?(?:才|再)(?:能|可以)?(?:继续|开始|推进|动手|做)(?:(?:其他|其余|剩下的|后续)(?:工作|步骤|任务|部分|的|页)?)?"),
)
_SIGNED=(
    re.compile(r"i (?:approve|accept|sign off on|(?:have |hereby )?(?:approved|accepted|signed off on)) "+_APPROVAL_OBJECT),
    re.compile(r"我(?:已经|已|现在|本人)?(?:批准|认可|确认通过)(?:了)?"+_APPROVAL_OBJECT),
    re.compile(r"我(?:已经|已|现在|本人)?(?:确认|验收)"+_APPROVAL_OBJECT+r"(?:通过|无误|合格|可以了)"),
)
_ACCEPTED=re.compile(_APPROVAL_OBJECT+r"我(?:已经|已|亲自)?(?:验收|核对|检查)(?:过了|好了|完了),"
                     r"(?:没(?:有)?问题|无误|合格|通过了?)(?:,(?:请|可以)?继续(?:吧|做吧|推进)?)?")
_REPAIR_PREFIX=(
    re.compile(r"([^,]{1,60}?)(?:改完|修好|修完|改好|修正)(?:之)?后,(.+)"),
    re.compile(r"(?:after (?:you )?|once you )(?:fix|repair|correct|revise)(?:ing)? (?:the )?([^,]{1,60}?),\s*(.+)"),
    re.compile(r"(?:after|once) (?:the )?([^,]{1,60}?) (?:is|has been) (?:fixed|repaired|corrected|revised),\s*(.+)"),
)
# Sign-off takes stronger evidence than the act of inspecting something.
# Check the complete utterance before splitting it into commands: a later
# correction, rejection or doubt can qualify the earlier words.
_DISPUTED=re.compile(
    r"不|未|否|没|待定|待核|存疑|有误|错|失败|撤回|收回|取消|拒绝|更正|其实|不过|但|暂缓|[?？]|"
    r"\b(?:no|not|never|didn't|don't|cannot|failed?|fails?|reject\w*|withdraw\w*|revok\w*|"
    r"pending|uncertain|unless|except|however|but|mistake|correction|error|wrong|probably|maybe|tentative\w*)\b")
_WAIT_FOR_OWNER=re.compile(
    r"(?:等我|在我|必须由我|需要我|要我|经我|直到我)(?:亲自|本人)?(?:确认|批准|签字|验收|同意|认可)|"
    r"\b(?:until i (?:approve|accept|sign off)|(?:requires?|await(?:ing)?|wait for|without) my (?:approval|sign.off|confirmation))\b")


def _object(forms,clause):
    for form in forms:
        if match:=form.fullmatch(clause):
            obj=re.sub(r"^(?:the |这(?:个|些|项|份))","",match["object"].strip())
            return "approval:"+obj if obj else None
    return None


def _reason(instance,event):
    if not event.startswith("approval:"):
        return event
    # An opaque comparison key, scoped to this conversation instance.
    return "approval:"+sha256((instance+"\0"+event).encode()).hexdigest()


def prerequisite(sentence):
    """Return the prerequisite phrase only for a fully bound blanket condition."""
    sentence=sentence.strip(" \t。.!！?？\n;；")
    if _PERSONAL.search(sentence):
        return None
    for form in (_BEFORE,_UNTIL,_WAIT_FOR):
        if hit:=form.fullmatch(sentence):
            return hit["name"].strip()
    return None


def _release(c):
    # Requiring an imperative across the *entire* clause avoids cancelling
    # a pause on a mention, a conditional offer or an account of past work.
    for form,kind in ((_UNPAUSE,"release_pause"),(_UNFOCUS,"release_focus"),(_RESUME,"release")):
        match=form.search(c)
        if not match:
            continue
        prefix=c[:match.start()].strip()
        if kind=="release" and match[0].startswith(("按","照")):
            prefix=re.sub(r"(?:其余|其他|剩下的)(?:部分|工作|步骤|任务)$","",prefix)
        if not _AFFIRM.fullmatch(prefix):
            continue
        tail=c[match.end():].strip()
        if not (_DIRECTIVE_END.fullmatch(tail) or tail in {"now","please","again"}):
            continue
        if kind=="release":
            if match[0].startswith(("按","照")) and not tail:
                continue
            # Resuming the broader plan lifts focus only. A separate pause
            # needs its own restart and a withdrawal is never reversible here.
            if match[0] in {"恢复工作","恢复推进","恢复执行","重新开始工作","重新开始执行","resume work"}:
                return "release_pause"
            return "release_focus"
        return kind
    return None


def _clauses(text):
    clean=_request(text)
    can_sign=not _DISPUTED.search(clean)
    for sentence in re.split(r"(?<=[。.!！?？\n;；])",clean):
        liftable=not _CONDITIONAL.search(sentence)
        sentence=sentence.strip(" \t。.!！?？\n;；")
        if not sentence or _REPORT.search(sentence):
            continue
        personal=_object(_PERSONAL_WAIT,sentence)
        # Bind an introductory repair clause only to its own sign-off.
        # A second object or a different precondition keeps the generic veto.
        if not personal:
            for form in _REPAIR_PREFIX:
                if lead:=form.fullmatch(sentence):
                    bound=_object(_PERSONAL_WAIT,lead[2])
                    if bound=="approval:"+lead[1]:
                        personal=bound
                    break
        if personal:
            yield personal,sentence
            continue
        # A verdict can follow the act of checking. Consume this tightly
        # bound pair as a unit, never treat a bare reassurance as consent.
        if clean.strip(" \t。.!！\n;；")==sentence and (match:=_ACCEPTED.fullmatch(sentence)):
            if not _DISPUTED.search(match["object"]) and not _CONDITIONAL.search(match["object"]):
                yield "release_approval:"+match["object"],sentence
                continue
        if _WAIT_FOR_OWNER.search(sentence) and not _QUESTION.search(sentence):
            yield "approval",sentence
        if prerequisite(sentence):
            yield "dependency",sentence
            continue
        if _REJECT.search(sentence) and not _QUESTION.search(sentence):
            yield "withdrawn",sentence
        for clause in _PARTS.split(sentence):
            c=clause.strip()
            if not c or _REPORT.search(c) or _QUESTION.search(c):
                continue
            if liftable and can_sign and (signed:=_object(_SIGNED,c)):
                yield "release_"+signed,c
                continue
            if liftable and (kind:=_release(c)):
                yield kind,c
                continue
            yield "speech",c
            events=[]
            other=_OTHER_SCOPE.search(c)
            if other and not _NEGATE.search(c[:other.start()]):
                events.append((other.start(),"focus"))
            for m in _BLOCK.finditer(c):
                if other and m.start()<other.end() and m.end()>other.start():
                    continue
                if not _NEGATE.search(c[:m.start()]):
                    events.append((m.start(),"pause"))
            for m in _LIMITER.finditer(c):
                tail=c[m.end():].strip()
                if _NEGATE.search(c[:m.start()]) or _TIME.match(tail) or _BOUND.match(tail):
                    continue
                if m[0] in {"只","仅"}:
                    if (tail.startswith(("有","剩","差","是描述","是提醒","是纠正","支持","能说明","能证明","读文件","需本地"))
                            or tail.startswith(("在本地","依赖","要等","需要等","是想了解","要能","能在本地"))
                            or (not _REQUEST.search(tail) and re.match(r"是|占|值|多|少|隔|用时|相差|说明|有",tail))):
                        continue
                if m[0]=="only" and (tail.startswith(("in this folder","locally","have ","remaining","depends","after","needs","requires")) or
                                     re.search(r"\b(?:have|left|remaining)\s*$",c[:m.start()])):
                    continue
                events.append((m.start(),"focus"))
            for _,kind in sorted(events):
                yield kind,c


def _events(text):
    return (kind for kind,_ in _clauses(text) if kind not in {"speech","dependency"})


def work_request(text):
    """Use the same interpretation for task switches, release and eligibility.

    Do not feed a control, e.g. a cancelled limit, into goal-change detection.
    A dependency in the future tense is not a completion assertion.
    """
    parts=list(_clauses(text))
    speech=_request(text)
    for kind,clause in parts:
        if kind.startswith(("release","approval:")) or kind=="dependency":
            speech=speech.replace(clause," ",1)
    return speech,any(k.startswith("release") for k,c in parts),any(k=="dependency" for k,c in parts)


def record(db,key,prompt,*,overlap):
    """Keep only named vetoes and scoped digests, never permissions or text."""
    for event in _events(prompt):
        if event.startswith("release"):
            if not overlap:
                cleared=db.execute("""DELETE FROM task_veto WHERE project=? AND reader=? AND source=? AND instance=?
                                     AND reason=?""",(*key,_reason(key[3],_lift(event)))).rowcount
                if cleared:
                    # Reconsider an unchanged plan exactly once after the owner
                    # actually lifts a veto. A repeated "continue" isn't a reset.
                    db.execute("""UPDATE course_notice SET last_signal='',used=-1
                                  WHERE project=? AND reader=? AND source=?""",key[:3])
        else:
            db.execute("INSERT OR IGNORE INTO task_veto VALUES(?,?,?,?,?)",(*key,_reason(key[3],event)))


def _lift(event):
    return event.removeprefix("release_")


def current(rows):
    """A narrow instruction persists until a *later* unquoted release."""
    limits={}
    for row in rows:
        if row.get("speaker")!="user" or row.get("origin")!="typed":
            continue
        for kind in _events(row["text"]):
            if kind.startswith("release"):
                limits.pop(_lift(kind),None)
            else:
                limits[kind]=dict(kind=kind.partition(":")[0],evidence={**_ref(row),"text":row["text"]})
    return next((value for kind in ("withdrawn","approval","pause","focus")
                 for value in limits.values() if value["kind"]==kind),None)
