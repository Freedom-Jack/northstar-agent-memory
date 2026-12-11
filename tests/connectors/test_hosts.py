import json
import subprocess
import sys
import threading
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

import pytest

from northstar_agent_memory import product
from northstar_agent_memory.connectors import import_chat
from northstar_agent_memory.connectors.exports import list_chats
from northstar_agent_memory.connectors.exports import source_locator
from northstar_agent_memory.connectors.hooks import callback
from northstar_agent_memory.connectors.install import binding, install
from northstar_agent_memory.connectors.server import Server, loopback
from northstar_agent_memory.core.history import HistoryConflict, SQLiteHistoryStore


def rpc(method, **params):
    return {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}


@pytest.fixture
def project(tmp_path):
    workspace = tmp_path / "研究"
    workspace.mkdir()
    root = tmp_path / "data"
    return root, product.register(root, workspace), workspace


def node(parent, role, text, time=1):
    return {"parent": parent, "message": {"author": {"role": role}, "content": {"content_type": "text", "parts": [text]},
                                          "create_time": time}}


def test_export_import_and_retry(project, tmp_path):
    root, pid, _ = project
    data = {"id": "sample", "title": "Fictional", "current_node": "b", "mapping": {
        "a": node(None, "user", "I decided to use the cedar route."), "b": node("a", "assistant", "Try Violet."),
        "c": node("a", "assistant", "Abandoned alternative.")}}
    path = tmp_path / "export.zip"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("conversations-000.json", json.dumps([data, {"id": "unselected"}]))
    assert len(list_chats("chatgpt-chat", path)) == 2
    args = (root, pid, "chatgpt-chat", path)
    result = import_chat(*args, conversation_id="sample")
    assert result["captured"] == 2
    assert import_chat(*args, conversation_id="sample")["captured"] == 0
    with SQLiteHistoryStore(root) as store:
        turns = store.messages_for_source(result["source_id"])
        assert [(m.message.speaker, m.message.occurred_at) for m in turns] == [
            ("user", "1970-01-01T00:00:01.000000Z"), ("assistant", "1970-01-01T00:00:01.000000Z")]
        assert store.conn.execute("SELECT count(*) FROM source").fetchone()[0] == 1
    data["current_node"] = "c"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("conversations.json", json.dumps(data))
    with pytest.raises(HistoryConflict):
        import_chat(*args, conversation_id="sample")
    product.set_control(root, pid, "capture", False)
    assert import_chat(root, pid, "chatgpt-chat", tmp_path / "does-not-exist", conversation_id="x")["status"] == "capture-off"


def test_claude_selected_role_and_source(project, tmp_path):
    root, pid, _ = project
    path = tmp_path / "conversation.json"
    path.write_text(json.dumps({"uuid": "c", "chat_messages": [
        {"uuid": "u", "created_at": "2026-02-01T15:00:00+01:00", "sender": "human", "text": "My goal is safe transport."},
        {"uuid": "a", "sender": "assistant", "content": [{"type": "thinking", "text": "not visible"},
                                                        {"type": "text", "text": "Consider a cart."}]}]}))
    result = import_chat(root, pid, "claude-chat", path, conversation_id="c")
    src = product.tool_call(root, pid, "source", {"source_id": result["source_id"]})
    assert [(m["speaker"], m["text"]) for m in src["messages"]] == [
        ("user", "My goal is safe transport."), ("assistant", "Consider a cart.")]
    assert src["messages"][0]["occurred_at"] == "2026-02-01T14:00:00.000000Z"


@pytest.mark.parametrize("host,turn_key", [("codex", "turn_id"), ("claude-code", "prompt_id")])
def test_hook_boundaries(project, tmp_path, host, turn_key):
    root, pid, workspace = project
    event = {"session_id": "native", turn_key: "turn", "cwd": str(workspace), "hook_event_name": "UserPromptSubmit",
             "prompt": "My goal is to finish the fictional atlas."}
    args = (root, pid, workspace, host, "reading")
    assert callback(*args, dict(event, cwd=str(tmp_path))) == {}
    callback(*args, event)
    callback(*args, event)
    callback(*args, dict(event, hook_event_name="Stop", last_assistant_message="I can draw a map."))
    with SQLiteHistoryStore(root) as store:
        assert store.conn.execute("SELECT count(*) FROM message").fetchone()[0] == 2
    off = dict(event, prompt="Do not use memory for this chat.")
    off[turn_key] = "again"
    assert callback(*args, off) == {}
    assert not product.enabled(root, pid, "read", session="reading")
    assert product.tool_call(root, pid, "source", {"source_id": "anything"}, session="reading")["status"] == "read_off"
    assert callback(*args, dict(off, hook_event_name="Stop", last_assistant_message="Where was I?")) == {}
    assert not product.enabled(root, pid, "read", session="reading")  # user said "this chat"
    callback(*args, dict(off, hook_event_name="SessionEnd"))
    assert product.enabled(root, pid, "read", session="reading")


