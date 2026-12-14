"""Independent Stage 2 regressions. The host transport is replaced, the stores are real."""
from contextlib import closing
import json
import sqlite3
import subprocess
from time import sleep

import pytest

from northstar_agent_memory import operations, policy, product
from northstar_agent_memory.connectors import codex_run, hooks
from northstar_agent_memory.connectors.server import Server
from northstar_agent_memory.core.history import SQLiteHistoryStore
from northstar_agent_memory.core.ids import utc_now
from northstar_agent_memory.core.working import SQLiteWorkingStore
from northstar_agent_memory.forgetting import forget_source
from northstar_agent_memory.models import harness_codex
from northstar_agent_memory.runtime_cli import decide, remember
from northstar_agent_memory.transcript import Message, Source


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.setenv("NORTHSTAR_HOME", str(tmp_path))
    monkeypatch.setenv("NORTHSTAR_COMPARE", "1")
    monkeypatch.setenv("NORTHSTAR_DIRECTION", "1")
    root = tmp_path / "data"
    work = tmp_path / "fictional"
    work.mkdir()
    return root, policy.register(root, work), work


def call(project, name, *, reader="owner", **args):
    root, scope, _ = project
    return product.tool_call(root, scope, name, args, session=reader)


def add(project, sid, text, *, idx=1, title=""):
    root, scope, _ = project
    stamp = f"2026-03-17T08:{idx:02}:00Z"
    message = Message(sid+"-user", sid, 0, "user", text, origin="typed", occurred_at=stamp)
    with SQLiteHistoryStore(root) as store:
        store.add_source_from_transcript(Source(sid, title=title, started_at=stamp, messages=[message]), scope=scope)
    assert product.after_capture(root, scope)["processed"] == 1
    return message.id


def test_erasing_correction_does_not_reclassify_superseded_evidence_as_unfiled(project):
    root, scope, _ = project
    add(project, "first", "We decided to use cedar for decking.")
    add(project, "later", "We decided to use larch instead of cedar for decking.", idx=2)
    add(project, "unfiled", "Alder decking model WREN-934", idx=3)
    query = "cedar decking WREN-934"
    def hits():
        return {row["source_id"] for row in call(project, "recall", query=query, mode="pull")["items"]}
    assert hits() == {"later", "unfiled"}
    forget_source(root, scope, "later")
    assert hits() == {"unfiled"}
    assert "cedar" in call(project, "source", source_id="first")["messages"][0]["text"]
    assert "cedar" not in str(call(project, "compare", query=query))


def test_old_work_store_forgetting_scrubs_user_evidence_and_keeps_other_thread(project):
    root, scope, _ = project
    old = "My goal is to survey beacon ELLIPSE-667."
    mid = add(project, "s", old)
    with closing(SQLiteWorkingStore.open(root)) as working:
        thread = working.open_thread("fictional", scope=scope, goal_text=old, goal_message_id=mid)
        other = working.open_thread("retain", scope=scope)
        working.add_live_decision(thread, "constraint", old, old, mid)
        version = working.record_version(thread, "fictional.png", artifact_kind="render")
        working.add_feedback(version, old, mid)
        working.add_side_topic(thread, old, opened_at_message=mid)
    forget_source(root, scope, "s")
    with closing(SQLiteWorkingStore.open(root)) as working:
        assert working.get_thread(other)["title"] == "retain"
        assert "ELLIPSE-667" not in "\n".join(working.conn.iterdump())
        assert not working.conn.execute("PRAGMA foreign_key_check").fetchall()
    assert "ELLIPSE-667" not in str(call(project, "handoff"))


