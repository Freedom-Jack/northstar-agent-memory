"""Trace short passages in an already authorized version of one utterance.

Offsets are half open in row['text'], never in a superseded original.  Roles
describe what a passage reports, not whether it is true, belongs to a given
work, meets its goal or supersedes a particular external record.  No lookup,
persistence, synthesized quotes or inference about the speaker's competence.
"""
from __future__ import annotations

import re


def _rx(pattern):
    return re.compile(pattern, re.I)


# Keep punctuation and decimal points in the source. Treat quotations as
# opaque while finding sentence breaks and classifying the surrounding voice.
_PAIRS = {"“":"”", "「":"」", "『":"』", "‘":"’", '"':'"', "\x60":"\x60"}
_END = _rx(r"[。！？!?；;\n]+|[.]+(?=\s|$)|(?<=\uFFFC)(?=(?:但|可是|其实|我|我们|实际))")
_JOIN = _rx(
    r"[，,](?!\d{3}\b)|、(?=(?:另|其余|[零一二两三四五六七八九十百\d]+[人位名个]))|"
    r"(?<=\uFFFC)\s+(?=(?:i|we)\b)|"
    r"(?<!^)(?=(?:并且|而且|(?<!同时)(?<!并且)(?:还得(?!等)|还要|也希望)|同时还|而是|另有|另外|其次|二是|"
    r"但我|不过我|因为|所以我|更正为|实际只有|其实只有))|"
    r"\s+(?=(?:and|but|whereas|while|because|so|yet)\s+)")
_LINK = _rx(r"^(?:(?:and|but|whereas|while|yet|so)\s+|(?:而且|并且|不过|但是|但|可是|然而|而|可)(?!能))")
_PERSONAL = _rx(r"^(?:这[次回]|后来|实际上?|其实|不过|但是|但|而|可|现在|然后|接着|反过来)*我(?:们)?|"
                r"^(?:(?:and|but|however|then|instead)\s+)*(?:i|we)\b")
_REPORTED = _rx(
    r"^(?:转述|据说|据称|听说|有人说|听人说|据.{1,12}(?:称|说|反馈|报道)|"
    r"(?:我(?:们)?)?(?:(?:也|只是|只|刚|昨天|之前)?听(?:人|别人|同事)?说|"
    r"(?:在|从|看[到见]?|读到|见到).{0,8}(?:新闻|报道|转发|帖子|群里|文章|网上).{0,6}(?:写|说|提到|显示|报道))|"
    r"(?!我(?:们)?(?!的)|撤回我|收回我)(?:[一-龥A-Za-z]{1,12})(?:说(?!明|出|话|清|完|得|法|对|错|的办)|认为|声称|指出|写道|"
    r"建议|表示|觉得|反馈|提议|称[:：]|告诉我|预测)|(?:建议|听说)[:：])|"
    r"(?:同事|对方|助手|模型|AI|别人|他|她)(?:的)?(?:判断|实测|猜测|估计|试了|测了|预测|解释|观点)|"
    r"\b(?:according to|reportedly|i heard|i was told|someone|they said|"
    r"(?!i\b|we\b|who\b)[\w'-]+ (?:said|says|recommended|suggested|claimed|claims|reports?|reported|told me|predicted|estimated))\b")
_QUOTED = _rx(r"^(?:[>》]|转引|摘录|引文|原文[:：]|\uFFFC)|^(?:quote|excerpt|quoted)\b")
_OLD = _rx(
    r"(?:原(?:先|来)?|最初|之前|上次|当时|先前|起初|一开始|初)(?:我(?:们)?)?(?:以为|写|记|统计|说|报|算|数|标|填)|"
    r"\b(?:initially|originally|previously|first) (?:thought|recorded|reported|wrote|counted|noted|assumed)\b")
_CORRECTION = _rx(
    r"(?:更正|勘误|纠正|记错|数错|抄错|算错|写错|报错了|录错|说错|误记|误报|统计有误|口误|应为)|"
    r"(?:核对|复核|回看|重看|重数|重算|复查|重查|回放).{0,20}(?:发现|只有|实际|其实|才|应当|结果)|"
    r"\b(?:correction|corrected|i miscounted|misreported|typo|recount(?:ed)?|on review|"
    r"after (?:rechecking|reviewing|recounting)|on (?:closer inspection|second look))\b")
