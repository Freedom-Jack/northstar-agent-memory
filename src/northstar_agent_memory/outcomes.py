"""Local evidence roles. No judgment of achievement and no synthetic explanations."""
from __future__ import annotations

import re

from .retrieval import tokens

_FIT = re.compile(
    r"还有多远|差多远|差多少|相差|离.{0,20}多远|符合|对得上|对上了|吻合|契合|偏离|背离|违背|做到|实现|达到|达成|验证|解决了|偏了|走偏|跑偏|"
    r"\b(?:meet|met|achieve\w*|fulfil\w*|satisf\w*|align\w*|match\w*|live[sd]? up to|how close|how far|deliver\w*|solve\w*|evidence)\b",re.I)
_INTENT = re.compile(
    r"目标|目的|初衷|构想|设想|预期|愿景|本意|初始|起初|最初|原本|一开始|当初|原来的想法|想解决|"
    r"\b(?:original|intent\w*|goal\w*|objective\w*|purpose|vision|set out|expectation\w*)\b",re.I)
_GOAL = re.compile(
    r"(?:最初|起初|原本|一开始|当初|本来|最早).{0,7}(?:想|要|希望|为了)|"
    r"(?:我的|我们的|最初的|起初的)?(?:初衷|构想|设想|愿景|目标|本意|目的)(?:是|在于|就是|要|[：:])|"
    r"我(?:们)?(?:想让|希望|想解决|要让|想帮|是想)|要解决的(?:问题|是)|^让.{2,28}(?:也能|也可以|能够)|"
    r"\b(?:we|i) (?:set out|wanted|aimed|hoped|want) to\b|\b(?:purpose|vision|goal|intent) (?:is|was)\b",re.I)
_REVISION = re.compile(
    r"(?:目标|重点|方向|范围|目的|初衷|重心).{0,8}(?:改成|改为|改了|换成|转为|变成|只做|只想|调整|收窄)|"
    r"(?:我|我们)?(?:已经|这次)?(?:不再追求|不再要求|不再以|不再把.{1,24}当作?目标|放弃了?原.{0,5}目标)|"
    r"(?:本期|这期|这一期|这阶段|现阶段).{0,7}只(?:要求|考虑|追求|面向|想让)|"
    r"(?:只想|只做|先做|先让|先改|先满足|这期|本期|原目标).{0,60}(?:延期|推迟|暂缓|延后|先搁置|以后再说)|"
    r"(?:延期|推迟|暂缓|延后|先搁置).{0,30}(?:先做|只想|只做|先让|只考虑)|"
    r"\b(?:revised|new|current|changed|updated|narrowed) (?:goal|scope|aim|objective)\b|"
    r"\b(?:i|we) (?:changed|revised|narrowed|postponed|deferred) (?:my|our|the) (?:goal|objective|aim)\b|"
    r"\b(?:no longer (?:aim|expect|want|require)|put .{1,60} on hold)\b",re.I)
_STILL = re.compile(r"(?:目标|目的|初衷|方向).{0,4}(?:不变|照旧|没改|没变|没有改变|仍然是)|"
                    r"\b(?:goal|objective|intent) (?:is |remains )?(?:unchanged|the same)\b",re.I)
_ATTRIBUTED = re.compile(
    r"^(?:[>“「]|转述)|听说|据说|据称|听人说|(?:新闻|报道|消息|邮件|通知|网上|群里|文章).{0,8}(?:写|称|说|报道|表示)|"
    r"(?:他|她|对方|客户|同事|朋友|经理|主任|负责人|老师|站长|用户|主管|团队|助手|模型|AI)"
    r".{0,6}(?:表示|报告|认为|声称|提到|反馈|告诉我|说(?!话|明)|推测|估计|建议)|"
    r"(?:^|[。！？\n])\s*(?!我|我们|我的|最初|当初|本来)[\u3400-\u9fff]{1,10}(?:声称|说(?!话|明)|表示|告诉我|反馈)[，,:： ]?|"
    r"\b(?:said|says|heard|claimed|reports?|reportedly|told me|according to|suggested)\b",re.I)
