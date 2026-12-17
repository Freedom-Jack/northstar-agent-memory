"""Check the reader's loopback endpoints, including a fresh server over the same store."""
from contextlib import contextmanager
from http.client import HTTPConnection
import json
from threading import Thread
from urllib.parse import urlsplit

import pytest

from northstar_agent_memory import policy, product
from northstar_agent_memory.core.history import SQLiteHistoryStore
from northstar_agent_memory.reader_ui import make_server
from northstar_agent_memory.transcript import Message, Source


@contextmanager
def reader(root, project, session="reader"):
    server, url = make_server(root, project, session)
    parsed = urlsplit(url)
    thread = Thread(target=server.serve_forever, kwargs={"poll_interval": .01}, daemon=True)
    thread.start()

    def call(name, *, code=200, **args):
        client = HTTPConnection(parsed.hostname, parsed.port, timeout=15)
        try:
            headers = {"Authorization": "Bearer " + parsed.fragment,
                       "Content-Type": "application/json", "Origin": "http://" + parsed.netloc}
            client.request("POST", "/api", json.dumps({"name": name, "args": args}), headers)
            response = client.getresponse()
            data = json.loads(response.read())
            assert response.status == code, data
            assert response.getheader("Cache-Control") == "no-store"
            return data
        finally:
            client.close()

    try:
        yield call
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def record(root, project, sid, topic, words, day):
    stamp = f"2025-01-{day:02}T11:00:00Z"
    messages = [Message(f"{sid}-{i}", sid, i, "user", line, occurred_at=stamp)
                for i, line in enumerate(words)]
    with SQLiteHistoryStore(root) as history:
        history.add_source_from_transcript(
            Source(sid, title=topic, started_at=stamp, messages=messages), scope=project)
    assert product.notify_capture(root, project)["pending"] == 0


def rows(view):
    for topic in view["topics"]:
        for section in ("ideas", "contextual", "questions", "changes", "passages"):
            yield from topic[section]


def original(call, ref):
    data = call("source", source_id=ref["source_id"], message_id=ref["message_id"])
    message, = data["messages"]
    assert message["speaker"] == "user" and message["id"] == ref["message_id"]
    return message["text"]


OLD = "我决定给修伞摊的伞挂手写纸签，因为便宜，丢了也好补。"


def test_10_exact_edition_includes_the_typed_acceptance_at_the_same_cutoff(isolated_home,tmp_path):
    root=isolated_home/"pair"
    project=policy.register(root,tmp_path)
    stamp="2026-02-04T09:00:00Z"
    selected="建议𠮷野展签用宋体。"
    answer="1、建议展板标题用黑体。\n2、"+selected
    reply="我只采纳第二条建议，其他先不采纳。"
    def put(sid,lines):
        messages=[Message(f"{sid}-{i}",sid,i,who,text,occurred_at=stamp,
                          origin="typed" if who=="user" else "assistant_output")
                  for i,(who,text) in enumerate(lines)]
        with SQLiteHistoryStore(root) as history:
            history.add_source_from_transcript(Source(sid,title="展签",app="codex",started_at=stamp,
                                                messages=messages),scope=project)
        assert product.notify_capture(root,project)["pending"]==0
    put("pair",[("assistant",answer),("user",reply)])
    long="我决定把展签标在"+"墙面"*240+"𠮷 😀 𝒜 的旁边。"
    put("symbols",[("user",long)])
    with reader(root,project) as call:
        view=call("overview")
        item,=[r for r in rows(view) if r.get("attribution")=="adopted_assistant"]
        assert item["text"]==selected and answer[item["start"]:item["end"]]==selected
        ref={key:item[key] for key in ("id","source_id","message_id","version")}
        ref["latest"]=ref["version"]
        data=call("edition_source",**ref)
        assert data["confirmation"]["text"]==reply and data["confirmation"]["speaker"]=="user"
        assert data["messages"][0]["text"]==answer
        assert "confirmation" not in call("edition_source",**dict(ref,message_id="pair-1"))
        assert "confirmation" not in call("edition_source",**ref,as_of="2026-01-01")
        assert original(call,dict(source_id="symbols",message_id="symbols-0"))==long
        policy.select_sources(root,project,["symbols"],reader="reader")
        assert "confirmation" not in call("edition_source",**ref)


