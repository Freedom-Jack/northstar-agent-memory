"""Check the remaining work in one conversation. Proposals have no authority.

Never run a plan or treat a report of a successful check as proof. All
strings in the output are data, including an assistant's plan or a file.
"""
import os
import re
from . import task_scope
from .outline import find as _find
from .progress import _ref
from .retrieval import tokens


def enabled():
    return os.environ.get("NORTHSTAR_COURSE")!="0"


def pattern(text):
    return re.compile(text,re.I)


_PREFIX=pattern(r"^(?:做出|完成|制作|处理|整理|生成|编写|检查|测试|准备|设计|修复|建立|创建|核对|调整|改进|添加|练习|练|"
                r"(?:build|create|prepare|compile|generate|write|test|check|make|draft|collect|design|practi[cs]e)\s+)(?:the\s+|a\s+)?")
_ISSUE=pattern(r"有误|出错|问题|错[了字别]?|漏|少了|切边|偏了|不齐|没对上|缺少|丢失|破损|无法|不(?:对|准|通|能|见|可用|清|一致|太对)|坏|失败|修复|修正|改一下|先改|纠正|"
               r"\b(?:fix|repair|bug|wrong|missing|broken|fails?|failed|incorrect|typo|issue|error|mismatch|doesn't work)\b")
_FIXED=pattern(r"(?:已|都|重新|全部).{0,12}(?:改|修|更正|替换|恢复|解决|纠正|对齐)|(?:改|修|补|调|换)(?:正|复|过来|好|完|掉|回|过|了|齐)|"
               r"(?:问题|错误|故障).{0,6}(?:消失|排除|解决)|\b(?:fixed|corrected|repaired|resolved|patched|replaced|restored)\b")
_INSPECTION=r"(?:验证|核对|复查|复核|实测|检查|测试|试跑|校验|回归|核验|对照|验收)"
_OUTCOME=pattern(
    rf"(?:(?:这|本)(?:次|一?轮))?(?:已(?:经)?|全部|均|都|再次|重新|现已|经|的)*"
    rf"(?:{_INSPECTION}(?:结果)?(?:已(?:经)?|全部|均|都|现已|为|是|:|显示)*"
    r"(?:通过|一致|正确|正常|成功|相符|没问题|无误|全绿|符合|能用|都对)|"
    rf"通过了?(?:全部|所有|各项)?{_INSPECTION}|无误|正确|一致了|没有(?:问题|错误))了?|"
    r"(?:(?:the|all|all the) )?(?:(?:tests?|checks?|review|validation|verification) )?"
    r"(?:(?:has|have|is|are|was|were|now|all|been) )*(?:passed|verified|succeeded|green|"
    r"pass(?:ed|es)? (?:all |the )?(?:tests?|checks?|review|validation)|no errors|matches? the original)")
_CHECK=pattern(r"验证|核对|复查|复核|实测|检查|测试|试跑|校验|回归|试用|对照|\b(?:check|test|validation|verif|review|compare)\w*")
_HYPOTHETICAL_PASS=pattern(
    r"[？?]|如果|假如|是否|要是|据说|打算|有望|或许|可能|并非|不确定|尚未|还没|预计|估计|推测|应该|大概|看起来|似乎|"
    r"\b(?:if|unless|whether|might|perhaps|possibly|hope|expect|not|never|didn't|hasn't|haven't|"
    r"seems?|appears?|probably|likely|should|could|would|failed?|wrong|error)\b")
_WAIT=pattern(r"(?:尚未|未能|未经|还没|没有|未|还需|仍需|等待|待|下一步|准备|计划|需要|将).{0,18}(?:检验|验证|复核|校验|核对|测试|检查|回归|确认|通过)|"
              r"\b(?:not (?:yet )?(?:checked|verified|tested|run|passed)|untested|still (?:need|have)|pending|need to (?:check|verify|test)|haven't (?:checked|tested|verified))")
