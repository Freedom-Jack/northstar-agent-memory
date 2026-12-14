"""Reconstruct visible lines of work around dated objectives, never around a title alone.

Keep independent evidence for choosing the subject, following a change of method,
and evaluating an observation. The graph is rebuilt from authorized endpoints.
A tentative connection is never itself a bridge to another source.
"""
from collections import defaultdict
from dataclasses import dataclass
import re

from . import membership, outcomes
from .core.reader import normalize_time
from .maintenance.store import key

# Qualifiers are useful for checking a trial but are poor subject identifiers.
_QUALIFIERS = re.compile(
    r"为什么|怎么|每次|我想让|我的目标|我希望|也能|能够|不需要|可以|不必|一次|下个|这个|个月|之前|"
    r"早先|起初|最初|构想|问题|这次|我们|现在|暂时|到时候|时候|本月|以前|后来|已经|需要|"
    r"不在场?|独自|能够|自己|还没|目标|达成|所有|全部|实测|成功|试用|使用|试过|确认|没完成|"
    r"第一次|头一次|第一回|头一回|初次|首次|初访者?|来的人|新手|初学者|参加者|第一次来|参与者|"
    r"学员|学生|游客|邻居|新人|用户|熟人|客人|读者|顾客|管理人员?|管理员|工作人员|老师|志愿者|"
    r"指导员|教练|助手|店员|同事|教过|指导|带路|提示|帮忙|协助|帮助|问人|求助|打听|"
    r"资料|手机号码?|电话号码?|邮箱|账号|登录|注册|入口|现场|打开|完成|做完|决定|因为|导致|留下|"
    r"[零一二两三四五六七八九十百\d]+[名位人张个次份天]?|"
    r"\b(?:original|goal|want|first|never|only|without|independently|new|alone|my|our|made|"
    r"worked|work|tried|test|teacher|tutor|staff|guide|trial|five|all|three|no|not|did|correctly)\b",re.I)
_GLUE = re.compile(r"[的了着也都把请在有到是时这他她它从还让能我给和不没就来一个那又才已或几后前过所但与按再用为而得被着将]")
# Shared pronouns or conditions must not outvote different tasks.
_FACETS = tuple(re.compile(pattern,re.I) for pattern in (
    r"初次|头一[次回]|第一[次回]|首次|初访|新手|初学|新[人客]|first.time|newcomer|beginner",
    r"独自|独立|自己|自行|没人|不靠|无需.*帮助|without help|independently|alone",
    r"无网|断网|离线|没网|不联网|offline|without internet",
))
_FAMILY = tuple(re.compile(pattern,re.I) for pattern in (
    r"挑到|选对|选错|选择|挑选|选的|\b(?:choose|select|pick)(?:d|ing)?\b",
    r"走完|走到|抵达|折返|走错|\b(?:walk|reach|navigate)(?:ed|ing)?\b",
    r"校准|校正|标定|\bcalibrat",
    r"报名|注册|登记|\bregister",
    r"领到|领取|拿到|取到|取回|\bcollect",
))
_CHANGE = re.compile(r"换|改|替|不再|取消|不用|停用|取代|改成|instead|switch|replac",re.I)
_DISJOINT = re.compile(r"另一件事|另外一件|不相干|无关|另一个项目|separate (?:task|project)|unrelated",re.I)
_ADOPTION = re.compile(r"采纳|同意了|按.+做|就这么办|accepted|adopted",re.I)


def _at(row):
    return normalize_time(row.get("occurred_at") or row["recorded_at"])


def later(goal,row):
    return _at(row)>_at(goal) or (_at(row)==_at(goal) and row["message_id"]==goal["message_id"]
                                  and row.get("start",0)>goal.get("start",0))


def _features(text):
    terms = outcomes.action_terms(_QUALIFIERS.sub(" ",text))
    return {t for t in terms if not _GLUE.search(t) and not _QUALIFIERS.search(t)}


def _matches(patterns,text):
    return {i for i,p in enumerate(patterns) if p.search(text)}


@dataclass
class Signal:
    text: str
    terms: set
    facets: set
    actions: set

    @classmethod
    def of(cls,row):
        text = row.get("lead_in","")+row["text"]
        return cls(text,_features(text),_matches(_FACETS,text),_matches(_FAMILY,text))


def _phrase(terms,text):
    if not terms:
        return ""
    # Show an actual contiguous overlap, never a proposed paraphrase.
    spans = [m[0] for m in re.finditer(r"[a-zA-Z][a-zA-Z0-9_-]+",text) if m[0].casefold() in terms]
    start = None
    for i in range(len(text)):
        if text[i:i+2] in terms:
            if start is None:
                start=i
        elif start is not None:
            spans.append(text[start:i+1])
            start=None
    return max(spans,key=len,default=sorted(terms)[0])[:32]


