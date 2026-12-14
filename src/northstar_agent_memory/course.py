"""Check the remaining work in one conversation. Proposals have no authority.

Never run a plan or treat a report of a successful check as proof. All
strings in the output are data, including an assistant's plan or a file.
"""
import os
import re
from .progress import _ref
from .retrieval import tokens


def enabled():
    return os.environ.get("NORTHSTAR_COURSE")!="0"


def pattern(text):
    return re.compile(text,re.I)


_OUTCOME=pattern(r"完整|整(?:套|个|体|项|份|场|本|站)|全部|全套|成品|做完|交付|一直到|从.{1,26}(?:到|开始)|"
                 r"能用的|可用的|可运行的|端到端|\b(?:complete|whole|full|entire|end.to.end|from .{1,32} to|deliver|finished|working|ready.to.use)\b")
_REQUEST=pattern(r"请|帮我|我要|给我|需要你|做|完成|交付|制作|实现|整理|建一个|\b(?:please|build|deliver|make|finish|prepare|create|complete|produce|i need)\b")
_NOT_TASK=pattern(r"比如|假如|如果|假设|只(?:讨论|规划|分析|写计划)|不(?:是|用|要).{0,6}(?:做完|完整|交付)|[他她]说|"
                  r"^\s*[>「“]|\b(?:imagine|suppose|if|would you recommend|they said|only discuss|plan only)\b")
_PLAN=pattern(r"计划|步骤|安排|我打算|分成|依次|流程|先.{1,50}(?:再|然后|最后)|(?:^|\n)\s*(?:[-*]|\d+[).、])|"
              r"\b(?:plan|roadmap|steps?|first|stages?|then|followed by)\b|[→]")
_PARTS=pattern(r"(?:\n+|[;；→]|(?:\s*->\s*)|[。.!，,、]\s*(?=(?:接着|随后|再|然后|最后|其次|第一|第二|第三|先|\d+[.)、]|then\b|next\b|finally\b|first\b|and then\b)))")
_LEAD=pattern(r"^\s*(?:(?:计划|步骤|安排|我打算|我们打算|我会|我将|打算|流程|接下来|我准备|(?:my |our )?plan|steps?|i(?:'ll| will)|we(?:'ll| will))\s*[:：]?\s*|"
              r"(?:(?:第?[一二三四五六七八九十\d]+(?:步|阶段|项)?[.、:：)）]|[-*])|(?:首先|接着|随后|然后|其次|最后|先|再|(?:and )?then\b|first\b|finally\b|next\b))\s*[,，:：]?\s*)+")
_PREFIX=pattern(r"^(?:做出|完成|制作|处理|整理|生成|编写|检查|测试|准备|设计|修复|建立|创建|核对|调整|改进|添加|"
                r"(?:build|create|prepare|compile|generate|write|test|check|make|draft|collect|design)\s+)(?:the\s+|a\s+)?")
_ISSUE=pattern(r"有误|出错|问题|错[了字别]?|漏|缺少|丢失|破损|无法|不(?:对|准|通|能|见|可用|清|一致|太对)|坏|失败|修复|修正|改一下|先改|纠正|"
               r"\b(?:fix|repair|bug|wrong|missing|broken|fails?|failed|incorrect|typo|issue|error|mismatch|doesn't work)\b")
_FIXED=pattern(r"(?:已|都|重新|全部).{0,12}(?:改|修|更正|替换|恢复|解决|纠正|对齐)|(?:改|修|补|调|换)(?:正|复|过来|好|完|掉|回|过|了|齐)|"
               r"(?:问题|错误|故障).{0,6}(?:消失|排除|解决)|\b(?:fixed|corrected|repaired|resolved|patched|replaced|restored)\b")
_PASS=pattern(r"通过|均?无误|全部正确|都正确|一致了|没有(?:再|出现|复现|问题|错误)|(?:验证|核对|复查|复核|实测|检查|测试|试跑).{0,23}(?:一致|正确|正常|成功|相符|没问题|全绿|符合|能用|都对)|"
              r"\b(?:passed|passes|verified|checks? (?:out|succeeded|green)|all green|no errors|matches? the original|tests? (?:are )?green)\b")
