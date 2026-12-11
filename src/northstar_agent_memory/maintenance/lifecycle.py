"""Recognize first-person goal/plan changes and resolve their named targets conservatively."""

import re

from northstar_agent_memory.retrieval import tokens

_VERB = r"(?:retir(?:e|ed|ing)|end(?:ed|ing)?|abandon(?:ed|ing)?|discontinu(?:e|ed|ing)|cancel(?:led|ing|ling)?|paus(?:e|ed|ing)|suspend(?:ed|ing)?|resum(?:e|ed|ing)|reactivat(?:e|ed|ing))"
_EN = re.compile(rf"(?:^|[,;]\s*(?:(?:so|and|therefore|now)\s+)?|\bso\s+)(?:I|we)\s+(?:(?:am|are|have|hereby)\s+)?(?P<body>{_VERB}\s+[^.!?\n]{{1,220}})",re.I)
_TARGET = re.compile(rf"\b({_VERB})\s+(?:(?:the|my|our|this|that)\s+)?([^,.;!?]{{0,90}}?)\b(goal|objective|aim|plan|schedule)\b",re.I)
_ZH = re.compile(r"(?:^|[，,；;。])(?:因此|所以|现在)?(?:我|我们)(?:决定|已决定|已经|正式|现在)?(取消|结束|终止|放弃|停止推行|暂停|搁置|恢复|重启)(?:了)?(?:我的|我们的|这个|这一)?([^，。；;！？!?]{0,50}?)(目标|计划|日程)")
_GENERIC = {"the","my","our","this","that","goal","plan","schedule","objective","for","and","a","an"}


def changes(text):
    if re.search(r"^(?:if|suppose|assuming)\b|^(?:如果|假设)|[\"“「>]|\b(?:might|could|may)\b",text.strip(),re.I):
        return []
    targets = []
    for assertion in _EN.finditer(text):
        for match in _TARGET.finditer(assertion["body"]):
            verb = match[1].lower()
            state = "paused" if verb.startswith(("paus","suspend")) else "active" if verb.startswith(("resum","reactivat")) else "retired"
            targets.append(("goal" if match[3].lower() in {"goal","objective","aim"} else "plan",match[2].strip(),state))
    for match in _ZH.finditer(text):
        state = "paused" if match[1] in {"暂停","搁置"} else "active" if match[1] in {"恢复","重启"} else "retired"
        targets.append(("goal" if match[3]=="目标" else "plan",match[2].strip(),state))
    return targets


def _anchored_tokens(text):
    def stem(term):
        if len(term)>6 and term.endswith("ing"):
            return term[:-3]
        return term
    return {stem(w) for w in tokens(text) - _GENERIC}


def resolve(anchor,peers):
    if not anchor:
        return peers[0] if len(peers)==1 else None
    terms = _anchored_tokens(anchor)
    if not terms:
        return None
    matches = [(len(terms & _anchored_tokens(row["words"] if row["attribution"]=="user_corrected" else row["source_words"])),row) for row in peers]
    best = max((n for n,_ in matches),default=0)
    winners = [r for n,r in matches if n==best]
    if best and best*2>=len(terms) and len(winners)==1:
        return winners[0]
    return None
