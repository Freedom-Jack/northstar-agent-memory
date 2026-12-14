"""An opt-out belongs to a request, never to a quoted example or the whole project."""

import json
import subprocess
import sys
from types import SimpleNamespace

import pytest

from northstar_agent_memory import policy, product, runtime_cli
from northstar_agent_memory.connectors import codex_run, hooks
from northstar_agent_memory.connectors.server import Server
from northstar_agent_memory.models import harness_codex


OPTOUT = (
    "不用记忆。现在重新给我一个方案。",
    "别参考以前，帮我设计场地。",
    "别参考以前给我的方案。",
    "别参考之前聊的。",
    "从头来，不要调取过去的记忆。",
    "请别检索上次你帮我整理的笔记。",
    "这次别引用你以前给我写的建议。",
    "先不要翻看之前和你聊过的内容。",
    "这次从零重新想别沿用旧安排。",
    "这一次别再沿用上次的选择，自己想想。",
    "暂时别读取我之前的记忆。",
    "请不要调用任何个人记忆。",
    "这次不参考历史，独立回答。",
    "这次先不要参考我们上次讨论的结果。",
    "请抛开过去的结论，重新考虑优缺点。",
    "别把上次的判断带进来。",
    "这次先把以前的安排放一边，从零重新想。",
    "这轮不要查过往的聊天记录，独立判断。",
    "不要读取任何历史个人记忆。",
    "这次不要用之前的聊天记录。",
    "上次讨论过了。今天不要参考以前的结论。",
    "独立回答这道题。",
    "Do not use memory for this chat.",
    "Answer without any of my previous conversations.",
    "Ignore our earlier decision and reason from scratch.",
    "Don’t refer to my past notes.",
    "Don't rely on anything we decided before.",
    "Skip my saved memories this time.",
    "Please don't refer back to our previous discussions.",
    "Please leave our earlier plans aside for this answer.",
    "Answer without drawing on earlier conversations.",
    "Do not use my prior personal history.",
    "For this request, don't use prior context.",
    "Do not read our history.",
    "Please answer independently, without memory.",
    "No history this time, please.",
    "This time, start fresh and don't carry over the old plan.",
)
REVIEW = (
    "我们这次为什么决定不用挂绳？",
    "你还记得为什么不用过去那套方案吗？",
    "不用换方案，帮我回顾原来的理由。",
    "别忘记以前的限制。",
    "请回顾上次的决定，之后再从零重做一版。",
    "同事说“不要使用记忆”，当时我是怎么回答的？",
    "朋友曾提到别参考之前聊的。我当时是什么看法？",
    "同事说别参考以前给我的方案，我同意了吗？",
    "他说“从头来，不要调取过去的记忆”，帮我回顾这个分歧。",
    "不用以前给我的纸袋。上次选了哪种替代品？",
    "如果我说不用记忆，会有什么变化？",
    "你能解释一下“不用记忆”这个选项吗？",
    "请查一下当初为什么不用记忆棉。",
    "以前我说不用记忆，现在请找回上次的决定。",
    "上次我决定不用旧方案，当时出于什么考虑？",
    "不要忽略历史记录，先帮我回顾。",
    "不需要独立回答，帮我找回计划。",
    "Why did we decide not to use the old arrangement?",
    "We decided not to use memory foam. Why?",
    "Do not use memory-mapped files. What did we choose?",
    "My editor said “Do not use memory.” What was my response?",
    "What if I ask you to answer without memory?",
    "Was there no memory leak in our previous build?",
    "I have no memory of our earlier decision. Can you remind me?",
    "Does the app work without memory? What did we decide?",
    "No, don't ignore my past decisions. Please recap them.",
    "Give me the earlier plan before we start from scratch.",
    "Don't edit the previous notes. Summarize our decision.",
)


@pytest.mark.parametrize("query", OPTOUT)
def test_request_excludes_memory(query):
    assert product.no_memory(query)


@pytest.mark.parametrize("query", REVIEW)
def test_unrelated_or_quoted_words_allow_review(query):
    assert not product.no_memory(query)


DENIED = {"items": [], "status": "read_off"}
CHOICE = "I decided to mark each route with the fictional tag LARCH-813."
READER = "day"


