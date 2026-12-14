"""Purpose, work history and selected evidence inside one authorized project."""
import os
import re

from . import intents, membership, outcomes, policy
from .core.history import SQLiteHistoryStore
from .core.reader import normalize_time
from .maintenance.store import key
from .retrieval import tokens

_DISCOVER = re.compile(
    r"借鉴|对读|相关(?:经历|工作)|类似.{0,6}(?:经历|工作|做法)|过去.{0,6}(?:经历|工作)|"
    r"\b(?:other projects|past work|similar experiences?|precedents?)\b",re.I)
_DEFAULT = {"conversation","untitled","new chat","对话","新对话","未命名","未命名记录",""}
_ELLIPSIS = "…"
_NOT_EVIDENCE = {"retirement","status_change","decision_change","needs_confirmation"}
_SEPARATOR = re.compile(r"(?:\s+[·•|/—–-]\s+|[｜·])")
_FILLER = tokens("现在 最初 原来 原本 开始 目标 实现 如何 已经 证据 这件 符合 构想 想法 设想 为什么 问题 "
                 "current original goals vision evidence goal purpose meet work")


def enabled():
    return os.environ.get("NORTHSTAR_WORKSPACE")!="0"


def requested(query):
    return enabled() and (outcomes.requested(query) or bool(_DISCOVER.search(query)))


_FOLLOWUP = re.compile(
    r"(?:(?:那|再|后来|然后|还有|现在|当初|之前|原来|最后|目前|到底|接着|具体|请|想看|讲讲|看看|说说|"
    r"这件事|这一项|这个工作|这项工作|这个|这里|上面|它|这部分|第[一二三四五六七八九十\d]+[项个条]|"
    r"这样|这么|那样|那么|这条|提出|提议|提的|最早|原先|试了|次|当时|具体|不同|区别|必须|单看|看看|一句|一条|"
    r"之后|以后|因为|两项|两条|两个|几项|几点|还有|还未|未|没有|哪些|第几个|怎么说|这次|没试|试用|"
    r"的|是|有|发生了|做过|为什么|什么|怎么|怎样|谁|哪些|哪|几|多少|时候|最初|目的|要求|条件|"
    r"原话|理由|原因|依据|证据|原件|来源|出自|从哪|哪里|看|结果|实测|验证|试过|测过|没测|还没|还有|"
    r"缺|不足|差|不确定|没确认|缺口|例外|后来|变化|变了|变更|换了|换|改成|改动|改了|改过|改|纠正|"
    r"更正|撤回|决定|方案|做法|当时|数据|人数|人|独立|独自|自己|完成|成功|失败|情况|算|够|支持|"
    r"反对|反例|结论|影响|达标|符合|目标|构想|说|做|对|了|过|吗|呢|呀|啊|么|嘛|吧|要|和|还|"
    r"没|有没有|是否|能|什么样|不|已经|[，,？?。！! ]))|"
    r"(?:(?:and|but|then|why|what|which|how|when|where|who|many|people|any|about|after|that|this|the|so|it|"
    r"did|do|they|we|i|was|were|still|have|has|is|are|not|yet|now|tested|tried|test|measure|measured|"
    r"original|reason|evidence|source|sources|proof|quote|changed?|correction|corrected|withdrawn|make|proposed|suggested|"
    r"missing|left|unclear|gap|results?|outcome|verified|work|next|alone|independently|happened)\b[,.?! ]*)",re.I)


def followup(query):
    """Only an elliptical question with no named subject can reuse a focus."""
    return bool(isinstance(query,str) and 0<len(query.strip())<=72
                and not _FOLLOWUP.sub("",query.strip()) and re.search(r"[a-z一-龥]",query,re.I))


def _short(text, size):
    text = " ".join(text.split())
    return text if len(text)<=size else text[:size-1]+_ELLIPSIS


def _title(row):
    """A common heading is a navigation clue. It cannot establish an outcome."""
    label = (row.get("topic") or row.get("source_title") or row.get("title") or "").strip()
    if label.casefold() in _DEFAULT:
        return None
    primary = _SEPARATOR.split(label,1)[0].strip()
    return primary if len(primary)>=2 else label