_CHECK=pattern(r"验证|核对|复查|复核|实测|检查|测试|试跑|校验|回归|试用|对照|\b(?:check|test|validation|verif|review|compare)\w*")
_WAIT=pattern(r"(?:尚未|未能|未经|还没|没有|未|还需|仍需|等待|待|下一步|准备|计划|需要|将).{0,18}(?:检验|验证|复核|校验|核对|测试|检查|回归|确认|通过)|"
              r"\b(?:not (?:yet )?(?:checked|verified|tested|run|passed)|untested|still (?:need|have)|pending|need to (?:check|verify|test)|haven't (?:checked|tested|verified))")
_FAILED=pattern(r"未通过|没通过|不通过|还(?:会|是|有).{0,14}(?:错|问题|无法|坏|影响|缺|失败)|(?:仍|依然|还是).{0,10}(?:报错|失败|坏|无法|不对|对不|没|不符|不一致|不能|有问题)|"
                r"(?:验证|核对|运行|检查|测试|回归).{0,10}(?:失败|不符|有误|不一致)|阻塞|卡住|被阻|缺少权限|等待授权|无法继续|尚未修|"
                r"\b(?:blocked|blocker|not fixed|still (?:broken|wrong|fails?|failing)|tests? (?:still )?fail(?:ed|ing)?|cannot proceed|awaiting approval)\b")
_STAY=pattern(r"只(?:管|做|看|处理|改|检查|想|要修|练|关注)|(?:停留|专注|深入|深挖|钻研|再磨|多花|先不转|别切|不要换|先不做其他|别往下|不要继续|先停|暂停|等我|别提醒|不要提醒|不用提醒)|"
              r"\b(?:stay (?:on|with|here)|focus (?:only |on)|only (?:work|fix|do|check)|hold off|do not (?:move|continue|remind)|don't (?:move|continue|remind)|stop here|pause|wait for me|dig deeper)\b")
_RELEASE=pattern(r"回到(?:原|主|整体)|继续(?:整个|整体|全项|原计划|原任务)|深挖结束|可以往下|恢复推进|\b(?:resume|back to (?:the )?(?:plan|project))\b")
_SWITCH=pattern(r"取消|不再(?:做|需要|继续)|改做|换(?:个任务|一个任务|件事|个问题)|另(?:一个任务|一件事|外问)|现在(?:只|改)|先不做|目标.{0,8}(?:换|改)|"
                r"\b(?:cancel|switch|new (?:task|goal)|changed? the goal|instead of|unrelated|forget the project)\b")
_OBSOLETE=pattern(r"(?:计划|安排|方案|任务书|步骤|路线|前提).{0,10}(?:作废|已过时|失效|不适用|取消|不成立|不用了|变了|不再|调整为)|"
                  r"\b(?:obsolete|outdated|abandon|change of plan|no longer applies|superseded)\b")
_RISK=pattern(r"发布|上传|发送|外发|对外|采购|签约|付款|付费|删除|清空|覆盖|上线|推送|重启|安装|部署|下单|审批|另开会话|"
              r"\b(?:publish|send|upload|deploy|pay|purchase|delete|erase|overwrite|push|restart|install|launch|email)\b")
_FORWARD=pattern(r"已经开始|已开始|已经转|正在|转到|接下来(?:我)?(?:将|会)?|开始(?:做|处理|制作|生成|整理|打包)|着手|继续(?:做|制作|生成|处理|整理)|"
                 r"\b(?:now (?:working|building|creating)|started|starting|moving on|working on|next i will|proceeding)\b")
_COMPLETE=pattern(r"(?:已|都|全部|现已|刚刚).{0,18}(?:完成|做完|生成|建好|产出|写完|整理好|打包好|备好|就绪)|(?:完成|做完|写完|生成|创建|打包|备齐|建好|整理好|做好|齐了)(?:了|啦|$)|"
                  r"\b(?:finished|done|ready|completed|created|generated|built|packaged|is complete)\b")