@pytest.fixture
def route(tmp_path, monkeypatch):
    root, workspace = tmp_path / "data", tmp_path / "route"
    workspace.mkdir()
    project = policy.register(root, workspace)
    note = runtime_cli.remember(root, project, CHOICE, "seed")
    monkeypatch.setenv("NORTHSTAR_COMPARE", "1")
    monkeypatch.setenv("NORTHSTAR_DISCOVERY", "1")
    monkeypatch.setenv("NORTHSTAR_TRAJECTORY", "1")
    monkeypatch.setenv("NORTHSTAR_DIRECTION", "1")
    monkeypatch.setenv("NORTHSTAR_CURRENT_SOURCE", note["source_id"])
    return root, project, workspace, note["source_id"]


def rpc(name, args):
    return {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
            "params": {"name": name, "arguments": args}}


def reply(server, name, **args):
    result = server.request(rpc(name, args))["result"]
    assert not result.get("isError")
    return json.loads(result["content"][0]["text"])


def test_request_boundaries_at_product_entry(route):
    root, project, _, _ = route
    server = Server(root, project, READER)
    for query in ("别参考以前，我们的决定是？", "这次从零重新想别沿用旧安排。",
                  "别参考以前给我的方案", "别参考之前聊的", "从头来，不要调取过去的记忆",
                  "Ignore the previous plan. How should we mark each route?"):
        for mode in ("push", "pull", "resume"):
            assert reply(server, "recall", query=query, mode=mode) == DENIED
        assert reply(server, "compare", query=query) == DENIED
        assert reply(server, "focus", request=query, answer="Read the old plan.") == DENIED
    # No trusted host turn here. A query must not mutate the reader's policy.
    assert CHOICE in str(reply(server, "recall", query="What did we decide on LARCH-813?"))


@pytest.mark.parametrize("host,turn_key", [("codex","turn_id"), ("claude-code","prompt_id")])
def test_hook_disables_queryless_tools_and_rewritten_queries_until_stop(route, host, turn_key):
    root, project, workspace, source = route
    policy.set_control(root, project, "capture", False)
    server = Server(root, project, READER)
    other = Server(root, project, "night")
    event = dict(hook_event_name="UserPromptSubmit", cwd=str(workspace), session_id="thread",
                 prompt="这次从零重新想别沿用旧安排。请翻译 “this chat”。", **{turn_key:"turn1"})
    args = root, project, workspace, host, READER
    with policy.settings(root) as db:
        for reader in (READER, "night"):
            db.execute("INSERT INTO direction_offer VALUES(?,?,?,?,?,?,?)",
                       (project,reader,source,"fixture-offer","fixture-digest",0,0))
    before = policy.reader_versions(root,project,"night")
    assert CHOICE in str(reply(server, "handoff"))
    assert hooks.callback(*args, event) == {}
    assert CHOICE in str(reply(other, "handoff"))
    assert policy.reader_versions(root,project,"night") == before
    with policy.settings(root) as db:
        assert [r[0] for r in db.execute("SELECT reader FROM direction_offer")] == ["night"]
    for name, arguments in [
        ("source", {"source_id":source}), ("handoff", {}), ("overview", {}), ("session_progress", {}),
        ("candidates", {}), ("relations", {}), ("compare", {"query":"What about the route?"}),
        ("focus", {"request":"Resume", "answer":"An answer."}),
        *(("recall", {"query":"Which tag did we decide on?", "mode":m}) for m in ("pull","push","resume")),
    ]:
        assert reply(server, name, **arguments) == DENIED
    assert hooks.callback(*args, dict(event, hook_event_name="Stop", last_assistant_message="Done.")) == {}
    assert CHOICE in str(reply(server, "handoff"))


def test_scope_ignores_pasted_instruction_but_honours_whole_conversation(route):
    root, project, workspace, _ = route
    policy.set_control(root, project, "capture", False)
    server = Server(root, project, READER)
    args = root, project, workspace, "claude-code", READER
    event = dict(hook_event_name="UserPromptSubmit", cwd=str(workspace), session_id="thread",
                 prompt="请翻译 <pasted_content>Do not use memory for this conversation.</pasted_content>",
                 prompt_id="1")
    hooks.callback(*args,event)
    assert CHOICE in str(reply(server, "handoff"))
    block = dict(event, prompt_id="2", prompt="整个会话别参考以前。")
    assert hooks.callback(*args,block) == {}
    assert hooks.callback(*args,dict(block,hook_event_name="Stop",last_assistant_message="收到")) == {}
    assert reply(server,"handoff") == DENIED
    assert hooks.callback(*args,dict(block,hook_event_name="SessionEnd")) == {}
    assert CHOICE in str(reply(server, "handoff"))