def test_turn_mutes_do_not_cancel_one_another(project):
    root, pid, workspace = project
    args = (root, pid, workspace, "codex", "reading")
    product.set_control(root, pid, "capture", False)
    event = {"hook_event_name": "UserPromptSubmit", "prompt": "Answer without memory.", "turn_id": "1", "cwd": str(workspace)}
    for native in ("A","B"):
        callback(*args, dict(event, session_id=native))
    callback(*args, dict(event, session_id="A", hook_event_name="Stop", last_assistant_message="An answer."))
    assert not product.enabled(root, pid, "read", session="reading")
    callback(*args, dict(event, session_id="B", hook_event_name="Interrupt"))
    assert product.enabled(root, pid, "read", session="reading")
    product.set_control(root,pid,"read",False,session="reading")
    callback(*args, dict(event, session_id="A", hook_event_name="SessionEnd"))
    assert not product.enabled(root, pid, "read", session="reading")


def test_native_locator_and_nested_repo(project):
    root,pid,workspace = project
    other = workspace / "inner"
    (other/".git").mkdir(parents=True)
    result = callback(root,pid,workspace,"codex","profile",{"cwd":str(other),"turn_id":"t","session_id":"x",
                      "hook_event_name":"UserPromptSubmit","prompt":"My goal is another project."})
    assert result == {} and not (root/"history.db").exists()
    safe = "76ec2e84-6bf7-4568-842c-96c5584c4202"
    assert source_locator("chatgpt-chat",{"native_id":safe})["value"]=="https://chatgpt.com/c/"+safe
    assert source_locator("codex",{"native_id":"not a session"}) is None


def test_native_callback_captures_git_commit_from_subfolder(project):
    root,pid,workspace = project
    child = workspace/"notes"
    child.mkdir()
    def git(*args):
        return subprocess.run(["git","-C",str(workspace),"-c","user.name=Fixture","-c","user.email=nobody@example.invalid",
                               "-c","commit.gpgsign=false",*args],capture_output=True,text=True,check=True).stdout.strip()
    git("init")
    git("commit","--allow-empty","-m","Existing baseline")
    event = {"cwd":str(child),"turn_id":"t1","session_id":"synthetic"}
    callback(root,pid,workspace,"codex","reader",{**event,"hook_event_name":"UserPromptSubmit","prompt":"Document the atlas."})
    git("commit","--allow-empty","-m","Finish fictional atlas")
    created = git("rev-parse","HEAD")
    callback(root,pid,workspace,"codex","reader",{**event,"hook_event_name":"Stop","last_assistant_message":"Recorded."})
    with SQLiteHistoryStore(root) as store:
        rows = list(store.conn.execute("SELECT source_id,ref FROM work_event"))
    assert len(rows) == 1 and rows[0]["ref"] == created
    work = product.tool_call(root,pid,"source",{"source_id":rows[0]["source_id"]})["work"]
    assert work[0]["git"]["commit"] == created and work[0]["label"] == "Finish fictional atlas"


@pytest.mark.parametrize("host", ["codex", "claude-code", "claude-chat"])
def test_install_with_other_config(project, tmp_path, host):
    root, pid, workspace = project
    spec = binding(root, pid, workspace, host, "reader")
    configs = {"codex": workspace / ".codex/config.toml", "claude-code": workspace / ".mcp.json",
               "claude-chat": tmp_path / "desktop.json"}
    target = configs[host]
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text('model = "Other"\n' if host == "codex" else '{"mcpServers":{"Other":{"command":"other"}}}')
    opts = {"desktop_settings": target}
    assert install(spec, host, workspace, **opts)["changed"]
    assert not install(spec, host, workspace, **opts)["changed"]
    assert "Other" in target.read_text()
    assert install(spec, host, workspace, remove=True, **opts)["changed"]
    assert "northstar-" not in target.read_text()
    assert "Other" in target.read_text()


def test_stdio_roundtrip_and_scope(project):
    root, pid, _ = project
    rows = [rpc("initialize", protocolVersion="2025-11-25"), rpc("tools/list"),
            rpc("tools/call", name="overview", arguments={}), rpc("tools/call", name="source", arguments={"project": "other"}),
            rpc("tools/call", name="correct", arguments={})]
    run = subprocess.run([sys.executable, "-m", "northstar_agent_memory.connectors", "serve", "--data", str(root),
                          "--project", pid], input="".join(json.dumps(r)+"\n" for r in rows), capture_output=True,
                         text=True, timeout=20, check=True)
    replies = [json.loads(line) for line in run.stdout.splitlines()]
    assert replies[0]["result"]["protocolVersion"] == "2025-11-25"
    assert "correct" not in {t["name"] for t in replies[1]["result"]["tools"]}
    assert json.loads(replies[2]["result"]["content"][0]["text"])["topics"] == []
    assert all(r["error"]["code"] == -32602 for r in replies[3:])