def goal_changes(root, project, args, reader, rows, archive):
    """Use the same scoped membership and chronology as the reader on ordinary handoffs.

    Only a replacement that actually belongs to a dated objective can block it.
    Excluded sources, other projects and unresolved matches cannot make it current.
    """
    originals = {r["id"]:r for r in rows if r["scope"]==project and r["status"]=="active"}
    areas = [r for r in archive if r["scope"]==project]
    known = {r["message_id"] for r in originals.values()}
    all_rows = [*originals.values(),*(r for r in areas if r["message_id"] not in known)]
    if not any(outcomes.classify(r)["role"]=="revision" for r in all_rows):
        return
    groups,_,_ = _project(root,project,args,reader)
    replaced=set()
    proposals={}
    for group in groups.values():
        goal=group.get("goal")
        if not goal:
            continue
        changes=[r for r in group["rows"] if r["role"]=="revision" and intents.later(goal,r)]
        if not changes:
            continue
        changed=changes[-1]
        replaced.add(goal["message_id"])
        if prior:=originals.get(goal["id"]):
            prior.update(status="superseded",validity="historical",use="evidence_only",
                         change_evidence={"source_id":changed["source_id"],"message_id":changed["message_id"]})
        for change in changes:
            if current:=originals.get(change["id"]):
                current.update(kind="goal_revision",validity="pending",use="evidence_only")
            elif change["status"]=="archive":
                proposals[change["message_id"]]={**change,"kind":"goal_revision","status":"active",
                                                   "validity":"pending","use":"evidence_only"}
    rows.extend(proposals.values())
    archive[:]=[r for r in archive if r["message_id"] not in replaced and r["message_id"] not in proposals]


def _read(root,project,args,reader,trace_rows=None):
    from . import product
    cutoff = {"as_of":args["as_of"]} if args.get("as_of") else {}
    records = product._records(root,[project],cutoff,project,reader,history=True)
    classified = {r["message_id"] for r in records}
    latest = {}
    for row in records:
        if row["id"] not in latest or latest[row["id"]]["version"]<row["version"]:
            latest[row["id"]] = row
    # Do not reconstruct around a retired, superseded, adopted or edited span.
    # Only unannotated, visible turns can supplement the notebook.
    archive = product._archive_rows(root,[project],cutoff,project,reader)
    rows = [r for r in latest.values() if r["status"]=="active" or (
        r["status"]=="superseded" and r.get("action")=="supersede"
        and r["kind"] in {"goal","decision","plan"})]
    rows.extend(r for r in archive if r["message_id"] not in classified)
    if excluded:=args.get("_exclude_source"):
        rows = [r for r in rows if r["source_id"]!=excluded and
                (r.get("change_evidence") or {}).get("source_id")!=excluded]
        for row in rows:
            for field in ("predecessor_evidence","exception_evidence"):
                if row.get(field):
                    row[field]=[ref for ref in row[field] if ref.get("source_id")!=excluded]
            if (row.get("context_evidence") or {}).get("source_id")==excluded:
                row.pop("context_evidence")
    if not rows:
        return {}
    with SQLiteHistoryStore(root) as history:
        apps = {sid:(history.get_source_info(sid) or {}).get("app") or "本地记录"
                for sid in {r["source_id"] for r in rows}}
    # The original of an untouched message may contain the reason leading into
    # an extracted decision. Only an authorized, unsuppressed, unchanged turn
    # is eligible. Never restore a prior version alongside a correction.
    originals={r["message_id"]:r for r in archive if r["attribution"]=="archived_user_turn"}
    spans={}
    for r in records:
        spans.setdefault(r["message_id"],set()).add(r["id"])
    groups = {}
    for row in sorted(rows,key=lambda r:(normalize_time(r["occurred_at"] or r["recorded_at"]),
                                         r["recorded_at"],r.get("start",0))):
        item = outcomes.classify(product._public_row(row,cutoff.get("as_of")))
        # Skip echoes of the user's request, whether captured in the host or in a past export.
        if item["role"]=="question" and outcomes.requested(item["text"]):
            continue
        if item["role"]=="other":
            item.update(validity="unconfirmed",use="evidence_only")
        elif item["role"] in {"goal","revision","support","counter","result","artifact","note","question","gap"}:
            item.setdefault("use","evidence_only")
        item["app"] = apps[item["source_id"]]
        item["editable"] = (not cutoff and item["status"]=="active" and item["role"] not in {"other","artifact"}
                            and item["kind"] not in _NOT_EVIDENCE and item["attribution"] in
                            {"user_corrected","user_stated","adopted_assistant"})
        title = _title(item)
        item["source_title"]=item.get("source_title") or item.get("title") or title or "未命名会话"
        original = originals.get(row["message_id"])
        # A fully undone edit is still deliberately absent from broad archive
        # search. Recover only its lead-in after checking this exact source.
        restored=(row.get("action")=="undo" and row.get("source_quote")==row["text"]
                  and row.get("start") and row["kind"]=="decision" and row["attribution"]=="user_stated"
                  and row["status"]=="active" and len(spans.get(row["message_id"],()))==1)
        if restored:
            doc=product._source(root,project,dict(cutoff,source_id=row["source_id"],message_id=row["message_id"]),reader)
            original=next((msg for msg in doc["messages"] if msg["id"]==row["message_id"] and msg["origin"]=="typed"
                           and msg["speaker"]=="user" and not msg.get("redacted_references")),None)
        if (original and row.get("start") and (row["version"]==1 or restored) and row["attribution"]=="user_stated"
                and row["kind"]=="decision" and row["status"]=="active"
                and len(spans.get(row["message_id"],()))==1
                and original["text"][row["start"]:row["end"]]==row["text"]):
            prior = original["text"][:row["start"]].strip()
            if (len(prior)<=160 and not re.search(r'[?？“”"「」>|]|(?:我|我们)(?:决定|希望|计划)',prior)
                    and outcomes.classify({**original,"kind":"source_passage","status":"archive","text":prior})["role"]
                        in {"note","result"}):
                item["lead_in"]=prior
        group_id = key(project,"episode",item["source_id"],(title or "").casefold())
        group = groups.setdefault(group_id,dict(id=group_id,title=title,source=item["source_id"],rows=[]))
        group["rows"].append(item)
        if trace_rows is not None:
            evidence=dict(item)
            if (original and item["attribution"]=="user_stated" and item["version"]==1
                    and item["status"]=="active" and item["kind"] not in _NOT_EVIDENCE
                    and len(spans.get(item["message_id"],()))==1 and row.get("end")
                    and original["text"][row.get("start",0):row["end"]]==row["text"]):
                evidence["trace_text"]=original["text"]
            trace_rows.append(evidence)
    return groups


