"""Compare versioned observations in one authorized transcript, without an evaluator or I/O.

A report is not an experiment or an asset. Only the user's own outcome reports can
enter a series. A shared version letter, equal denominators or a common environment
alone cannot establish comparability. Do not make this a source of permissions.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
import re

from . import direction, progress
from .maintenance.extract import _reported_ranges


_N = r"(?:[0-9]{1,6}|[零〇一二两三四五六七八九十百]{1,6})"
_PEOPLE = r"(?:名|位|个人|人|个|份|项|件|台|次|组|道|张|条)"
_NAME = r"(?:[A-Z](?:[0-9]{1,3})?|[甲乙丙丁戊己庚辛壬癸])"
_MARK = re.compile(
    rf"(?<![A-Za-z0-9])({_NAME}|{_N})\s*(?:版(?:本)?|稿|轮|号方案)(?!号)"
    rf"|(?:版本|方案|稿件|样稿|第)\s*({_NAME}|{_N})(?:\s*[版稿轮])?(?![a-zA-Z0-9])"
    r"|(?<![A-Za-z0-9])([Vv][0-9]{1,3}(?:\.[0-9]{1,3})?)(?![a-zA-Z0-9])"
    r"|(?i:\b(?:version|variant|draft|revision|round|design)\s+)([a-zA-Z0-9]{1,3})\b"
)
_FRACTION = re.compile(rf"(?<![0-9./])({_N})\s*[/／]\s*({_N})(?![/0-9])"
                       r"|\b(\d{1,6})\s+(?:of|out of)\s+(\d{1,6})\b", re.I)
_COUNT = re.compile(rf"({_N})\s*({_PEOPLE}|participants?|people|readers?|users?)", re.I)
_TOTAL = re.compile(
    rf"({_N})\s*{_PEOPLE}(?:(?:新|初次|首次|名|初访|到访|第一次|来|的|者|读者|用户|访客|邻居|学生|人){{0,7}}(?:中|里|之中)|(?:中|里|当中)|(?=[，,。；;、\s]))"
    rf"|(?:共(?:有)?|全体|同(?:样)?(?:一)?[组批拨]|同(?:样|一)|这|那|原来(?:的)?|还是|固定|样本(?:为|量)?|招募|换[成了]?)\s*({_N})\s*{_PEOPLE}"
    r"|(?:same|all)\s+(\d+)\s+(?:people|users?|participants?)", re.I)
_SAME = re.compile(
    rf"同(?:一|样|样的)?(?:批|组|拨|班|群|队|一组|一批|{_N}\s*{_PEOPLE})|原班|原(?:来)?(?:那|这|来的|先的)?(?:批|组|拨|{_N}\s*{_PEOPLE})"
    r"|(?:还是|沿用|仍(?:然)?[用是]?|仍由|还[用是]|仍旧|仍给|再[让请])(?:原来)?[这那上]?(?:一批|一组|[零一二两三四五六七八九十百\d]+\s*[个位名人])"
    rf"|相同(?:的)?{_N}\s*{_PEOPLE}|[这那]{_N}\s*(?:名|位|个人|人)"
    r"|(?:样本|受试者|参加者|参与者|人选|人群|测试者|人员)(?:完全|都)?(?:没变|不变|相同|一致)"
    r"|\bsame (?:group|people|cohort|participants|users|sample|\d+)\b", re.I)
_CHANGE = re.compile(
    r"(?:另[换请找用了招选来一]|新[请招找来换]了?|改[请用找为]|重新[请招找选]|换成?|换[了过]?)"
    r"[^，。；;]{0,12}(?:[一几]?[批拨组群位名人]|样本|受试|参与者|志愿者|访客|学生|读者|用户|[十\d]+个)"
    r"|(?:改用|换(?:成|了)|只测|这次用|改为)(?:[零一二两三四五六七八九十百\d]+[位个人名]*)?(?:新人|另一组|老用户|熟手|从未|第一次)"
    r"|(?:只给|只有|这次是|都是|全是|对象改成)(?:新人|熟手|老用户|新手)|(?:样本|人群|人数|人选|条件|口径|测试者)(?:有变|变了|不同|不一样|换了)"
    r"|不(?:再|是)?同(?:一|样)(?:批|组|群)|\b(?:different|another|new) (?:group|people|cohort|participants|users|sample)\b", re.I)
_TIME = re.compile(rf"({_N})\s*(分钟|分[钟鐘]?|秒钟?|minutes?|seconds?|mins?|secs?)(?:以?内|之内|钟)?", re.I)
_MEASURE = re.compile(
    rf"(准确率|正确率|通过率|成功率|完成率|命中率|失败率|错误率|误差率|漏报率|误报率|误差|耗时|延迟|用时|得分|时长)"
    rf"(?:为|是|只有|有|约为|升至|降至|[:：\s])*({_N}(?:\.\d+)?)(毫秒|秒|分钟|分|%|％)")
_NEGATIVE = re.compile(
    r"失败|出错|漏[掉了报印]|错误|选错|答错|做错|迷路|走错|折返|放弃|未能|没(?:有)?(?:能|[找选看走答做]|通过|完成|成功)|"
    r"\b(?:failed|missed|errors?|wrong)\b", re.I)
_SUCCESS = re.compile(
    r"成功|通过|达标|完成|做到|得分|找(?:到|对|着)|走到|到达|选对|选中|读对|看懂|做对|用对|答对|判对|分对|按对|填对|交对|"
    r"读出|认出|说出|独立|独自|自己|无[误错]|办好|全部正确|合格|"
    r"\b(?:succeeded|completed|success(?:es|ful)?|found|located|reached|passed|correct)\b", re.I)
_TRIAL = re.compile(r"实测|复测|试用|试放|测了|测试|测得|测出|试了|结果|数据|记录|实际|\b(?:test(?:ed)?|measured|results?)\b", re.I)
_UNKNOWN = re.compile(
    r"没(?:有)?(?:人)?(?:再|实|试|去)?(?:测|试过|验证|跑过)|从未[测试]|(?:尚|暂|还)?未(?:实|复)?[测试]|没有(?:结果|数据|成绩)|"
    r"待[测试]|未验证|没做(?:测试|实测)|还没[人有]|not (?:yet )?tested|untested|no results", re.I)
_PREFERENCE = re.compile(
    r"觉得|感觉|偏好|更喜欢|更爱|更美|太丑|更好看|更漂亮|难看|顺眼|好看|审美|喜欢|满意|不满意|个人认为|"
    r"\b(?:prefer|feels?|like|prettier|looks?)\b", re.I)
_CORRECT = re.compile(
    r"更正|勘误|纠正|抄错|记错|报错了|录错|写错|说错|数据有误|应为|其实是|实际是|不是.{1,14}而是|正确(?:的)?(?:数字|结果|记录)(?:应)?是|"
    r"\b(?:correction|corrected|actually|typo)\b", re.I)
_ATTRIBUTED = re.compile(
    r"(?:据说|听说|听人说|有人说|别人说|转述|引述|据称|声称|据他|据她|据同事|据老师|告诉我|转告我|你说|刚才你|"
    r"(?:他|她|朋友|同学|同事|老师|助手|模型|AI|教练|主管|负责人|代表|甲方|客户|经理)(?:刚才|刚|也|又)?(?:说|称|讲|表示|猜|认为|估计|反馈|测))"
    r"|\b(?:said|says|someone|reportedly|claimed|claims|predicted)\b", re.I)
_SPECULATIVE = re.compile(
    r"[?？]|(?:如[果若]|假[如设]|比方说|例如|示例|举例|演示|示范|预测|推测|预估|预计|猜想|我猜|估计|假想|可能|应该能|"
    r"或许|期望|希望|最[多少]|至少|至多|计划|打算|有望|目标是|下次|还要|明天|将会|拟定|大约|不到|超过)|"
    r"\b(?:if|would|might|may|suppose|expected|likely|guess|estimate|should|imagine)\b", re.I)
_GOAL = re.compile(
    r"(?:目标|目的|标准)(?:是|在于|定为|改|换|调整|变|为|[：:])|(?:我|我们)?(?:希望|想|要)(?:能|让|使|改进|降低|减少|提高|提升)|"
    r"(?:本次|这次|今天|我们)(?:要|的任务是|打算)(?:做|改|让|使|把|设计|优化)|为了让|想解决|要解决|"
    r"\b(?:our|my|the) (?:aim|purpose|objective|goal) (?:is|was)|\bwe want to|\bi want to\b", re.I)
_SHIFT = re.compile(
    r"(?:目标|目的|要求|标准|任务)(?:现在|已经|先)?(?:改为|改成|换成|调整为|变成)|"
    r"(?:现在|接下来|以后|目前|这次|本轮|改天)(?:的目标是|改做|转向|改去|改给|改[成为](?:写|做|让|给|准备|设计|检查|研究|学习))|\b(?:new goal|new objective)\b", re.I)
_FEEDBACK = re.compile(
    r"遗漏|缺少|缺失|没有(?:文字|动作|说明|按钮|标签|提示)|没(?:有)?(?:覆盖|提到|说明|考虑|给出|体现|显示|标出)|漏了|挡住|看不见|遮住|被遮|看不清|模糊|"
    r"混淆|不清楚|太小|太暗|不一致|截[断掉]|被裁|对比度|顺序[错乱]|不可见|"
    r"(?:已经|已)(?:修复|解决|补上|改为)|依然存在|仍然存在|破坏|违反|超出")
_ALL = re.compile(r"(?:全(?:部|员)?|都|无一例外)(?:都|能|已|自己|独立|独自|在.{1,6}内){0,4}(?:[对过]|成功|通过|完成|[选找做看读答][到对出懂]|达标|合格)|满分")
_NONE = re.compile(r"(?:没有一[人个位名]|无一[人位]?|没人)(?:能|成功|找到|通过|完成|答对)|全(?:都|部)?失败")
_ACTION = re.compile(r"找(?:到|对|着)|走到|到达|认出|选[对中]|读[懂对出]|看[懂清到]|迁移|搬[到运]|导入|打开|提交|交回|取回|领取|完成|使用|访问|打开|进入|写[出对]|答[出对]|挑[出对]|说出|做[到对]|分[出对]|识别|辨认|报名|归还|装配|操作|取出|拼[对出]|登录|注册|安装|完成|送到|接上|通过|选择|定位|把|给|从|将|在")
_CLEAN = re.compile(r"实测|复测|测试|目标是|结果|^了|^的|^自己|^独[立自]|^顺利|^所需的|^正确的|^成功|^也|^都|^按时|[，,。；;：:？！\s]")
_CLAUSES = re.compile(r"[^，,。；;！!？?\n]+")


def _number(text):
    if text.isascii():
        return int(text)
    digits = "零一二三四五六七八九"
    text = text.translate(str.maketrans("两〇", "二零"))
    if text == "一百":
        return 100
    if "十" in text:
        left, right = text.split("十", 1)
        if (not left or left in digits) and (not right or right in digits) and len(left+right) <= 2:
            return 10 * digits.index(left or "一") + digits.index(right or "零")
    return digits.index(text) if len(text) == 1 and text in digits else None


def _total(text):
    for m in _TOTAL.finditer(text):
        value = _number(next(k for k in m.groups() if k))
        if value:
            return value
    return None


def _seconds(text):
    for m in _TIME.finditer(text):
        if re.search(r"耗时|用时|延迟|时长|得分|用了|花了", text[max(0, m.start()-6):m.start()]):
            continue
        if m[2] == "分" and not m[0].endswith("内"):
            continue
        n = _number(m[1])
        if n:
            return n * (60 if m[2].startswith(("分", "m")) else 1)
    return None


def _markers(text):
    # A bare ordinal ("第一位", "第二台") or count ("四版都") is not an edition.
    return [m for m in _MARK.finditer(text)
            if not (m[0].startswith("第") and not m[0].endswith(("版", "稿", "轮")))
            and not (m[1] and re.fullmatch("[零〇一二两三四五六七八九十百]+", m[1]))]


def _identity(mark):
    key = next(x for x in mark.groups() if x)
    return str(_number(key) or key) if re.fullmatch(_N, key) else key.upper()


def _evidence(row, start=0, end=None):
    text = row["text"][start:end]
    return {"text": text, "ref": progress._ref(dict(row, text=text, start=row.get("start", 0)+start))}


def _direct(text):
    return not (direction._QUOTED.search(text) or _ATTRIBUTED.search(text)
                or next(_reported_ranges(text), None))


@dataclass(frozen=True)
class _Metric:
    name: str
    score: str
    value: float
    total: int | None
    direction: int


def _count(n, total, negative=False):
    if n is None or total is not None and (n > total or total <= 0):
        return None
    return _Metric("失败数" if negative else "成功数",
                   f"{n}/{total}" if total else str(n), n, total, -1 if negative else 1)


def _measure(clause, total, corrected=False):
    if re.search(r"不是|并非|不再是|别用|不要用|错误写成|误写为", clause):
        clause = clause.partition("而是")[2]
    scalar = _MEASURE.search(clause)
    if scalar:
        name, value, unit = scalar.groups()
        if "." in value and not value.isascii():
            return None
        value = float(value) if "." in value else _number(value)
        unit = unit.replace("％", "%")
        if value is None or unit == "%" and value > 100:
            return None
        sign = -1 if name in {"错误率", "失败率", "误差率", "漏报率", "误报率", "延迟", "耗时", "用时", "时长", "误差"} else 1
        return _Metric(name+f"（{unit}）", f"{value:g}{unit}", value, total, sign)
    fraction = _FRACTION.search(clause)
    negative = bool(_NEGATIVE.search(clause))
    if fraction:
        n, denominator = [_number(x) for x in fraction.groups() if x]
        return _count(n, denominator, negative)
    if _NONE.search(clause):
        return _count(0, total)
    counts = list(_COUNT.finditer(clause))
    if _ALL.search(clause):
        n = _number(counts[-1][1]) if counts else total
        return _count(n, total or n)
    if counts and (negative or _SUCCESS.search(clause) or corrected):
        last = counts[-1]
        if len(counts) == 1 and _TOTAL.search(clause) and not re.search(r"有|只|为", clause[:last.start()]):
            return None
        return _count(_number(last[1]), total, negative)
    return None


def _objects(text):
    """Recognize short action objects, keeping qualifiers such as which list or desk."""
    objects = []
    for clause in _CLAUSES.findall(text):
        words = _ACTION.split(clause)
        for word in words[1:]:
            name = _CLEAN.sub("", word).strip("的了")
            if 2 <= len(name) <= 16 and not re.search(r"分钟|时限|秒|这次|同一|原来|\d+人", name):
                objects.append(name)
    return objects


def _match(text, targets):
    if not targets:
        return 0
    actual = _objects(text)
    # Different qualifiers on a common noun are a warning even with the
    # same user group, timing, shared environment, action or version tag.
    for target in targets:
        if len(target) < 3 or target in text:
            continue
        for m in re.finditer(re.escape(target[-2:]), text):
            prefix = text[max(0, m.start()-len(target)+2):m.start()]
            if prefix and re.search("[\u3400-\u9fff]$", prefix) and not re.search(
                    r"到|对|出|中|了|把|将|的|看|是|这|个|那|[一二三四五六七八九十\d]$", prefix):
                return -1
    overlap = [len(t) for t in targets if t in text]
    if overlap:
        return max(overlap)
    if actual:
        if any(k in t for k in actual for t in targets):
            return 1
        return -1
    return 0


@dataclass(frozen=True)
class _Entry:
    label: str
    evidence: dict
    metric: _Metric | None
    kind: str
    seconds: int | None
    same: bool
    change: bool
    assisted: bool
    scope: str
    correction: dict | None = None

    def record(self):
        details = []
        if self.same and not self.change:
            details.append("同一组")
        if self.seconds:
            details.append(f"限时 {self.seconds} 秒")
        if self.change:
            details.append("条件有变")
        if self.assisted:
            details.append("有人协助")
        if self.correction:
            details.append("已更正")
        result = dict(label=self.label, score=self.metric.score if self.metric else "",
                      metric=self.metric.name if self.metric else "", conditions=" · ".join(details),
                      kind=self.kind, scope=self.scope, **self.evidence)
        if self.correction:
            result["replaces"] = self.correction
        return result


def _select(text, total, targets, correction):
    scores = []
    for clause in _CLAUSES.findall(text):
        metric = _measure(clause, total, correction)
        if metric:
            scores.append((_match(clause, targets), metric))
    if not scores:
        return None, False
    high = max(rank for rank, _ in scores)
    if high < 0 or (high == 0 and _match(text, targets) < 0):
        return None, True
    winners = {value for rank, value in scores if rank == high}
    return (winners.pop() if len(winners) == 1 else None), False


def _candidate(label, evidence, goal, scope, prior):
    text = evidence["text"]
    if _ATTRIBUTED.search(text) or not _direct(text):
        return None
    if _SPECULATIVE.search(text) and not _UNKNOWN.search(text):
        return None
    corrected = bool(_CORRECT.search(text))
    total = _total(text) or (prior.metric.total if corrected and prior and prior.metric else _total(goal))
    metric, unrelated = _select(text, total, _objects(goal), corrected)
    if unrelated:
        kind = "different"
    elif _UNKNOWN.search(text):
        kind = "untested"
    elif metric and not (_PREFERENCE.search(text) and not (_TRIAL.search(text) or _SUCCESS.search(text))):
        kind = "measured"
    elif _PREFERENCE.search(text):
        kind = "subjective"
    elif _TRIAL.search(text) or corrected or _SUCCESS.search(text) or _NEGATIVE.search(text):
        kind = "uncertain"
    else:
        return None
    same = bool(_SAME.search(goal) or _SAME.search(text))
    change = bool(_CHANGE.search(text) or _CHANGE.search(goal))
    seconds = _seconds(text)
    assisted = bool(re.search(r"逐个帮|逐一帮|有人帮|(?:有|给了|提供|接受|得到|需要)(?:人|了)?(?:提示|协助|帮助|指点|引导)|在.{1,8}(?:提示|协助|帮助|引导)下", text))
    original = None
    if corrected and prior and not unrelated:
        same = same or prior.same
        seconds = seconds or prior.seconds
        change = change or prior.change
        assisted = assisted or prior.assisted
        original = prior.evidence["ref"]
    return _Entry(label, evidence, metric if kind == "measured" else None, kind, seconds or _seconds(goal),
                  same, change, assisted, scope, original)


def _ranges(text):
    marks = _markers(text)
    if not marks:
        return
    first = marks[0].start()
    # A decision and an observation can share a message. Isolate the measurement
    # after the last sentence boundary, e.g. when the decision quotes a label.
    start = max([0] + [m.end() for m in re.finditer(r"[。！？!?；;\n]", text[:first])])
    if direction._QUOTED.search(text[:start]) and not re.search(r"[。！？!?]$", text[:start]):
        return
    for i, mark in enumerate(marks):
        end = marks[i+1].start() if i+1 < len(marks) else len(text)
        yield _identity(mark), start, end
        start = end


def _goals(messages, state):
    # Resolve state pointers back to this edition. Never consume old state text.
    goal = state.get("goal")
    anchors = []
    for i, row in enumerate(messages):
        if row["speaker"] != "user" or not _direct(row["text"]):
            continue
        text = row["text"]
        identified = (goal and goal["id"] == row["id"] and goal.get("version", 1) == row.get("version", 1)
                      and goal.get("text", "") in text)
        shift = bool(_SHIFT.search(text))
        if "?" in text or "？" in text or direction._OTHER_OR_DENIED.search(text):
            continue
        # A limit on what to check *now* does not redefine success for the work.
        if anchors and not shift and re.search(
                r"只(?:想|需|要|用|打算)?(?:核对|验证|评估|检查|查|看|测|比较|关注|考虑|关心|做|优化|改进|练)|"
                r"\b(?:only check|now focus on)\b", text, re.I):
            continue
        if not (identified or shift or not anchors and _GOAL.search(text)):
            continue
        if _markers(text) and not identified and not shift and _TRIAL.search(text) and anchors:
            continue
        if not anchors or shift or identified:
            anchors.append((i, dict(progress._ref(row), text=text)))
    return anchors


def _mismatch(entries, goal):
    durations = {e.seconds for e in entries if e.seconds}
    if _seconds(goal):
        durations.add(_seconds(goal))
    if durations and any(not e.seconds for e in entries):
        return "部分版本没有给出限时，尚不能确认测试条件相同。"
    if any(e.change for e in entries) or len(durations) > 1:
        return "样本、条件或限时有变化，不能把这次差异归给版本。"
    if any(e.assisted for e in entries) and (
            "独" in goal or "自己" in goal or not all(e.assisted for e in entries)):
        return "有人协助，尚不能按独立完成来比较。"
    if len({(e.metric.name, e.metric.total) for e in entries}) > 1 or (
            _total(goal) and any(e.metric.total != _total(goal) for e in entries)):
        return "记录的指标、单位或样本数量不同。"
    if any(e.metric.name in {"成功数", "失败数"} and not e.metric.total for e in entries):
        return "缺少总数，无法确认各版成功或失败的比例。"
    if not all(e.same for e in entries[1:]):
        return "未确认各版使用同一批样本，人数相同也可能换了人。"
    if len({e.label for e in entries}) != len(entries):
        return "同一版出现多份记录，需先区分复测和更正。"
    return ""


def _describe(active, goal):
    if not active:
        return ("changed", "目标已调整，旧记录只供回看。", "未找到按新要求核对的实测。", "先按当前要求做一次小范围检查吗？", None)
    recent = active[-1]
    if recent.kind == "different":
        return ("incomparable", "最后一次测的对象与目标不同。", "评估对象不同，原目标的本版结果仍缺证。",
                "先核对这次要测的任务，再做同条件试用吗？", None)
    if recent.kind == "untested":
        return ("untested", f"{recent.label} 版尚未实测。", "做了改动不代表效果已验证。", "先保持其他条件不变，测一次当前版吗？", None)
    if recent.kind == "subjective":
        return ("subjective", "最近记录的是个人偏好。", "审美意见不能证明目标是否更容易完成。", "先找一条能直接核对目标的试用记录吗？", None)
    if not goal or recent.kind != "measured":
        return ("uncertain", "暂不能判断版本优劣。", "还需核实目标、实测指标和对应版次。", "先核对这次实际想改善的结果吗？", None)
    valid = [e for e in active if e.metric]
    if len(valid) == 1:
        return ("single", "只有一次可辨认的实测。", "没有第二份同条件结果可供比较。", "保留本次记录，做一次同条件对照吗？", None)
    mismatch = _mismatch(valid, goal["text"])
    if mismatch:
        return ("incomparable", "这些结果不能直接排出优劣。", mismatch, "要按相同样本、任务和时限复测两个版本吗？", None)
    values = [e.metric.direction*e.metric.value for e in valid]
    best = valid[values.index(max(values))]
    tie = values.count(max(values)) > 1
    summary = f"{best.label} 版 {best.metric.score}，{recent.label} 版 {recent.metric.score}"
    metric = recent.metric.name
    reason = "只比较这批记录，重复参与、测试顺序和其他改动都可能影响差异。"
    if values[-1] < max(values):
        return ("regression", f"同组{metric}对照，{summary}，近期低于先前较好记录。" if recent.metric.direction > 0
                else f"同组{metric}对照，{summary}，近期高于先前较低记录。", reason,
                f"要以 {best.label} 版为对照，只改一个变量再测吗？", best)
    if tie:
        return ("steady", f"{recent.label} 版{metric} {recent.metric.score}，与先前较好记录持平。", reason,
                "先保持这一版，单独核对准备改动的部分吗？", best)
    label = "逐次改善" if all(a < b for a,b in zip(values, values[1:])) else "优于此前各次"
    return ("improving", f"同组{metric}{label}，最近 {recent.label} 版 {recent.metric.score}。", reason,
            "先保留当前结果，另做一次单变量小试吗？", recent)


def _quality(messages, table, best):
    """Do not evaluate historical replies against experiments that came later."""
    findings = []
    by_label = {e.label:e for e in table if e.metric}
    evidence = {e.evidence["ref"]["id"]:e for e in table}
    places = {row["id"]:i for i,row in enumerate(messages)}
    last = max((places.get(mid, -1) for mid in evidence), default=-1)
    for i, row in enumerate(messages):
        text = row["text"]
        entry = evidence.get(row["id"])
        if entry and row["speaker"] == "user" and not _ATTRIBUTED.search(text):
            before = entry.evidence["ref"]["start"] - row.get("start", 0)
            decision = re.match(r"我(?:们)?(?:决定|选择|把|改用|改成|给|加上|重新)(?!不).{1,100}?[。；\n]", text)
            if decision and decision.end() <= before:
                findings.append(dict(kind="decision", label=entry.label, note="本人对该次改动的说明。",
                                     **_evidence(row, 0, before)))
        if not _direct(text) or _SPECULATIVE.search(text):
            continue
        spans = list(_ranges(text))
        if row["speaker"] == "assistant" and i > last:
            # In an answer, a previously established label can stand alone.
            # Only test a labelled claim, never a letter inside a word.
            short = re.finditer(r"(?<![A-Za-z0-9])([A-Z])(?=\s*(?:最[好差优高低]|[是为有]|[0-9]+[/／]))", text)
            for m in short:
                if m[1] in by_label:
                    stop = re.search(r"[。！？!?；;，,\n]", text[m.end():])
                    end = m.end()+stop.start() if stop else len(text)
                    spans.append((m[1], m.start(), end))
        if not spans and i and progress._pair(messages[i-1], row) and _FEEDBACK.search(text):
            paired = evidence.get(messages[i-1]["id"])
            if paired:
                spans.append((paired.label, 0, len(text)))
        for label, left, right in spans:
            entry = by_label.get(label)
            piece = text[left:right]
            if not entry:
                continue
            kind, note = "", ""
            if row["speaker"] == "assistant" and i > last and not re.search(
                    r"并非|不是|不能说|不一定|未必|不代表|别说|不算|不算是|未证实|不可能|没说|无法|不确定|"
                    r"不应|不再|不见得|颜色|美观|审美|漂亮|喜欢|好看|prefer|\bnot\b", piece, re.I):
                value, _ = _select(piece, entry.metric.total, [], False)
                if _UNKNOWN.search(piece):
                    kind, note = "conflict", f"本人已有 {label} 版的测量记录，请核对答复所说的范围。"
                elif value and value.name == entry.metric.name and value.score != entry.metric.score:
                    kind, note = "conflict", f"答复中的数字与本人记录不符，{label} 版记录为 {entry.metric.score}。"
                elif best and re.search(r"最好|最佳|最优|最高|最差|最糟|最低|\b(?:best|worst)\b", piece, re.I):
                    better = bool(re.search(r"最好|最佳|最优|\bbest\b", piece, re.I))
                    worse = bool(re.search(r"最差|最糟|\bworst\b", piece, re.I))
                    values = [e.metric.value for e in by_label.values()]
                    highest = better and entry.metric.direction > 0 or worse and entry.metric.direction < 0
                    lowest = worse and entry.metric.direction > 0 or better and entry.metric.direction < 0
                    if ((highest or "最高" in piece) and entry.metric.value < max(values)
                            or (lowest or "最低" in piece) and entry.metric.value > min(values)):
                        kind, note = "conflict", f"答复中的排序与实测不符，请核对 {label} 版和其他版的原始数字。"
            if not kind and _FEEDBACK.search(piece):
                kind, note = "feedback", "有关具体改动的反馈，仍需回到原件核实。"
            if not kind and _PREFERENCE.search(piece):
                kind, note = "preference", "个人偏好，不能作为实测结果。"
            if kind:
                findings.append(dict(kind=kind, label=label, note=note, **_evidence(row, left, right)))
    return sorted(findings[-8:], key=lambda v:v["kind"] != "conflict")[:4]


def review(messages: list[dict], state: dict) -> dict | None:
    """Compare explicitly versioned trials in this ordered, authorized snapshot."""
    if not any(row.get("speaker") == "user" and _markers(row.get("text", "")) for row in messages):
        return None
    progress._validate_sources(messages)
    anchors = _goals(messages, state)
    first, original = anchors[0] if anchors else (-1, None)
    start, goal = anchors[-1] if anchors else (-1, None)
    entries = []
    positions = {}
    starts = dict(anchors)
    conditions = []
    context = ""
    for i, row in enumerate(messages):
        if row["speaker"] != "user" or i < first:
            continue
        scope = "previous" if i < start else "current"
        if i in starts:
            context = starts[i]["text"]
            positions = {}
        elif (not _markers(row["text"]) and _direct(row["text"])
              and (_SAME.search(row["text"]) or _CHANGE.search(row["text"]))
              and not _SPECULATIVE.search(row["text"])):
            # A separate, explicit statement about the experimental setup can
            # govern later trials. Its exact source remains independently visible.
            conditions.append(_evidence(row))
            context += "。" + row["text"]
        if _ATTRIBUTED.search(row["text"]) or direction._QUOTED.search(row["text"]):
            continue
        for label, left, right in _ranges(row["text"]):
            evidence = _evidence(row, left, right)
            position = positions.get(label)
            prior = entries[position] if position is not None else None
            item = _candidate(label, evidence, context, scope, prior)
            if not item:
                continue
            if item.correction:
                # Correcting B after D should not make B the latest design.
                entries[position] = item
            else:
                positions[label] = len(entries)
                entries.append(item)
    if not entries or (not goal and len(entries) < 2):
        return None
    active = [entry for entry in entries if entry.scope == "current"]
    status, summary, reason, question, best = _describe(active, goal)
    selected = {0, len(entries)-1, *range(max(len(entries)-10, 0), len(entries))}
    if best:
        selected.add(entries.index(best))
    return dict(status=status, summary=summary, next=question, reason=reason,
                observations=[entries[i].record() for i in sorted(selected)], omitted=len(entries)-len(selected),
                best=best.record() if best else None, latest=active[-1].record() if active else None,
                goal=goal, original=original, conditions=conditions[-4:], quality=_quality(messages[start+1:], active, best))