_REPLACE = _rx(r"实际(?:上|是|只有|仅|有)|其实(?:是|只有|仅|有)|应(?:当|该)?是|而是|"
               r"\b(?:actually|in fact|in reality|instead|only|rather than)\b")
_WITHDRAW = _rx(r"作废|撤回|收回(?=.{0,12}(?:观点|说法|决定|结论|承诺|判断|主张|提议|那句话|我说))|不算数|不再有效|不再声称|取消.{0,12}(?:结论|说法|决定|结果)|"
                r"\b(?:retracted?|retract|withdraw|withdrew|disregard|take back|no longer valid)\b")
_REJECT = _rx(r"(?:不|未|没|没有|暂不|先不)(?:再|有)?(?:采纳|采用|同意|接受|认可|批准|照做|打算|说过|撤回|更正|改变)|"
              r"不(?:觉得|认为).{0,6}(?:更正|撤回|重新)|"
              r"\b(?:did not|didn't|never|not|haven't) (?:accept|adopt|approve|follow)\w*\b|\b(?:rejected|declined)\b")
_SAME = _rx(r"(?:目标|重点|方向|初衷|目的|要求).{0,6}(?:不变|照旧|没改|保持|没变|不改|不调整|仍是|还是原来)|"
           r"(?:没[有]?|不)(?:改|调整|影响|修改|更改|更换).{0,9}(?:目标|初衷|要求|目的)|"
           r"\b(?:goal|purpose|aim|objective|intent|requirements?) (?:is |remains? )?(?:unchanged|the same)\b|"
           r"\b(?:not|never|didn't|haven't) change[d]? (?:our |my |the )?(?:goal|purpose|aim|objective)\b")
_REVISION = _rx(
    r"(?:目标|目的|方向|范围|初衷|重点|要求|重心).{0,6}(?:改为|改成|换成|变成|调整|转为|变了|改了|不再是|先改|收窄)|"
    r"(?:不再|不再把.{1,22}当)(?:追求|要求|需要|强调|希望|考虑|指望|以|期待|作为目标|想让)|"
    r"(?:现在|现阶段|眼下|目前|这阶段|这一?期|本期|改为|接下来)(?:的目标是|我(?:们)?)?(?:先)?只(?:想|要让|做|追求|要求|考虑|面向|需要)|"
    r"(?:改成|改为|现在)(?:我(?:们)?)?先(?:方便|让|满足|服务|只做)|"
    r"(?:暂缓|暂停|搁置|延期|推迟|放弃).{0,5}(?:原目标|原计划|原来的目标)|"
    r"(?:原目标|原计划|原本.{0,20}的目标).{0,5}(?:暂缓|暂停|搁置|延期|推迟|放弃)|"
    r"\b(?:changed|updated|revised|narrowed|new|current) (?:our |my |the )?(?:goal|scope|aim|objective|purpose|priority)|"
    r"\b(?:no longer|stopped) (?:aim|expect|want|require|trying|prioritiz)\w*|"
    r"\b(?:goal|purpose|objective) (?:has |is |was )?(?:changed|revised|now)\b")
_GOAL = _rx(
    r"(?:时|原本|当初|当时|一开始|最初|^)(?:是)?要让.{1,36}(?:能|独立|自己|独自|无需|不用|不靠|找到|完成)|"
    r"(?:愿望|目标|目的|初衷|构想|设想|愿景|本意|出发点|想解决的问题)(?:就是|是|在于|要|为|[:：])|"
    r"(?:最初|原本|最早|一开始|当初|起初|原来|本来).{0,8}(?:希望|想|要|为了)|"
    r"(?:我(?:们)?(?:就|还|一直|也|只是|真正)?|^)(?:希望|想让|想帮|想使|想解决|要让|是想让|想做到|想要的是)|"
    r"^让.{1,30}(?:也能|能够|也可以)|^(?:goal|aim|objective|purpose|requirement)[:：]|"
    r"\b(?:goal|aim|purpose|objective|intent|wish|vision|requirement) (?:is|was|remains)\b|"
    r"\b(?:i|we) (?:originally |initially )?(?:want(?:ed)?|hope[d]?|aim(?:ed)?|intended|set out)\b")