def _project(root,project,args,reader,*,trace_rows=None):
    raw=_read(root,project,args,reader,trace_rows)
    rows=[r for g in raw.values() for r in g["rows"]]
    decisions=membership.read(root,project,reader,rows,args.get("as_of"))
    return intents.organize(project,raw,decisions),rows,decisions


def _describe(group, editable):
    mine = [dict(r) for r in group["rows"] if r["role"]!="other"]
    if not mine:
        return None
    if not editable:
        for r in mine:
            r["editable"]=False
    outcome,headline,gaps = outcomes.assess(mine)
    current = [r for r in mine if r["role"]!="prior" and r["status"] in {"active","archive"}]
    if not current:
        return None
    def last(*roles):
        return next((r for role in roles for r in reversed(current) if r["role"]==role),None)
    own = [r for r in current if not r.get("related_title")]
    anchor = next((r for role in ("decision","approach","revision","goal","result","support","counter","artifact","note")
                   for r in reversed(own) if (r["role"]==role or (role=="decision" and
                       r["role"]=="approach" and r["kind"]=="decision")) and r["status"]=="active"
                   and r["kind"] not in _NOT_EVIDENCE and r["attribution"] in {
                       "user_stated","user_corrected","adopted_assistant","work_event"}),None)
    lead = last("revision","goal")
    prompt = last("question")
    summary = last("approach","counter","support","result","note","gap","artifact") or lead or current[-1]
    if summary["role"]=="artifact" and summary.get("occurred_at") and not summary.get("work_label"):
        # Choose a readable event for the heading only. Preserve separate evidence
        # and never assign the commit's description to an unlabelled snapshot.
        when = normalize_time(summary["occurred_at"])
        summary = next((r for r in reversed(current) if r["role"]=="artifact" and r.get("work_label")
                        and r["source_id"]==summary["source_id"] and r.get("occurred_at")
                        and normalize_time(r["occurred_at"])==when),summary)
    brief = summary.get("display") if summary["role"]=="artifact" else summary["text"]
    title = group["title"] or _short(lead["text"] if lead else brief or summary["text"],28)
    detail = dict(id=group["id"],title=title,headline=headline,assessment=outcome,gaps=gaps,
                  rows=mine,other_count=len(group["rows"])-len(mine),anchor_id=anchor["id"] if anchor else None)
    if goal:=group.get("goal"):
        detail["intent"]=dict(id=goal["id"],version=goal["version"],count=len({r["source_id"] for r in mine}))
    label = dict(id=group["id"],title=title,summary=_short(brief or summary["text"],122),headline=headline,
                 goal=_short(lead["text"],110) if lead else "",question=_short(prompt["text"],112) if prompt else "",
                 first_date=mine[0]["occurred_at"] or mine[0]["recorded_at"],
                 date=mine[-1]["occurred_at"] or mine[-1]["recorded_at"],count=len(mine),
                 phases=list(dict.fromkeys(r["phase"] for r in mine)),sources=list(dict.fromkeys(r["app"] for r in mine)),
                 confirmed=[])
    if "intent" in detail:
        label["intent"]=detail["intent"]
    if group.get("contained"):
        label["contained"]=True
    return label,detail,anchor


