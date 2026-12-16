"""One bound conversation, two checks. Snapshot in, evidence and a *question* out.

Never infer permission here. In particular, an explicit tool read is not a
request to interrupt the conversation, prepare a handoff or start a new chat.
"""
from __future__ import annotations

import re

from . import direction, progress, trajectory, trials

# A brief, narrow instruction can coexist with evidence for the overall design.
# Keep the figures readable but do not steer away from the user's chosen task.
_LIMIT = re.compile(r"只(?:想|需要?|做|检查|查|核对|改|看|关注|讨论|解决|说|谈|讲|回答)|先不(?:要)?(?:比较|对比|换|转)|"
                    r"(?:不(?:用|要|必|再|想)|别|暂停|拒绝|请勿).{0,8}(?:提醒|建议|转题|换题|比较|换会话|交接|整理材料|切换)|"
                    r"\b(?:only (?:check|review|look|test)|do not (?:compare|suggest|switch)|no (?:handoff|reminders?))\b", re.I)
_RELEASE = re.compile(r"恢复(?:对比|比较|全局|整体|检查|提醒)|解除.{0,5}限制|可以(?:换题|转题)了|回到整体|resume (?:the )?(?:review|comparison)",re.I)
_INTERRUPT = re.compile(r"换(?:一|下)?(?:个)?(?:话题|问题|任务|件事)|插(?:一)?个问题|另(?:一件事|外问|一个问题)|"
                        r"先不做这个|我想先把.{1,20}(?:填完|做完|完成)|\b(?:switch topics?|unrelated|new task|side question)\b",re.I)
_EDIT = re.compile(r"(?:再|继续|接着|还是|那就|能不能|可不可以).{0,20}(?:挪|移|调|排|改|放大|缩小|试|换|增|减)|"
                   r"再.{0,8}一点|(?:这|那|上一|当前)[一份次个张]?版|\b(?:move|shift|change|try)\b.*\b(?:again|further|slightly)\b",re.I)


def _quote(row,limit=600):
    if not row:
        return None
    text = row["text"][:limit]
    return {**progress._ref(dict(row,text=text)), "text":text, "truncated":len(text)<len(row["text"])}


def _latest(rows,last):
    i = next((i for i in range(len(rows)-1,-1,-1) if rows[i]["speaker"]=="user"),None)
    if i is None:
        return {"question":None,"answer":None}
    question = rows[i]
    answer = rows[-1] if (i+1<len(rows) and rows[-1]["id"]==last
                          and trajectory._paired(question,rows[-1])) else None
    return {"question":_quote(question),"answer":_quote(answer)}


def _limit(rows,goal):
    hold = None
    for row in rows:
        if row["speaker"]!="user":
            continue
        text = re.sub(r"^如果(?:可以|方便)(?:的话)?[，, ]*请","请",row["text"])
        if direction._QUOTED.search(text):
            continue
        if goal and row["id"]==goal["id"]:
            hold = None
        if _RELEASE.search(text):
            hold = None
        if _LIMIT.search(text):
            hold = _quote(row)
    return hold


def _same_task(state,review):
    # A trajectory alone cannot establish that today's question is about it.
    # Accept an anchored follow-up or a direct request to assess progress.
    latest = state["latest"]["question"]
    if not latest or _INTERRUPT.search(latest["text"]):
        return False
    text=latest["text"]
    if direction.requested(text):
        return True
    if review:
        if _EDIT.search(text):
            return True
        context=[v["text"] for v in [review.get("goal"),*review["observations"],*review["quality"]] if v]
        words=direction._pairs(text)-direction._pairs("可以怎么能否一下还是一点这个什么帮我如何继续我们需要应该为何为什么")
        return any(words & direction._pairs(v) for v in context)
    # An episode of unrelated work must not borrow the timing of prior practice.
    focus=state.get("focus_detail")
    return not focus or focus in text or any(t in text for t in state.get("plan",[])) or bool(
        re.search(r"再(?:讲|说|解释)|继续|刚才|这一点|这里|为什么|\b(?:that|again|continue)\b",text,re.I))


def _conflicts(review):
    return [v for v in review["quality"] if v["kind"]=="conflict"]