_UNTESTED = re.compile(
    r"(?:未曾|没有|尚未|还没|没能|没[有请让]?).{0,7}(?:实测|试过|试用|试走|试验|验证|测试|观察)|"
    r"(?:尚未|还没|还没有|暂时没)(?:有)?(?:遇到|找到|等到|请到|见到|人(?:来|参加|试)|开始试)|"
    r"还没有.{0,6}(?:结果|证据|数据)|待验证|未验证|没试过|未试用|"
    r"\b(?:not (?:yet )?tested|no trials?|untested|haven.t (?:yet )?(?:tested|tried)|no one has tried)\b",re.I)
_SPECULATIVE = re.compile(
    r"假[如设]|如果|或许|但愿|可能|预计|期待|计划|有望|要是|应该能|准备|打算|推测|猜测|估计|也许|"
    r"\b(?:if|could|couldn.t we|may|might|should|would|will|plan to|expect\w* to)\b",re.I)
_N = r"[零一二两三四五六七八九十百\d]+"
_EN_PERSON = r"(?:participants?|volunteers?|beginners?|users?|visitors?|students?|learners?|people|everyone|newcomers?|trainees?|readers?|guests?)"
_PERSON = re.compile(
    _N+r"\s*(?:名|位|人|个(?:.{0,4}者|人|新|老|[男女]生|孩子))|"
    r"所有人|每个人|学员|来访者|初访者|新手|用户|参与者|受试者|尝试者|新人|学生|志愿者|"
    r"(?:(?:头一|第一|初)次|头一回|首次)来|\b"+_EN_PERSON+r"\b",re.I)
_TRIAL = re.compile(
    r"实测|试[用走验跑]|旁观|现场|亲眼|测试|观察|尝试|看[到见了]?|体验|"
    +_N+r"\s*(?:名|位|人|个)|参加者|参与者|新手|受试者|"
    r"\b(?:pilot|tested|observed|saw|tried|"+_EN_PERSON+r")\b",re.I)
_OBSERVED = re.compile(
    r"能打开|可以打开|已完成|做完|已实现|能用|上线|已支持|跑通|打开了|可以使用|无需登录|"
    r"(?:都|已经|已|全部).{0,9}(?:好|齐|完|分开|装上|做好|完成|换上|放上|准备就绪).{0,7}了|"
    r"\b(?:implemented|built|shipped|deployed|works offline|available|opens?)\b",re.I)
_PROPOSAL = re.compile(
    r"想试(?:一试|试|的是|一下|着)|先试试看|考虑先试|准备用|打算试|"
    r"\b(?:want to try|plan to try|considering trying)\b",re.I)
_FUNCTION = re.compile(
    r"打开|开启|启动|装好|安装|上线|加载|显示|运行|上传|下载|"
    r"\b(?:open|install|launch|load|upload|download)(?:ed|ing)?\b",re.I)
_UNRESOLVED = re.compile(r"还没想好|尚不清楚|未决|不确定|还不清楚|尚未决定|待确认|拿不准|仍需搞清",re.I)
_OFFLINE = re.compile(r"没网|无网|断网|离线|没有网络|不联网|offline|without (?:an? )?(?:internet|network)",re.I)
_HELP = r"(?:指导|帮助|协助|提示|帮忙|带路|指路|求助|帮手|搀扶|教练|陪同|问人)"
_EN_HELP = r"(?:help|assistance|guidance|hints?|prompts?|support|guide|tutor|coach|teacher|instructor)"
_INDEPENDENT = re.compile(
    r"独自|独立|自行|自己|靠自己|没问人|(?:无人|没人|无需|不需要|不用|不靠|不必|没有人).{0,6}"+_HELP+r"|"
    r"\b(?:alone|independently|on (?:their|his|her|my) own|unaided|unassisted|without (?:an? |any |the )?"+_EN_HELP+r")\b",re.I)

# Resolve the scope of negation on its own event, before looking for failures or help.
# A negative participle in one clause must not negate the entire experiment.
_NO_HELP = re.compile(
    r"(?:没有(?:任何|一个)?人|没(?:有)?一人|无人|没人|不曾|未曾|并未|从未|无需|没(?:有)?|不(?:需要|必|用|靠))"
    r"[^，,。；;！？\n]{0,8}?"+_HELP+r"|"
    r"\b(?:without|no one|nobody|none(?: of (?:the )?\w+)?|did(?: not|n.t)|never|no|not a single \w+)"
    r"(?:\s+\w+){0,5}?\s+"+_EN_HELP+r"\b",re.I)