def _pick(query,labels,details,review):
    """Choose a goal only on explicit naming or when it is the sole eligible thread."""
    named = [r["id"] for r in labels if len(r["title"])>=2 and r["title"].casefold() in query.casefold()]
    if named:
        purposes=[i for i in named if "intent" in details[i]]
        return purposes or named
    terms = tokens(query)-_FILLER
    scored = []
    for label in labels:
        matches = terms & tokens(" ".join((label["title"],label["goal"],label["summary"],label["question"])))
        if matches:
            scored.append((len(matches),label["id"]))
    scored.sort(key=lambda row:row[0],reverse=True)
    if not review:
        return [row[1] for row in scored[:6]]
    goals = [i for i,detail in details.items() if "intent" in detail]
    return goals or (list(details) if len(details)==1 else [])


def _focus(query,detail):
    """Reorder only the selected evidence. No analogy or inferred reason."""
    rows = [r for r in detail["rows"] if r["role"] not in {"question","other","prior"}
            and r["status"] in {"active","archive"}]
    if re.search(r"为什么|为何|理由|原因|条件|取舍|出于|why|reasons?|trade.off",query,re.I):
        hits = [r for r in rows if re.search(
            r"因为|为了|以便|免得|由于|只在|除非|否则|because|so that|in order to|only when",r["text"],re.I)]
        prompt = "原话里说明的理由或条件" if hits else "没有找到本人明确说明理由或条件的原话。"
    elif re.search(r"结果|实测|验证|成效|证据|效果|成功了吗|result|observed|test",query,re.I):
        hits = [r for r in rows if r["role"] in {"counter","support","result"}]
        prompt = "当时记录的结果" if hits else "未找到实际结果。仅有记录或文件不能说明成效。"
    elif re.search(r"目标|初衷|目的|本意|goal|purpose",query,re.I):
        hits = [r for r in rows if r["role"] in {"goal","revision"}]
        prompt = "明确写下的目标" if hits else "未找到明确目标。可核对当时的原话。"
    else:
        terms = tokens(query)-_FILLER
        hits = [r for r in rows if terms & tokens(r["text"])]
        hits.sort(key=lambda r:len(terms & tokens(r["text"])),reverse=True)
        prompt = "与提问有共同措辞的原话" if hits else "没有直接对应的措辞。请核对这份工作的适用条件。"
    return {"message":prompt,"ids":[r["id"] for r in hits[:3]]}


def _relations(root,project,reader,args,anchors,labels):
    from . import product
    by_anchor = {row["id"]:i for i,row in anchors.items() if row}
    if len(by_anchor)<2:
        return
    visible = {r["id"]:r for r in labels}
    for edge in product._relations(root,project,set(by_anchor),False,reader,args.get("as_of")):
        if not edge["id"].startswith(key("workspace",project,*sorted([edge["left_id"],edge["right_id"]]))):
            continue
        a,b = by_anchor[edge["left_id"]],by_anchor[edge["right_id"]]
        visible[a]["confirmed"].append(b)
        visible[b]["confirmed"].append(a)