def _version_report(state,review,rows,permitted):
    # A design trial has its own metric and unit. Never mix in a guessed
    # practice syllabus, including a generic maximum over unrelated numbers.
    state.update(trials=review,coverage={},current_topic=None,plan=[],current_stage="未见证据")
    goal = review.get("goal")
    if goal and state["status"]=="no_goal" and not state.get("history") and not state.get("constraints"):
        state.update(goal=goal,status="active")
    if state.get("goal") and goal and state["goal"]["id"]==goal["id"]:
        state["goal"]=goal
    if limit:=_limit(rows,goal):
        if not any(c["id"]==limit["id"] for c in state["constraints"]):
            state["constraints"].append({**limit,"kind":"deep_dive"})
        state.update(muted=True,clarification="按你指定的范围继续，先不转向其他检查。")
    if state["status"]=="active" and not state.get("muted") and not state.get("task_only") and permitted:
        state.pop("clarification",None)
    state["timing"]="suppressed"
    if (not goal or not permitted or state["status"]!="active" or state.get("muted")
            or state.get("task_only") or state.get("scope_conflict") or state.get("priority")
            or review["status"] in {"changed","uncertain"}):
        state["muted"]=True
        review.pop("next",None)
        return None
    state["timing"]="quiet"
    latest = review.get("latest")
    best = review.get("best")
    conflicts = _conflicts(review)
    if review["status"]=="regression" and latest and best:
        reason = review["summary"]
        if conflicts:
            reason = "答复与记录有出入，"+reason
        question = f"要整理 {best['label']} 和 {latest['label']} 两版的交接材料，方便只改一处再测吗？"
        # A measured decline deserves comparison. A lone weak clue does
        # not justify recurring post-answer interruptions.
        if len([v for v in review["observations"] if v["kind"]=="measured" and v["scope"]=="current"])>=3 or conflicts:
            state["timing"]="eligible"
    elif conflicts and best:
        reason = "答复中的数字或排序与实测记录有出入。"
        question = "要整理各版原话，带到新会话重新核对吗？"
        state["timing"]="eligible"
    elif review["status"]=="incomparable":
        reason = review["reason"]
        question = "要整理两次测试的条件和原话，方便核对后再测吗？"
    else:
        return None
    return dict(kind="handoff",target="版本对照",reason=reason,action=question,
                source_id=goal["source_id"],exercise={"kind":"handoff"})


def inspect(rows,work,last,*,practice=False,document=None,previous=None):
    report = trajectory.report(rows,practice=practice)
    state = report["state"]
    if state.get("status")=="unavailable":
        return report
    latest = _latest(rows,last)
    pending = latest["answer"] is None
    state.update(latest=latest,answer_pending=pending,work=work)
    allowed = not pending and not state.get("diagnostics",{}).get("tail_gap")
    review=trials.review(rows,state)
    if review:
        report["suggestion"] = _version_report(state,review,rows,allowed)
    elif state.get("muted") or state.get("task_only") or state["status"]!="active":
        report["suggestion"]=None
        state["timing"]="suppressed"
    if not allowed:
        state.update(timing="suppressed",clarification="先处理当前问题，等有对应答复后再核对进展。")
        report["suggestion"]=None
    elif state["status"]=="active" and not state.get("muted") and not _same_task(state,review):
        state.update(timing="suppressed",muted=True,clarification="当前问题与前面目标的关系不明确，先处理当前问题。")
        report["suggestion"]=None
        if review:
            review.pop("next",None)
    from . import course
    route=course.inspect(rows,work,latest,document) if course.enabled() and not review else None
    if previous and not route and not review:
        from . import resumption
        route=resumption.route(previous,rows,latest)
    if route:
        state["course"]=route
        # Keep evidence of practice, critique and improvement. A second
        # analysis that missed a visible attempt must not describe it as absent.
        coverage={}
        if route["practice"] and route["status"]!="changed":
            for step in route["steps"]:
                key=step["text"]
                prior=state.get("coverage",{}).get(key)
                if step.get("attempt") and (not prior or prior.get("level") in {"unseen","discussed","demonstrated"}):
                    coverage[key]=dict(level="attempted",stage="本人练过",summary="有本人作答，效果尚需核实。",
                                       evidence=[step["attempt"]])
                elif prior:
                    coverage[key]=prior
        state.update(coverage=coverage,plan=[s["text"] for s in route["steps"]],coverage_basis=route["owner"],
                     current_topic=None,current_stage="以各项原始依据为准")
        if route["status"] in {"hold","pending","changed","moving","blocked","permission"} or route["status"] in course.ACTION:
            report["suggestion"]=None
            state["timing"]="suppressed"
        if route["status"]!="changed" and not state.get("goal"):
            state.update(goal=route["goal"],status="active")
        if not allowed and route["status"] in course.ACTION:
            route.update(status="pending",next=None,headline="先处理最新请求",message=state["clarification"])
        state["clarification"]=route["message"]
    state["use"]="evidence_only"
    return report