def test_current_relation_expires_after_replacement_and_history_stays_permission_bound(project):
    root, scope, _ = project
    add(project, "violet", "我决定潮位计使用标记 WAVE-321，方便器材盘点。", title="器材")
    add(project, "dock", "我认为潮位计盘点时应先核对铭牌。", idx=2, title="器材")
    proposal, = call(project, "candidates")["relations"]
    assert not call(project, "overview")["relations"]
    decide(root, scope, "owner", proposal["id"], True)
    prior, = call(project, "relations")["relations"]
    before = utc_now()
    sleep(0.015)
    row = next(item for item in call(project, "recall", query="WAVE-321")["items"]
               if item["kind"] == "decision")
    args = {"action": "correct", "item_id": row["id"], "expected_version": row["version"],
            "text": "我决定订书机使用标记 BIND-456，方便器材盘点。", "reason": "盘点对象已换"}
    call(project, "correct", **args)
    for tool in ("relations", "overview"):
        assert not call(project, tool)["relations"]
        assert call(project, tool, as_of=before)["relations"] == [prior]
        policy.select_sources(root, scope, ["dock"], reader="guest")
        assert not call(project, tool, reader="guest", as_of=before)["relations"]
    with pytest.raises(ValueError):
        call(project, "correct", **args)
    with pytest.raises(ValueError):
        call(project, "correct", action="undo", item_id=row["id"], expected_version=2, as_of=before)
    call(project, "correct", action="withdraw", item_id=row["id"], expected_version=2)
    assert not call(project, "relations")["relations"]
    call(project, "correct", action="undo", item_id=row["id"], expected_version=3)
    assert not call(project, "relations")["relations"]
    assert "BIND-456" in call(project, "recall", query="BIND-456")["items"][0]["text"]
    forget_source(root, scope, "violet")
    assert not call(project, "relations", as_of=before)["relations"]


@pytest.mark.parametrize("change", ["edit", "forget", "reselect", "remute", "regrant"])
def test_managed_host_never_delivers_after_an_intervening_change(project, monkeypatch, change):
    root, scope, work = project
    add(project, "basis", "We decided to select the fictional RIVER-821.")
    row = call(project, "recall", query="RIVER-821")["items"][0]
    other = policy.register(root, work.parent)
    policy.grant(root, scope, other)
    def host(*args, **kwargs):
        if change == "edit":
            call(project, "correct", item_id=row["id"], expected_version=1, action="replace",
                 text="We decided to select the fictional STREAM-921.")
        elif change == "forget":
            forget_source(root, scope, "basis")
        elif change == "reselect":
            policy.select_sources(root, scope, [], reader="owner")
            policy.select_sources(root, scope, None, reader="owner")
        elif change == "remute":
            policy.set_control(root, scope, "read", False, session="owner")
            policy.set_control(root, scope, "read", True, session="owner")
        elif change == "regrant":
            policy.grant(root, scope, other, False)
            policy.grant(root, scope, other)
        event = {"type": "item.completed", "item": {"type": "agent_message", "text": "STALE-8942"}}
        return subprocess.CompletedProcess([], 0, json.dumps(event), "")
    monkeypatch.setattr(codex_run.shutil, "which", lambda _: "mock-host")
    monkeypatch.setattr(harness_codex, "require_codex_subscription", lambda *a, **kw: [])
    monkeypatch.setattr(codex_run.subprocess, "run", host)
    displayed = []
    with pytest.raises(PermissionError):
        codex_run.run_turn(root, scope, work, "owner", "What did we decide about RIVER-821?",
                           on_answer=displayed.append)
    assert not displayed
    with SQLiteHistoryStore(root) as store:
        assert not store.conn.execute("SELECT 1 FROM message WHERE text='STALE-8942'").fetchone()


@pytest.mark.parametrize("endpoint", ["left_id", "right_id"])
def test_reconfirmed_relation_invalidated_by_undoing_replacement(project, endpoint):
    root, scope, _ = project
    add(project, "a", "我决定潮位计使用标记 WAVE-321，方便器材盘点。", title="器材")
    add(project, "b", "我认为潮位计盘点时应先核对铭牌。", idx=2, title="器材")
    first, = call(project, "candidates")["relations"]
    decide(root, scope, "owner", first["id"], True)
    column = first[endpoint]
    call(project, "correct", item_id=column, action="replace", expected_version=1, text="我决定保留工具箱。")
    with pytest.raises((ValueError, PermissionError)):
        decide(root, scope, "owner", first["id"], True)
    assert not call(project, "relations")["relations"]
    revised, = call(project, "candidates")["relations"]
    assert revised["id"] != first["id"]
    decide(root, scope, "owner", revised["id"], True)
    edge, = call(project, "relations")["relations"]
    assert edge["id"] == revised["id"]
    cutoff = utc_now()
    sleep(.015)
    call(project, "correct", item_id=column, action="undo", expected_version=2)
    assert not call(project, "relations")["relations"]
    assert call(project, "relations", as_of=cutoff)["relations"] == [edge]


PAIR = ("我决定产品发布时在 LOT-0123456789 先用小流量验证，因为这样能尽早发现故障。",
        "我决定做发布说明时在 LOT-2345671234 先交代全局，因为这样大家容易理解变更。")
QUERY = "安排产品发布时，先说明全局还是先动手验证？"


