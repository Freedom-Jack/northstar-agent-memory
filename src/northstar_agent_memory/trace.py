"""Build one on-demand evidence comparison from current, authorized editions only."""
from __future__ import annotations

from collections import defaultdict
import re

from . import trace_claims, trace_links
from .maintenance.store import key

_LABELS = dict(goal="原先的要求",revision="目标调整",approach="做法",reason="当时的理由",
               implementation="已做的工作",observation="实际记录",correction="后来的更正",
               withdrawal="撤回",plan="拟尝试或设想",gap="尚待验证",other="他人的说法",
               question="当时的问题",note="原话线索")
_BY = dict(user="本人",adopted="本人采纳的助手建议",assistant="助手",reported="本人转述",
           quoted="引用材料",artifact="工作产物",unknown="来源待核")
_ASSIST = re.compile(r"跟着|跟队|照着|被.{0,9}(?:提醒|帮助|协助)|有人(?:帮|教|带)|"
                     r"\b(?:followed|assisted|needed (?:help|prompts?)|with help)\b",re.I)
_SOLO = re.compile(r"独自|独立|自己|自行|不用.{0,4}帮|无需.{0,4}帮|"
                   r"\b(?:independent(?:ly)?|alone|unaided|unassisted|without help)\b",re.I)
_EVIDENCE = {"observation","correction","withdrawal"}


def _cards(rows):
    cards=[]
    seen=set()
    for row in rows:
        if row.get("kind") in {"retirement","status_change","needs_confirmation"}:
            continue
        withdrawal=row.get("kind")=="decision_change"
        if withdrawal and (row.get("attribution")!="user_stated" or row.get("status")!="active"):
            continue
        edition=row["text"]
        version=row.get("version",1)
        active=row.get("status","active") in {"active","archive"}
        source=row["source_id"]
        mid=row["message_id"]
        # Only the caller can opt in to an expanded, verified first edition.
        whole=(row.get("trace_text") if active and version==1 and row.get("attribution") in {
            "user_stated","archived_user_turn"} else None)
        start=row.get("start") or 0
        if not whole or whole[start:start+len(edition)]!=edition:
            whole=None
        data=row if whole in (None,edition) else dict(row,text=whole,kind="source_passage")
        parts=trace_claims.extract(data)
        if withdrawal and not any(p["actor"]=="user" and p["role"]=="withdrawal" and
                                  re.search(r"我说|那句|说法|记录|结果|结论|报道|claim|report",p["text"],re.I)
                                  for p in parts):
            # A physically returned object may have been classified as a
            # decision change. Only keep an unambiguous additional requirement.
            parts=[p for p in parts if p["actor"]=="user" and p["role"]=="goal"
                   and p.get("continuation") and not trace_claims._WITHDRAW.search(p["text"])]
            withdrawal=False
        for piece in parts:
            if withdrawal and piece["role"] not in {"withdrawal","observation","note","reason","gap"}:
                continue
            begin=piece["start"]+(0 if whole else start)
            end=piece["end"]+(0 if whole else start)
            actor=piece["actor"]
            token=(source,mid,begin,end,piece["text"],actor)
            if token in seen:
                continue
            seen.add(token)
            old=not active or piece.get("obsolete",False)
            card=dict(piece,id=key("trace",source,mid,row["id"],str(version),str(begin),str(end),piece["text"]),
                      item_id=row["id"],source_id=source,message_id=mid,version=version,
                      source_title=row.get("source_title") or row.get("title") or "",
                      app=row.get("app") or "",occurred_at=row.get("occurred_at"),recorded_at=row.get("recorded_at"),
                      editable=bool(row.get("editable") and not old and start<=begin and end<=start+len(edition)),
                      kind=row.get("kind","source_passage"),status=row.get("status","active"),
                      label=_LABELS[piece["role"]],by=_BY[actor],start=begin,end=end,historical=old,
                      corrected=row.get("attribution")=="user_corrected" or piece["role"]=="correction")
            if card["editable"]:
                card["full_text"]=edition
            if row.get("attribution")=="user_corrected":
                card["by"]="本人更正"
            if actor=="artifact":
                card["label"]="工作产物"
            cards.append(card)
    return cards


