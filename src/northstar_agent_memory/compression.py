"""Select complete, source-addressable utterances without storing a second transcript."""

from __future__ import annotations

from collections import deque
import hashlib
import json
import re


MAX_ROWS = 256
MAX_CHARS = 16_000


_SCORE = re.compile(r"(?<!总)(得分|准确率|通过率|正确率|错误率|失败率|延迟|耗时)"
                    r"(?:为|是|有|降到|升到|达到|降至|升至|[:： ]){0,2}"
                    r"(\d+(?:\.\d+)?|[零一二三四五六七八九十百]{1,5})(毫秒|秒|分|[%％])")


def metric(text):
    """Only compare single, unambiguous observations of the same metric and unit."""
    matches = _SCORE.findall(text)
    if len(matches)!=1 or re.search(r"满分|总分|上限|下限|目标|至少|至多|大约|多于|低于|不到",text):
        return None
    name,value,unit = matches[0]
    if not value.isascii():
        numerals = "零一二三四五六七八九"
        if value=="一百":
            value="100"
        elif re.fullmatch("[一二三四五六七八九]?十[一二三四五六七八九]?",value):
            left,right = value.split("十")
            value = str(10*numerals.index(left or "一")+numerals.index(right or "零"))
        elif len(value)==1 and value in numerals:
            value=str(numerals.index(value))
        else:
            return None
    quality = float(value)
    if name in {"错误率","失败率","延迟","耗时"}:
        quality = -quality
    return (name,unit.replace("％","%")),quality


def digest(row: dict) -> bytes:
    """Bind incremental hints to the entire source revision, including its role and coordinates."""
    return hashlib.sha256(json.dumps(row, ensure_ascii=False, sort_keys=True).encode()).digest()


class Selection:
    """Ephemeral row coordinates. Never load or deliver a row on the basis of this object alone."""

    def __init__(self):
        self.signatures = []
        self.sizes = []
        self.pins = set()
        self.best = {}
        self.latest = {}
        self.peaks = {}
        self.recent = deque(maxlen=5)
        self.previous = None

    def remember(self, row: dict, *, pin: bool, topic: str | None, stage: int, reset: bool):
        n = len(self.sizes)
        self.signatures.append(digest(row))
        body = [n+1, row["speaker"][0], row["text"]]
        self.sizes.append(1 + len(json.dumps(body,ensure_ascii=False,separators=(",",":"))))
        if reset:
            self.best.clear()
            self.latest.clear()
            self.peaks.clear()
            self.recent.clear()
        if pin:
            self.pins.add(n)
        if row["speaker"] == "user":
            self.previous = (n, topic, stage)
            self.recent.append(n)
            if topic:
                self._observe(topic, stage, n, row)
        else:
            if self.previous and self.previous[1] and self.previous[2] >= 2 and stage >= 3:
                self._observe(self.previous[1], stage, self.previous[0], row)
            self.previous = None

    def _observe(self, topic, stage, index, row):
        # Keep the first highest-quality observation and the last attempt independently.
        if topic not in self.best or stage > self.best[topic][0]:
            self.best[topic] = stage, index
        if stage >= 2 or topic not in self.latest:
            self.latest[topic] = index
        if stage==3 and (value:=metric(row["text"])):
            key=(topic,row["speaker"],value[0])
            if key not in self.peaks or value[1]>self.peaks[key][0]:
                self.peaks[key]=value[1],index

    def pick(self, current):
        must = self.pins.union(self.latest.values(), (i for _,i in self.best.values()),
                               (i for _,i in self.peaks.values()))
        if current:
            must.add(len(current)-1)
        groups = []
        for i, row in enumerate(current):
            if (i and row["speaker"]=="assistant" and current[i-1]["speaker"]=="user"
                    and row.get("turn_id") and row["turn_id"]==current[i-1].get("turn_id")):
                groups[-1].append(i)
            else:
                groups.append([i])
        # One complete, ordered tail, even when an omitted message is too large. Do
        # not splice in yet older optional turns and create fictitious adjacency.
        selected = set()
        cost = 1
        reason = ""
        for mandatory in (True, False):
            for group in reversed(groups):
                if any(i in must for i in group) != mandatory:
                    continue
                size = sum(self.sizes[i] for i in group)
                if cost+size>MAX_CHARS or len(selected)+len(group)>MAX_ROWS:
                    if mandatory:
                        reason = "required_evidence_exceeds_limit"
                    break
                selected.update(group)
                cost += size
            if reason:
                selected.clear()
                cost = 2
                break
        positions = sorted(selected)
        # Do not infer consecutive repetitions across a gap in the recent tail.
        diagnostics = dict(input_rows=len(current),input_chars=1+sum(self.sizes),
                           kept_rows=len(positions),kept_chars=cost,reason=reason,
                           tail_gap=any(i not in selected for i in self.recent),
                           omitted_feedback=sum(row["speaker"]=="assistant" and i not in selected
                                                for i,row in enumerate(current)),
                           mode="evidence" if len(selected)<len(current) else "full",
                           positions=[i+1 for i in positions])
        return [current[i] for i in positions], diagnostics