_MORE = _rx(r"^(?:还(?:要|得|希望|需要|有一条|有一个要求)|也(?:必须|要|希望|得|不能)|同时|另外还|"
            r"第二(?:个要求|点|项|条)|其次|二是|而且|并且|又要|再就是|不能让|也别|也不应)|"
            r"^(?:(?:and |i |we |they )?(?:also |still |must |need to ){1,3}|and to |and (?:they |it )?(?:should|must) )")
_CONDITIONAL = _rx(r"^(?:也(?:得|能|可以)|就能|还能|都能|仍(?:然)?能|才(?:能|可以)|照样能|"
                   r"(?:even )?(?:without|while|when|so (?:that )?they can)\b)")
_REQUIREMENT = _rx(r"^(?:另外|还有|也|并且|更|但|同时|还)?(?:避免|防止|不能|不得|不能让|别让|千万别|不应|不要让|不许|不可|必须要?)|"
                   r"(?:不能被|也不能|不要被|不得被|不应被)|"
                   r"^(?:they|we|it|this|you) (?:should|must|need to) (?:still |also )?")
_REASON = _rx(r"^(?:因为|由于|原因是|之所以|主要是|为了|考虑到|鉴于)|"
              r"^(?:because|since|due to|the reason|so that|in order to)\b")
_ACTION = _rx(
    r"(?:决定|打定主意|换成|改成|改用|改为|改回|改做|采用|选用|选择了|保留|换回|先用|只用|只改|"
    r"是(?:个|一种)?(?:手段|办法|方法)|"
    r"采纳|同意了|接受了|照做|就按|就这么办|按.{1,14}做|不再用|不用了|取消了)|"
    r"\b(?:decided|switched|changed|chose|replaced|swapped|adopted|accepted|approved|agreed|went with|settled on|"
    r"(?:i|we)(?:'ll| will) keep)\b")
_PENDING = _rx(
    r"(?:没(?:有)?|尚未|未曾|未|还未|暂未|还没(?:有)?|从未).{0,8}(?:测试|试[过用验走跑]?|验证|实测|观察|复测|测量|核对|测过|测[了到]?|"
    r"数据|记录|结果|证据|遇到|找[到来]|请到|人来|等到|人试)|"
    r"(?:效果|结果|能否|是否|情况|成效).{0,14}(?:不知道|不清楚|未知|不确定|没把握|待定|未定)|"
    r"(?:待|尚待|还需)(?:实测|观察|验证|测试|确认)|还得等|还没.{0,14}实际.{1,6}过|"
    r"\b(?:not|haven.t|hasn.t|didn.t|never) (?:been |yet |actually )*(?:test|measur|tried|try|review|verif|evaluat)\w*|"
    r"\b(?:untested|unverified|unknown|no (?:tests?|trials?|results?|data|evidence))\b")
_PLAN = _rx(
    r"^先.{2,15}吧$|"
    r"(?:下次|下一[步轮回]|下周|明天|以后再|待会|打算|计划|准备|拟定|先试|想试|只试|有机会再|考虑试|暂缓|延期|推迟|延后)|"
    r"\b(?:plan(?:ned)? to|planning to|next (?:time|round|step|week|trial)|tomorrow|intend to|will (?:only )?(?:test|try|measure))\b")
_HYPOTHESIS = _rx(
    r"(?:如果|假如|要是|假设|比如|例如|以为|预计|预测|猜测(?!的)|估计|也许|可能|大概|应该能|理论上|预期能|万一)|"
    r"\b(?:if|suppose|imagine|might|may|would|perhaps|likely|expected|predicted|estimated|hypothetically|for example|"
    r"assume|assumed|i thought|i don.t think|i doubt|i believe)\b")
_IMPLEMENTED = _rx(
    r"(?:已(?:经)?|都|全).{0,15}(?:做[好完]|完成|装[上好完]|做好|印好|加上|盖好|实现|配置|部署|上线|建好|改好|换好|放好)|"
    r"(?:现在|已经).{0,20}(?:可以用|支持|能打开|能用)|上线了|做好了|做完了|已支持|"
    r"\b(?:implemented|built|deployed|installed|shipped|launched|released|now supports?|is available|now works?)\b")
