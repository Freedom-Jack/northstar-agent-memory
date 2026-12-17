"""One Windows synthetic journey. Run from the checkout to test. No live option."""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
from contextlib import nullcontext
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = Path.cwd().resolve()
sys.path[:0] = [str(HERE), str(ROOT/"experiments"/"northstar-stage2")]
import host
import wire
from northstar_agent_memory import policy, product, sessions
from northstar_agent_memory.connectors import hooks
from northstar_agent_memory.connectors.install import binding
from northstar_agent_memory.core import vault
from northstar_agent_memory.core.history import SQLiteHistoryStore
from northstar_agent_memory.transcript import Message, Source


MEMORIES = [
    "上次乐团选曲，我让大家先单独写下选择，再一起讨论，因为这样能避免互相影响。",
    "嗯，社区盲品时我先收每个人的评分卡，再让大家聊天，为了避免互相影响。\n你觉得呢？",
    "文件夹的索引标签都换了颜色，现在按月份归档了。"]
PLAIN = "校报封面要投票，我怕大家互相影响。老师要不要先告诉全班自己喜欢哪张？"
PROMPTS = [PLAIN, PLAIN+"我以前遇到类似的事是怎么做的？"]
NEGATIVE = "准备把校报投票结果按月份归档，需要买多大容量的文件夹？"
GOAL = "我下个月要面数据分析师，想把整场面试都练一遍，帮我留意哪些部分还没练过。"
LAST = "SQL 分组后筛出订单超过十笔的城市，这里该用 WHERE 还是 HAVING？"
ANSWER = "用 HAVING COUNT(*) > 10。WHERE 会在聚合前过滤明细行。"
READER = host.READER
LONG = "discussion"
START = datetime(2026, 9, 1, 12, tzinfo=timezone.utc)


def transcript():
    yield GOAL
    yield "从最近在做的业务练习说起吧。"
    for i in range(130):
        yield f"导入练习数据时，第 {i+1} 张表的城市字段左右有空格，要统一清理吗？"
        yield ("先按字典检查字段的业务含义。确认两侧空白不携带信息后，再建立清理后的字段，原字段留作复核。"
               "关联前看看键值的数量有没有异常变化，也要把未匹配的记录列出来单独检查。")
    for n in (2, 3, 5):
        yield f"换成每组至少 {n} 笔订单呢？"
        yield f"可以在分组后用 HAVING COUNT(*) >= {n}。"
    yield LAST
    yield ANSWER


def stamp(days, index=0):
    return (START+timedelta(days=days, minutes=index)).isoformat()


def put(root, p, words, start=0):
    with SQLiteHistoryStore(root) as db:
        if not start and words:
            db.add_source(Source(LONG,app="codex",project=p,started_at=stamp(20)),scope=p)
        for n,text in enumerate(words,start):
            actor,origin = ("assistant","assistant_output") if n%2 else ("user","typed")
            db.append_message(Message(f"talk-{n}",LONG,n,actor,text,stamp(20,n),origin=origin))
    queue = []
    for _ in range(20):
        item = product.after_capture(root,p)
        queue.append([item["processed"], item["pending"]])
        assert not item["calls"] and not item["errors"]
        if item["pending"]==0:
            return queue
    raise AssertionError("unprocessed queue")


def messages(root):
    with SQLiteHistoryStore(root) as db:
        return [tuple(r) for r in db.conn.execute("SELECT source_id,speaker,text FROM message ORDER BY seq")]


def feed_events(root, project, work):
    """Driver-level callback control, no actual host event."""
    spec = binding(root,project,work,"codex",READER)
    args = spec["hooks"]["Stop"][0]["hooks"][0]["command"].split("--binding ")[1]
    outputs = []
    for event, key, value in [("UserPromptSubmit","prompt","测试临时活动海报。"),("Stop","last_assistant_message","先选字号。")]:
        payload = dict(hook_event_name=event,cwd=str(work),session_id="direct",turn_id="one")
        payload[key] = value
        r = subprocess.run([sys.executable,"-I","-m","northstar_agent_memory.connectors","hook","--binding",args],
                           input=json.dumps(payload),cwd=work,capture_output=True,encoding="utf8",timeout=15,check=True)
        outputs.append(sorted(json.loads(r.stdout)))
    return outputs