def test_compare_binds_launching_and_target_reader_filters(project, monkeypatch):
    root, scope, work = project
    target = policy.register(root, work.parent)
    add(project, "home", PAIR[0])
    add((root, target, work.parent), "away", PAIR[1])
    args = {"query": QUERY, "scopes": [scope, target]}
    with pytest.raises(PermissionError):
        call(project, "compare", **args)
    policy.grant(root, scope, target)
    assert {r["text"] for r in call(project, "compare", **args)["items"]} == set(PAIR)
    with pytest.raises(PermissionError):
        call(project, "recall", mode="push", **args)
    policy.select_sources(root, scope, ["home"], reader="guest")
    assert "LOT-2345671234" not in str(call(project, "compare", **args, reader="guest"))
    policy.select_sources(root, scope, ["home", "away"], reader="guest")
    policy.select_sources(root, target, [], reader="guest")
    assert "LOT-2345671234" not in str(call(project, "compare", **args, reader="guest"))
    server = Server(root, scope, "guest")
    for field in ("session", "thread", "reader", "native_session", "project", "root"):
        params = {"name": "compare", "arguments": {**args, field: "owner"}}
        reply = server.request({"jsonrpc": "2.0", "method": "tools/call", "id": 1, "params": params})
        assert reply["error"]["code"] == -32602 and "LOT-" not in str(reply)
    monkeypatch.delenv("NORTHSTAR_COMPARE")
    assert "compare" not in Server(root, scope, "owner").tools
    assert not call(project, "overview").get("compare_enabled")
    assert "LOT-0123456789" in str(call(project, "recall", query="LOT-0123456789"))


@pytest.mark.parametrize("change", ["correct", "forget", "narrow_restore", "revoke"])
def test_comparison_rechecks_during_generation(project, change, monkeypatch):
    from northstar_agent_memory import comparison
    root, scope, _ = project
    add(project, "first", PAIR[0])
    add(project, "second", PAIR[1], idx=2)
    original = comparison.choose
    attempted = []
    def interrupt(*args, **kw):
        reply = original(*args, **kw)
        assert reply["comparison"] and len(reply["items"]) == 2
        attempted.append(True)
        if change == "correct":
            call(project, "correct", item_id=reply["items"][0]["id"], expected_version=1,
                 action="replace", text="我改用新的编号。")
        elif change == "forget":
            forget_source(root, scope, "first")
        elif change == "narrow_restore":
            policy.select_sources(root, scope, ["second"], reader="owner")
            policy.select_sources(root, scope, None, reader="owner")
        else:
            policy.set_control(root, scope, "read", False)
        return reply
    monkeypatch.setattr(comparison, "choose", interrupt)
    answer = call(project, "compare", query=QUERY)
    assert attempted
    assert not answer.get("items") and not answer.get("comparison") and "LOT-" not in str(answer)


def test_restoring_without_current_controls_or_from_stale_authority_is_quarantined(project, tmp_path):
    root, scope, _ = project
    add(project, "private", PAIR[0])
    add(project, "public", PAIR[1], idx=2)
    saved = tmp_path / "first-backup"
    operations.backup(root, saved)
    def closed(dest):
        for tool, args in (("source", {"source_id": "private"}), ("compare", {"query": QUERY}),
                           ("overview", {}), ("recall", {"query": "LOT-0123456789"}), ("handoff", {})):
            result = product.tool_call(dest, scope, tool, args, session="owner")
            assert result["status"] == "read_off" and "LOT-" not in str(result)
        assert remember(dest, scope, "We decided to enable the archive.", "owner")["status"] == "capture_off"
        assert product.after_capture(dest, scope)["status"] == "paused"
    closed(saved)
    assert operations.verify(saved)
    missing = tmp_path / "no-control"
    assert operations.restore(saved, missing)["quarantined"]
    closed(missing)
    policy.set_control(missing, scope, "read", True)
    closed(missing)
    policy.select_sources(root, scope, ["public"], reader="guest")
    denied = tmp_path / "authority-changed"
    assert operations.restore(saved, denied, current=root)["quarantined"]
    closed(denied)
    selected = tmp_path / "second-backup"
    operations.backup(root, selected)
    forget_source(root, scope, "private")
    forgotten = tmp_path / "after-deletion"
    assert operations.restore(selected, forgotten, current=root)["quarantined"]
    closed(forgotten)
    assert operations.verify(saved)
    assert operations.verify(selected)
    clean = tmp_path / "clean-backup"
    operations.backup(root, clean)
    current = tmp_path / "clean-restored"
    assert not operations.restore(clean, current, current=root)["quarantined"]
    assert "LOT-2345671234" in str(product.tool_call(current, scope, "overview", {}, session="guest"))
    with pytest.raises(PermissionError):
        product.tool_call(current, scope, "source", {"source_id": "private"})
    operations.rebuild(current)
    assert "LOT-0123456789" not in str(product.tool_call(current, scope, "overview", {}))