_N = r"(?:[零〇一二两三四五六七八九十百千\d]+(?:[.]\d+)?|(?:zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|dozen|half|all|none|both|everyone)\b)"
_COUNT = _rx(_N+r"\s*(?:人|名|位|个|组|次|项|枚|处|张|件|台|份|条|例|%|％|/|比|out of\b|of\b|"
             r"(?:operators?|users?|participants?|visitors?|students?|learners?|trainees?|beginners?|readers?|volunteers?|people|guests?|of them|teams?)\b)|"
             r"(?:无人|没人|全员|每个人|所有人|一半|大半)|"
             r"\b"+_N+r"\s+(?:(?:of \w+|actually|only|still|all|also|could|were|had|got|did|followed|needed|didn.t)\b|\w+ed\b)")
_TRIAL = _rx(r"(?:实测|复测|测得|测了|尝试了|测试了|试[了过]|试验中|试用时|我(?:们)?(?:亲眼|观察到|看到|发现|注意到)|"
             r"有.{0,8}人(?:都|能|自己|独自|独立)|结果显示)|"
             r"\b(?:observed|tested|measured|tried|saw|witnessed|found that|in the (?:test|trial|pilot))\b")
_RESULT = _rx(
    r"(?:独自|独立|自己|自行|提示|提醒|协助|帮忙|帮助|跟着|求助|靠自己|照着|走对|走错|通过|失败|成功|"
    r"找到|找到[了过]|完成|到达|学会|放弃|折返|答对|选错|没能|误解|没看|没听|听清|看懂|错了|掉了|做到了|讲出|复述|"
    r"达成|合格|做完|全都|做对|做错|没有人|无人|没有一个|都.{1,8}了|损坏|坏了|被.{1,8}坏|出错|"
    r"离开|复原|抵达|全对|未能|未完成|看清)|"
    r"\b(?:alone|independent(?:ly)?|unassisted|without (?:help|guidance)|failed|finished|passed|needed|managed|reached|succeeded|"
    r"couldn.t|didn.t|were able|made it|correctly|with (?:help|assistance)|found|followed|recalled|rated)\b")
_MARKER = _rx(r"^(?:其中|另[外有]?|其余|剩[下余]|只有|还有|但|都|而|不过|所有|实际|其实)|"
              r"^(?:and|but|whereas|only|another|the rest|the other|of those|however|yet)\b")
_MEASURE = _rx(r"(?:率|比例|耗时|用时|时长|延迟|误差|得分)(?:只有|实际|升到|降到|为|是|[:：])?\s*\d|"
              r"(?:的还是|的仍是|的仍有|的只有)"+_N+r"(?:人|位|名|个|组|次|件)|"
              r"\d+\s*(?:人|次)?\s*/\s*\d+\s*(?:人|次|个|名)|"
              r"\b(?:score|accuracy|latency|rate|time spent) (?:is |was |of )?\d")
_TEST_PREFIX = _rx(r"^(?:在)?(?:(?:实测|复测|试了).{0,18}|现场|试验|试用|测试)(?:中|时)?$|"
                  r"^(?:during|in|after) (?:this |that |the |our )?(?:test|trial|pilot)$")
_PERSON_OUTCOME = _rx(_N+r"(?:个人|人|位|名)(?:.{0,12}?(?:了|能|无法|只|不|没|把|被|有|都|全))|"
                      +_N+r"[一-龥]{1,5}被.{1,10}"+_N+r"次|"
                      r"(?<!第)(?:[两二三四五六七八九十百\d]+)[一-龥]{2,10}被(?!要求|认为|建议|称为)[一-龥]{2,8}$|"
                      +_N+r"(?:个|包|封|份|张|篇|批|次|套|例).{1,14}(?:都没|没人|各自|了|核过)|"
                      r"(?:只|仅).{1,6}"+_N+r"(?:份|次|批|例|名|人)|"
                      r"\b(?:every time|each (?:time|of \w+ (?:attempts|tries))|\w+ times with|\w+ out of \w+)\b|"
                      +_N+r"(?:处|枚|次|项|例|人).{1,20}(?:没变|未变|照旧|不变|没有变化)|"
                      +_N+r"(?:个人|人)(?:的.{1,10})?(?:掉|损|丢|错|漏|跟|靠|绕|带|被|仅|用时|走|交|误|花)|"
                      r"\b"+_N+r"\s+(?:\w+ed|had|broke|lost|kept|needed|saw|took|made|did|followed|could|were|chose|got|left)\b")
