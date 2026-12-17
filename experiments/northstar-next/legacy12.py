"""Northstar 0.2.3 | 2026-12-11 | Offline diagnostic for connection candidates.

Run at the Northstar repository root with its environment and python -B -X utf8.
No account, model call, previous notes, or project file writes are needed.
Authored synthetic scenarios and labels. This is a diagnostic, not a held-out
benchmark or a test of human learning. Never report a proposed link as correct
merely because both records exist. Do not reuse the cases as a final evaluation.

Protocol before running: load twelve prior claims, branch the same temporary
profile for each new source, compare at most two candidate links per case.
A = unmodified local candidate pipeline. B = existing lexical rank() reused
as an alternative candidate generator on prior text, stripping only the common
first-person lead-in from the query. No tuning, threshold, or reranking.
Report hit@2 for eight intended links, nuisance suggestions on four controls,
and all suggested IDs. Each intended link is a useful comparison to consider,
not proof of agreement or endorsement. Labels never go to either method.
"""
from pathlib import Path
import os
import re
import shutil
import sys
import tempfile


PRIOR = [
    ("A", "后端开发", "我认为支付请求超时后重试，要沿用同一幂等键，避免重复扣款。"),
    ("B", "实验方法", "我认为试验时只改一个变量，更容易判断结果变化的原因。"),
    ("C", "检索服务", "我认为召回率上升不代表生成答案正确，应该分开测量。"),
    ("D", "面试准备", "我决定限时演练时把自己的项目失败经历放在开头。"),
    ("E", "合作安排", "我决定小组讨论录像只发给在场成员，因为大家只同意内部回顾。"),
    ("F", "数据平台", "我认为迟到事件要同时保存事件发生时间和写入时间，才能还原当时已知的资料。"),
    ("G", "设计复盘", "我认为默认先给结论和少量依据，深入材料按需展开。"),
    ("H", "读书笔记", "我认为每学完一章应合上书复述，再查漏掉的推理。"),
    ("I", "检索服务", "我决定下周先接入日语文档。"),
    ("J", "系统运维", "我认为备份任务成功后仍需在另一台机器上实际恢复数据，才能宣布可用。"),
    ("K", "语言学习", "我认为练习音标前先拿到母语者的自然读音录音。"),
    ("L", "活动安排", "我决定周末工作坊前一天确认投影设备和房间容量。"),
]
NEW = [
    ("检索服务", "我决定新版上线先分开测量召回率和答案正确率。"),
    ("面试准备", "我决定限时演练时先给结论，项目失败经历挪到中间。"),
    ("支付排障", "我认为支付请求超时不一定失败，重试时要复用最初的操作标识。"),
    ("季度报表", "我认为一季度报表应按写入时间排除迟到事件，避免用四月才收到的数据。"),
    ("资料管理", "我认为小组讨论录像不适合发给缺席的新成员。"),
    ("厨房笔记", "我决定这次面包只把盐量减半，烤箱温度和其他材料都不动，好知道味道为什么变了。"),
    ("手机导航", "我认为路线页面先放下一步转向，完整行程点开再看。"),
    ("口语训练", "我决定关掉字幕把这段对话讲一遍，对照原稿看看哪段没讲出来。"),
    ("后端开发", "我决定把工程组的例会改到周三中午。"),
    ("检索服务", "我决定把检索服务的图标改成深蓝色。"),
    ("阳台种植", "我决定今年在阳台上种紫苏。"),
    ("乐器保养", "我决定每次演出前一天更换吉他琴弦。"),
]
# Same subject x2, different subjects with overlapping terms x3,
# analogy with little shared vocabulary x3, no intended connection x4.
EXPECTED = "CDAFEBGH----"


def execute(tmp):
    src = Path.cwd() / "src"
    if not (src / "northstar_agent_memory" / "product.py").is_file():
        raise SystemExit("Run from a Northstar checkout.")
    os.environ.update(NORTHSTAR_HOME=str(tmp / "empty"), NORTHSTAR_TEST_MODE="1",
                      NORTHSTAR_NO_KEYCHAIN="1")
    sys.path.insert(0, str(src))
    from northstar_agent_memory import policy, product
    from northstar_agent_memory.core.history import SQLiteHistoryStore
    from northstar_agent_memory.retrieval import rank
    from northstar_agent_memory.transcript import Message, Source
    work = tmp / "fictional-work"
    work.mkdir()
    original = tmp / "initial"
    project = policy.register(original, work)
    assert policy.preference(original, project, "model", "local") == "local"

    def ingest(root, rows, first=0):
        with SQLiteHistoryStore(root) as store:
            for i, (sid, title, body) in enumerate(rows, first):
                when = f"2026-11-{i+1:02}T10:00:00+00:00"
                msg = Message(sid + "-u", sid, 0, "user", body, when, origin="typed")
                store.add_source_from_transcript(Source(sid, app="codex", title=title,
                    started_at=when, messages=[msg]), scope=project)
        assert not product.after_capture(root, project).get("pending")

    ingest(original, PRIOR)
    predictions = []
    for i, (title, body) in enumerate(NEW):
        root = tmp / f"case-{i+1}"
        shutil.copytree(original, root)
        ingest(root, [("new", title, body)], len(PRIOR))
        overview = product.tool_call(root, project, "overview", {})
        items = [r for t in overview["topics"] for k in ("ideas", "contextual", "questions", "passages")
                 for r in t[k]]
        origin = {r["id"]: r["source_id"] for r in items}
        assert len(origin) == 13 and len(set(origin.values())) == 13
        candidates = product.tool_call(root, project, "candidates", {})["relations"]
        same = set()
        for c in candidates:
            pair = {origin[c["left_id"]], origin[c["right_id"]]}
            if "new" in pair:
                same.update(pair - {"new"})
        texts = [dict(text=x["text"], occurred_at=x["occurred_at"], sid=x["source_id"])
                 for x in items if x["source_id"] != "new"]
        snippet = re.sub("^我(?:认为|决定)", "", body)
        hits = rank(snippet, texts)
        lexical = [h["sid"] for h in hits[:2]]
        assert len(same) <= 2
        predictions.append((sorted(same), lexical))
    return predictions


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="ns-candidates-") as folder:
        predictions = execute(Path(folder))
    assert len(predictions) == len(EXPECTED)
    print("case  target   local  lexical")
    for i, (gold, (a, b)) in enumerate(zip(EXPECTED, predictions), 1):
        print(f"{i:02}    {gold}        {''.join(a) or '-':5}  {''.join(b) or '-'}")
    for j, name in enumerate(("local", "lexical")):
        got = [p[j] for p in predictions]
        hits = sum(g in p for g, p in zip(EXPECTED[:8], got[:8]))
        controls = sum(bool(p) for p in got[8:])
        print(f"{name}: hit@2 {hits}/8, nonempty controls {controls}/4, candidates {sum(map(len,got))}")