def test_11_reader_opens_a_verified_change_with_both_original_voices(isolated_home,tmp_path):
    root=isolated_home/"past-choice"
    project=policy.register(root,tmp_path)
    proposal="我建议白榆义卖的号码牌用纸签。"
    reason="现场缺一张时可以手写补做。"
    other="我建议白榆义卖的窗帘用白色。"
    acceptance="好，就按你说的，白榆义卖号码牌用纸签。"
    changed="我撤回白榆义卖号码牌用纸签的决定。"
    current="我决定把白榆义卖的号码牌改为刻字木片。"
    def visit(sid,day,*lines):
        stamp=f"2026-03-{day:02}T09:00:00Z"
        messages=[Message(f"{sid}-{n}",sid,n,speaker,text,occurred_at=stamp,
                          origin="typed" if speaker=="user" else "assistant_output")
                  for n,(speaker,text) in enumerate(lines)]
        with SQLiteHistoryStore(root) as history:
            history.add_source_from_transcript(Source(sid,title="义卖",app="codex",started_at=stamp,
                                                       messages=messages),scope=project)
        assert product.notify_capture(root,project)["pending"]==0
    visit("spring",1,("user","我的目标是让白榆义卖的志愿者快速交班。"),
          ("assistant",proposal+reason+other),("user",acceptance))
    with reader(root,project) as call:
        old,=[r for r in rows(call("overview")) if r.get("action")=="adopt"]
        ref={k:old[k] for k in ("id","source_id","message_id","version")}
        assert "disposition" not in call("edition_source",**ref,latest=old["version"])
    visit("later",19,("user","白榆义卖遇雨，两张纸签上的字模糊了。"),("user",changed),("user",current))
    with reader(root,project) as call:
        recalled=call("recall",query="白榆义卖的号码牌当时为什么这样选，现场出了什么问题，现在用什么？",mode="pull")
        prior,=[r for r in recalled["items"] if r.get("id")==ref["id"]]
        assert prior["disposition"]["message_id"]=="later-1" and prior["validity"]=="historical"
        checked=call("recall",query="白榆义卖的号码牌当时为什么这样选，现场出了什么问题，现在用什么？",
                     mode="pull",check_editions=True)
        assert checked["items"]==recalled["items"] and "checked_editions" not in recalled
        verified=checked["checked_editions"]
        assert {r["text"] for r in verified}<={proposal,changed,current}
        assert any(r["id"]==ref["id"] and r["version"]==ref["version"]
                   and r["latest"]==ref["version"]+1 for r in verified)
        assert reason not in str(verified) and other not in str(verified)
        assert {r["choice_part"]:r["text"] for r in recalled["items"] if "choice_part" in r}=={
            "proposal":proposal,"context":reason,"confirmation":acceptance,"disposition":changed}
        assert call("edition_source",**ref,latest=old["version"])["status"]=="selection_changed"
        head=max((r for r in rows(call("overview")) if r["id"]==ref["id"]),key=lambda r:r["version"])
        assert head["status"]=="retracted"
        link=dict(ref,latest=head["version"])
        data=call("edition_source",**link)
        assert data["messages"][0]["text"]==proposal+reason+other
        assert data["confirmation"]["text"]==acceptance
        assert data["disposition"]["text"]==changed
        assert data["disposition"]["source_id"]=="later" and data["disposition"]["message_id"]=="later-1"
        assert data["disposition"]["status"]=="retracted" and data["disposition"]["speaker"]=="user"
        assert current not in str(data)
        from_head=call("edition_source",**dict(link,version=head["version"]))
        assert from_head["edition"]["version"]==head["version"]
        assert from_head["adoption"]["version"]==old["version"] and from_head["adoption"]["text"]==proposal
        assert from_head["confirmation"]==data["confirmation"] and from_head["disposition"]==data["disposition"]
        assert "disposition" not in call("edition_source",**link,as_of="2026-03-03")
        policy.select_sources(root,project,["spring"],reader="reader")
        hidden=call("edition_source",**link)
        assert "disposition" not in hidden and changed not in str(hidden) and "later-1" not in str(hidden)