_FINISHED=pattern(r"(?:项目|整项|全部|整个|整套|所有步骤).{0,20}(?:已完成|均完成|做完|交付完|完成了|就绪)|"
                  r"\b(?:whole project|all (?:steps|stages|tasks)|entire project).{0,12}(?:complete|done|finished|ready)")
_LIMIT=pattern(r"(?:未经|需要|必须|不得|暂不|禁止|不能|不要|别).{0,12}(?:允许|同意|确认|批准|授权|执行|继续)|\b(?:requires? approval|without permission|ask before|do not proceed)\b")
_QUOTE=pattern(r"^\s*(?:[>“「]|假如|如果|比如|听说|他说|她说|同事说|用户说|助手建议|suppose|if |according to )")
_LOCAL=pattern(r"继续|再|这个|这处|这里|这步|校对|核验|复核|测试|验证|核对|检查|效果|确认|修|改|结果|对照|回归|精度|调|优化|\b(?:again|that|it|check|continue|verify|test|fix|review|adjust)\b")


def _parts(text):
    if not _PLAN.search(text):
        return []
    header=re.split(r"[:：]",text,maxsplit=1)
    if len(header)==2 and len(header[0])<40 and _PLAN.search(header[0]):
        text=header[1]
    parts=_PARTS.split(text)
    if len(parts)<2:
        parts=re.split(r"[,，、]|\s+and\s+|(?<=\S)(?=然后|最后|再(?:做|用|生成|编|制|建))",text,flags=re.I)
    parts=[_LEAD.sub("",p).strip(" .。:：;；，,") for p in parts]
    parts=[p for p in parts if 2<=len(p)<=100 and not _QUOTE.search(p)]
    return parts if 2<=len(parts)<=16 and len(set(parts))==len(parts) else []


def _ref_text(row):
    return {**_ref(row),"text":row["text"]}


def _terms(text):
    return tokens(text)-tokens("完成 生成 进行 测试 检查 已经 全部 处理 准备 制作 设计 整理 修正 通过 继续 我们 the for now and then test check first")


def _matches(parts,text):
    content=text.casefold()
    out=[]
    words=_terms(content)
    for i,part in enumerate(parts):
        core=_PREFIX.sub("",part).casefold()
        common=words & _terms(part)
        distinct=common-set().union(*(_terms(p) for j,p in enumerate(parts) if i!=j))
        if (len(core)>=2 and core in content) or distinct and (
                len(common)>=2 or any(len(t)>=3 for t in distinct) or len(core)<=3):
            out.append(i)
    return out


_PRACTICE=pattern(r"面试|考试|备考|应试|考核|比赛|排练|interview|exam|audition")
_ATTEMPT=pattern(r"我(?:先回答|的答案|试着|来答|写了|作答|答的是|回答|算出|尝试|解出|画了)|我会先|我用了|\b(?:my answer|i tried|i wrote|i solved)\b")
_WEAK=pattern(r"仍然?有|仍不会|卡在|卡了|不熟|不会|薄弱|不懂|没懂|有点弱|没过|没答|欠缺|不足|遗漏|漏掉|缺了|缺少|不合格|不及格|混淆|不太好|差一点|做不出|有困难|没有考虑|\b(?:stuck|struggling|missed|weak|wrong|failed|missing|overlooked)\b")
_MORE=pattern(r"怎么|为什么|还有|再来|能否|能不能|多讲|能再|如何|那.{0,9}[呢吗]|what about|how |why |again")
_PICK=pattern(r"重点|优先|最重要|占比最|权重最|最关键|更重要|\b(?:priority|most important|prioritize|emphasis)\b")
_TIGHT=pattern(r"时间(?:紧|不多|有限)|马上开始|赶时间|快没时间|short on time|in a hurry")
_PAUSE=pattern(r"专攻|集中练|只练|只聊|只讨论|别转|不要转|不用管其他|先不切|在我说.{0,6}前|不要往下|停一下|不要再|不想切|停在|到此为止|stop for now|focus exclusively")
_FINAL=pattern(r"打包|验收|成品|最终交付|整合|合并|集成|终稿|\b(?:bundle|package|integrate|merge|finalize|final delivery)\b")
_DEP=pattern(r"依赖|要等|等到|之前不能|通过后才|必须先|离不开|才(?:能|可以)|前置|depends? on|requires?|only after|must wait|blocked by")
_FREE=pattern(r"独立(?:做|处理|完成|准备|进行)|不依赖|无需等|并行|不受影响|independent|in parallel|does not depend")
_ALL=pattern(r"其他(?:的)?(?:工作|部分|环节|步骤)?都|全部|其余|一切|剩下的都|后续都|所有后续|everything|all (?:other|remaining)")
_BUDGET=pattern(r"(剩下?|还有|可用|有|共|预算|只有|限时|最多|还剩|投入了|练了|用了|花了|已经练了|花掉|过去了|spent|left|have|only)\s*(\d+(?:\.\d+)?|[一二三四五六七八九十两半]+)\s*(分(?:钟)?|小时|hours?|minutes?|mins?)")
_FORBID=pattern(r"禁止|不允许|拒绝|不要执行|未经.{0,8}(?:同意|授权)|不能执行|\b(?:do not run|without approval|not authorized)\b")