def test_migration_interruption_and_reopen_apply_bound_relations_once(project, monkeypatch):
    from northstar_agent_memory.maintenance import store
    root, scope, _ = project
    add(project, "left", PAIR[0], title="发布")
    add(project, "right", PAIR[1], title="发布", idx=2)
    original, = call(project, "candidates")["relations"]
    decide(root, scope, "owner", original["id"], True)
    # Reconstruct an isolated v3 database with an existing two-event relation journal.
    with closing(sqlite3.connect(root / "notebook.db")) as db:
        db.executescript("DROP TABLE relation_basis; DROP TABLE revision_epoch; "
                         "DROP TABLE suppressed_turn; PRAGMA user_version=3;")
    with monkeypatch.context() as m:
        m.setattr(store, "BOUND_RELATIONS", store.BOUND_RELATIONS + "\nSELECT * FROM synthetic_missing_table;")
        with pytest.raises(sqlite3.OperationalError, match="synthetic_missing_table"):
            call(project, "overview")
    with closing(sqlite3.connect(root / "notebook.db")) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 3
        assert not db.execute("SELECT 1 FROM sqlite_master WHERE name='relation_basis'").fetchone()
        assert db.execute("SELECT count(*) FROM relation_state").fetchone()[0] == 2
    for _ in range(2):
        edge, = call(project, "overview")["relations"]
        assert edge["id"] == original["id"]
    with store.database(root) as db:
        assert db.execute("SELECT count(*) FROM relation_basis").fetchone()[0] == 2
        assert not db.execute("PRAGMA foreign_key_check").fetchall()


GOAL = "下周我要去面 AI 系统设计，陪我整体过一遍，帮我留意还有哪些没覆盖。整体还有哪些空白？"


def test_recall_suppresses_result_if_corrected_while_ranking(project, monkeypatch):
    from northstar_agent_memory import bilingual
    add(project, "violet", "我决定潮位计使用标记 WAVE-321，方便器材盘点。")
    original = bilingual.ranked
    def interleave(*args, **kwargs):
        rows = original(*args, **kwargs)
        # The archive pass runs separately. Change the editable passage only once.
        m.setattr(bilingual, "ranked", original)
        row = rows[0]
        call(project, "correct", action="correct", item_id=row["id"], expected_version=row["version"],
             text="我决定订书机使用标记 BIND-456，方便器材盘点。", reason="盘点对象已换")
        return rows
    with monkeypatch.context() as m:
        m.setattr(bilingual, "ranked", interleave)
        result = call(project, "recall", query="WAVE-321")
        assert result == {"items":[], "status":"selection_changed"}
    result = call(project, "recall", query="BIND-456")
    assert "BIND-456" in str(result) and "WAVE-321" not in str(result)


def test_unbound_push_cannot_resume_the_only_native_goal(project):
    root, scope, _ = project
    hooks._append(root,scope,"codex","other","1","user","My goal is to survey beacon ELLIPSE-667.")
    product.after_capture(root,scope)
    assert "ELLIPSE-667" in str(call(project, "recall", query="继续上次", mode="resume"))
    assert "ELLIPSE-667" not in str(call(project, "recall", query="继续上次", mode="push"))
    assert call(project,"focus",request="继续",answer="What was the original goal?")["status"]=="select_conversation"


def test_late_stop_or_replayed_prompt_cannot_start_an_exercise(project,monkeypatch):
    monkeypatch.delenv("NORTHSTAR_HIDDEN_RUN", raising=False)
    callback(project, "UserPromptSubmit", GOAL)
    callback(project, "UserPromptSubmit", "好", turn="2")
    assert not callback(project, "Stop", "知道了。").get("systemMessage")
    callback(project, "UserPromptSubmit", GOAL, turn="3")
    assert callback(project, "Stop", "建议从请求链路看起。", turn="3").get("systemMessage")
    assert not callback(project, "UserPromptSubmit", "好", turn="2").get("systemMessage")