def _public(row,review):
    hidden={"sentence","context","obsolete","continuation","implicit","replacement"}
    if not review:
        hidden.add("full_text")
    return {k:v for k,v in row.items() if k not in hidden}


def _assign(events,requirements):
    """Do not reuse an observation across all requirements of a work."""
    target=[trace_links._terms(g["text"]) for g in requirements]
    buckets=defaultdict(list)
    recent=None
    previous=None
    revised=None
    prior=[]
    for row in events:
        if row["role"]=="revision" and row in requirements:
            revised=requirements.index(row)
            previous=recent=None
            continue
        if row["role"] not in _EVIDENCE or row["actor"]!="user":
            continue
        text=row["text"]
        tokens=trace_links._terms(text)
        matched=False
        if row["role"]=="withdrawal" and not row["historical"]:
            # A withdrawn quote can be quite specific even when two requirements
            # share its wording and neither can be assigned with confidence.
            for earlier in reversed(prior):
                phrase=trace_links._phrase(tokens & trace_links._terms(earlier["text"]),text)
                if len(phrase)>=3 and phrase in earlier["text"]:
                    earlier.update(historical=True,why="后有明确撤回，请对照原话。")
                    matched=True
                    break
        if row["role"] in {"observation","correction"}:
            prior.append(row)
        scores=[len(tokens&terms)*3+int(bool((_SOLO.search(text) or _ASSIST.search(text))
                                             and _SOLO.search(g["text"])))
                if g["role"]!="revision" else -1 for terms,g in zip(target,requirements)]
        owner=None
        if revised is not None:
            if row["role"]=="observation":
                owner=revised
            elif tokens&target[revised]:
                owner=revised
        elif scores.count(-1)==len(scores)-1:
            owner=0
        if owner is None and scores and max(scores)>0 and scores.count(max(scores))==1:
            owner=scores.index(max(scores))
        elif (owner is None and previous and previous["message_id"]==row["message_id"] and
                previous["sentence"]==row["sentence"] and row.get("continuation")):
            owner=recent
        if owner is None:
            row["why"]="还不能确定对应哪项要求，请查原话。"
            previous,recent=row,None
            continue
        group=buckets[owner]
        if row["role"] in {"correction","withdrawal"} and not row["historical"] and not matched:
            possible=(r for r in reversed(group) if not r["historical"] and
                      r["role"] in {"observation","correction"})
            # A repeated method name in a trial heading must not outweigh the
            # actual count in the following observation.
            def prior_match(r):
                measured=bool(trace_claims._COUNT.search(r["text"]) or trace_claims._MEASURE.search(r["text"]))
                return measured and bool(row.get("replacement")),len(tokens & trace_links._terms(r["text"]))
            earlier=max(possible,key=prior_match,default=None)
            if earlier:
                earlier.update(historical=True,why="后有更正或撤回，请对照原件核实。")
        group.append(row)
        previous,recent=row,owner
    return buckets


def _point(goal,events,review):
    candidates=[c for c in events if not c["historical"] and (c["role"]=="observation" or (
        c["role"]=="correction" and c.get("replacement")))]
    if not candidates:
        gap="尚未找到能对应这一项的本人实测记录。"
    elif _SOLO.search(goal["text"]) and any(_ASSIST.search(c["text"]) for c in candidates):
        gap="有他人协助的记录，不能把这些人也算作独立完成。"
    elif _SOLO.search(goal["text"]) and not any(_SOLO.search(c["text"]) for c in candidates):
        gap="记录中还不能确认是否独立完成。"
    else:
        gap=""
    by_message=defaultdict(list)
    for c in candidates:
        by_message[c["source_id"],c["message_id"]].append(c)
    latest=[_public(c,review) for rows in reversed(by_message.values()) for c in rows][:3]
    return dict(goal=_public(goal,review),observations=latest,gap=gap)