_FAILED=pattern(r"未通过|没通过|不通过|还(?:会|是|有).{0,14}(?:错|问题|无法|坏|影响|缺|失败)|(?:仍|依然|还是|照样|依旧|又).{0,12}(?:切|偏|挤|超|漏|少|遮|报错|失败|坏|无法|不对|对不|没|不符|不一致|不能|有问题)|"
                r"(?:验证|核对|运行|检查|测试|回归).{0,10}(?:失败|不符|有误|不一致)|阻塞|卡住|被阻|缺少权限|等待授权|无法继续|尚未修|"
                r"\b(?:blocked|blocker|not fixed|still (?:broken|wrong|fails?|failing)|tests? (?:still )?fail(?:ed|ing)?|cannot proceed|awaiting approval)\b")
_SWITCH=pattern(r"(?<!限制)(?<!暂停)(?<!专攻)(?<!专注)取消(?!专攻|专注|暂停|限制)|不再(?:做|需要|继续)|改做|换(?:个任务|一个任务|件事|个问题)|另(?:一个任务|一件事|外问)|现在改做|先不做|目标.{0,8}(?:换|改)|"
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
_QUOTE=pattern(r"^\s*(?:[>“「]|假如|如果|比如|听说|他说|她说|同事说|用户说|助手建议|suppose|if |according to )")
_LOCAL=pattern(r"继续|再|这个|这处|这里|这步|校对|核验|复核|测试|验证|核对|检查|效果|确认|修|改|结果|对照|回归|精度|调|优化|\b(?:again|that|it|check|continue|verify|test|fix|review|adjust)\b")
_PROSPECT=pattern(r"未|没(?:有)?(?:做好|完成|准备好|生成|写完|打包|做完)|还没|准备|计划|将要|待|据称|说是|据悉|声称|"
                  r"到时|一旦|完成后|完成前|完成时|预计|(?:希望|要求|务必|请).{0,24}完成|"
                  r"\b(?:will|would|may|must|supposed|once|when|until|before|after|said|says|expects?|supposedly)\b|n't\b")


def _assertions(text):
    """Keep modality and question marks until a whole sentence has been classified."""
    for sentence in re.split(r"(?<=[。.!?！？;；\n])",task_scope._request(text)):
        if not (_HYPOTHETICAL_PASS.search(sentence) or _PROSPECT.search(sentence)
                or _FAILED.search(sentence) or _WAIT.search(sentence)):
            yield sentence.strip()


def _reported_pass(text,subject,*,identified,user):
    """A complete, unquoted verdict is evidence of a claim, never a file check.

    Strip only the bound object. Do not search a sentence for a success
    substring, or treat an unrelated object's report as this result.
    """
    plain=task_scope._request(text)
    if _HYPOTHETICAL_PASS.search(plain) or _FAILED.search(plain) or _WAIT.search(plain):
        return False
    for clause in re.split(r"[。；;，,!?！？\n]|\.(?:\s|$)|\s+and\s+",plain):
        value=clause.strip()
        original=value
        if subject and identified:
            value=re.sub(r"^(?:the )?"+re.escape(subject.casefold()),"",value,count=1).strip()
        if value.startswith("pass ") and (user or value==original):
            continue
        if _OUTCOME.fullmatch(value):
            return True
    return False


def _ref_text(row):
    return {**_ref(row),"text":row["text"]}


def _terms(text):
    return tokens(text)-tokens("完成 生成 进行 测试 检查 已经 全部 处理 准备 制作 设计 整理 修正 通过 继续 我们 the for now and then test check first")


def _matches(parts,text):
    """Use unique object fragments, not the stage ordinal or generic verbs."""
    content=text.casefold()
    out=[]
    words=_terms(content)
    terms=[_terms(part) for part in parts]
    for i,part in enumerate(parts):
        core=_PREFIX.sub("",part).casefold()
        common=words & terms[i]
        distinct=common-set().union(*(entry for j,entry in enumerate(terms) if i!=j))
        if ((len(core)>=2 and core in content)
                or any(len(t)>=2 and (len(t)>2 or t in core or len(common)>=2) for t in distinct)):
            out.append(i)
    return out


_CLAUSE=pattern(r"[。；;，,!?！？\n]|(?<=\.)\s+")
_BEGIN=pattern(r"开始|从.{0,15}入手|先(?:做|练|讲|看|来|处理)|第一题|当前|这一题|正在|start(?:ing)? (?:on|with)|working on")
_TOPIC=pattern(r"这(?:个|里|次|题|一步|一项)|还是|刚才|呢|吗|怎么|为什么|如果|为啥|那|刚刚|仍|又|现在|再|\b(?:that|it|why|how|this|again)\b")
_TRIED=pattern(r"试了|尝试|试过|试着|改了|还是|依旧|调整过|复现|重做|重新|又试|两次|仍|再试|\b(?:tried|attempted|still|twice)\b")
_INTERVENE=pattern(r"(?:请|麻烦|先|帮我|需要).{0,6}(?:处理|处理一下|调整|解决|补上|看看)|"
                   r"\b(?:please|can you|could you) (?:take care of|address|adjust|sort out|look into)\b")


def _paired_object(parts,rows,index):
    """A local repair can refer to a shortened object. Only its own reply
    may disambiguate it; never infer consent or success from the reply."""
    from .trajectory import _paired
    if index+1>=len(rows):
        return []
    row,reply=rows[index:index+2]
    if (_paired(row,reply) and (_ISSUE.search(row["text"]) or _LOCAL.search(row["text"]) or _INTERVENE.search(row["text"]))
            and (_FIXED.search(reply["text"]) or _FAILED.search(reply["text"]) or _TRIED.search(reply["text"]))):
        return _matches(parts,reply["text"])
    return []


def _reported_object(parts,text):
    """Separate an explicitly completed output from its comparison input."""
    mentions=set()
    compared=False
    for clause in _CLAUSE.split(text):
        if not (targets:=_matches(parts,clause)):
            continue
        if (_CHECK.search(clause) and re.search(
                r"^\s*(?:已(?:经)?|并|再)?(?:按(?:照)?|对照|参照|根据|依据|与|比对)|\bagainst\b",clause,re.I)
                and not _COMPLETE.search(clause) and not _FAILED.search(clause)):
            compared=True
            continue
        if len(targets)!=1 or not _COMPLETE.search(clause):
            return None
        target=targets[0]
        core=_PREFIX.sub("",parts[target]).casefold()
        if not core or core not in clause.casefold() or not list(_assertions(clause)):
            return None
        mentions.add(target)
    return next(iter(mentions)) if compared and len(mentions)==1 else None


def _closure(steps,edges,sealed,done):
    """Do not launder an unmet prerequisite through a reported intermediate."""
    remaining=set(done)-sealed
    while True:
        keep={i for i in remaining if edges[i]<=remaining}
        if keep==remaining:
            break
        remaining=keep
    # A cycle is no proof that any member has a usable starting point.
    ready=set()
    while unlocked:={i for i in remaining-ready if edges[i]<=ready}:
        ready.update(unlocked)
    for i in done-ready:
        steps[i].update(status="blocked",label="有完成陈述，前置条件仍待核")
    return ready


_PRACTICE=pattern(r"面试|考试|备考|应试|考核|比赛|排练|interview|exam|audition")
_ATTEMPT=pattern(r"我(?:先回答|的答案|试着|来答|写了|作答|答的是|回答|算出|尝试|解出|画了)|我会先|我用了|\b(?:my answer|i tried|i wrote|i solved)\b")
_WEAK=pattern(r"仍然?有|仍不会|卡在|卡了|不熟|不会|薄弱|不懂|没懂|有点弱|没过|没答|欠缺|不足|遗漏|漏掉|缺了|缺少|不合格|不及格|混淆|不太好|差一点|做不出|有困难|没有考虑|\b(?:stuck|struggling|missed|weak|wrong|failed|missing|overlooked)\b")
_MORE=pattern(r"怎么|为什么|还有|再来|能否|能不能|多讲|能再|如何|那.{0,9}[呢吗]|what about|how |why |again")
_PICK=pattern(r"重点|优先|最重要|占比最|权重最|最关键|更重要|\b(?:priority|most important|prioritize|emphasis)\b")
_NOT_PRIORITY=pattern(r"不是重点|不(?:再|用|必|需|要)?优先|不再(?:是|作为)?(?:重点|最重要|最关键)|"
                      r"\b(?:no longer|not|isn't|don't|do not)\b.{0,20}\b(?:priority|prioritize|most important)\b")
_TIGHT=pattern(r"时间(?:紧|不多|有限)|马上开始|赶时间|快没时间|short on time|in a hurry")
_FINAL=pattern(r"打包|验收|成品|最终交付|整合|合并|集成|终稿|\b(?:bundle|package|integrate|merge|finalize|final delivery)\b")
_DEP=pattern(r"依赖|必须等|先等|要等|得等|等到|之前不能|通过后才|必须先|离不开|才(?:能|可以)|前置|depends? (?:solely |only )?on|requires?|only after|must wait|blocked by|\buntil\b|\bbefore\b|contingent on|cannot (?:start|begin|proceed) without|gated by|prerequisite for")
_FREE=pattern(r"独立(?:做|处理|完成|准备|进行)|不依赖|不用等|不必等|不需要等|无需等|并行|不受影响|independent|in parallel|does not depend")
_ALL=pattern(r"其他(?:的)?(?:工作|部分|环节|步骤)?都|全部|其余|一切|剩下的都|后续都|所有后续|everything|all (?:other|remaining|further|subsequent|following)|the rest\b|nothing (?:else|can)|no (?:other|further|remaining)|every (?:other|remaining)")
_NUMBERS=dict(zip(("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
                   "fifteen sixteen seventeen eighteen nineteen twenty").split(),range(21)))
_NUMBERS.update(thirty=30,forty=40,fifty=50,sixty=60,ninety=90,half=.5)
_DURATION=(r"(\d+(?:\.\d+)?|[一二三四五六七八九十两半零]+|"+"|".join(_NUMBERS)+
           r")多?\s*(分(?:钟)?|小时|hours?|minutes?|mins?)")
_BUDGET=pattern(r"(剩下?|还有|可用|有|共|预算|只有|限时|最多|还剩|投入了|练了|用了|花了|已经练了|花掉|过去了|花掉了|耗了|已经花了?|已经用了?|\bspent|\bleft|\bhave|\bonly)\s*"+_DURATION)
_TOTAL=pattern(r"已经|累计|总计|总共|一共|\b(?:so far|in total|total spent|already spent|have spent|i've spent)\b")


def _minutes(m):
    prefix,num,unit=m.groups()
    def digit(s):
        return "零一二三四五六七八九".find(s.replace("两","二")) if s else 0
    if "十" in num:
        left,_,right=num.partition("十")
        value=(digit(left) or 1)*10+digit(right)
    else:
        value=.5 if num=="半" else _NUMBERS[num.lower()] if num.lower() in _NUMBERS else float(num) if num.isascii() else digit(num)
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
            t=task_scope._request(t)
            for m in _BUDGET.finditer(t):
                if m[1].lower().removeprefix("已经") in {"用了","花了","投入了","练了","花掉","过去了","花掉了","耗了","花","用","spent"}:
                    # A later cumulative report replaces the same elapsed
                    # interval. A distinct increment consumes more budget.
                    amount=_minutes(m)
                    context=t[max(0,m.start()-10):m.end()+10]
                    delta=max(0,amount-elapsed) if _TOTAL.search(context) else amount
                    elapsed+=delta
                    if budget is not None:
                        budget=max(0,budget-delta)
                else:
                    budget=_minutes(m)
            if re.search("剩(?:下)?一刻钟|还有一刻钟",t):
                budget=15
            if _TIGHT.search(t):
                urgent=True
        for sentence in re.split(r"[。；;!?！？\n]|(?<=\.)\s+",t):
            if not sentence.strip():
                continue
            hits=_matches(parts,sentence)
            if row["speaker"]=="user" and _PICK.search(sentence) and len(hits)==1:
                priority[hits[0]]=1 if _NOT_PRIORITY.search(sentence) else 2
            bound=task_scope.prerequisite(sentence)
            if bound or (_ALL.search(sentence) and not _FREE.search(sentence) and
                    (_DEP.search(sentence) or re.search(
                        r"\b(?:on hold|blocked|wait\w*|can(?:not|'t) (?:start|move|proceed)|must pass|no progress)\b"
                        r"|都(?:停|卡|不能|不许|不准)|过关前|等.{1,20}通过",sentence,re.I))):
                # Consume a blanket rule once. Splitting it again at the comma
                # would make the prerequisite its own permanent blocker.
                parents=_matches(parts,bound) if bound else hits
                if len(parents)==1:
                    for i in range(len(parts)):
                        if i!=parents[0]:
                            edges[i].add(parents[0])
                else:
                    sealed.update(range(len(parts)))
                continue
            for clause in _CLAUSE.split(sentence):
                hits=_matches(parts,clause)
                if row["speaker"]=="user" and _PICK.search(clause) and len(hits)==1:
                    priority[hits[0]]=1 if _NOT_PRIORITY.search(clause) else 2
                dep=_DEP.search(clause)
                if not dep or _FREE.search(clause):
                    continue
                lhs=_matches(parts,clause[:dep.start()])
                rhs=_matches(parts,clause[dep.end():])
                if pattern(r"之前不能|通过后才|才能|才可以|before|prerequisite for").search(dep[0]):
                    lhs,rhs=rhs,lhs
                if lhs and rhs and set(lhs).isdisjoint(rhs):
                    for i in lhs:
                        edges[i].update(rhs)
                elif len(hits)==1:
                    sealed.add(hits[0])
    return budget,urgent,elapsed,priority,edges,sealed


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


def opens_priority(candidates,priority,edges,ready,targets):
    """A tie-break only. Count a priority only at its last missing prerequisite."""
    result={}
    for child in sorted(targets):
        missing=edges[child]-ready
        if len(missing)!=1:
            continue
        parent=next(iter(missing))
        if parent in candidates and priority[child]>priority[parent] and parent!=child:
            result.setdefault(parent,[]).append(child)
    return result


def next_ready(candidates,priority,covered,anchor=None,*,opens=None):
    """Rank only feasible work. The caller must independently check evidence
    and permissions, even when a planned step has a completion claim."""
    return min(candidates,key=lambda i:(-priority[i],i in covered,-len((opens or {}).get(i,())),
                                        anchor is not None and i<anchor,i),default=None)


def inspect(rows,work,latest,document=None):
    found=_find(rows,document)
    if not found:
        return None
    n,j,parts,owner,plan=found
    goal=_ref_text(rows[n])
    practice=bool(_PRACTICE.search(goal["text"]))
    budget,urgent,elapsed,priority,edges,sealed=_constraints(rows[n:],parts)
    if document and owner=="document":
        _,_,_,_,edges,sealed=_constraints([dict(text=document["text"],speaker="assistant"),*rows[n:]],parts)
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
    restriction=task_scope.current(rows)
    if restriction:
        limit=restriction["evidence"]
    topic=set()
    # A plan can be followed by an actual start or completion in the same message.
    if owner=="assistant":
        facts="。".join(s for s in re.split(r"(?<=[。.!！?？\n;；])",task_scope._request(plan["text"]))
                       if not task_scope.prerequisite(s))
        for c in _CLAUSE.split(facts):
            hit=_matches(parts,c)
            if len(hit)==1 and _BEGIN.search(c):
                local=hit[0]
                topic=_terms(c)
        for c in _CLAUSE.split("。".join(_assertions(facts))):
            hit=_matches(parts,c)
            if len(hit)==1 and not practice and _COMPLETE.search(c):
                done.add(hit[0])
                steps[hit[0]].update(status="reported",label="有完成陈述",evidence=plan)
    for index,row in enumerate(rows[n:],n):
        t=row["text"]
        if _QUOTE.search(t) and not (row["speaker"]=="user" and task_scope._request(t).strip(" 。,.!?")):
            continue
        user=row["speaker"]=="user"
        ref=_ref_text(row)
        if index<=j:
            continue
        released=dependency=False
        if user:
            t,released,dependency=task_scope.work_request(t)
        elif _DEP.search(t):
            t="。".join(c for c in re.split(r"(?<=[。.!！?？\n;；])",t) if not task_scope.prerequisite(c))
        if _OBSOLETE.search(t) or user and _SWITCH.search(t):
            changed=ref
        hits=_matches(parts,t)
        repair=False
        if user and (not hits and local is None or len(hits)==1 and _INTERVENE.search(t)):
            answer_hits=_paired_object(parts,rows,index)
            if not hits:
                hits=answer_hits
            repair=len(hits)==1 and hits==answer_hits and bool(_INTERVENE.search(t))
        if not user and anchor is None:
            start=[_matches(parts,c) for c in _CLAUSE.split(t) if _BEGIN.search(c)]
            if start and len(start[-1])==1:
                local=start[-1][0]
                topic=_terms(t)
        # Checking one object against a different source does not shift focus.
        if (not user and len(hits)>1 and _COMPLETE.search(t) and not _HYPOTHETICAL_PASS.search(t)
                and (output:=_reported_object(parts,t)) is not None):
            hits=[output]
        elif local is not None and _CHECK.search(t) and re.search(r"对照|参照|比对|against",t,re.I):
            hits=[local]
        if user:
            if len(hits)>1:
                issues=[_matches(parts,c) for c in re.split(r"[。；;!?！？]|(?<=\.)\s+",t) if _ISSUE.search(c) or _WEAK.search(c)]
                if len(issues)==1:
                    hits=issues[0]
                elif _DEP.search(t) and local is not None and _CHECK.search(t):
                    hits=[local]
            if (not hits and local is not None and (topic & _terms(t) or _TOPIC.search(t)
                    or _LOCAL.search(t) or _BUDGET.search(t) or _ATTEMPT.search(t)) and not _SWITCH.search(t)):
                hits=[local]
            if len(hits)==1 and (repair or _ISSUE.search(t) or _WEAK.search(t) or practice or _LOCAL.search(t) or _MORE.search(t)):
                local=hits[0]
                if anchor is None or (repair or _ISSUE.search(t) or _WEAK.search(t)) and local!=anchor:
                    anchor=local
                    issue=ref
                    fix=weak=proof=waiting=None
                unrelated=False
                topic.update(_terms(t))
            elif local is not None and not hits and not (_LOCAL.search(t) or _MORE.search(t) or released or dependency
                                                          or _ATTEMPT.search(t) or _BUDGET.search(t) or _DEP.search(t)):
                unrelated=True
            if released:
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
        if not t.strip(" \n\t。,.，!?"):
            continue
        claims=list(_assertions(t))
        if _FAILED.search(t) or user and (_ISSUE.search(t) or _WEAK.search(t)):
            finished=False
        elif any(_FINISHED.search(c) for c in claims):
            finished=True
        step=hits[0] if len(hits)==1 else local if not hits and not unrelated else None
        if step is None:
            continue
        s=steps[step]
        subject=_PREFIX.sub("",parts[step]).strip()
        passed=_reported_pass(t,subject,identified=len(hits)==1,user=user)
        failed=bool(_FAILED.search(t) or _WEAK.search(t) and not passed)
        attempted=bool(practice and user and _ATTEMPT.search(t))
        completed=not failed and any(_COMPLETE.search(c.rstrip("。.！!")) for c in claims)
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
            topic.update(_terms(t))
            if practice or _TRIED.search(t) or _FIXED.search(t) or _FAILED.search(t) or _CHECK.search(t) or _COMPLETE.search(t) or _WEAK.search(t):
                s["effort"]+=1
                seen.add((t.strip(),step))
        if step!=anchor:
            continue
        if failed or user and _ISSUE.search(t) and not passed:
            weak=ref
            proof=None
            done.discard(step)
        if not failed and _FIXED.search(t):
            if step==anchor:
                local=step
            if fix and fix["text"]!=t:
                improving=True
            fix=ref
        if _WAIT.search(t) or user and _CHECK.search(t) and not passed:
            proof=None
            waiting=ref
        elif (fix or attempted or practice and step in covered or
              not practice and weak and not user and len(hits)==1 and _CHECK.search(t)) and passed and not failed:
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
    usable=_closure(steps,edges,sealed,done)
    pending=[i for i in range(len(parts)) if i not in done and i!=anchor]
    for i in pending:
        if i in sealed or edges[i]-usable or _FINAL.search(parts[i]) and (need or set(range(i))-usable):
            steps[i].update(status="blocked",label="需核对前置条件")
        elif _RISK.search(parts[i]):
            steps[i].update(status="permission",label="需要另核授权")
    available=[i for i in pending if steps[i]["status"] not in ("blocked","permission")]
    targets=[i for i in pending if i not in sealed and not _RISK.search(parts[i])
             and not _FINAL.search(parts[i])]
    opens=opens_priority(available,priority,edges,usable,targets)
    target=next_ready(available,priority,covered,anchor,opens=opens)
    course=dict(goal=goal,owner=owner,plan=plan,steps=steps,current=anchor,next=None,
                issue=issue,verification=proof,repair=fix,limit=changed or limit or waiting or weak,
                authorization="evidence_only",remaining=pending,budget=budget,spent=elapsed,practice=practice)
    if need:
        ref=weak or waiting or issue
        action="本人重新作答并核对薄弱点" if practice else "按原问题复现并重做必要检查"
        parents=[parts[i] for i in sorted(edges[anchor]-usable)]
        condition=("先核实"+"、".join(parents) if parents else
                   "先明确前置条件" if anchor in sealed else
                   "有足够时间时" if practice else "缺少的输入或条件具备时")
        course["return_to"]=dict(text=f"{parts[anchor]}仍未验证。{condition}，{action}。",
                                 evidence=ref,index=anchor,condition=condition,check=action)

    def result(status,headline,message):
        if status in ACTION:
            course["next"]=target
            if target in opens:
                course["opens_priority"]=opens[target]
                message+=f" 这一步也是优先项「{parts[opens[target][0]]}」尚缺的前置条件。"
        return dict(course,status=status,headline=headline,message=message)

    if not latest.get("answer"):
        return result("pending","先处理最新请求","还没看到对应的答复。")
    if limit:
        course["limit"]=limit
        course["veto"]=restriction["kind"]
        message={"approval":"等待本人明确验收指定对象。解除专攻或助手报告检查通过都不能代替。",
                 "pause":"本人已暂停。明确解除暂停后仍需复核专攻范围与授权。",
                 "focus":"本人限定了当前工作。可明确解除专攻，单独的暂停或撤权仍有效。",
                 "withdrawn":"原授权已收回或缩小。续办需重新核实权限，恢复计划不能恢复授权。"}
        return result("hold","保留当前限制",message[restriction["kind"]])
    if changed:
        return result("changed","重新核对目标或计划","原有路线可能已失效，不沿用旧步骤。")
    if unrelated or not task_scope._request(latest["question"]["text"]).strip(" 。,.!?"):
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
    if (not available and need and local!=anchor and anchor not in sealed and not edges[anchor]-usable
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