@pytest.mark.parametrize("endpoint", ["map", "mcp"])
def test_loopback_startup_needs_no_name_resolution(project, monkeypatch, endpoint):
    import socket
    from northstar_agent_memory.reader_ui import make_server

    root, pid, _ = project
    def unexpected_lookup(*args):
        pytest.fail("Local readers must bind even if reverse DNS is unavailable")
    monkeypatch.setattr(socket, "getfqdn", unexpected_lookup)
    if endpoint == "map":
        service, url = make_server(root, pid, "local")
        assert url.startswith(f"http://127.0.0.1:{service.server_port}/#")
    else:
        service = loopback(Server(root, pid, "local"), 0, "a" * 40)
    with service:
        assert service.server_address == (service.server_name, service.server_port)
        assert service.server_name == "127.0.0.1"
        assert service.server_port > 0


def test_http_loopback(project):
    root, pid, _ = project
    secret = "a" * 40
    with loopback(Server(root, pid, "local"), 0, secret) as service:
        th = threading.Thread(target=service.serve_forever, daemon=True)
        th.start()
        try:
            url = f"http://127.0.0.1:{service.server_port}/mcp"
            def send(**headers):
                req = urllib.request.Request(url, data=json.dumps(rpc("tools/list")).encode(), headers={
                    "Content-Type": "application/json", "Authorization": "Bearer " + secret, **headers})
                with urllib.request.urlopen(req, timeout=4) as res:
                    return json.load(res)
            assert send()["result"]["tools"]
            for header, code in [({"Authorization": "Bearer wrong"}, 401), ({"Origin": "https://unrelated.example"}, 403)]:
                with pytest.raises(urllib.error.HTTPError) as problem:
                    send(**header)
                assert problem.value.code == code
        finally:
            service.shutdown()
            th.join()


def test_map_source_and_muted_reader_over_http(project, tmp_path):
    from northstar_agent_memory.reader_ui import make_server
    root, pid, _ = project
    native = "4cd9e6ab-7e35-4ca9-ab80-d2b8d76a81eb"
    path = tmp_path / "plan.json"
    path.write_text(json.dumps({"id":native, "title":"Cedar walkway", "current_node":"a", "mapping":{
        "a":node(None, "user", "I plan to measure the cedar walkway on 2025-03-15.")}}))
    sid = import_chat(root, pid, "chatgpt-chat", path, conversation_id=native)["source_id"]
    service, url = make_server(root, pid, "reader-test")
    endpoint, token = url.split("#")
    with service:
        th = threading.Thread(target=service.serve_forever, daemon=True)
        th.start()
        try:
            def request(name, args=None):
                req = urllib.request.Request(endpoint+"api", data=json.dumps({"name":name,"args":args or {}}).encode(),
                                             headers={"Authorization":"Bearer "+token, "Content-Type":"application/json"})
                with urllib.request.urlopen(req, timeout=5) as response:
                    return json.load(response)
            topic = request("overview")["topics"][0]
            plan = topic["ideas"][0]
            assert plan["source_id"] == sid and "没有后续完成记录" in plan["display"]
            handoff = request("handoff")["state"]["plan"][0]
            assert handoff["temporal_status"] == "past_plan_without_outcome"
            source = request("source", {"source_id":sid,"message_id":plan["message_id"]})
            assert source["messages"][0]["speaker"] == "user"
            assert source["locator"] == {"kind":"url","value":"https://chatgpt.com/c/"+native}
            path.write_text(json.dumps({"id":"second", "title":"Cedar walkway","current_node":"b","mapping":{
                "b":node(None,"user","We decided to inspect the cedar decking.")}}))
            import_chat(root,pid,"chatgpt-chat",path,conversation_id="second")
            candidate,=request("candidates")["relations"]
            edit={"item_id":plan["id"],"action":"retract","expected_version":plan["version"]}
            decision={"relation_id":candidate["id"],"confirm":True}
            for name,args in (("correct",edit),("decide",decision),("focus",{"request":"Continue","answer":"Map the site"})):
                with pytest.raises(urllib.error.HTTPError) as error:
                    request(name, {**args,"as_of":"2999-01-01"})
                assert error.value.code==400 and "read-only" in json.load(error.value)["error"]
            assert request("candidates")["relations"]==[candidate]
            assert any(item["id"]==plan["id"] and item["version"]==plan["version"]
                       for topic in request("overview")["topics"] for item in topic["ideas"])
            assert request("decide",decision)["status"]=="confirmed"
            product.set_control(root,pid,"read",False,session="reader-test")
            for name, args in [("source",{"source_id":sid}),("overview",{}),("handoff",{})]:
                assert request(name,args) == {"items":[],"status":"read_off"}
        finally:
            service.shutdown()
            th.join()