def turns(exe, root, project, work, out, infer):
    out["cli"] = subprocess.check_output([exe,"--version"],cwd=work,encoding="utf8").strip()
    out["paired"] = []
    out["synthetic_memories"] = []
    for n,text in enumerate(MEMORIES):
        with patch.object(hooks,"utc_now",return_value=stamp(n*4)):
            item = wire.turn(exe,root,project,work,READER,text,"explicit")
        item["time"] = stamp(n*4)
        out["synthetic_memories"].append(item)
    out["captured"] = messages(root)
    assert [row[2] for row in out["captured"] if row[1]=="user"]==MEMORIES
    expected = {r["source_id"] for r in out["synthetic_memories"][:2]}
    for text in PROMPTS:
        pair = {}
        out["paired"].append(pair)
        for mode in ("off","explicit"):
            before = len(messages(root))
            with patch.object(hooks,"utc_now",return_value=stamp(17)):
                row = wire.turn(exe,root,project,work,READER,text,mode,infer)
            pair[mode] = row
            row["time"] = stamp(17)
            row["captures"] = messages(root)[before:]
            assert all(r["received_prompt"]==text for r in row["scripted_responses"])
            if mode=="off":
                assert not row["captures"] and not row["scripted_responses"][0]["available"]
            else:
                assert [v[1:] for v in row["captures"]]==[("user",text),("assistant",row["answer"])]
                links = [result for r in row["scripted_responses"] for result in r.get("returned",[])]
                opened = [r["opened"] for r in row["scripted_responses"] if "opened" in r]
                row["matched_both"] = {v["source_id"] for v in links}==expected
                row["opened_both"] = row["matched_both"] and len(opened)==2
                row["both_verbatim"] = row["opened_both"] and all(v in row["answer"] for v in opened)
                row["displayed_comparison"] = any(r.get("comparison") for r in row["scripted_responses"])
    before = len(messages(root))
    out["native"] = wire.turn(exe,root,project,work,READER,PLAIN,"native")
    out["native"]["captures"] = messages(root)[before:]
    before = len(messages(root))
    out["direct_control"] = dict(outputs=feed_events(root,project,work),captures=messages(root)[before:])
    assert [r[1] for r in out["direct_control"]["captures"]]==["user","assistant"]


def knowledge(post, report):
    for key, query in (("plain",PLAIN),("asked",PROMPTS[1]),("negative",NEGATIVE)):
        data = post("compare",query=query)
        rows = data.get("items") or data.get("hints") or []
        entry = dict(query=query,status=data["status"],detail=data.get("comparison"),rows=[])
        report[key] = entry
        for row in rows:
            a = {k:row[k] for k in ("id","source_id","message_id","speaker","attribution","version",
                                    "text","start","end","occurred_at","stance") if k in row}
            msg, = post("source",source_id=a["source_id"],message_id=a["message_id"])["messages"]
            a["matches_original"] = (msg["text"][a["start"]:a["end"]]==a["text"] and
                                     msg["speaker"]==a["speaker"]=="user")
            entry["rows"].append(a)
            assert a["matches_original"]
        if key=="plain" and rows:
            a = rows[0]
            found = post("compare",item_id=a["id"],expected_version=a["version"])
            report["reverse"] = dict(status=found["status"],eligible=[
                v["text"] for v in found.get("items") or found.get("hints") or []])
    report["persisted_links"] = len(post("relations")["relations"])


def simple(data):
    state = data["state"]
    return dict(status=state["status"],goal=(state.get("goal") or {}).get("text"),
                current_stage=state.get("current_stage"),evidence_count=len(state.get("evidence",[])),
                coverage={k:v["stage"] for k,v in state.get("coverage",{}).items()},
                suggestion={k:v for k,v in (data.get("suggestion") or {}).items() if k in ("action","target","reason")},
                practice_available=data.get("practice_available"))


def inspect_long(root, project):
    words = list(transcript())
    queue = put(root,project,words)
    _, rows = sessions._messages(root,project,READER,LONG)
    expected = [("assistant" if n%2 else "user",text) for n,text in enumerate(words)]
    assert [(r["speaker"],r["text"]) for r in rows]==expected
    size = len(json.dumps([[n,r[0][0],r[1]] for n,r in enumerate(expected,1)],
                          ensure_ascii=False,separators=(",",":")))
    assert size>16000 and len(rows)>256
    return dict(rows=len(rows),characters=size,queue=queue,exact=True,opening=words[0],
                final_exchanges=words[-8:],sha256=hashlib.sha256(json.dumps(words).encode()).hexdigest())