_NO_FAILURE = re.compile(
    r"(?:没有(?:任何|一个)?人|没(?:有)?一人|无人|没人|未曾|从未|都没(?:有)?|没有)(?:中途)?"
    r"(?:放弃|折返|失败|迷路|[一-龥]错)|\b(?:nobody|no one|none|never|did not) (?:failed|fail|gave up|give up|turned back)\b",re.I)
_FAILURE = re.compile(
    r"折返|放弃|中途返回|迷路|失败|未能|没能|做不到|无法|没成功|(?!没|不|无|纠|改)[一-龥]错(?:了|过了|[，。；]|$)|"
    r"(?:没|未|不)(?:有|能|都|法|成功|一个人|一人|任何人|人|独自|完全){0,4}(?:走完|做完|完成|通过|到达|抵达|成功|选对|做到)|"
    r"\b(?:fail(?:ed|ure)?|gave up|turned back|could not|couldn't|unable to|"
    r"(?:none of|not a single|no one|nobody|did not|didn't|never)\b(?:\s+\w+){0,6}\s+"
    r"(?:complet\w*|finish\w*|succeed\w*|reach\w*|pass\w*|make it|made it)|wrong|incorrectly)\b",re.I)
_ASSISTED = re.compile(
    r"带领下|陪同下|帮助下|协助下|提示下|指导下|辅助下|带着|带路才|求助|帮忙|"
    r"(?:需要|依赖|必须|得靠|听完|看了|得到|接受|有人|全程|逐个|靠|请|让)[^，。！？,;]{0,12}(?:提示|讲解|帮助|指导|带领|陪同|指路|带路|协助)|"
    r"\b(?:(?:needed|received|required|requested|asked for|with)(?: (?:the|a|some|an|their|\w+.s)){0,3} "+_EN_HELP+r"|"
    r"assisted by|guided by|helped by)\b",re.I)
_FINISHED = re.compile(
    r"(?:全部|全都|均|都|全程|独立|独自|自行|顺利|成功|各自|自己).{0,10}(?:完成|走完|通过|做到|到达|抵达|成功|做完|[一-龥](?:好|对|完|成|会)了)|"
    r"(?:走完|通过了|完成了|抵达了|全员成功|到达了|[一-龥](?:对|好)了|(?:的|结果)(?:全|都|均)是)|"
    r"\b(?:completed|finished|succeeded|successfully|passed|reached|made it|correctly)\b",re.I)

# Remove actors and enabling conditions before matching a task. Tokenize with separators
# to avoid creating bogus adjacent character pairs across removed text.
_NON_ACTION = re.compile(
    r"(?:头一回|头一次|第一次|首次|初次|第一次来|初次来)(?:来的?|到的?)?|初访者|来访者|"
    +_N+r"(?:名|位|个|人)|所有人|每个人|参与者|受试者|游客|新手|用户|学员|"
    r"独自|自行|独立|自己|尝试|完成了?|都能?|管理员|指导员|在场|不在|"
    r"实测|希望|测试|发现|观察|现场|目标|不用|没人|能够|成功|需要|帮助|"
    r"\b(?:"+_EN_PERSON+r"|tried|needed|tested|observed|completed|complete|original|goal|let|new|"
    r"without|alone|independently|first|time|people|"+_EN_HELP+r")\b",re.I)
_PRIVATE = re.compile(
    r"(?:不必|不用|不要求|不需要|无需|不想|不留|不收)[^，。！？,;\n]{0,8}?"
    r"(?P<field>手机号码?|手机号|电话号码?|电话|姓名|邮箱|地址|个人资料|个人信息|账号|账户|登录|注册)",re.I)


PHASE = {"goal":"最初目标","revision":"目标调整","approach":"做法与条件","result":"已做与观察",
         "counter":"反例线索","support":"支持线索","gap":"仍待验证","question":"待回答",
         "artifact":"工作产物","other":"其他来源","note":"原话线索","prior":"过去的做法"}


def requested(query):
    return bool(_FIT.search(query) and _INTENT.search(query))