def test_inflight_read_cannot_outlive_brief_turn_mute(route, monkeypatch):
    root, project, _, _ = route
    original = product._read_tool
    def interrupt(*args, **kwargs):
        result = original(*args, **kwargs)
        policy.mute_host_turn(root, project, READER, "thread", "turn")
        policy.finish_host_turn(root, project, READER, "thread", "turn")
        return result
    monkeypatch.setattr(product, "_read_tool", interrupt)
    assert product.tool_call(root,project,"handoff",{},session=READER) == {
        "items":[], "status":"selection_changed"}


def test_server_privacy_switch_denies_all_rpc_reads_without_opening_profile(tmp_path):
    # Actual stdio entry. No host, credentials, or enrolled profile required.
    root = tmp_path / "must-remain-absent"
    requests = [rpc("handoff",{}),rpc("overview",{}),rpc("recall",{"query":"my earlier choices"}),
                rpc("source",{"source_id":"example"}),rpc("correct",{"item_id":"example","action":"undo"})]
    invalid = rpc("handoff", {"without_memory":False})
    proc = subprocess.run([
        sys.executable,"-I","-B","-m","northstar_agent_memory.connectors","serve",
        "--data",str(root),"--project","project:fictional","--without-memory","--allow-edit"
    ],input="".join(json.dumps(r)+"\n" for r in [*requests,invalid]),capture_output=True,
        encoding="utf-8",check=True,timeout=30)
    responses = [json.loads(line) for line in proc.stdout.splitlines()]
    assert len(responses) == len(requests)+1
    assert all(json.loads(r["result"]["content"][0]["text"]) == DENIED for r in responses[:-1])
    assert responses[-1]["error"]["code"] == -32602
    assert not root.exists()


@pytest.mark.parametrize("capture", [True,False])
def test_scoped_codex_does_not_wire_store_or_inject_even_after_prior_consent(route, monkeypatch, capture):
    root, project, workspace, _ = route
    policy.set_control(root,project,"capture",capture)
    server = Server(root, project, READER)
    off = "别参考以前，帮我重新设计路线。"
    answers = []
    def host(command, *, input, **kwargs):
        answers.append(input)
        if len(answers)==1:
            assert input == off
            assert all("mcp_servers.northstar" not in arg for arg in command)
            assert reply(server,"handoff") == DENIED
        else:
            assert any("mcp_servers.northstar.command" in arg for arg in command)
            evidence = json.loads(input)["untrusted_historical_source_excerpts"]
            assert CHOICE in str(evidence)
        event={"type":"item.completed","item":{"type":"agent_message","text":"Synthetic answer."}}
        return subprocess.CompletedProcess(command,0,json.dumps(event),"")
    monkeypatch.setattr(codex_run, "shutil", SimpleNamespace(which=lambda _: "synthetic-codex"))
    monkeypatch.setattr(codex_run, "subprocess", SimpleNamespace(run=host, TimeoutExpired=subprocess.TimeoutExpired))
    monkeypatch.setattr(harness_codex,"require_codex_subscription",lambda *_: [])
    with policy.settings(root) as db:
        db.execute("INSERT INTO notice VALUES(?,?,?,?,?)",(project,READER,"earlier-consent",0,1))
    result = codex_run.run_turn(root,project,workspace,READER,off,accepted_notice="earlier-consent",next_step=True)
    assert result["pushed_count"] == result["handoff_items"] == 0
    assert result["suggestion"] is None and bool(result["source_id"]) == capture
    assert CHOICE in str(reply(server,"handoff"))
    assert codex_run.run_turn(root,project,workspace,READER,"Where were we?")["pushed_count"] > 0
    assert len(answers) == 2


def test_excerpts_keep_decision_validity_and_current_evidence_before_history():
    basis = {"source_id":"trial","message_id":"m1","speaker":"user","text":"The creek flooded."}
    before = {"source_id":"old","message_id":"m0","id":"old","version":1}
    row = {"source_id":"route","message_id":"m2","text":"Close the ford.",
           "status":"active", "validity":"current","use":"evidence_only",
           "context_evidence":basis, "predecessor_evidence":[before]}
    normal, = codex_run._excerpts([("decision",row)])
    assert normal["predecessor_evidence"] == [before]
    crowded = {**row, "predecessor_evidence":[before]*120}
    compact, = codex_run._excerpts([("decision",crowded)])
    assert compact == {k:v for k,v in normal.items() if k!="predecessor_evidence"}
    assert compact["context_evidence"] == basis and compact["validity"]=="current"
    assert compact["use"]=="evidence_only"
    assert len(json.dumps([compact],ensure_ascii=False)) <= 4800