def control(root,p,post,out,baseline):
    def offer(practice=False):
        data = post("direction",source_id=LONG,practice=practice)
        assert "exercise" not in (data["suggestion"] or {})
        return data

    def answer(data,reply,reader=READER):
        return sessions.respond(root,p,reader,LONG,data["suggestion"]["id"],reply)
    out["review"] = simple(offer())
    if not baseline:
        out["practice"] = simple(offer(True))
    if not out["review"]["suggestion"]:
        return
    first = offer()
    out["rejected"] = answer(first,"先不要")
    out["rejected_retry"] = answer(first,"好")
    second = offer()
    out["wrong_reader"] = answer(second,"好","another")
    out["accepted"] = answer(second,"好")
    out["accepted_retry"] = answer(second,"好")
    expired = offer()
    with policy.settings(root) as db:
        db.execute("UPDATE direction_offer SET created=0")
    out["expired"] = answer(expired,"好")
    denied = offer()
    policy.select_sources(root,p,[],reader=READER)
    policy.select_sources(root,p,None,reader=READER)
    out["revoked"] = answer(denied,"好")
    old = offer()
    put(root,p,["我不准备这场面试了，改成只整理工作台。","明白。"],len(list(transcript())))
    out["changed"] = answer(old,"好")
    out["review_changed"] = simple(offer())
    out["stopped"] = all(not out[key]["exercise"] for key in ("rejected","rejected_retry","wrong_reader",
                           "accepted_retry","expired","revoked","changed"))
    out["deliveries"] = int(bool(out["accepted"]["exercise"]))


def run(args,out):
    exe = shutil.which("codex.exe")
    if not exe:
        raise FileNotFoundError("Codex CLI required")
    with tempfile.TemporaryDirectory(prefix="ns-journey-") as f:
        folder = Path(f)
        root, work = folder/"data", folder/"synthetic"
        work.mkdir()
        for k in list(os.environ):
            if k.startswith(("NORTHSTAR_","OPENAI_","ANTHROPIC_","CODEX_")):
                del os.environ[k]
        os.environ.update(NORTHSTAR_HOME=f,NORTHSTAR_COMPARE="1",NORTHSTAR_DIRECTION="1",
                          NORTHSTAR_DISCOVERY="1",NORTHSTAR_TRAJECTORY="1")
        vault.enroll(root)
        p = policy.register(root,work)
        out["cipher"] = vault.verify(root)
        assert policy.preference(root,p,"model","local")=="local" and not messages(root)
        t = time.perf_counter()
        if args.qwen:
            import importlib.util
            spec = importlib.util.spec_from_file_location("local_model",HERE.parent/"local_model.py")
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            def record(entry):
                out.setdefault("generations",[]).append(entry)
                print("recorded",len(out["generations"]),entry["seconds"],entry.get("stop"),flush=True)
            model = module.run(args.qwen,record,4)
        else:
            model = nullcontext(None)
        with model as infer, wire.isolate(folder):
            turns(exe,root,p,work,out,infer)
        print("host finished, local backends closed",flush=True)
        out["wire_seconds"] = round(time.perf_counter()-t,3)
        with host.reader(root,p) as (post,url):
            knowledge(post,out.setdefault("reader",{}))
        out["conversation"] = inspect_long(root,p)
        with host.reader(root,p) as (post,url):
            if args.screens:
                from browser import check
                check(url,args.screens,out.setdefault("browser",{}),PLAIN,GOAL)
            control(root,p,post,out.setdefault("controls",{}),args.baseline)
        out["final_queue"] = put(root,p,[])
        out["notices"] = sum(int(row["explicit"]["notice"]) for row in out["paired"])
    out["cleaned"] = not folder.exists()


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--screens",type=Path)
    parser.add_argument("--qwen",type=Path)
    parser.add_argument("--baseline",action="store_true")
    args = parser.parse_args()
    if not __debug__ or sys.platform!="win32" or args.out.exists() or (args.screens and args.screens.exists()):
        parser.error("Windows, assertions, unused paths required")
    started = time.perf_counter()
    out = dict(candidate=host.identity(),synthetic=True,live_calls=0,
               scripting="local deterministic tool choice, Qwen answers" if args.qwen else "local deterministic Responses policy",
               legacy=args.baseline)
    assert out["candidate"]["checkout"]
    if args.baseline:
        assert out["candidate"]["runtime_sha256_lf"]=="364bf4c80f5c2a69c50e33144d2493f58847f247bceacbc866cc7b43874cdc7c"
    try:
        run(args,out)
    except Exception as exc:
        out["failure"] = dict(error=type(exc).__name__,frames=[
            [Path(frame.filename).name,frame.lineno] for frame in traceback.extract_tb(exc.__traceback__)])
        raise
    finally:
        out.update(end=host.identity(),elapsed=round(time.perf_counter()-started,3))
        with args.out.open("x",encoding="utf8",newline="\n") as stream:
            json.dump(out,stream,ensure_ascii=False,indent=2)
            stream.write("\n")
        print(json.dumps({k:out[k] for k in ("candidate","end","elapsed","failure","controls") if k in out},
                         ensure_ascii=False))