def _reason(goal, row, target, item, methods, same_title):
    """Return how this row was linked and the evidence for review."""
    role=row["role"]
    if _DISJOINT.search(item.text):
        return None
    common=target.terms & item.terms
    action=target.actions & item.actions
    facets=target.facets & item.facets
    shared=_phrase(common,item.text)
    # A shared location or tool cannot become a method just because it was
    # mentioned again in a design decision. Require an additional detail.
    method=_phrase((methods-target.terms) & item.terms,item.text)
    conflict=target.actions and item.actions and not action
    if role=="gap" and not conflict and (common or facets):
        return ("gap","尚未尝试，原话提到了同一条件。")
    if role=="revision" and (common or action) and not conflict and later(goal,row):
        return ("subject","目标调整提及原先的任务"+(f"「{shared}」。" if shared else "。"))
    if role=="result":
        # Explicitly contrary tasks cannot be trial evidence, even in the same work.
        if not conflict and outcomes.matches_action(goal["text"],row["text"]):
            if shared and (len(shared)>2 or re.search(re.escape(shared)+r"(?:的|[。，、；！？]|$)",target.text)):
                return ("subject",f"原目标与这次记录都提到了「{shared}」。")
            if action and facets and not conflict:
                return ("subject","与目标的动作及试用条件相符。")
        if action and len(facets)>=2 and not conflict and not outcomes.setting_only(goal["text"],row["text"]):
            return ("conditions","动作、对象和试用条件相符，请核对所指是否一致。")
        if method and (row.get("observation")=="implementation" or (len(method)>2 and not conflict)):
            return ("method",f"对应已记录的做法「{method}」，只说明进度。")
    elif role in {"approach","prior","artifact","question"}:
        if shared and not conflict:
            return ("subject",f"与原目标共同提到「{shared}」。")
        if method and _CHANGE.search(item.text):
            return ("change",f"这次调整接续了先前提到的「{method}」。")
    if shared or method or same_title or (action and facets):
        why = f"原话同样提到「{shared or method}」" if shared or method else (
            "标题相近" if same_title else "有相同的动作或条件")
        return ("pending",why+"，还不能确认属于同一目标。")
    return None


def _options(goals,row,signals,methods,group_of):
    if row["role"]=="other":
        return {}
    options={}
    for goal in goals:
        if _at(row)<_at(goal) or (row["role"]=="revision" and not later(goal,row)):
            continue
        gid=goal["id"]
        title=group_of[gid]["title"]
        proof=_reason(goal,row,signals[gid],signals[row["id"]],methods[gid],
                      bool(title and title==group_of[row["id"]]["title"]))
        if proof:
            options[gid]=proof
    return options


def _attach(row,goal,group,origin,kind,reason):
    r=dict(row,membership="accepted" if kind=="accept" else "auto",membership_reason=reason)
    if row["source_id"]!=goal["source_id"]:
        r["related_title"]=origin["title"] or "另一条记录"
    if kind=="method":
        r["method_only"]=True
    if kind=="conditions":
        r["context_text"]=goal["text"]
    if kind=="accept" and r["role"]=="result":
        # User resolved the referent, not the truth or the outcome.
        r["context_text"]=goal["text"]
    group["rows"].append(r)