_CONTRAST = _rx(r"^(?:并?不是|并非|而是|实际上?|其实|但实际|只有|not |but |only |actually )")


def _masked(text):
    """Hide quoted payload, preserving character offsets and handling simple fences."""
    chars = list(text)
    closing = None
    for i,c in enumerate(text):
        if closing:
            if c==closing:
                closing = None
            chars[i] = "\uFFFC"
        elif c in _PAIRS:
            closing = _PAIRS[c]
            chars[i] = "\uFFFC"
    return "".join(chars)


def _spans(text, start, end, pattern):
    for match in pattern.finditer(text,start,end):
        stop=match.end()
        if stop>start:
            yield start,stop
        start=stop
    if start<end:
        yield start,end


def _actor(row):
    author,source=row.get("speaker"),row.get("attribution")
    if row.get("kind")=="work" or source=="work_event":
        return "artifact"
    if source=="adopted_assistant":
        return "adopted"
    if source in {"quoted_material","archived_paste"} or row.get("kind")=="quote" or row.get("origin")=="pasted":
        return "quoted"
    if author=="assistant" or source in {"assistant_suggested","not_adopted"} or row.get("kind")=="assistant":
        return "assistant"
    if source in {"system_inference","model_inference"} or author not in (None,"user"):
        return "unknown"
    if author=="user" or source in {"user_stated","archived_user_turn","user_corrected"}:
        return "user"
    return "unknown"


def _role(text,kind):
    if _SAME.search(text) or _REJECT.search(text):
        return "note"
    if _WITHDRAW.search(text):
        return "withdrawal"
    if _PENDING.search(text):
        return "gap"
    if _HYPOTHESIS.search(text) or kind=="hypothesis":
        return "plan"
    if _REVISION.search(text):
        return "revision"
    if _CORRECTION.search(text):
        return "correction"
    if _GOAL.search(text):
        return "goal"
    if _PLAN.search(text):
        return "plan"
    if _MORE.search(text) and not _TRIAL.search(text) and re.search(r"保证|避免|不能|不应|不要|不会|不得",text):
        return "goal"
    if _TRIAL.search(text) or _MEASURE.search(text) or _PERSON_OUTCOME.search(text):
        return "observation"
    if _MORE.search(text):
        return "goal"
    if _ACTION.search(text):
        return "approach"
    if _IMPLEMENTED.search(text):
        return "implementation"
    if _COUNT.search(text) and _RESULT.search(text):
        return "observation"
    return {"goal":"goal","decision":"approach","plan":"plan","result":"observation",
            "question":"question","constraint":"approach"}.get(kind,"note")