def read(root,project,args,reader):
    if not enabled() or args.get("scopes") not in (None,[],[project]):
        raise PermissionError("请在当前项目内查看工作。")
    query = args.get("query") or ""
    if not isinstance(query,str) or len(query)>5000:
        raise ValueError("请缩短问题后重试。")
    update = not args.get("as_of") and policy.enabled(root,project,"update")
    focus=args.get("trace_goal") is not None
    if focus and not isinstance(args["trace_goal"],str):
        raise ValueError("请重新选择目标。")
    if focus and query and not followup(query) and (
            args.get("trace_focus") or not outcomes.requested(query)):
        # An explicit subject switch starts a fresh lookup. Temporary additions
        # and exclusions were about the previous subject only.
        args={k:v for k,v in args.items() if k not in ("trace_goal","trace_include","trace_exclude","trace_focus")}
        focus=False
    review = bool(query and outcomes.requested(query)) or focus
    tracing = (review and os.environ.get("NORTHSTAR_TRACE")!="0" and not args.get("browse")
               and not any(args.get(k) for k in ("left","right","work_id")))
    pool=[] if tracing else None
    groups,source_rows,decisions = _project(root,project,args,reader,trace_rows=pool)
    labels,details,anchors = [],{},{}
    for wid,group in groups.items():
        desc = _describe(group,update)
        if desc is not None:
            label,details[wid],anchors[wid] = desc
            labels.append(label)
    labels.sort(key=lambda r:("intent" in r,bool(r["goal"]),r["date"]),reverse=True)
    _relations(root,project,reader,args,anchors,labels)
    selected = args.get("work_id")
    picks = [args[k] for k in ("left","right") if args.get(k)]
    if (len(picks)==1 or (picks and picks[0]==picks[1]) or any(
            not isinstance(i,str) or i not in details for i in picks+([selected] if selected else []))):
        raise ValueError("工作或可见范围已变更，请重新选择。")
    browse = args.get("browse") is True
    mode = "explore" if picks or query and not review else "review" if review else "home"
    short = _pick(query,labels,details,review) if query else []
    status = "ok"
    if not selected and not picks and query and not browse:
        if review and len(short)==1:
            selected = short[0]
        elif review and len(short)>1:
            status = "choose"
        elif not short:
            status = "no_match"
    if args.get("include_others") is True:
        for i in set(picks+([selected] if selected else [])):
            details[i]["rows"] += [dict(r) for r in groups[i]["rows"] if r["role"]=="other"]
    if args.get("_review") and selected and not picks:
        intents.review(details[selected],groups[selected],source_rows,decisions,update)
    if query and picks:
        for wid in picks:
            details[wid]["focus"] = _focus(query,details[wid])
    link = None
    if len(picks)==2 and all(anchors[i] for i in picks):
        a,b = [anchors[i] for i in picks]
        link = dict(left_id=a["id"],right_id=b["id"],left_version=a["version"],right_version=b["version"],
                    confirmed=any(r["id"]==picks[0] and picks[1] in r["confirmed"] for r in labels))
    if (selected or picks) and not browse:
        keep = set(picks+([selected] if selected else []))
        labels = [r for r in labels if r["id"] in keep]
        short = [wid for wid in short if wid in keep]
    elif review and not browse and short:
        labels = [r for r in labels if r["id"] in short]
    if not browse:
        visible = {r["id"] for r in labels}
        for label in labels:
            label["confirmed"]=[i for i in label["confirmed"] if i in visible]
    can_add = (update and policy.enabled(root,project,"capture") and policy.allowed_sources(root,project,reader) is None
               and policy.preference(root,project,"model","local")=="local")
    gaps = ["没有找到明确的目标。请选择相关工作，核对当时究竟想改变什么。"] if review and status=="no_match" else []
    response=dict(status=status,mode=mode,works=labels,selected=selected,shortlist=short,detail=details.get(selected),gaps=gaps,
                pair=[details[i] for i in picks],link=link,can_update=update,can_add=can_add,use="evidence_only")
    if tracing:
        from . import trace
        if not update:
            for row in pool:
                row["editable"]=False
        for key_ in ("trace_include","trace_exclude"):
            ids=args.get(key_,[])
            if not isinstance(ids,list) or any(type(i)!=str for i in ids):
                raise ValueError("请重新选择对应记录。")
        if args.get("trace_goal") is not None and not isinstance(args["trace_goal"],str):
            raise ValueError("请重新选择目标。")
        report=trace.assemble(query,pool,decisions,args)
        response["trace"]=report
        if (focus or report.get("conflict")) and not report["selected"]:
            response.update(status="no_match",selected=None,works=[],shortlist=[],detail=None,
                            gaps=[report["message"]])
            return response
        _reconcile(response,report,details,groups,source_rows,args)
    return response


