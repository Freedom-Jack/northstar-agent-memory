"""Bind a direct restatement to one whole suggestion, keeping source offsets."""
import re
import unicodedata


_ACCEPT=re.compile(
    r"(?:(?:好(?:的)?|行|可以|ok)[,。!\s]*)?(?:我决定|那|就|那就)?(?:按|照|采纳)"
    r"你(?:刚才|刚刚|前面)?(?:说|提出|推荐|建议|提)?的(?:建议|方案|做法)?(?:来|办|做)?"
    r"[,、:。.…\s]*(?P<zh>.+?)|"
    r"(?:ok[, ]+)?(?:let's go with|i (?:accept|adopt|agree with)) your (?:proposal|suggestion|recommendation)"
    r"[,.: -]+(?P<en>.+?)",re.I)
_UNSURE=re.compile(
    r"[?？「」“”『』\x22\x60<>]|(?:如果|假如|除非|是否|可能|也许|暂不|不|别|没有|不要|待定|前提|试试|考虑|或者|还是|但|否则|引用|据说|转述|举例)|"
    r"(?:他|她|别人|对方|其他人|同事|客户|朋友|用户|编辑)(?:们)?(?:曾|刚才)?(?:说|提议|建议|推荐|希望|要求)|"
    r"\b(?:if|unless|provided|assuming|until|maybe|might|consider|not|never|don't|but|or|instead|reject|said|says|quoted|example|suggested)\b",re.I)
_CHOICE=re.compile(
    r"(?:我(?:觉得)?(?:建议|推荐)|建议|推荐|可以)?(?P<subject>[\u3400-\u9fff\w ]{0,54}?)"
    r"(?:可以|建议|推荐)?(?:选用|使用|采用|用|选|换成|改用)(?P<value>[\u3400-\u9fff\w ]{2,60})|"
    r"(?:(?:i |we )?(?:suggest|recommend|propose) )?(?:use|using|choose|choosing) (?P<object>[\w '’-]{2,94})",re.I)


def _choice(text):
    words=unicodedata.normalize("NFKC",text).strip(" ，,.。!！\n\t").casefold()
    if _UNSURE.search(words) or not (m:=_CHOICE.fullmatch(words)):
        return None
    if m["object"]:
        return "en",m["object"]
    return "zh",m["subject"].replace("的","").strip(),m["value"].strip()


def restated(reply):
    """An agreement without a stated choice cannot select a subpart."""
    if len(reply)>240 or _UNSURE.search(reply):
        return None
    words=unicodedata.normalize("NFKC",reply).replace("’","'")
    if matched:=_ACCEPT.fullmatch(words):
        return _choice(matched["zh"] or matched["en"])
    return None


def selected_span(answer,choice):
    """Never adopt an unrelated clause, an ambiguous match or a condition."""
    if not choice or _UNSURE.search(answer):
        return None
    candidates=[]
    for part in re.finditer(r"[^。；;.!！\n]+[。；;.!！]?",answer):
        if _choice(part[0].rstrip("；;"))==choice:
            candidates.append((part.start()+len(part[0])-len(part[0].lstrip()),part.end()))
    return candidates[0] if len(candidates)==1 else None