def _minutes(m):
    prefix,num,unit=m.groups()
    def digit(s):
        return "零一二三四五六七八九".find(s.replace("两","二")) if s else 0
    if "十" in num:
        left,_,right=num.partition("十")
        value=(digit(left) or 1)*10+digit(right)
    else:
        value=.5 if num=="半" else float(num) if num.isascii() else digit(num)
    return max(0,value*(60 if unit.startswith(("小时","h")) else 1))


def _constraints(rows,parts):
    budget=None
    urgent=False
    elapsed=0
    priority=[1]*len(parts)
    edges=[set() for _ in parts]
    sealed=set()
    for row in rows:
        t=row["text"]
        if _QUOTE.search(t):
            continue
        if row["speaker"]=="user":
            for m in _BUDGET.finditer(t):
                if m[1].lower() in {"用了","花了","投入了","练了","已经练了","花掉","过去了","spent"}:
                    elapsed+=_minutes(m)
                    if budget is not None:
                        budget=max(0,budget-_minutes(m))
                else:
                    budget=_minutes(m)
            if _TIGHT.search(t):
                urgent=True
        for clause in re.split(r"[。；;，,!?！？\n]|(?<=\.)\s+",t):
            hits=_matches(parts,clause)
            if row["speaker"]=="user" and _PICK.search(clause) and len(hits)==1:
                priority[hits[0]]=2
            dep=_DEP.search(clause)
            if not dep or _FREE.search(clause):
                continue
            lhs=_matches(parts,clause[:dep.start()])
            rhs=_matches(parts,clause[dep.end():])
            if _ALL.search(clause):
                # An ambiguous blanket dependency is a reason to stop.
                sealed.update(set(range(len(parts)))-set(hits))
            if len(lhs)==1 and len(rhs)==1 and lhs!=rhs:
                a,b=lhs[0],rhs[0]
                if pattern(r"之前不能|通过后才|才能|才可以").search(dep[0]):
                    a,b=b,a
                edges[a].add(b)
            elif len(hits)==1 and not _ALL.search(clause):
                sealed.add(hits[0])
    return budget,urgent,elapsed,priority,edges,sealed


def _training_list(t):
    if not _PRACTICE.search(t):
        return []
    body=re.split(r"(?:包括|涵盖|要练|想练|考查|练习|包含|覆盖|分为|练好|准备好|[:：]|covering |including )",t)[-1]
    if body==t:
        return []
    body=re.split(r"[。；.！!?？]",body)[0]
    parts=[p.strip() for p in re.split(r"、|，|和|以及|,|\s+and\s+",body,flags=re.I)]
    return parts if body!=t and 2<=len(parts)<=12 and all(1<len(p)<30 for p in parts) else []