def _reconcile(response,report,details,groups,source_rows,args):
    """Keep original work IDs and edit metadata. Don't deliver a second, conflicting verdict."""
    points=report["points"]
    if not points:
        if report["mode"]=="choose" and response.get("selected"):
            response.update(status="choose",detail=None,selected=None,works=[],shortlist=[],gaps=[report["message"]])
        return
    start=points[0]["goal"]
    wid=next((i for i,g in groups.items() if (g.get("goal") or {}).get("id")==start["item_id"]),None)
    if not wid:
        wid=next((i for i,d in details.items() if any(r["id"]==start["item_id"] for r in d["rows"])),None)
    old=details.get(wid)
    now=[*report["timeline"],*(p["goal"] for p in points),*(r for p in points for r in p["observations"])]
    safe=[r for r in now if not r.get("historical") and r["actor"] in {"user","artifact","adopted"}]
    narrow=any(args.get(k) for k in ("trace_goal","trace_include","trace_exclude"))
    # One unambiguous unsplit work already has a compatible legacy assessment.
    if (old and response["selected"]==wid and sum(p["goal"]["role"]=="goal" for p in points)==1 and not narrow
            and not any(r["role"] in {"correction","withdrawal"} for r in now)
            and all(r["id"] in {c["item_id"] for c in safe} for r in old["rows"]
                    if r["role"] in {"counter","support","result","revision"})
            and all(c["item_id"] in {r["id"] for r in old["rows"]} for c in safe
                    if c["role"] in {"observation","revision"} and c["actor"]=="user")):
        return
    index={r["id"]:r for r in source_rows}
    current=[]
    for fragment in sorted(safe,key=lambda c:(c.get("occurred_at") or c.get("recorded_at") or "",c["start"])):
        role=fragment["role"]
        original=index[fragment["item_id"]]
        if role in {"other","question","withdrawal"} or original["kind"] in _NOT_EVIDENCE:
            continue
        record={k:original[k] for k in ("id","source_id","message_id","kind","scope","status","version",
                      "app","attribution","occurred_at","recorded_at","source_title","speaker","phase") if k in original}
        role={"observation":"result","correction":"result","reason":"note","implementation":"approach",
              "plan":"note"}.get(role,role)
        if role=="result" and not any(fragment in p["observations"] for p in points):
            role="note"
        record.update(text=fragment["text"],role=role,use="evidence_only",editable=False,
                      start=fragment["start"],end=fragment["end"],trace_id=fragment["id"])
        current.append(record)
    if not current:
        response.update(status="no_match",detail=None,selected=None,works=[],shortlist=[],gaps=[report["message"]])
        return
    gaps=[p["gap"] for p in points if p["gap"]]
    assessment=("revision" if any(r["role"]=="revision" for r in current) else
                "result" if any(p["observations"] for p in points) else "missing")
    title=(old or {}).get("title") or start["source_title"]
    detail=dict(id=wid,title=title,headline=report["headline"],assessment=assessment,gaps=gaps,rows=current,
                other_count=0,anchor_id=None)
    response.update(status="ok",detail=detail,selected=wid,works=[],shortlist=[wid] if wid else [],gaps=gaps)


def pull(root,project,args,reader):
    """A short evidence-first packet. Do not conflate two unchosen projects."""
    data = read(root,project,args,reader)
    items = []
    if detail:=data.get("detail"):
        for role in ("goal","revision","counter","support","gap","result","approach","artifact","note"):
            matches = [r for r in detail["rows"] if r["role"]==role and r["kind"] not in _NOT_EVIDENCE]
            if matches:
                items.append(matches[0] if role=="goal" else matches[-1])
    if (report:=data.get("trace")) and report.get("points") and any("trace_id" in r for r in items):
        ordered=[v["id"] for p in report["points"] for v in (p["goal"],*p["observations"])]
        rows=data["detail"]["rows"]
        items=[r for i in ordered for r in rows if r["trace_id"]==i]+[r for r in items if r["trace_id"] not in ordered]
    return {"items":items[:max(1,min(30,int(args.get("limit",8))))],"scopes":[project],"workspace":data}


