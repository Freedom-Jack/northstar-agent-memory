"""Rebuild a single authorized conversation from current passages, without retaining a copy.

The caller owns selection, trusted thread identity, version checks and one-shot delivery.
An offer is a question for the current conversation. No answer is amended, no action is run.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import re


_YES = re.compile(
    r"(?:(?:好(?:的|啊)?|行(?:啊)?|可以|同意|没问题|我同意)[，,。 ]*)?"
    r"(?:(?:就)?(?:按|照)(?:你(?:刚才|刚)?(?:说|提|建议|推荐)的(?:那项|那题|练习)?|这个|这个建议|这项建议|刚才的建议)"
    r"[，, ]?(?:来|做|开始(?:练习)?|出题|进行|执行这项练习)吧?"
    r"|(?:我们|请)?(?:开始(?:下一题|练习)?|出题|继续)吧?)"
    r"|好(?:的|啊)?|行(?:啊)?|可以|同意|没问题|我同意"
    r"|(?:yes|ok(?:ay)?|sure)(?:[, ]+(?:let['’]s start|please start|go ahead)"
    r"(?: with (?:the|your) (?:suggested exercise|suggestion))?)?", re.I,
)
_QUOTED = re.compile(
    r"""^\s*(?:[>"'“「『‘]|转述|转引|引用|原文|示例|例如|假设|如果|(?:他|她|有人|作者|文中|同事)(?:说|问|写)|suppose\b|if\b|quote\b)"""
    r"|<pasted_content>|<northstar-context>|\[Pasted text|[「“‘『].{0,100}(?:目标|暂停|下一步|练习)"
    r"|^\s*(?:资料|摘录|转发|示范|~{3}|\x60{3}|按照原文|请总结|(?:请)?分析(?:以下|这段))"
    r"|(?:翻译|译成|译为|转译|润色|改写)(?:这|下|为|成|一|引|句|英|中|[:： ])|\b(?:translate|paraphrase|rewrite)\b"
    r"|(?:同事|朋友|同学|学生|同伴|作者|他|她)(?:说|问|写道|表示)|\b(?:said|says|wrote|asked)\s*[:,'“\x22]", re.I,
)
_NEXT = re.compile(
    r"(?:下一步|下一题|接下来(?:怎么|该|练|做)|(?:哪些|什么|哪里|还有).{0,10}(?:空白|没.{0,4}(?:覆盖|练|涉及)|遗漏|漏掉|没过|没做|缺口)"
    r"|还缺什么|查漏补缺|检查.{0,5}进度|\bwhat(?:'s| is| should (?:we|i) do) next\b|\bwhat (?:did we miss|is missing)\b)", re.I,
)


def accepts(text: str) -> bool:
    """Only a whole, unqualified assent. The caller must already have one live offer."""
    return len(text) <= 100 and bool(_YES.fullmatch(text.strip().rstrip("。！!.")))


def requested(text: str) -> bool:
    """Recognize a direct question, not a promise, a quotation or a request to watch later."""
    if _QUOTED.search(text) or re.search(
        r"(?:不想|别|不要|不用|拒绝|暂停|不要再|don['’]t).{0,12}(?:下一|建议|提醒|next)|"
        r"(?:下一|接下来|提醒).{0,8}(?:别|不要|不用|暂停|先不)", text, re.I,
    ):
        return False
    for clause in re.split(r"[。！!；;\n]|(?<=[?？])", text):
        if not _NEXT.search(clause) or re.search(
            r"留意|以后|将来|待会|回头|如果|假如|提到|说过|他问|我的下一步|我下一步|[‘“「『]", clause
        ):
            continue
        if clause.strip() in {"下一步", "下一题", "查漏补缺"} or re.search(
            r"[？?]|怎么|哪|什么|如何|请|帮我|建议|检查|列出|告诉我|给个|what", clause, re.I,
        ):
            return True
    return False


_GOAL = re.compile(
    r"^(?:(?:我(?:们)?(?:的)?)?(?:新|首要|当前)?目标(?:是|改[成为]|换[成为]|[:：]|调整为)"
    r"|(?:把)?目标(?:改[成为]|换[成为]|调整为)|(?:现在|这次|我们)?改为"
    r"|(?:我(?:们)?(?:想|希望|要|打算|准备)(?:去)?|(?:请)?[陪帮带]我)(?:全面|整体|系统地?)?(?:准备|备考|复习|学会|学习|搞懂|理解|掌握|完成|改善|改进|熟悉|面试)"
    r"|(?:my|our|the) (?:new |current )?(?:goal|objective|aim) is\b|(?:help me|i want to) (?:prepare|practice|learn|understand|design)\b)",
    re.I,
)
_INTERVIEW = re.compile(r"面试|(?:去|要)面.{0,16}设计|\binterview\b", re.I)
_PERSONAL_INTERVIEW = re.compile(
    r"^(?:(?:请)?[带陪帮]我|我(?:们)?(?:下周|最近|明天|这周|快|正|在|即将|马上|就要|想|希望|准备|要|有|打算|将|面试))"
    r"|[，, ](?:请)?[带陪帮]我(?:从头|整体|全面|过|练|准备|复习)"
    r"|^(?:(?:please )?help me (?:prepare|practice|review)|i(?:['’]m| am| will)? (?:prepar|practi[cs]|have |study|going ))", re.I,
)
_OTHER_OR_DENIED = re.compile(
    r"(?:不再|不打算|不想|放弃|不准备|没(?:有)?|无需|不需要|不去|不是|并非).{0,18}(?:目标|准备|面试|去面|练习)"
    r"|(?:替|帮|陪|为|给)(?:我的?)?(?:朋友|同学|同事|别人|他|她|客户|学生|候选人)"
    r"|\b(?:not|no|never|don['’]t|won['’]t|isn['’]t|aren['’]t)\b.{0,50}\b(?:interview|prepar\w*)\b"
    r"|\b(?:prepare|help|coach|for) (?:my |our |a |the )?(?:friend|coworker|colleague|student|candidate|him|her|them)\b", re.I,
)
_PAUSE = re.compile(r"暂停|先停|先不练|先歇|别恢复|不恢复|到此为止|(?:别|不要|不用).{0,6}(?:提醒|建议|出题)|\b(?:pause|stop for now)\b", re.I)
_DEPTH = re.compile(r"深挖|想深入|专门研究|只(?:想|练|看|讲|聊|讨论)|先别|先不要|别(?:切换|催|换|推进|打断)|deep dive|focus only", re.I)
_EXPLORE = re.compile(r"探索|随便(?:问|聊)|发散|岔开|\b(?:explore|brainstorm|what if)\b", re.I)
_DECLINE = re.compile(r"^(?:不[，。！ ]?|先不|算了|下次|拒绝|no[,. ]*|not now)(?:要|了|用|必|行|好|做|继续|改|开始|先|$|[，。！, .])|别再提醒", re.I)
_RESUME = re.compile(
    r"(?:^|[，。！,;\s])(?:我们|现在|可以|请|好|重新|继续|还是|那就|来)*"
    r"(?:恢复(?:练习|原|目标|主线|备考|面试|学习)|回到?(?:原来(?:的)?|之前的)?(?:目标|主线)|按原目标|取消.{0,8}(?:限制|暂停)|解除.{0,8}(?:限制|暂停)|resume\b|back to\b)", re.I,
)
_LIMIT = re.compile(r"不要|不能|禁止|不得|必须|不允许|只允许|不超过|以内|限制为|\b(?:never|cannot|must|only use|do not)\b", re.I)


def _goal(text: str) -> str:
    phrase = re.split(r"(?<=[。！？!?])|\n|(?<=\.)\s", text, maxsplit=1)[0].strip()
    if (_QUOTED.search(phrase) or _OTHER_OR_DENIED.search(phrase)
            or re.search(r"不是.{0,5}目标|不再|不打算|不想|放弃|不准备", phrase)):
        return ""
    if re.search(r"^(?:我的|我们的)?目标是(?:什么|啥|哪)|^(?:什么|哪个).*目标", phrase):
        return ""
    start = re.sub(r"^(?:这次|这回|今天|接下来|目前|最近|明天|下周|现在|本周)[，, ]*", "", phrase)
    if _GOAL.search(start):
        return phrase
    if _INTERVIEW.search(phrase) and not _change(phrase) and _PERSONAL_INTERVIEW.search(start):
        return phrase
    return ""


def _change(text: str) -> str | None:
    if _PAUSE.search(text) and not re.search(r"(?:解除|取消).{0,6}暂停", text):
        return "paused"
    if _DECLINE.search(text):
        return "declined"
    if _EXPLORE.search(text):
        return "exploring"
    if _DEPTH.search(text):
        return "deep_dive"
    if _RESUME.search(text):
        return "active"
    return None


def _ref(row: dict, phrase: str | None = None) -> dict:
    """Offsets address the selected version. A corrected passage is not the archived message."""
    text = row["text"] if phrase is None else phrase
    start = row.get("start", 0) + row["text"].index(text)
    ref = {key: row[key] for key in ("source_id", "speaker", "origin", "occurred_at", "recorded_at", "turn_id", "item_id")
           if key in row}
    ref.update(id=row["id"], message_id=row["id"], version=row.get("version", 1), start=start, end=start + len(text))
    return ref


def _user(row: dict) -> bool:
    return row["speaker"] == "user" and row.get("origin") == "typed" and not _QUOTED.search(row["text"])


def latest_goal(messages: list[dict]) -> tuple[int, dict | None]:
    for index in range(len(messages) - 1, -1, -1):
        row = messages[index]
        if _user(row) and (phrase := _goal(row["text"])):
            return index, {**_ref(row, phrase), "text": phrase}
    return -1, None


def _limits(rows: list[dict]) -> tuple[str, list[dict]]:
    status, controls = "active", []
    for row in rows:
        if not _user(row):
            continue
        text = row["text"]
        change = _change(text)
        if change == "active":
            for control in controls:
                if control["kind"] != "constraint" and "ended_by" not in control:
                    control["ended_by"] = _ref(row)
            status = "active"
        elif change:
            status = change
            controls.append({**_ref(row), "kind": change})
        if _LIMIT.search(text) and not change:
            controls.append({**_ref(row), "kind": "constraint"})
    return status, controls


def _outline(goal: str) -> list[str]:
    """Keep a user's sequence when present. Topic names remain labels, never commands."""
    match = re.search(r"(?:依次|按顺序|分别|逐项|逐个|先(?=.{1,50}(?:再|然后|最后|接着)))(.+)", goal)
    if not match:
        return []
    parts = re.split(r"[、，,和与及。！？；]|(?:然后|接着|最后|再)", match[1])
    labels = []
    for part in parts:
        label = re.sub(r"^(?:练习|练|看|学|复习|探究|检查|试试|讲|了解|讨论|做|过一遍|过)+", "", part.strip())
        if label and re.fullmatch(r"[\w +\-]{1,24}", label) and label not in labels:
            labels.append(label)
    return labels if 1 < len(labels) <= 20 else []


_SYSTEM = re.compile(r"系统设计|系统架构|\bsystem design\b", re.I)
_NAMES = {
    "架构": r"架构|端到端|服务边界|请求链路|\barchitecture\b",
    "检索": r"检索|召回|候选(?:数|量)|\bretrieval\b",
    "评估": r"评估|评测|测评|效果验证|\bevaluation\b",
    "上线": r"上线|部署|发布|回滚|运维|\bdeployment\b",
    "容量": r"容量|吞吐|峰值|并发|\bcapacity\b",
    "数据权限": r"数据权限|鉴权|越权|隐私|访问权限|\bprivacy\b",
    "可靠性": r"可靠性|容错|故障恢复|容灾|\breliability\b",
}


def _plan(goal: str, rows: list[dict]) -> tuple[list[str], bool]:
    if labels := _outline(goal):
        return labels, False
    # A suggested coverage check, not a record that the user committed to a syllabus.
    if _SYSTEM.search(goal) and _INTERVIEW.search(goal):
        scope = ["架构", "评估", "上线"]
        for name, pattern in _NAMES.items():
            if name not in scope and (re.search(pattern, goal, re.I)
                    or any(_user(r) and re.search(pattern, r["text"], re.I) for r in rows)):
                scope.insert(-1, name)
        return scope, True
    if re.search("学习|理解|学会|搞懂|探究|掌握", goal):
        return ["原理", "测量", "应用"], True
    if re.search("改进|优化|改版|设计", goal):
        return ["使用场景", "备选方案", "评估"], True
    return [], True


def _topic(text: str, topics: list[str]) -> str | None:
    candidates = [(m.start(), -len(t), t) for t in topics
                  if (m := re.search(_NAMES.get(t, re.escape(t)), text, re.I))]
    return min(candidates)[-1] if candidates else None


_TRY = re.compile(
    r"我(?:已经|又|再|这次|继续|先|刚才|最初|实际|自己|在.{0,10}时)?(?:用|画|按|选|取|试|答|做|测|算|把|写|缩|减|给|加|调|拍|改|完成|比较|设计|实现|部署|验证|记录|检查|选择)"
    r"|我(?:已经|刚|之前|曾经)?(?:练过|练完|演练|尝试过|讲过)|(?:我|我的)(?:答案|方案|回答)(?:是|为|如下|[:：])"
    r"|\bI (?:used|drew|tested|worked|tried|measured|implemented|chose|designed|practiced)\b", re.I,
)
_RESULT = re.compile(
    r"(?:验收|核验|实测|评测|测试)(?:结果|全部|均)?通过|(?:满足|符合)(?:评分|验收|评测)标准|"
    r"(?:读对|答对|正确率|得分|通过率|准确率).{0,8}[零一二三四五六七八九十百\d]+(?:人|分|%|％|项)|\btests passed\b", re.I,
)
_WORSE = re.compile(
    r"恶化|更差|变差|退步|(?:读对|答对|通过率|得分|准确率|正确率|完成率).{0,10}(?:降到|下降|降低|下滑|减少)"
    r"|(?:错误率|耗时|延迟|失败率).{0,10}(?:上升|增长|升到|变高)|\b(?:worse|regressed)\b", re.I,
)
_BETTER = re.compile(r"改善|解决了|进步|进展|好转|提升|已经有|已补|更好|通过了|不再|improved", re.I)
_UNRESOLVED = re.compile(r"仍|还是|还缺|还没|没说明|没有解释|缺少|只[有给报]|不足|缺乏|未说明|\bstill\b", re.I)
_AGAIN = re.compile(r"再(?:解释|讲|说|谈)|重复|重新解释|再来一次|again", re.I)
_STAGES = ("未见证据", "讨论过", "本人练过", "有表现依据")


@dataclass(frozen=True)
class _Turn:
    topic: str
    user: dict
    feedback: dict | None
    stage: int
    trend: str
    result: dict | None

    @property
    def reply(self):
        return self.feedback["text"] if self.feedback else ""

    def evidence(self) -> dict:
        evidence = {"activity": _ref(self.user), "stage": _STAGES[self.stage], "trend": self.trend}
        if self.feedback:
            evidence["feedback"] = _ref(self.feedback)
        if self.result:
            evidence["result"] = _ref(self.result)
            evidence["basis"] = "答复中报告的结果，未独立验证" if self.result["speaker"] == "assistant" else "本人自述结果，未独立验证"
        return evidence


def _turn(topic: str, user: dict, reply: dict | None) -> _Turn:
    text = user["text"]
    practice = bool(_TRY.search(text) and not re.search(r"我(?:还|从来)?(?:没|不|未)|应该|假设|如果|[？?]", text))
    result, trend = None, "unknown"
    if practice:
        for row in (user, reply):
            if not row:
                continue
            content = row["text"]
            if re.search(r"[?？]|假如|如果|假设|并未|未通过|不满足|未满足|不能确认|没有通过|没有下降|不一定|可能|例如", content):
                continue
            if _WORSE.search(content):
                trend = "declining"
                if _RESULT.search(content):
                    result = row
            elif _RESULT.search(content):
                trend, result = "reported", row
            elif _BETTER.search(content):
                trend = "improving"
    return _Turn(topic, user, reply, 3 if result else 2 if practice else 1, trend, result)


def _events(rows: list[dict], topics: list[str]) -> list[_Turn]:
    result = []
    for i, user in enumerate(rows):
        if not _user(user) or _change(user["text"]):
            continue
        topic = _topic(user["text"], topics)
        if not topic:
            continue
        reply = rows[i+1] if i + 1 < len(rows) else None
        if reply and (reply["speaker"] != "assistant" or reply.get("origin") != "assistant_output"
                      or reply.get("turn_id") != user.get("turn_id")):
            reply = None
        result.append(_turn(topic, user, reply))
    return result


def _pairs(text: str) -> set[str]:
    return set(re.findall(r"(?=([\u4e00-\u9fff]{2}))", text)) | set(re.findall(r"[a-z]{3,}", text.casefold()))


def _current(events: list[_Turn], topics: list[str], final: list[dict]) -> str | None:
    if not final or not _user(final[0]):
        return None
    if direct := _topic(final[0]["text"], topics):
        return direct
    words = _pairs(" ".join(row["text"] for row in final))
    matches = [(len(words & _pairs(e.user["text"] + " " + e.reply)), i, e.topic) for i, e in enumerate(events)]
    if matches and max(matches)[0]:
        return max(matches)[2]
    return None


def _coverage(topics: list[str], events: list[_Turn]) -> dict:
    result = {}
    for topic in topics:
        attempts = [event for event in events if event.topic == topic]
        # A follow-up question is not another attempt or a changed result.
        practice = [event for event in attempts if event.stage >= 2]
        best = max(reversed(attempts), key=lambda e: (e.stage, e.trend != "declining"), default=None)
        result[topic] = {
            "stage": _STAGES[best.stage if best else 0],
            "best": best.evidence() if best else None,
            "latest": (practice or attempts)[-1].evidence() if attempts else None,
        }
    return result


def _repeated(recent: list[_Turn]) -> bool:
    """Require a recurring unresolved issue or repeated explanation, not just a topic count."""
    if len(recent) < 3 or len({e.topic for e in recent}) != 1:
        return False
    if any(e.trend != "unknown" or _BETTER.search(e.reply) for e in recent[-2:]):
        return False
    if all(e.stage == 1 for e in recent):
        return (sum(bool(_AGAIN.search(e.user["text"])) for e in recent) >= 2
                and (bool(_pairs(recent[0].reply) & _pairs(recent[-1].reply)) or bool(_UNRESOLVED.search(recent[-1].reply))))
    if not all(e.stage == 2 for e in recent):
        return False
    misses = [e for e in recent if _UNRESOLVED.search(e.reply)]
    if len(misses) < 2 or misses[-1] != recent[-1]:
        return False
    numeric = all(re.search(r"(?:\d+|[一二三四五六七八九十百]+)(?:个|条|份|项|毫秒|秒|%|$)", e.user["text"]) for e in recent)
    problems = [_pairs(_UNRESOLVED.sub("", e.reply)) for e in misses]
    return numeric or any(p & q for i, p in enumerate(problems) for q in problems[i+1:])


def _activity(target: str, topic: str | None) -> tuple[str, str]:
    if re.search("架构|系统全貌|端到端", target):
        setup = "请把刚才的检索放回完整请求链路。" if topic == "检索" else "请为内部资料库设计一个问答服务。"
        return ("要试一轮端到端架构设计吗？",
                f"{setup}从收到请求到返回结果，哪些组件依次参与？请指出其中一处超时后可以怎样降级。")
    if re.search(r"评估|测评|评测|验证", target):
        return ("要做一次效果与代价的评估吗？",
                "用同一批输入对照两种方案，你会选哪一个效果指标和哪一个代价指标？两者冲突时怎样判断能否采用？")
    if re.search("测量|观测|测温", target):
        return ("要把刚才的解释变成一组可验证的观测吗？",
                "请设计一次对照测量，选两个可比较的地点或样本。你会在什么时刻记录哪个量，如何排除一个干扰因素？")
    if re.search("上线|发布|部署", target):
        return ("要演练一次上线决策吗？", "第一批用户出现异常时，哪个信号足以让你停止扩大流量？请说明如何验证回滚有效。")
    if target == "曝光":
        return ("要试一道曝光选择题吗？", "保持构图不变，主体偏暗、背景很亮。你会先调哪项曝光设置，如何检查高光有没有丢失？")
    if target == "检索":
        return ("要试一道检索设计题吗？", "同一个问题有多种说法，怎样找回相关内容？请说出一个漏掉关键依据的例子和改进办法。")
    return (f"要以「{target}」做一个对照吗？", f"围绕主题「{target}」，请给出两个备选做法。哪个条件变化时你会改选另一个？")


def _offer(goal: dict, coverage: dict, inferred: bool, recent: list[_Turn], current: str | None,
           requested: bool) -> dict | None:
    axis = recent[-1].topic if recent else current
    stalled = _repeated(recent)
    regression = (len(recent) == 3 and len({e.topic for e in recent}) == 1
                  and all(e.trend == "declining" for e in recent[-2:])
                  and coverage[axis]["best"]["trend"] == "reported")
    if not requested and (current != axis or not (regression or stalled)):
        return None
    if regression:
        target = "版本对比"
        reason = f"「{axis}」较早有可回看的表现记录，最近两次反馈都显示下降。"
        metric = "同一指标"
        for event in recent:
            if event.result and (match := re.search(r"读对(?:人数)?|答对(?:人数)?|通过率|得分|准确率|正确率|完成率", event.result["text"])):
                metric = match[0] + ("人数" if match[0] in {"读对", "答对"} else "")
                break
        action = "要在这里对比先前表现较好的一版和最近一版吗？"
        exercise = f"请对比「{axis}」早先表现较好的一版和最近一版，指出一处变动。若只保留这项差异，怎样用「{metric}」复测它的影响？"
        kind = "compare"
    else:
        # Select the first unpracticed area, never an item already exercised.
        target = next((name for name, item in coverage.items()
                       if (not stalled or name != axis) and item["stage"] in _STAGES[:2]), None)
        if not target and requested:
            target = next((name for name, item in coverage.items() if item["stage"] in _STAGES[:2]), None)
        if not target:
            return None
        if stalled:
            context = f"最近几次都围绕「{axis}」"
        else:
            context = "按这次会话的记录"
        reason = f"{context}，还没看到你练过「{target}」。"
        action, exercise = _activity(target, axis)
        if inferred:
            action = "这只是建议，" + action
        kind = "coverage"
    return {"kind": kind, "target": target, "reason": reason, "action": action, "exercise": exercise,
            "source_id": goal.get("source_id"), "evidence": [e.evidence() for e in recent]}


def report(messages: list[dict], *, requested: bool = False) -> dict:
    """One ordered, current, authorized thread including the latest user turn and delivered reply.

    requested=False is for isolated evaluation only. The product must explicitly opt in.
    """
    start, goal = latest_goal(messages)
    goal_version = hashlib.sha256(json.dumps(goal, ensure_ascii=False, sort_keys=True).encode()).hexdigest() if goal else None
    rows = messages[start+1:]
    status, limits = _limits(messages[start:] if goal else rows)
    topics, inferred = _plan(goal["text"], rows) if goal else ([], False)
    last = next((i for i in range(len(rows)-1, -1, -1) if rows[i]["speaker"] == "user"), len(rows))
    events = _events(rows[:last], topics)
    current = _current(events, topics, rows[last:])
    coverage = _coverage(topics, events + _events(rows[last:], topics))
    state = {
        "goal": goal, "goal_version": goal_version, "status": status if goal else "no_goal",
        "constraints": limits, "coverage": coverage, "coverage_basis": "suggested" if inferred else "stated",
        "current_topic": current, "current_stage": coverage[current]["stage"] if current else _STAGES[1] if rows else _STAGES[0],
    }
    suggestion = None
    if goal and status == "active" and messages and (requested or messages[-1]["speaker"] == "assistant"):
        suggestion = _offer(goal, coverage, inferred, events[-3:], current, requested)
    return {"state": state, "suggestion": suggestion}
