"""Interactive local handoff with actual capture, review and one-shot consumption."""
import json
import subprocess
import sys
from types import SimpleNamespace

import pytest

from northstar_agent_memory import main, policy, product, sessions
from northstar_agent_memory.connectors import codex_run
from northstar_agent_memory.models import harness_codex


@pytest.mark.parametrize("reply,started", [("行，开始吧。", True), ("先不要。", False), ("", False)])
def test_interactive_next_answers_before_consent(tmp_path, monkeypatch, capsys, reply, started):
    monkeypatch.setenv("NORTHSTAR_DIRECTION", "1")
    workspace, root = tmp_path / "fictional", tmp_path / "data"
    workspace.mkdir()
    project = policy.register(root, workspace)
    reader = "local-review"
    # No request for a next step in the question itself. The CLI switch is the opt-in.
    question = "下周我要去面 AI 系统设计，陪我整体过一遍。检索候选数量怎么选？"
    answer = "先用同一批请求对比召回率和延迟。"
    calls, prompts = [], []

    def host(command, *, input, **kwargs):
        assert command[:2] == ["synthetic-codex", "exec"]
        calls.append(input)
        event = {"type": "item.completed", "item": {"type": "agent_message", "text": answer}}
        return subprocess.CompletedProcess(command, 0, json.dumps(event), "")

    # Only replace the Codex executable and its login check. The registered project,
    # stored source, pending offer and consent checks all use the application paths.
    monkeypatch.setattr(codex_run, "shutil", SimpleNamespace(which=lambda name: "synthetic-codex"))
    monkeypatch.setattr(codex_run, "subprocess", SimpleNamespace(run=host, TimeoutExpired=subprocess.TimeoutExpired))
    monkeypatch.setattr(harness_codex, "require_codex_subscription", lambda *args: [])

    def respond_to_prompt(label):
        prompts.append(label)
        if len(prompts) == 1:
            assert "提问" in label
            return question
        assert len(prompts) == 2 and "回复" in label
        shown = capsys.readouterr()
        first, suggestion = shown.out.splitlines()
        assert not shown.err and first == answer
        assert "架构" in suggestion and "Northstar notice" in suggestion
        assert "哪些组件" not in suggestion
        return reply

    monkeypatch.setattr("builtins.input", respond_to_prompt)
    monkeypatch.setattr(sys, "argv", [
        "northstar", "connect", "run", "--interactive", "--next", "--project", project,
        "--workspace", str(workspace), "--data", str(root), "--session", reader,
    ])
    with pytest.raises(SystemExit) as exit_status:
        main()
    assert exit_status.value.code == 0 and len(prompts) == 2 and calls == [question]
    after = capsys.readouterr()
    assert not after.err
    if started:
        assert "哪些组件" in after.out and "超时" in after.out and "？" in after.out
    else:
        assert after.out.strip() == "已停止。"
    with policy.settings(root) as db:
        offer, = db.execute("SELECT source,offer,used FROM direction_offer WHERE project=? AND reader=?",
                            (project, reader)).fetchall()
    assert offer["used"] == 1
    source = product.tool_call(root, project, "source", {"source_id":offer["source"]}, session=reader)
    assert [(m["speaker"], m["text"]) for m in source["messages"]] == [("user",question), ("assistant",answer)]
    assert sessions.respond(root,project,reader,offer["source"],offer["offer"],"好")["status"] == "stopped"