def witnessed(text):
    """Make a direct, first-person observation independently editable on ingestion."""
    return (bool(re.search(r"我(?:们)?.{0,10}(?:亲眼|看到|观察|旁观|见到|实地)|\b(?:i|we) (?:observed|saw)\b",text,re.I))
            and _TRIAL.search(text) and _PERSON.search(text)
            and not (_SPECULATIVE.search(text) or _ATTRIBUTED.search(text) or _GOAL.search(text))
            and bool(_FINISHED.search(text) or _FAILURE.search(text)))


def _role(row):
    text = row["text"].strip()
    kind = row["kind"]
    if kind=="work":
        return "artifact"
    if row.get("attribution")=="adopted_assistant":
        return "approach"
    if (row.get("speaker")=="assistant" or row.get("attribution") in {
            "not_adopted","system_inference","quoted_material","archived_paste"}
            or kind in {"quote","assistant"} or _ATTRIBUTED.search(re.split(r"因为|\bbecause\b",text,maxsplit=1,flags=re.I)[0])):
        return "other"
    if re.search(r"[?？]\s*$",text) or _UNRESOLVED.search(text):
        return "question"
    if _UNTESTED.search(text):
        return "gap"
    if _PROPOSAL.search(text):
        return "question"
    if kind in {"hypothesis","needs_confirmation"} or _SPECULATIVE.search(text):
        return "question"
    if _REVISION.search(text) and not _STILL.search(text):
        return "revision"
    if kind=="goal" or _GOAL.search(text):
        return "goal"
    if kind in {"question","plan"}:
        return "question"
    if row["status"] not in {"active","archive"}:
        return "prior"
    if kind in {"decision","decision_change","constraint","principle","conclusion","view"}:
        return "approach"
    if kind=="result" or _TRIAL.search(text) or _OBSERVED.search(text):
        return "result"
    return "note"


def classify(row):
    role = _role(row)
    if row["status"] not in {"active","archive"} and role!="goal":
        role = "prior"
    item = {**row,"role":role,"phase":PHASE[role]}
    if role=="question" and _PROPOSAL.search(row["text"]):
        item.update(phase="待尝试的做法",observation="proposal",validity="unconfirmed",use="evidence_only")
    if role=="gap":
        item["observation"] = "untried"
    if role=="result" and (_OBSERVED.search(row["text"]) or _FUNCTION.search(row["text"])):
        item["observation"] = "implementation"
    return item


def action_terms(text):
    text = _PRIVATE.sub(" ",_OFFLINE.sub(" ",text))
    return {term for term in tokens(_NON_ACTION.sub(" ",text)) if len(term)>1}


# A name following "finished"/"gave up" is more specific than another mention of
# a place or a participant. Keep arguments local to their predicate. In particular
# a source chosen by the reader can resolve "that time" but cannot turn a different
# action into evidence for the goal.
_OBJECT = re.compile(
    r"(?P<action>完成|放弃|走完|做完|通过|抵达|到达|[一-龥]错|[一-龥]完)(?:了)?"
    r"(?P<object>[^，。；！？、,\s]{2,24})|"
    r"\b(?:completed|finished|gave up|abandoned|passed|reached)\s+(?:the |a |an )?"
    r"(?P<english>[a-zA-Z][a-zA-Z -]{1,55})",re.I)
_DEICTIC = re.compile(r"^(?:这|那|该|全程|全部|整个|最后|所有|其中|它|了|过|的人|"
                       r"(?:it|that|this|them|successfully|alone|without|independently)\b)",re.I)
_ANAPHORA = re.compile(r"这(?:次|回|件事|个|项)|那(?:次|回|个|项)|该(?:项|任务)|这一步|全程|最后一步|"
                        r"\b(?:that time|this time|it|the task|this step)\b",re.I)
_FOLLOWUP = re.compile(r"^(?:其中|还有|但|不过|仍有|没人|无人|没有人|他们|她们|都|只有|"
                       r"(?:they|one of|none of|no one|nobody|however|but)\b)",re.I)
