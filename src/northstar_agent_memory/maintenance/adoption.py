"""Bind an explicit choice to one whole suggestion, keeping source offsets."""
import re
import unicodedata


_ACCEPT=re.compile(
    r"(?:(?:好(?:的)?|行|可以|ok)[,。!\s]*)?(?:我(?:决定)?|那|就|那就)?(?:只|仅)?(?:按|照|采纳|接受)"
    r"你(?:刚才|刚刚|前面)?(?:说|提出|推荐|建议|提)?的(?:建议|方案|做法)?(?:来|办|做)?"
    r"[,、:。.…\s]*(?P<zh>.+?)|"
    r"(?:ok[, ]+)?(?:let's go with|i (?:only )?(?:accept|adopt|agree with)) (?:only )?your (?:proposal|suggestion|recommendation)"
    r"[,.: -]+(?P<en>.+?)",re.I)
_UNSURE=re.compile(
    r"[?？「」“”『』\x22\x60<>]|(?:如果|假如|除非|是否|可能|也许|暂不|不|别|没有|不要|待定|前提|试试|考虑|或者|还是|但|否则|引用|据说|转述|举例)|"
    r"(?:他|她|别人|对方|其他人|同事|客户|朋友|用户|编辑)(?:们)?(?:曾|刚才)?(?:说|提议|建议|推荐|希望|要求)|"
    r"\b(?:if|unless|provided|assuming|until|maybe|might|consider|not|never|don't|but|or|instead|reject|said|says|quoted|example|suggested)\b",re.I)
_CHOICE=re.compile(
    r"(?:我(?:觉得)?(?:建议|推荐)|建议|推荐|可以)?(?P<subject>[\u3400-\u9fff\w ]{0,54}?)"
    r"(?:可以|建议|推荐)?(?:选用|使用|采用|用|选|换成|改用)(?P<value>[\u3400-\u9fff\w ]{2,60})|"
    r"(?:(?:i |we )?(?:suggest|recommend|propose) )?(?:use|using|choose|choosing) (?P<object>[\w '’-]{2,94})",re.I)
_ORDER=("first","second","third","fourth","fifth","sixth","seventh","eighth","ninth")
_ORDINAL=re.compile(
    r"我(?:决定|明确|就)?(?:只|仅)?(?:采纳|接受|选)(?:你(?:刚才|提出|建议)?的)?第([一二三四五六七八九1-9])(?:条|项|个)(?:建议|方案)?|"
    r"(?:i (?:only )?(?:adopt|accept|choose)|i(?:'ll| will) go with|let's go with) (?:only )?"
    r"(?:the|your) ("+"|".join(_ORDER)+r") (?:proposal|suggestion|recommendation|option)(?: only)?")
_REMAINDER=re.compile(
    r"[,;。.!]\s*(?:(?:其余|其他|剩下)(?:的|建议|部分|方案)*(?:先|暂时|都)?(?:不采纳|不采用|不接受|不考虑|搁置|保留意见)|"
    r"(?:i (?:reject|decline)|not) the rest)[。.!]*$")
_NUMBER=re.compile(r"^[ \t]*(?:[（(]([1-9])[）)]|([1-9])[.)、．）])[ \t]*",re.M)


def _choice(text):
    words=unicodedata.normalize("NFKC",text).strip(" ，,.。!！\n\t").casefold()
    if _UNSURE.search(words) or not (m:=_CHOICE.fullmatch(words)):
        return None
    if m["object"]:
        return "en",m["object"]
    return "zh",m["subject"].replace("的","").strip(),m["value"].strip()


def restated(reply):
    """An ordinal requires a complete numbered answer checked later."""
    if len(reply)>240:
        return None
    words=unicodedata.normalize("NFKC",reply).replace("’","'").casefold()
    words=_REMAINDER.sub("",words).strip()
    if _UNSURE.search(words):
        return None
    if index:=_ORDINAL.fullmatch(words.rstrip("。.! ")):
        if index[2]:
            return "position",_ORDER.index(index[2])
        return "position","一二三四五六七八九".find(index[1]) if not index[1].isdecimal() else int(index[1])-1
    if matched:=_ACCEPT.fullmatch(words):
        return _choice(matched["zh"] or matched["en"])
    return None


def _numbered(answer):
    """Recognize only a consecutive list of single, positive suggestions."""
    parts=[]
    for line in re.finditer(r"[^\r\n]+",answer):
        if not line[0].strip():
            continue
        number=_NUMBER.match(line[0])
        if not number or int(number[1] or number[2])!=len(parts)+1:
            return []
        words=line[0][number.end():].rstrip()
        if not (selected:=_choice(words)):
            return []
        start=line.start()+number.end()
        parts.append((selected,(start,start+len(words))))
    return parts if len(parts)>1 else []


def multiple_suggestions(answer):
    """A singular acknowledgement cannot approve several distinct choices."""
    if len(_NUMBER.findall(answer))>1:
        return True
    return sum(bool(_choice(part)) for part in re.split(r"[。；;.!！\n]",answer))>1


def selected_span(answer,choice):
    """Never adopt an unrelated clause, an ambiguous match or a condition."""
    if not choice or _UNSURE.search(answer):
        return None
    numbered=_numbered(answer)
    if choice[0]=="position":
        return numbered[choice[1]][1] if 0<=choice[1]<len(numbered) else None
    if numbered:
        matches=[span for value,span in numbered if value==choice]
        return matches[0] if len(matches)==1 else None
    if _NUMBER.search(answer):
        return None
    candidates=[]
    for part in re.finditer(r"[^。；;.!！\n]+[。；;.!！]?",answer):
        if _choice(part[0].rstrip("；;"))==choice:
            candidates.append((part.start()+len(part[0])-len(part[0].lstrip()),part.end()))
    return candidates[0] if len(candidates)==1 else None