def test_08_reading_cues_belong_to_the_exact_visible_edition():
    from northstar_agent_memory.decision_read import reading_cues
    row=dict(kind="decision",status="active",attribution="user_corrected",
             text="🪴 只在周末开门，因为人手有限。周一休息。")
    cues=reading_cues(row)
    assert [(x["kind"],row["text"][x["start"]:x["end"]]) for x in cues]==[
        ("condition","只在周末开门"),("reason","因为人手有限")]
    assert not reading_cues(dict(row,text="我们不是因为缺人而关门。"))
    assert not reading_cues(dict(row,attribution="not_adopted"))
    assert not reading_cues(dict(row,status="retracted"))
    assert not reading_cues(dict(row,truncated=True))


def test_08_overview_open_cost_and_revocation(isolated_home,tmp_path,monkeypatch):
    from collections import Counter
    from pathlib import Path
    from northstar_agent_memory.core import vault
    root=isolated_home/"reader"
    project=policy.register(root,tmp_path)
    record(root,project,"first","收件",[OLD],1)
    opens=Counter()
    connect=vault.connect
    def counted(path,**kwargs):
        opens[Path(path).name]+=1
        return connect(path,**kwargs)
    monkeypatch.setattr(vault,"connect",counted)
    with reader(root,project) as call:
        assert OLD in str(call("overview"))
        # On 07 this one-item request opened profile/notebook/history 14/5/3 times.
        assert opens["profile.db"]==2
        assert 1<=opens["notebook.db"]<=2
        assert opens["history.db"]==1
        original=product._overview
        def interrupted(*args,**kwargs):
            result=original(*args,**kwargs)
            # A separate writer must be visible before delivery.
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(max_workers=1) as pool:
                pool.submit(policy.set_control,root,project,"read",False).result(timeout=5)
            return result
        monkeypatch.setattr(product,"_overview",interrupted)
        response=call("overview")
        assert response["status"] in {"selection_changed","read_off"} and OLD not in str(response)


def test_09_home_returns_both_views_at_one_revision_or_neither(isolated_home,tmp_path,monkeypatch):
    from collections import Counter
    from pathlib import Path
    from northstar_agent_memory.core import vault
    monkeypatch.setenv("NORTHSTAR_WORKSPACE","1")
    root=isolated_home/"landing"
    project=policy.register(root,tmp_path)
    record(root,project,"first","试用",[OLD],1)
    opens=Counter()
    connect=vault.connect
    def counted(path,**kwargs):
        opens[Path(path).name]+=1
        return connect(path,**kwargs)
    monkeypatch.setattr(vault,"connect",counted)
    with reader(root,project) as call:
        overview=call("overview")
        assert "landing" not in overview
        home=call("workspace")
        separate=opens.copy()
        opens.clear()
        together=call("overview",landing=True)
        assert together.pop("landing")==home and together==overview
        assert opens["profile.db"]==2 and separate["profile.db"]==4
        assert sum(opens.values())<sum(separate.values())
        original=product._overview
        def after_first_view(*args,**kwargs):
            result=original(*args,**kwargs)
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(max_workers=1) as pool:
                pool.submit(policy.select_sources,root,project,[],reader="reader").result(timeout=5)
            return result
        monkeypatch.setattr(product,"_overview",after_first_view)
        response=call("overview",landing=True)
        assert response=={"items":[],"status":"selection_changed"}
        assert OLD not in str(response)