_CLAUSES = re.compile(r"[。！？；;\n]+|\.(?=\s|$)")
_QUALIFIERS = re.compile(
    r"初学者|初次|管理员|老师|教练|工作人员|志愿者|旁观|一开始|原本|原先|最初|初衷|构想|"
    r"下来|本月|[上下这]个月|头一回|也能|可以|有人|没有|没有人|时候|想让|希望|反馈|自己|亲自|旁边|"
    r"\b(?:five|six|four|two|three|their|every|first|all|last|this|time|day)\b",re.I)


def _subjects(text):
    return action_terms(_QUALIFIERS.sub(" ",text))


def task_phrase(goal):
    """Isolate what the intended user should do, apart from a setting or tool.

    E.g. in 'people using X should be able to do Y without help' it is Y
    that supplies an outcome, even when an event mentions X by name.
    """
    introductions=list(re.finditer(
        r"独自|独立(?:地)?|自己|自行|(?:也|就)能(?:够)?|"
        r"\b(?:able to|can|could|should|to let .{1,28}? independently)\s+",goal,re.I))
    for marker in reversed(introductions):
        task=re.split(r"[。，？！；,;!?\n]|\b(?:without|when|while)\b",goal[marker.end():],1,flags=re.I)[0].strip()
        if _subjects(task):
            return task
    return ""


def setting_only(goal,text):
    """A mention confined to the introductory clause is context, not an action."""
    task=task_phrase(goal)
    if not task:
        return False
    common=_subjects(goal) & _subjects(text)
    if not common or common & _subjects(task):
        return False
    # An audience can refer back to a choice by the observed result instead
    # of repeating the whole objective. Require the operation in the account.
    if re.search(r"选|挑",task) and re.search(r"选|挑",text):
        return False
    return True


def _different_task(goal, text):
    subjects = _subjects(goal)
    # Recognising only the beginning of a longer named object does not identify
    # the same thing. Both strings may refer to the same venue or person.
    common = subjects & _subjects(text)
    if len(common)==1:
        shared, = common
        if re.fullmatch(r"[\u3400-\u9fff]{2}",shared):
            for match in _OBJECT.finditer(goal):
                obj = match["object"]
                if (obj and len(obj)>=4 and obj.startswith(shared)
                        and re.search(shared+r"[\u3400-\u9fff]{2}",text) and obj not in text):
                    return True
    if (operation:=_FUNCTION.search(text)) and operation[0].casefold() not in goal.casefold():
        # A component being operable is not evidence of the target task. An
        # independently named action later in the account can still be assessed.
        next_steps = re.split(r"[，,]",text[operation.end():])[1:]
        if not any(subjects & _subjects(step) for step in next_steps):
            return True
    for match in _OBJECT.finditer(text):
        obj = match["object"] or match["english"]
        if _DEICTIC.search(obj):
            continue
        if not (subjects & _subjects(obj)):
            return True
        # An incidental mention of the location is not the object of the task.
        if re.search(r"(?:入口|门口|附近|旁边|对面|周围|现场).+",obj):
            if not (_subjects(re.split(r"入口|门口|附近|旁边|对面|周围|现场",obj)[-1]) & subjects):
                return True
    return False


def matches_action(goal, text):
    """A common audience, access constraint or outcome alone is insufficient."""
    return bool(_subjects(goal) & _subjects(text)) and not (
        _different_task(goal,text) or setting_only(goal,text))


def _trial_events(text, goal, context):
    """Bind the outcome to the attempted action, not every sentence in the source.

    Same-sentence context carries across a comma. At a sentence break only an
    explicit continuation can extend the previous observation. Neither external
    context nor the goal supplies a missing participant, attempt or outcome.
    """
    referred = context and matches_action(goal,context)
    anchored = False
    for part in _CLAUSES.split(text):
        part = part.strip()
        if not part:
            continue
        follows = anchored and _FOLLOWUP.search(part)
        if _different_task(goal,part):
            anchored = False
            continue
        bound = (not setting_only(goal,part) and _subjects(goal) & _subjects(part)
                 or referred and _ANAPHORA.search(part))
        direct = bound and _TRIAL.search(part) and _PERSON.search(part)
        anchored = bool(direct or follows)
        if anchored:
            yield _NO_FAILURE.sub(" ",_NO_HELP.sub(" ",part))