def organize(project,groups,choices):
    """Project the notebook into original sources and independent goal histories."""
    group_of={r["id"]:g for g in groups.values() for r in g["rows"]}
    rows=[r for g in groups.values() for r in g["rows"]]
    goals=[r for r in rows if r["role"]=="goal"]
    if not goals:
        return groups
    by_goal={g["id"]:g for g in goals}
    signals={r["id"]:Signal.of(r) for r in rows}
    methods=defaultdict(set)
    chosen=defaultdict(dict)
    candidates=defaultdict(dict)
    hosts=defaultdict(list)
    work={}
    for goal in goals:
        gid=goal["id"]
        hosts[goal["source_id"]].append(goal)
        work[gid]=dict(id=key(project,"purpose",gid),title=group_of[gid]["title"],goal=goal,rows=[dict(goal)],
                       pending=candidates[gid])
    def take(gid,row,kind,reason):
        if choices.get((gid,row["id"]))=="exclude":
            return
        chosen[row["id"]][gid]=kind
        _attach(row,by_goal[gid],work[gid],group_of[row["id"]],kind,reason)
        if kind in {"local","accept","change","subject"} and (
                row["role"] in {"approach","prior"} or row.get("observation")=="proposal"):
            methods[gid].update(signals[row["id"]].terms)

    remaining=[]
    for row in rows:
        rid=row["id"]
        if rid in by_goal:
            continue
        manual=[g for g in by_goal if choices.get((g,rid))=="accept"]
        if manual:
            for gid in manual:
                take(gid,row,"accept","你确认这条记录属于这个目标。")
            continue
        local=hosts[row["source_id"]]
        if len(local)==1 and not _DISJOINT.search(signals[rid].text):
            # Preserve the originating discussion. Treat an unrelated named trial
            # as a separate observation, not as a test of this goal.
            goal=local[0]
            if ((row["role"]!="revision" or later(goal,row)) and
                    (row["role"]!="note" or _ADOPTION.search(row["text"])) and
                    (row["role"]!="result" or outcomes.matches_action(goal["text"],row["text"])
                     or row.get("observation")=="implementation")):
                take(goal["id"],row,"local","与目标在同一段会话中。")
                continue
            if row["role"]!="note" and _at(row)>=_at(goal):
                candidates[goal["id"]][rid]="同一会话也可能在谈另一件事。"
        remaining.append(row)

    # Fixed passes prevent weak evidence and trial results from snowballing into
    # new topics. Changes of method may supply a link to implementation records.
    for roles in ({"approach","prior","question"},{"revision","result","note","gap","artifact"}):
        batch=[]
        for row in remaining:
            rid=row["id"]
            if row["role"] not in roles:
                continue
            options=_options(goals,row,signals,methods,group_of)
            strong=[g for g,p in options.items() if p[0]!="pending"]
            if len(strong)>1:
                # Compare the distinctive task, not the number of overlapping
                # words. A shared background is not a vote for either side.
                targets={g:_features(outcomes.task_phrase(by_goal[g]["text"])) for g in strong}
                owners=defaultdict(set)
                for g,terms in targets.items():
                    for t in terms & signals[rid].terms:
                        owners[t].add(g)
                specific={next(iter(v)) for v in owners.values() if len(v)==1}
                if len(specific)==1:
                    strong=list(specific)
            if len(strong)==1:
                gid=strong[0]
                batch.append((gid,row,*options[gid]))
            for gid,(_,why) in options.items():
                if not strong or len(strong)>1:
                    candidates[gid][rid]=why if not strong else "不止一个目标可能符合，请核对原话。"
        for args in batch:
            take(*args)

    # An authorized source may also contain a snapshot or a reference to a
    # suggestion. Contextual adjacency cannot promote a suggestion to a fact.
    owners=defaultdict(set)
    for rid,assignments in chosen.items():
        for gid,kind in assignments.items():
            if kind in {"accept","subject","change","method"}:
                owners[group_of[rid]["source"]].add(gid)
    for row in remaining:
        rid=row["id"]
        if rid in chosen:
            continue
        owner=owners[row["source_id"]]
        if len(owner)==1:
            gid=next(iter(owner))
            method=signals[rid].terms & (methods[gid]-signals[gid].terms)
            if row["role"] in {"artifact","other"} or (
                    row["role"]=="note" and (_ADOPTION.search(row["text"]) or method)):
                take(gid,row,"context","与这次工作来自同一来源，仅供核对。")
        elif row["role"]=="other":
            for gid,g in work.items():
                if g["title"] and g["title"]==group_of[rid]["title"]:
                    take(gid,row,"context","相关来源中的其他说法。")

    merged={}
    for gid,group in work.items():
        group["rows"].sort(key=_at)
        merged[group["id"]]=group
    for original in groups.values():
        # Keep independent sources navigable, including an excluded record.
        if not any(r["id"] in by_goal for r in original["rows"]):
            own=[r for r in original["rows"] if r["role"]!="other"]
            merged[original["id"]]={**original,"contained":bool(own) and all(chosen.get(r["id"]) for r in own)}
        else:
            left=[r for r in original["rows"] if r["id"] not in chosen and r["id"] not in by_goal]
            if left:
                merged[original["id"]]={**original,"rows":left}
    return merged


def review(detail,group,rows,choices,can_update):
    """Only a direct reader selection may inspect, resolve or ignore uncertain rows."""
    goal=group.get("goal")
    if not goal:
        return
    gid=goal["id"]
    allow=can_update and membership.eligible(goal,goal=True)
    def controls(r):
        if allow and membership.eligible(r):
            r["member"]=dict(goal_id=gid,goal_version=goal["version"],item_id=r["id"],item_version=r["version"],
                             expected=choices.get((gid,r["id"]),"auto"))
        return r
    seen=set()
    for row in detail["rows"]:
        seen.add(row["id"])
        controls(row)
    candidates=[]
    for original in rows:
        rid=original["id"]
        if rid in seen or not membership.eligible(original):
            continue
        why=group["pending"].get(rid)
        decision=choices.get((gid,rid))
        if decision=="exclude":
            state,why="excluded","你把这条记录移出了当前目标。"
        elif why:
            state="pending"
        else:
            state,why="elsewhere","其他原话，尚未归入这件工作。"
        candidates.append(controls(dict(original,membership=state,membership_reason=why,evidence_pending=True)))
    detail["candidates"]=sorted(candidates,key=lambda r:_at(r),reverse=True)