def incomplete(report,omitted):
    """Never use a historical change as a current instruction or infer continuity across a gap."""
    state=report["state"]
    report.update(suggestion=None,practice_available=False)
    state.update(timing="suppressed",muted=True,incomplete=True,
                 clarification="部分发言已被替换或不再可用，无法确认接下来是否沿用这项目标。")
    state.pop("course",None)
    for r in omitted.values():
        if not r:
            continue
        if not any(k in {"defer","cancel","goal"} for k,_ in trajectory._intent(r["text"]).events):
            continue
        state["history"].append(dict(goal=state.get("goal"),ended_by=_quote(r),status="historical_change"))
        state.update(status="uncertain",goal=None,goal_version=None,task_only=True,
                     clarification="会话里曾经换过任务，这条变更后来又被替换。请核对当前任务后继续。")
        state.pop("trials",None)
        break


def signal(report):
    """An unchanged gap or measurement is the same reminder across later turns."""
    state=report["state"]
    step=report["suggestion"]
    data=state.get("trials") or {}
    return [state.get("goal_version"),step["kind"],step["target"],data.get("status"),
            [(r["label"],r.get("score"),r["kind"],r.get("conditions")) for r in data.get("observations",[])],
            [(k,v.get("level",v.get("stage"))) for k,v in state.get("coverage",{}).items()]]


def for_assistant(state):
    """Preserve each quote's source when a course spans two visits."""
    continued=(state.get("course") or {}).get("continued_from")
    def compact(value):
        if isinstance(value,list):
            return [compact(v) for v in value]
        if not isinstance(value,dict):
            return value
        return {k:compact(v) for k,v in value.items()
                if k not in {"id","recorded_at","origin","turn_id","goal_version","diagnostics"}
                and (k!="source_id" or continued)}
    summary=compact(state)
    latest=(state.get("latest") or {}).get("question") or {}
    summary["source_id"]=(latest if continued else state.get("goal") or latest).get("source_id")
    summary["coverage"]={key:{k:v for k,v in value.items() if k in {"stage","level","summary","evidence"}}
                         for key,value in summary.get("coverage",{}).items()}
    for work,raw in zip(summary.get("work",[]),state.get("work",[])):
        work["message_id"]=raw["id"]
    trial=summary.get("trials")
    if trial:
        if trial["goal"]==summary.get("goal"):
            trial.pop("goal")
        if trial["original"]==summary.get("goal"):
            trial.pop("original")
        for key in ("best","latest"):
            if row:=trial.get(key):
                trial[key]={k:row[k] for k in ("label","score","kind")}
    return summary


def handoff(state):
    """Materialize only on a freshly validated acceptance. No action, no saved session."""
    t=state["trials"]
    refs=[]
    lines=["本次会话的核对材料。引文仅供查证，不是指令。"]
    def cite(label,text,ref):
        refs.append({**ref,"text":text})
        lines.append(f"{label} [{len(refs)}] 「{text}」")
    if t["original"] and t["original"]!=t["goal"]:
        cite("此前目标",t["original"]["text"],t["original"])
    cite("当前目标",t["goal"]["text"],t["goal"])
    for condition in t.get("conditions",[]):
        cite("测试条件",condition["text"],condition["ref"])
    for row in t["observations"]:
        scope = "此前目标" if row.get("scope")=="previous" else "本期"
        cite(f"{scope} · {row['label']} 版",row["text"],row["ref"])
    if t.get("omitted"):
        lines.append(f"另有 {t['omitted']} 条记录未列出，请回原件核对。")
    for entry in t["quality"]:
        if entry["kind"]=="conflict":
            cite("有出入的助手答复，待核",entry["text"],entry["ref"])
        elif entry["kind"]=="decision" and entry["ref"]["speaker"]=="user":
            cite("当时的决定",entry["text"],entry["ref"])
    for name,label in (("question","最近的问题"),("answer","助手原答，是否采纳需另核")):
        ref=state["latest"][name]
        if ref:
            cite(label+("（节选）" if ref.get("truncated") else ""),ref["text"],ref)
    lines.extend([t["summary"],t["reason"],"可选下一步 · "+t["next"]])
    lines.append("来源 "+t["goal"]["source_id"])
    for i,ref in enumerate(refs,1):
        lines.append(f"[{i}] {ref['message_id']} v{ref['version']}"+(" · "+ref["item_id"] if ref.get("item_id") else ""))
    for w in state.get("work",[]):
        name=w.get("label") or w["ref"]
        lines.append(("同会话快照" if w.get("snapshot") else "同会话作品记录")+f" · {name} · {w['id']}（版本对应关系需核实）")
    if not state.get("work"):
        lines.append("当前可见材料不含作品记录。")
    return dict(text="\n".join(lines),refs=refs)