def _direction(text, goal, context=""):
    events = tuple(_trial_events(text,goal,context))
    if any(_FAILURE.search(event) for event in events):
        return "counter","failed"
    if _INDEPENDENT.search(goal) and any(_ASSISTED.search(event) for event in events):
        return "counter","assisted"
    # A result complement followed by 了 is useful only when it repeats
    # the action of this objective. Other activities cannot prove success.
    verbs=set(re.findall(r"[一-龥](?:到|懂|回|出|成|会|通|完)",task_phrase(goal)))
    for verb in verbs:
        if any(re.search(r"(?:没(?:有)?|未能|无法|未)"+verb,event) for event in events):
            return "counter","failed"
        if any(verb+"了" in event for event in events):
            return "support","completed"
    if any(_FINISHED.search(event) for event in events):
        return "support","completed"
    return "result",None


def _conditions(target, trials):
    gaps = []
    if _OFFLINE.search(target) and not all(_OFFLINE.search(t) for t in trials):
        gaps.append("完成记录没有逐次说明当时是否断网。")
    if _INDEPENDENT.search(target) and not all(_INDEPENDENT.search(t) or _NO_HELP.search(t) for t in trials):
        gaps.append("仍需核对完成时是否有人协助。")
    for constraint in _PRIVATE.finditer(target):
        if not all(constraint["field"] in t for t in trials):
            gaps.append(f"还需核对这次是否要求提供{constraint['field']}。")
    return gaps or ["这次记录只覆盖当时的人和条件，不能证明所有情况都达标。"]


def assess(rows):
    """Describe the state of the record. Never certify that a goal has been met."""
    rows = [r for r in rows if not r.get("evidence_pending")]
    goals = [r for r in rows if r["role"]=="goal"]
    revisions = [r for r in rows if r["role"]=="revision"]
    if not goals:
        if revisions:
            return "revision","有调整记录，尚未找到原目标。",["补充最初希望改变什么，才能核对这次调整。"]
        return "no_goal","还找不到明确的目标。",["只有做法或记录时，无法判断是否符合初衷。"]
    original = goals[0]
    changed = [r for r in revisions if r["occurred_at"]>=original["occurred_at"]]
    if changed:
        original.update(status="superseded",validity="historical",use="evidence_only",editable=False)
        for r in changed:
            if not r.get("as_of"):
                r.update(validity="pending",use="evidence_only")
        return "revision","目标有调整，请分别核对原目标和本期范围。",[
            "不能把早先的全部要求当成本期标准。请核对哪些条件保留，以及调整后的结果。"]
    if len(goals)>1:
        return "multiple","这里出现了不止一个目标。",["需要先明确要核对哪一个目标。"]
    if original["status"] not in {"active","archive"}:
        return "missing","只见旧目标，未找到对应的现行目标。",["请核对后来的目标是否仍适用。"]
    for row in rows:
        if row["role"]=="result" and not row.get("method_only") and row["occurred_at"]>=original["occurred_at"]:
            role,observation = _direction(row["text"],original["text"],row.get("context_text"))
            row.update(role=role,phase=PHASE[role])
            if observation:
                row["observation"] = observation
    evidence = {r["role"] for r in rows}
    if {"counter","support"}<=evidence:
        return "mixed","有支持记录，也有反例。",["需要比较人群、条件和时间，不能只取其中一次结果。"]
    if "counter" in evidence:
        if all(r.get("observation")=="assisted" for r in rows if r["role"]=="counter"):
            return "counter","这次有他人协助，还不能判断能否独自完成。",["请核对没有人协助时能否完成同一任务。"]
        return "counter","出现了困难或未完成的记录。",["请核对失败发生的条件和影响范围，再判断目标能否成立。"]
    if "support" in evidence:
        trials = [r["text"] for r in rows if r["role"]=="support"]
        return "support","找到实际完成的记录，可与原目标核对。",_conditions(original["text"],trials)
    if "gap" in evidence:
        return "missing","尚未试过，或暂时没有合适的试用者。",["需要目标对象实际尝试，再核对结果。"]
    return "missing","尚未找到能核对目标的实际结果。",[
        "记录了做法或功能，仍需目标对象在约定条件下尝试的结果。" if evidence & {"approach","result","artifact"}
        else "需要知道谁在什么条件下做了什么，以及结果如何。"]