def callback(project, kind, body, *, host="codex", thread="A", turn="1", reader="owner"):
    root, scope, work = project
    event = {"cwd": str(work), "hook_event_name": kind, "session_id": thread,
             "turn_id" if host == "codex" else "prompt_id": turn,
             "prompt" if kind == "UserPromptSubmit" else "last_assistant_message": body}
    return hooks.callback(root, scope, work, host, reader, event)


@pytest.mark.parametrize("host", ["codex", "claude-code"])
def test_acceptance_through_native_callback_only_once_for_bound_thread(project, monkeypatch, host):
    monkeypatch.delenv("NORTHSTAR_HIDDEN_RUN", raising=False)
    def event(kind, text, **opts):
        return callback(project, kind, text, host=host, **opts)
    event("UserPromptSubmit", GOAL)
    offered = event("Stop", "建议从请求链路看起。")
    assert "架构" in offered["systemMessage"]
    assert not event("Stop", "建议从请求链路看起。").get("systemMessage")
    assert not event("UserPromptSubmit", "好", thread="B").get("systemMessage")
    reply = event("UserPromptSubmit", "行，开始吧", turn="2")
    assert "？" in reply["systemMessage"] and "超时" in reply["systemMessage"]
    assert not event("UserPromptSubmit", "行，开始吧", turn="2").get("systemMessage")


@pytest.mark.parametrize(("answer", "reply"), [
    ("收到。", "<pasted_content>好</pasted_content>"),
    ("还要我另写一份计划吗？", "好"),
    ("收到。", "好，不过别开始，先停一下"),
    ("收到。", "现在换个目标，想准备摄影展。"),
])
def test_native_paste_ambiguity_rejection_and_switch_cancel_offer(project, monkeypatch, answer, reply):
    monkeypatch.delenv("NORTHSTAR_HIDDEN_RUN", raising=False)
    callback(project, "UserPromptSubmit", GOAL)
    assert callback(project, "Stop", answer).get("systemMessage")
    assert not callback(project, "UserPromptSubmit", reply, turn="2").get("systemMessage")
    assert not callback(project, "UserPromptSubmit", "好", turn="3").get("systemMessage")


def test_native_acceptance_rechecks_reader_before_callback_returns(project, monkeypatch):
    monkeypatch.delenv("NORTHSTAR_HIDDEN_RUN", raising=False)
    root, scope, _ = project
    callback(project, "UserPromptSubmit", GOAL)
    assert callback(project, "Stop", "已了解。").get("systemMessage")
    original = product.notify_capture
    def revoke(*args):
        result = original(*args)
        policy.set_control(root, scope, "read", False, session="owner")
        return result
    monkeypatch.setattr(product, "notify_capture", revoke)
    assert not callback(project, "UserPromptSubmit", "好", turn="2")


@pytest.mark.parametrize("change", ["goal", "expire", "remove", "read", "selection", "withdraw", "pause"])
def test_pending_action_cannot_outlive_its_authority(project, monkeypatch, change):
    from northstar_agent_memory import sessions
    root, scope, _ = project
    add(project, "opening", "我的目标是全面准备 AI 系统设计面试。")
    offer = sessions.review(root, scope, "owner", "opening")["suggestion"]
    assert offer and "exercise" not in offer
    args = (root, scope, "owner", "opening", offer["id"])
    assert not sessions.respond(root, scope, "guest", "opening", offer["id"], "好").get("exercise")
    assert not sessions.respond(root, scope, "owner", "wrong", offer["id"], "好").get("exercise")
    if change in ("goal", "withdraw"):
        row, = call(project, "handoff")["state"]["goal"]
        op = "replace" if change == "goal" else "retract"
        call(project, "correct", item_id=row["id"], action=op, expected_version=1, text="我的目标是布置画展。")
    elif change == "remove":
        forget_source(root, scope, "opening")
        with policy.settings(root) as db:
            assert not db.execute("SELECT 1 FROM direction_offer WHERE source='opening'").fetchone()
    elif change == "read":
        policy.set_control(root, scope, "read", False, session="owner")
        policy.set_control(root, scope, "read", True, session="owner")
    elif change == "selection":
        policy.select_sources(root, scope, [], reader="owner")
        policy.select_sources(root, scope, None, reader="owner")
    elif change == "pause":
        with SQLiteHistoryStore(root) as store:
            store.append_message(Message("pause", "opening", 1, "user", "今天先暂停练习。", origin="typed"))
        product.after_capture(root, scope)
    else:
        monkeypatch.setattr(sessions.time, "time", lambda: offer["expires"] + 1)
    assert not sessions.respond(*args, "好").get("exercise")
