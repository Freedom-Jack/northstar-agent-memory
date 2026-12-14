"""Recover a work's name from authorized dialogue, independent of topic titles.

This is an ephemeral index. An assistant's naming question can locate a user's
reply. Neither an assistant's own proposal nor a source title gives that reply.
"""
from __future__ import annotations

from collections import defaultdict
import re


_ASK=re.compile(
    r"取(?:个|什么|哪.{0,2})?名|起(?:个|什么|哪.{0,2})?名|(?:要|打算|想|该|准备)?叫(?:啥|什么)|"
    r"(?:名字|名称|标题).{0,10}(?:什么|怎么|想好|定了|取好)|怎么(?:称呼|叫|命名)|如何(?:称呼|命名)|"
    r"\b(?:what|how).{0,45}\b(?:name|called|title|call|label)\b",re.I)
_OTHER=re.compile(
    r"哪位|姓名|你叫什么|他叫什么|她叫什么|谁的名字|姓什么|作者叫|另一件事|换个话题|"
    r"\b(?:your name|his name|her name|someone else|another project|author's name)\b",re.I)
_SELF=re.compile(
    r"^(?:我(?:们)?(?:想|决定|准备)?(?:给|把|为)?(?:这(?:一)?(?:项|份|个|套|件)(?:工作|计划|项目|任务|作品|方案)?|它)?"
    r"(?:取名为?|起名为?|定名为?|命名为|叫作|叫做)|(?:这(?:个|份|项|件)(?:工作|方案|计划|项目|任务)|它)(?:就)?叫|"
    r"(?:i|we)(?:'ll| will| have)? (?:call|called|named|name) (?:it|this (?:project|work|task)) )",re.I)
_PREFACE=re.compile(r"^(?:(?:那|暂时|先)?(?:就|先)?(?:叫|用|取名|起名)(?:它|作|做|为)?|"
                    r"名字(?:就)?(?:叫|是|用)?|(?:let's |we'll )?(?:call|name) it )",re.I)
_REJECT=re.compile(
    r"[，,：:。.!！？?；;、\n]|(?:不|别|没|暂|其实|再定|待定|或是|还是|也许|大概|可能|老师说|别人说|听说|据说|提议|建议|包括|希望|换个)|"
    r"^(?:行|好的?|可以|试试|以后|明天|今天|算了|嗯|明白|收到|同意|照旧|随便)$|"
    r"\b(?:not|maybe|instead|ask|perhaps|later|never|sure|ok|okay|yes|no|said|suggested|suggest|unknown|another)\b",re.I)


def _name(row,asked):
    if row["actor"]!="user" or row["role"] not in {"note","approach"}:
        return None
    text=row["text"].strip().rstrip("。.")
    declaration=_SELF.match(text)
    if not declaration and not asked:
        return None
    text=text[declaration.end():] if declaration else _PREFACE.sub("",text)
    name=text.removesuffix("吧").strip(" “《”》「」\"")
    if not 2<=len(name)<=56 or _REJECT.search(name):
        return None
    if re.search("[一-龥]",name) and len(name)>16:
        return None
    if len(name.split())>6 or not re.search(r"[一-龥a-zA-Z]",name):
        return None
    return name


def identities(cards,by_goal,exclude,decisions):
    """Keep goal, naming prompt and reply in a single ordered source."""
    threads=defaultdict(dict)
    for c in cards:
        threads[c["source_id"]].setdefault(c["message_id"],[]).append(c)
    labels={}
    for messages in threads.values():
        current=asked=None
        for group in messages.values():
            goals=[c for c in group if c["id"] in by_goal]
            if goals:
                current=goals[0] if len(goals)==1 else None
                asked=None
                continue
            if current is None:
                continue
            gid=current["id"]
            if any(c.get("historical") or c["id"] in exclude or decisions.get(
                    (current["item_id"],c["item_id"]))=="exclude" for c in group):
                current=asked=None
                continue
            if all(c["actor"]=="assistant" for c in group):
                prompt="".join(c["text"] for c in group)
                if asked or _OTHER.search(prompt) or not _ASK.search(prompt) or not re.search("[?？]",prompt):
                    current=asked=None
                else:
                    asked=True
                continue
            if len(group)==1 and (name:=_name(group[0],asked)):
                labels[gid]=(name,group[0]["id"])
            elif not asked and all(c.get("continuation") and c["role"]=="goal" for c in group):
                continue
            current=asked=None
    return labels


def contains(text,name):
    if name.isascii():
        return bool(re.search(r"(?<![a-z0-9])"+re.escape(name)+r"(?![a-z0-9])",text,re.I))
    return name.casefold() in text.casefold()