def test_09_original_verifies_the_same_edition_and_drops_an_interrupted_read(isolated_home,tmp_path,monkeypatch):
    root=isolated_home/"edition"
    project=policy.register(root,tmp_path)
    quote="我决定把展柜图案改为𠮷 😀 𝒜，因为容易辨认。"
    record(root,project,"print","展柜",[quote],1)
    with reader(root,project) as call:
        item,=rows(call("overview"))
        def reference(row):
            return {**{k:row[k] for k in ("id","source_id","message_id","version")},"latest":row["version"]}
        ref=reference(item)
        source=call("edition_source",**ref)
        assert source["edition"]["id"]==ref["id"] and source["messages"][0]["text"]==quote
        assert "topics" not in source
        assert "messages" not in call("edition_source",**dict(ref,message_id="other"))
        call("correct",item_id=item["id"],expected_version=item["version"],action="replace",text="我决定改用圆点。")
        assert call("edition_source",**ref)=={"status":"selection_changed","items":[]}
        fresh=max(rows(call("overview")),key=lambda r:r["version"])
        assert call("edition_source",**reference(fresh))["edition"]["text"]=="我决定改用圆点。"
        # Force revocation after resolving the exact text, before delivery.
        original=product._source
        def interrupted(*args,**kwargs):
            result=original(*args,**kwargs)
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(max_workers=1) as pool:
                pool.submit(policy.select_sources,root,project,[],reader="reader").result(timeout=5)
            return result
        monkeypatch.setattr(product,"_source",interrupted)
        for result in (call("edition_source",**reference(fresh)),call("edition_source",**reference(fresh))):
            assert result["status"]=="selection_changed" and "messages" not in result and quote not in str(result)


NEW = "昨天雨一大，三把伞上的号码都洇掉了。修伞摊以后改挂刻号铝牌，手写纸签就不用了。"


@pytest.fixture
def desk(isolated_home, tmp_path):
    root = isolated_home / "data"
    project = policy.register(root, tmp_path)
    with reader(root, project) as call:
        assert not call("overview")["topics"]
        record(root, project, "first", "收件", [OLD], 1)
        first, = rows(call("overview"))
        assert first["status"] == "active" and first["text"] == OLD
        record(root, project, "second", "雨天试用", [NEW], 2)
    return root, project


def test_changed_reader_two_topics_correct_reopen_and_undo(desk):
    with reader(*desk) as call:
        view = call("overview")
        current, = [r for r in rows(view) if r["status"] == "active" and r["kind"] == "decision"]
        assert "铝牌" in current["text"]
        before, = current["predecessor_evidence"]
        prior, = [r for r in rows(view) if r["id"] == before["id"] and r["version"] == before["version"]]
        cue,=prior["reading_cues"]
        assert cue["kind"]=="reason" and prior["text"][cue["start"]:cue["end"]]=="因为便宜，丢了也好补"
        assert "reading_cues" not in current
        assert prior["topic"] != current["topic"]
        assert original(call, before) == OLD
        assert original(call, current) == original(call, prior["change_evidence"]) == NEW
        correction = "修伞摊从现在起挂刻号铜牌。"
        change = dict(action="replace", item_id=current["id"], expected_version=current["version"],
                      text=correction)
        updated = call("correct", **change)["item"]
        assert updated["version"] > current["version"]
        assert "error" in call("correct", code=400, **change)
        assert "error" in call("correct", code=400, as_of="2025-01-01",
                               item_id=updated["id"], expected_version=updated["version"], action="undo")

    with reader(*desk) as call:
        view = call("overview")
        edited, = [r for r in rows(view) if r["id"] == updated["id"] and r["version"] == updated["version"]]
        assert edited["text"] == correction and edited["attribution"] == "user_corrected"
        assert "reading_cues" not in edited
        assert original(call, edited) == NEW
        assert original(call, edited["predecessor_evidence"][0]) == OLD
        call("correct", item_id=edited["id"], expected_version=edited["version"], action="undo")
        restored, = call("handoff")["state"]["decision"]
        assert "铝牌" in restored["text"] and restored["version"] > edited["version"]
        assert "洇掉" in restored["context_evidence"]["text"]


def test_permissions_apply_on_following_a_reference_and_no_memory(desk):
    root, project = desk
    with reader(root, project) as call:
        active = [r for r in rows(call("overview")) if r["status"] == "active" and r["kind"] == "decision"]
        current, = active
        before, = current["predecessor_evidence"]
        assert call("recall", mode="pull", query="这次从零重新想，别沿用旧安排。")["status"] == "read_off"
        assert original(call, current) == NEW
        policy.select_sources(root, project, ["second"], reader="reader")
        assert "error" in call("source", code=400, source_id=before["source_id"], message_id=before["message_id"])
        visible = json.dumps(call("overview"), ensure_ascii=False)
        assert "丢了也好补" not in visible and before["message_id"] not in visible
        policy.select_sources(root, project, [], reader="reader")
        assert not call("overview")["topics"]