def assemble(query,rows,decisions,args):
    """No source lookup or mutation. An explicit reader adjustment lasts one request."""
    review=args.get("_review") is True
    decisions=decisions or {}
    cards=_cards(rows)
    index={c["id"]:c for c in cards}
    requirements=[c for c in cards if c["role"]=="goal" and c["actor"]=="user" and not c["historical"]]
    goals=[r for r in requirements if not r.get("continuation")]
    selected=args.get("trace_goal")
    include=args.get("trace_include") or []
    exclude=args.get("trace_exclude") or []
    invalid={i for i in [*include,*exclude] if i not in index}
    if selected is not None:
        chosen=index.get(selected)
        if not chosen or chosen["actor"]!="user" or chosen["historical"] or selected in exclude:
            invalid.add(selected)
        elif chosen not in goals:
            goals.append(chosen)
    links=trace_links.link(query,cards,goals,selected=selected,include=include,
                           exclude=exclude,decisions=decisions)
    target=links["selected"]
    if selected in invalid:
        target=None
    choices=[_public(index[i],review) for i in links["choices"]]
    result=dict(mode="choose" if choices else "unknown",selected=target,points=[],timeline=[],
                pending=[],choices=choices,total=len(cards),source_count=len({c["source_id"] for c in cards}),
                headline="想核对哪一件事？" if choices else "还没有明确的起点。",
                message="请按当时想改变的事情选择，也可以从所有发言里找。" if review else
                        "请先确认要对照的目标。" if choices else "尚未找到本人提出的明确目标。")
    if target:
        root=index[target]
        linked=links["linked"]
        invalid.update(i for i in include if i not in linked)
        selected_rows=[c for c in cards if c["id"] in linked]
        for c in selected_rows:
            c["why"]=linked[c["id"]]
        goals=[root]+[r for r in selected_rows if r is not root and r.get("continuation") and
                      r["role"]=="goal" and r["actor"]=="user" and not r["historical"]]
        start=cards.index(root)
        events=[c for c in cards[start+1:] if c["id"] in linked]
        goals.extend(c for c in events if c["role"]=="revision" and c["actor"]=="user" and not c["historical"])
        # A temporary filter can hide a correction. It cannot turn the original
        # report back into a current result. Preserve only the older item's
        # historical flag, never the text or identifiers of excluded material.
        if any(c["role"] in {"withdrawal","correction"} and c["id"] not in linked
               and (c["id"] in exclude or decisions.get((root["item_id"],c["item_id"]))=="exclude")
               for c in cards[start+1:]):
            prior=trace_links.link(query,cards,[root,*[index[i] for i in links["choices"] if i!=target]],
                                   selected=target,include=include,
                                   decisions={k:v for k,v in decisions.items() if v=="accept"})
            all_events=[c for c in cards[start+1:] if c["id"] in linked or (
                c["role"] in {"withdrawal","correction"} and c["id"] in prior["linked"])]
            buckets=_assign(all_events,goals)
            for group in buckets.values():
                group[:]=[c for c in group if c["id"] in linked]
        else:
            buckets=_assign(events,goals)
        points=[_point(g,buckets[i],review) for i,g in enumerate(goals)]
        seen={g["id"] for g in goals}|{o["id"] for p in points for o in p["observations"]}
        timeline=[_public(c,review) for c in selected_rows if c["id"] not in seen and
                  (review or not c["historical"] and c["actor"] in {"user","artifact","adopted"})]
        changed=any(c["role"]=="revision" and not c["historical"] for c in events)
        corrected=any(c["corrected"] or c["role"]=="withdrawal" for c in events)
        count=sum(bool(p["observations"]) for p in points)
        headline=("目标后来有调整，请分开看前后要求。" if changed else
                  "有更正或撤回，请按后来的记录核对。" if corrected else
                  f"{len(points)} 项要求中，{count} 项有相关实测记录。" if count else
                  "还不能判断是否达到最初的目的。")
        message=("本次以你选的发言为起点，尚未确认它就是原目标。" if root["role"]!="goal" else
                 "按原先要求查看当次记录，还需核对适用条件和后来变化。" if count else
                 "做法、建议和做完的功能不能代替实际试用结果。")
        result.update(mode="review",headline=headline,message=message,points=points,timeline=timeline,choices=[])
        if review:
            result["pending"]=[dict(_public(index[i],review),why=why) for i,why in links["pending"].items()]
    if review:
        result["ignored"]=sorted(invalid)
        if args.get("trace_pool") is True:
            result["pool"]=[_public(c,review) for c in cards]
    return result