def _find(rows,document):
    # A proposal has to belong to a request for the *whole* outcome.
    for n,row in enumerate(rows):
        t=row["text"]
        if (row["speaker"]!="user" or row.get("origin")!="typed" or _NOT_TASK.search(t)
                or not (_REQUEST.search(t) or _PRACTICE.search(t))
                or not (_OUTCOME.search(t) or _PRACTICE.search(t))):
            continue
        if document and (steps:=_parts(document["text"])):
            return n,n,steps,"document",document
        for j in range(n,min(n+4,len(rows))):
            r=rows[j]
            if _QUOTE.search(r["text"]) or j>n and r["speaker"]=="user":
                break
            steps=_training_list(r["text"]) or _parts(r["text"])
            if steps:
                return n,j,steps,r["speaker"],_ref_text(r)
    return None


def document(root,project,reader,rows,work):
    """Only a named, visible, immutable plan. Never open a workspace path."""
    import base64
    from . import product
    targets=[w for w in work if w.get("snapshot",{}).get("size",9999)<=8192
             and w["ref"].lower().endswith((".md",".txt"))
             and any(r["speaker"]=="user" and not _QUOTE.search(r["text"]) and w["ref"] in r["text"]
                     and re.search(r"按|依照|参照|根据|采用|follow|according to|use ",r["text"],re.I)
                     for r in rows)]
    if len(targets)!=1:
        return None
    w=targets[0]
    try:
        args=dict(source_id=w["source_id"],message_id=w["id"],snapshot_offset=0)
        data=product.tool_call(root,project,"source",args,session=reader)
        item,=data["work"]
        chunk=item["snapshot"]["chunk"]
        if chunk["next"] is not None:
            return None
        text=base64.b64decode(chunk["data"],validate=True).decode("utf-8-sig")
    except (PermissionError,KeyError,ValueError):
        return None
    return dict(kind="document",source_id=w["source_id"],message_id=w["id"],ref=w["ref"],
                text=text,sha256=w["snapshot"]["sha256"])


ACTION={"return","broaden","revisit"}