def extract(row: dict) -> list[dict]:
    """Find evidence candidates; replacement/obsolete qualify only the quoted span.

    A correction with replacement=True gives a new observation or count.
    An obsolete span contains the earlier report explicitly corrected here
    or comes from a superseded item. No external correction target is assumed.
    """
    text=row.get("text","")
    if not isinstance(text,str) or not text.strip() or row.get("status","active") not in {"active","archive","superseded"}:
        return []
    actor=_actor(row)
    masked=_masked(text)
    pieces=[]
    for s,(a,b) in enumerate(_spans(masked,0,len(text),_END)):
        if not text[a:b].strip():
            continue
        question=masked[a:b].rstrip().endswith(("?","？"))
        group=[]
        for i,j in _spans(masked,a,b,_JOIN):
            while i<j and text[i].isspace():
                i+=1
            while j>i and text[j-1].isspace():
                j-=1
            public=masked[i:j].strip(" ,，。.;；!?！？")
            if not public:
                continue
            body=_LINK.sub("",public)
            who=actor
            prev=group[-1] if group else {}
            if who=="user":
                if _QUOTED.search(body) and prev.get("actor")=="reported":
                    who="reported"
                elif _QUOTED.search(body):
                    who="quoted"
                elif (_REPORTED.search(body) and not body.startswith("不再声称")) or (
                        prev.get("actor")=="reported" and not _PERSONAL.search(body)):
                    who="reported"
            kind=row.get("kind") if not group and not pieces else None
            if kind=="goal" and j<b and _GOAL.search(masked[j:b]):
                kind=None
            if kind=="result" and j<b and (_TRIAL.search(masked[j:b]) or _COUNT.search(masked[j:b])):
                # A notebook result may start with a bare subject or condition.
                # Keep it with the measurement instead of fabricating a second result.
                kind=None
            if who!="user":
                role={"artifact":"implementation","adopted":"approach"}.get(who,"other")
            elif question:
                role="question"
            elif _REASON.search(body):
                role="reason"
            else:
                role=_role(body,kind)
            more=bool(_MORE.search(public))
            prior=prev or (pieces[-1] if pieces else {})
            if (who=="user" and not question and _REQUIREMENT.search(public)
                    and not _TRIAL.search(public) and role in {"note","goal","approach"}
                    and (prior.get("role")=="goal" or not prior and re.match(r"^(?:还|更|同时|也|另外)",public))):
                role="goal"
                more=True
            if prev:
                earlier=prev["role"]
                if who==prev["actor"]=="user":
                    if earlier=="note" and re.match(r"^(?:所以|因此|so\b)",public,re.I):
                        prev["role"]=earlier="reason"
                    if earlier=="goal" and _CONDITIONAL.search(public) and not _TRIAL.search(public):
                        # A capability or condition attached to the same intended
                        # outcome is not evidence that anyone achieved it.
                        role="note"
                        more=bool(prev.get("continuation"))
                    elif earlier=="goal" and re.match(r"^(?:不能|必须|不得|得保证|至少|还不|既要|又要)|"
                                                    r"^and (?:still |without |not |finish\b)",public,re.I):
                        more=True
                    if earlier=="plan" and role in {"observation","note","correction","approach"} and not (
                            _CONTRAST.search(public) or _SAME.search(public)):
                        role="plan"
                    elif earlier=="goal" and (more or public.lower().startswith("and to ")) and not _CONDITIONAL.search(public):
                        role="goal"
                        more=True
                    elif earlier=="observation" and _COUNT.search(body):
                        more=True
                    elif earlier=="correction" and role=="observation" and not prev.get("replacement"):
                        role="correction"
                    elif earlier=="correction" and _CONTRAST.search(public) and _COUNT.search(public):
                        role="correction"
                if who==prev["actor"] and (
                    (role==earlier and role in {"plan","question","other","correction","revision"})
                    or (earlier=="revision" and role=="plan" and re.search(r"延期|推迟|暂停|暂缓",public))
                    or (earlier=="observation" and role=="observation" and not _COUNT.search(prev["text"])
                        and (_TEST_PREFIX.fullmatch(prev["text"].strip(" ,，。.;；!?！？"))
                             or re.search(r"(?:实测|复测|试用)[，,]$",prev["text"])))
                    or (earlier=="note" and role not in {"other","note"} and not _REJECT.search(prev["text"])
                        and not _SAME.search(prev["text"]))
                    or (role=="note" and earlier in {"correction","reason","plan","approach","goal"} and
                        not _REJECT.search(public) and not _SAME.search(public))
                ):
                    group.pop()
                    i=prev["start"]
                    if role=="note" or earlier=="revision":
                        role=earlier
            q=text[i:j]
            item=dict(start=i,end=j,text=q,sentence=s,role=role,actor=who)
            if row.get("status")=="superseded":
                item["obsolete"]=True
            if more or (role=="observation" and _MARKER.search(public)):
                item["continuation"]=True
            if role=="correction" and (_COUNT.search(q) or _RESULT.search(q) and _REPLACE.search(q)):
                item["replacement"]=True
            if role=="correction":
                for old in reversed(group or pieces[-2:]):
                    if old["actor"]=="user" and old["role"]=="observation" and _OLD.search(old["text"]):
                        old["obsolete"]=True
                        break
            if group and i-a<=140:
                item["context"]=text[a:i].strip()
            group.append(item)
        if (pieces and group and group[0].get("continuation") and group[0]["role"]=="goal"
                and pieces[-1]["role"]=="note" and pieces[-1]["actor"]=="user"
                and re.search(r"也能|能够|也可以|should be able to",pieces[-1]["text"],re.I)):
            pieces[-1].update(role="goal",implicit=True)
        pieces.extend(group)
    return pieces