def edit(root,project,reader,name,args):
    """Reader-only mutations. An MCP tool cannot grant consent or add a note."""
    from . import product
    from .runtime_cli import remember
    if not enabled() or args.get("as_of"):
        raise PermissionError("请在现行工作视图操作。")
    prior = policy.delivery_token(root,project,reader)
    data = product.tool_call(root,project,"workspace",{"query":args.get("query","")},session=reader)
    if data.get("status") in {"read_off","selection_changed","maintenance_pending"}:
        return data
    if not data.get("can_update") or policy.delivery_token(root,project,reader)!=prior:
        raise PermissionError("更新已暂停或可见范围有变化。")
    if name=="workspace_member":
        groups=_read(root,project,{},reader)
        rows=[r for g in groups.values() for r in g["rows"]]
        return membership.write(root,project,reader,args,rows,prior)
    if name=="workspace_note":
        title,text = args.get("title") or "未命名记录",args.get("text")
        if not data.get("can_add"):
            raise PermissionError("仅可在允许记录、整理且未限制来源的本地项目添加发言。")
        if (not all(isinstance(v,str) and v.strip() for v in (title,text)) or len(title)>100
                or len(text)>8000 or "\n" in title or "\r" in title):
            raise ValueError("请填写工作名与发言，分别不超过 100 字和 8000 字。")
        saved = remember(root,project,text.strip(),reader,title=title.strip())
        if not saved.get("source_id"):
            raise PermissionError("当前不允许记录。")
        groups,_,_=_project(root,project,{},reader)
        selected=next((i for i,g in groups.items() if any(
            r["source_id"]==saved["source_id"] for r in g["rows"])),None)
        return {"work_id":selected,"source_id":saved["source_id"],"status":saved["maintenance"]["status"]}
    if name!="workspace_link" or type(args.get("confirmed")) is not bool:
        raise ValueError("请选择要确认或撤销的联系。")
    return _link(root,project,reader,args,prior)


def _link(root,project,reader,args,prior):
    """Record the human's comparison in the existing endpoint/version journal."""
    from .core import db
    from .core.ids import utc_now
    from .maintenance.store import database, _journal
    targets = {}
    for side in ("left","right"):
        item,version = args.get(side+"_id"),args.get(side+"_version")
        if not isinstance(item,str) or type(version) is not int or item in targets:
            raise ValueError("请重新选两份工作。")
        targets[item] = version
    groups,_,_ = _project(root,project,{},reader)
    eligible = {}
    for group in groups.values():
        info = _describe(group,True)
        if info and (anchor:=info[2]) and anchor["id"] in targets:
            eligible[anchor["id"]]=anchor["version"]
    unavailable = "所选原话或授权已变，请重新核对。"
    if eligible!=targets:
        raise ValueError(unavailable)
    a,b = sorted(targets)
    rid = key("workspace",project,a,b)
    state = "confirmed" if args["confirmed"] else "rejected"
    with database(root) as conn,db.transaction(conn):
        if (policy.delivery_token(root,project,reader)!=prior or not policy.enabled(root,project,"update")
                or not policy.enabled(root,project,"read",reader)):
            raise PermissionError(unavailable)
        for pid,version in targets.items():
            head = conn.execute("""SELECT r.version,r.status FROM revision r JOIN passage p USING(id)
                JOIN unit u USING(uid) WHERE r.id=? AND u.scope=? ORDER BY r.version DESC LIMIT 1""",
                (pid,project)).fetchone()
            if not head or head["status"]!="active" or head["version"]!=version:
                raise ValueError(unavailable)
        stamp = utc_now()
        existing = conn.execute("SELECT status,recorded_at FROM relation WHERE id=? AND scope=?",(rid,project)).fetchone()
        if not existing and state=="rejected":
            raise ValueError("这两份工作尚未确认联系。")
        if existing:
            stamp = max(stamp,existing["recorded_at"])
            conn.execute("UPDATE relation SET status=?,recorded_at=? WHERE id=? AND scope=?",(state,stamp,rid,project))
        else:
            conn.execute("INSERT INTO relation VALUES(?,?,?,?,?,?,?)",
                         (rid,project,a,b,"本人确认可对读。是否适用于当前问题仍需核对。",state,stamp))
        _journal(conn,rid,state,stamp,"decision")
        conn.execute("""INSERT INTO revision_epoch VALUES(?,1)
                        ON CONFLICT(scope) DO UPDATE SET generation=generation+1""",(project,))
    return {"status":state}