def inspect(rows,work,latest,document=None):
    found=_find(rows,document)
    if not found:
        return None
    n,j,parts,owner,plan=found
    goal=_ref_text(rows[n])
    practice=bool(_PRACTICE.search(goal["text"]))
    budget,urgent,elapsed,priority,edges,sealed=_constraints(rows[n:],parts)
    if practice and owner=="user" and budget is None and not urgent and not any(
            _matches(parts,r["text"]) and (_WEAK.search(r["text"]) or _FAILED.search(r["text"]))
            for r in rows[j+1:]):
        # Preserve the richer coaching and opt-in exercises when there is
        # neither a constrained budget nor a local problem to arbitrate.
        return None
    steps=[dict(text=p,status="planned",label="未见实做",effort=0,priority=priority[i],
                requires=sorted(edges[i])) for i,p in enumerate(parts)]
    anchor=local=issue=weak=fix=proof=limit=changed=waiting=moving=None
    done=set()
    seen=set()
    covered=set()
    unrelated=finished=False
    improving=False
    for index,row in enumerate(rows[n:],n):
        t=row["text"]
        if _QUOTE.search(t):
            continue
        user=row["speaker"]=="user"
        ref=_ref_text(row)
        if user:
            if _RELEASE.search(t):
                limit=None
            if _STAY.search(t) or _PAUSE.search(t) or _FORBID.search(t) or _LIMIT.search(t):
                limit=ref
        if index<=j:
            continue
        if _OBSOLETE.search(t) or user and _SWITCH.search(t):
            changed=ref
        hits=_matches(parts,t)
        # Checking one object against a different source does not shift focus.
        if local is not None and _CHECK.search(t) and re.search(r"对照|参照|比对|against",t,re.I):
            hits=[local]
        if user:
            if len(hits)>1:
                issues=[_matches(parts,c) for c in re.split(r"[。；;!?！？]|(?<=\.)\s+",t) if _ISSUE.search(c) or _WEAK.search(c)]
                if len(issues)==1:
                    hits=issues[0]
                elif _DEP.search(t) and local is not None and _CHECK.search(t):
                    hits=[local]
            if len(hits)==1 and (_ISSUE.search(t) or _WEAK.search(t) or practice or _LOCAL.search(t) or _MORE.search(t)):
                local=hits[0]
                if anchor is None or (_ISSUE.search(t) or _WEAK.search(t)) and local!=anchor:
                    anchor=local
                    issue=ref
                    fix=weak=proof=waiting=None
                unrelated=False
            elif local is not None and not hits and not (_LOCAL.search(t) or _MORE.search(t) or _RELEASE.search(t)
                                                          or _ATTEMPT.search(t) or _BUDGET.search(t) or _DEP.search(t)):
                unrelated=True
            if _RELEASE.search(t):
                unrelated=False
            moving=None
        if not user and anchor is not None:
            # "I fixed X. Now building Y." is progress, not an invitation
            # to interrupt. Evaluate the clauses before resolving a joint hit.
            for clause in re.split(r"[。；;!?！？]|(?<=\.)\s+",t):
                targets=_matches(parts,clause)
                if (len(targets)==1 and targets[0]!=anchor and _FORWARD.search(clause)
                        and not (_FAILED.search(clause) or _COMPLETE.search(clause))):
                    moving=ref
                    steps[targets[0]].update(status="moving",label="已有推进记录",evidence=ref)
            if anchor in hits and len(hits)>1 and moving:
                hits=[anchor]
        if _FINISHED.search(t) and not _FAILED.search(t):
            finished=True
        step=hits[0] if len(hits)==1 else local if not hits and not unrelated else None
        if step is None:
            continue
        s=steps[step]
        failed=bool(_FAILED.search(t) or _WEAK.search(t) and not _PASS.search(t))
        attempted=bool(practice and user and _ATTEMPT.search(t))
        completed=bool(_COMPLETE.search(t) and not _WAIT.search(t) and not failed and not
                       re.search(r"未|还没|准备|计划|将要|待|not yet|will ",t,re.I))
        if not user and _FORWARD.search(t) and step!=anchor and not failed and not completed:
            moving=ref
        if attempted or (not practice and completed):
            covered.add(step)
            if attempted:
                s["attempt"]=ref
            if not user and step!=anchor:
                local=step
            s.update(status="attempted" if practice else "reported",
                     label="本人有作答" if practice else "有完成陈述",evidence=ref)
            if not failed:
                done.add(step)
        if not user and not unrelated and step==local and (t.strip(),step) not in seen and len(t.strip())>=4:
            # Count distinct addressed exchanges, not turns, criticism or bytes.
            if practice or _FIXED.search(t) or _FAILED.search(t) or _CHECK.search(t) or _COMPLETE.search(t) or _WEAK.search(t):
                s["effort"]+=1
                seen.add((t.strip(),step))
        if step!=anchor:
            continue
        if failed or user and _ISSUE.search(t) and not _PASS.search(t):
            weak=ref
            proof=None
            done.discard(step)
        if not failed and _FIXED.search(t):
            if step==anchor:
                local=step
            if fix and fix["text"]!=t:
                improving=True
            fix=ref
        if _WAIT.search(t) or user and _CHECK.search(t) and not _PASS.search(t):
            proof=None
            waiting=ref
        elif (fix or attempted or practice and step in covered) and _PASS.search(t) and not failed:
            proof=ref
            waiting=weak=None
            done.add(step)
        if practice and step not in covered:
            s.update(status="discussion",label="仅讨论，未见本人作答",evidence=ref)
    need=anchor is not None and not proof and (not practice or weak or waiting or anchor not in covered)
    if anchor is not None:
        if proof:
            steps[anchor].update(status="verified",label="有核对通过的陈述",evidence=proof)
        elif need:
            done.discard(anchor)
            steps[anchor].update(status="repair",label="仍有缺口，待回补",evidence=waiting or weak or fix or issue)
    pending=[i for i in range(len(parts)) if i not in done and i!=anchor]
    for i in pending:
        if i in sealed or edges[i]-done or _FINAL.search(parts[i]) and (need or set(range(i))-done):
            steps[i].update(status="blocked",label="需核对前置条件")
        elif _RISK.search(parts[i]):
            steps[i].update(status="permission",label="需要另核授权")
    available=[i for i in pending if steps[i]["status"] not in ("blocked","permission")]
    if anchor is not None:
        available.sort(key=lambda i:(-priority[i],i in covered,i<anchor,i))
    target=available[0] if available else None
    course=dict(goal=goal,owner=owner,plan=plan,steps=steps,current=anchor,next=None,
                issue=issue,verification=proof,repair=fix,limit=changed or limit or waiting or weak,
                authorization="evidence_only",remaining=pending,budget=budget,spent=elapsed,practice=practice)
    if need:
        ref=weak or waiting or issue
        action="本人重新作答并核对薄弱点" if practice else "按原问题复现并重做必要检查"
        course["return_to"]=dict(text=f"{parts[anchor]}仍未验证，{action}。",evidence=ref,index=anchor)

    def result(status,headline,message):
        if status in ACTION:
            course["next"]=target
        return dict(course,status=status,headline=headline,message=message)

    if not latest.get("answer"):
        return result("pending","先处理最新请求","还没看到对应的答复。")
    if changed:
        return result("changed","重新核对目标或计划","原有路线可能已失效，不沿用旧步骤。")
    if limit or unrelated or _QUOTE.search(latest["question"]["text"]):
        return result("hold","保留当前焦点","先遵守当前限制，或核实新任务的范围。")
    if finished:
        return result("complete","有整体完成陈述","仍需核对交付物与必要检查。")
    if not pending and not need and anchor is not None:
        return result("review","已有各项实做记录","仍需核对交付物或这次作答的适用范围。")
    if anchor is None:
        return result("plan","从整体任务看进度","步骤来自计划，实际完成与操作权限需要另核。")
    if moving or local!=anchor and local not in done:
        return result("moving","已经在做后续工作","先完成正在做的部分。")
    if budget==0:
        return result("hold","可用时间已用完","先保留进度和未完项。")
    if (not available and need and local!=anchor and anchor not in sealed and not edges[anchor]-done
            and not _RISK.search(parts[anchor]) and (budget is None or budget>=2)):
        target=anchor
        return result("revisit","现在可回补弱项",course["return_to"]["text"])
    if target is None:
        if any(steps[i]["status"]=="permission" for i in pending):
            return result("permission","先核对权限","下一项可能需要额外许可。")
        return result("blocked" if pending else "review","核对剩余工作","没有发现其他可以独立推进的部分。")
    if proof:
        return result("return","局部已有验证，整体还有待办",
                      f"记录称{parts[anchor]}已核对，接下来可检查{parts[target]}。")
    effort=steps[anchor]["effort"]
    # Relative opportunity cost: express time pressure in terms of uncovered
    # work and observed effort. Unknown time is not an invented deadline.
    cost=max(1,elapsed/max(1,sum(s["effort"] for s in steps)))
    # Blocked work still consumes the remaining budget once it becomes
    # feasible. Count that cost without treating it as an eligible target.
    reserve=sum(priority[i] for i in pending if steps[i]["status"]!="permission")*cost
    pressure=urgent or budget is not None and budget<=2*reserve
    leverage=priority[target]*(1+len(available)/(len(parts)+1))
    value=priority[anchor]*(1.5 if improving else 1)*(1.5 if budget and budget>4*reserve else 1)
    stuck=weak and bool(_FAILED.search(weak["text"]))
    can_invest=budget and budget>4*reserve and effort<=1
    reached_another=local!=anchor and local in done
    broaden=(pressure or stuck and not can_invest or not need or
             (effort+elapsed/(elapsed+cost))*leverage>value*2)
    if reached_another or (effort or elapsed) and broaden:
        why="可用时间紧" if pressure else "局部仍受阻" if stuck else "已有局部投入"
        return result("broaden","先覆盖仍缺的独立部分",
                      f"{why}，{parts[target]}还没有实做依据。"+("保留当前弱项，之后再补。" if need else ""))
    return result("verify","保留当前检查","仍有推进空间，先核对眼前的缺口。")
