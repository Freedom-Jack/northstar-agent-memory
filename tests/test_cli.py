"""CLI tests: no network, no keys, no Keychain; a stub model stands in for the vendors."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

import northstar_agent_memory
from northstar_agent_memory import cli
from northstar_agent_memory import config as northstar_config
from northstar_agent_memory.capture import ingest as capture_ingest
from northstar_agent_memory.core import db as core_db
from northstar_agent_memory.eval import judge as jd
from northstar_agent_memory.eval import longmemeval as lme
from northstar_agent_memory.eval import runner
from northstar_agent_memory.models import harness
from northstar_agent_memory.models.harness import Process
from northstar_agent_memory.models.recorder import RecordingPort
from northstar_agent_memory.models.stub import StubModel
from northstar_agent_memory.paths import data_root, eval_root, harness_cwd

EVAL_TESTS = Path(__file__).parent / "eval"
TINY = EVAL_TESTS / "fixtures" / "lme_tiny.json"
CLAUDE_CODE = EVAL_TESTS / "fixtures" / "claude_code"
SECRET = "sk-test-do-not-print-0123456789"


def with_batches(single):
    """A handler that also answers a batched judge request: each pair goes to `single` as a one-pair request."""

    def handler(req):
        if req.purpose != "judge.qa.batch":
            return single(req)
        verdicts = []
        for pair_id, body in re.findall(r'<pair id="(p\d+)">\n(.*?)</pair>', req.messages[-1]["content"], re.S):
            one = replace(req, purpose="judge.qa", messages=[{"role": "user", "content": body}])
            verdicts.append({"id": pair_id, **single(one)})
        return {"verdicts": verdicts}

    return handler


def single_handler(req):
    """Answers anything, and judges everything correct; the flow is what these tests are about."""
    if req.purpose == "judge.qa":
        return {"rationale": "r", "label": "correct"}
    if req.purpose == "judge.meta.probes":
        return {"positive": "right", "wrong_on_topic": "wrong", "partial": None, "vague": "maybe", "stale": None}
    if req.purpose == "b4.observe":
        return {"observations": [{"text": "a note", "message_ids": []}]}
    if req.purpose in ("b2.step", "b2.answer"):
        return {"action": "answer", "pattern": None, "session_id": None, "start": None, "end": None, "answer": "an answer", "cited": []}
    return {"answer": "an answer", "cited": []}


handler = with_batches(single_handler)


@pytest.fixture(autouse=True)
def quiet_filevault(monkeypatch):
    monkeypatch.setattr(cli, "filevault_status", lambda: "FileVault is On.")


@pytest.fixture
def ports(monkeypatch, tmp_path):
    """Replace build_port with a recording stub; the calls it received are kept."""
    seen: list[dict] = []
    stub = StubModel(handler)

    def fake_build_port(config, *, run_id, mode="record", run_budget_usd=None, **_):
        seen.append({"run_id": run_id, "mode": mode, "budget": run_budget_usd})
        return RecordingPort(stub, tmp_path / "calls.sqlite", mode=mode)

    monkeypatch.setattr(cli, "build_port", fake_build_port)
    stub.seen = seen  # type: ignore[attr-defined]
    return stub


@pytest.fixture
def no_port(monkeypatch):
    def refuse(*a, **k):
        raise AssertionError("a port was built, so a model could have been called")

    monkeypatch.setattr(cli, "build_port", refuse)


@pytest.fixture
def tiny_test_selection(monkeypatch):
    """All five items of the fixture in the test split, none in dev."""
    monkeypatch.setitem(lme.SHA256, TINY.name, lme.sha256_of(TINY))
    settings = data_root() / "settings.toml"
    settings.parent.mkdir(parents=True, exist_ok=True)
    settings.write_text(
        "[eval.longmemeval]\nper_type_dev = 0\nper_type_test = 1\nabstention_dev = 0\nabstention_test = 1\n", encoding="utf-8"
    )
    assert cli.run(["eval", "lme", "prepare", "--file", str(TINY)]) == 0


def write_settings(text: str) -> None:
    settings = data_root() / "settings.toml"
    settings.parent.mkdir(parents=True, exist_ok=True)
    settings.write_text(settings.read_text(encoding="utf-8") + text if settings.exists() else text, encoding="utf-8")


@pytest.fixture
def tiny_selection(monkeypatch):
    """A one-per-type LongMemEval subset of the invented fixture, prepared the normal way."""
    monkeypatch.setitem(lme.SHA256, TINY.name, lme.sha256_of(TINY))
    settings = data_root() / "settings.toml"
    settings.parent.mkdir(parents=True, exist_ok=True)
    settings.write_text(
        "[eval.longmemeval]\nper_type_dev = 1\nper_type_test = 0\nabstention_dev = 1\nabstention_test = 0\n", encoding="utf-8"
    )
    assert cli.run(["eval", "lme", "prepare", "--file", str(TINY)]) == 0


# --- doctor ------------------------------------------------------------------------------------------------


def test_doctor_reports_the_setup_and_never_a_key(capsys, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", SECRET)
    assert cli.run(["doctor"]) == 0
    out = capsys.readouterr().out
    assert SECRET not in out
    assert f"data root: {data_root()}" in out
    assert "config version: " + northstar_config.load()["config_version"] in out
    assert ("FileVault: FileVault is On." in out) == (sys.platform == "darwin")
    assert "anthropic: sdk-default" in out and "openai: env" in out
    assert "monthly cost cap: not used on the harness route" in out  # the shipped route is the harness
    assert "anthropic.answerer: claude-opus-5-5" in out
    assert "openai.answerer: gpt-6-astra" in out and "openai.judge: gpt-6.1-sol" in out and "(not set)" not in out


def test_doctor_shows_caps_when_set_and_the_route_is_the_api(capsys):
    write_settings('[route]\ndefault = "api"\n[budget]\nmonthly_soft_usd = 80\nmonthly_hard_usd = 120\n')
    assert cli.run(["doctor"]) == 0
    out = capsys.readouterr().out
    assert "route: api (hidden model calls use the vendors' APIs and your keys, metered against the cost caps)" in out
    assert "monthly cost cap: soft $80.00, hard $120.00" in out and "run budget: $5.00" in out
    assert "settings file:" in out and "present" in out


def test_doctor_on_the_api_route_says_when_no_cap_is_set(capsys):
    write_settings('[route]\ndefault = "api"\n')
    assert cli.run(["doctor"]) == 0
    assert "monthly cost cap: not set, so live model calls are refused" in capsys.readouterr().out


# --- doctor: the stores and encryption at rest ----------------------------------------------------------------


def stores_section(out: str) -> str:
    return out.split("stores:\n", 1)[1].split("route:", 1)[0]


def test_doctor_lists_the_six_stores_and_creates_none(capsys,monkeypatch):
    from northstar_agent_memory.core import db

    monkeypatch.setattr(cli.sys,"platform","darwin")
    monkeypatch.setattr(core_db,"_is_test_run",lambda root: True)
    assert cli.run(["doctor"]) == 0
    section = stores_section(capsys.readouterr().out)
    for name in db.STORES:
        assert f"  {name}: not created yet\n" in section
    assert "isolated synthetic profile; macOS volume protection was not measured" in section
    assert not any(db.store_path(name).exists() for name in db.STORES)  # a check never creates a store


def test_doctor_shows_each_present_store_with_its_schema_version_and_size(capsys):
    from northstar_agent_memory.core import db

    for name in ("history", "memory"):
        db.open_store(name, data_root()).close()
    assert cli.run(["doctor"]) == 0
    section = stores_section(capsys.readouterr().out)
    for name in ("history", "memory"):
        assert re.search(rf"  {name}: present, schema v1, \d+(\.\d)? (B|KB|MB)\n", section), section
    for name in ("working", "index", "overview", "runs"):
        assert f"  {name}: not created yet" in section


def test_doctor_says_when_a_store_cannot_be_read(capsys):
    from northstar_agent_memory.core import db

    path = db.store_path("runs", data_root())
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"this is not a database" * 100)
    assert cli.run(["doctor"]) == 0
    line = next(l for l in stores_section(capsys.readouterr().out).splitlines() if l.startswith("  runs:"))
    assert "present, " in line and "but unreadable" in line


def test_doctor_says_when_encryption_at_rest_is_not_satisfied(capsys, monkeypatch):
    monkeypatch.setattr(cli.sys,"platform","darwin")
    monkeypatch.setattr(core_db,"_is_test_run",lambda root: False)
    monkeypatch.setattr(core_db,"_volume_info",lambda path: {"FilesystemType":"apfs","MountPoint":"/Volumes/Plain"})
    assert cli.run(["doctor"]) == 0
    section = stores_section(capsys.readouterr().out)
    assert "encryption at rest: NOT satisfied" in section and "not on an encrypted volume" in section
    assert "synthetic test exemption" not in section


def test_encryption_at_rest_reports_the_platform_check(monkeypatch):
    monkeypatch.setattr(cli.sys,"platform","darwin")
    monkeypatch.setattr(core_db,"_is_test_run",lambda root: False)
    monkeypatch.setattr(core_db,"_volume_info",lambda path: {"FilesystemType":"apfs","MountPoint":"/Volumes/Vault",
        "FileVault":True,"Encryption":True,"Locked":False,"CryptoMigrationOn":False})
    assert cli.encryption_at_rest() == (True, "verified unlocked encrypted APFS volume")
    monkeypatch.setattr(cli.sys, "platform", "linux")
    monkeypatch.setattr(core_db, "_is_test_run", lambda root: True)
    ok, detail = cli.encryption_at_rest()
    assert not ok and "Linux filesystem protection was not measured" in detail


def test_store_line_compares_the_schema_version_with_the_newest():
    base = {"name": "memory", "present": True, "latest": 2, "size": 2048}
    assert cli.store_line({**base, "version": 2}) == "  memory: present, schema v2, 2.0 KB"
    assert "schema v1 (v2 is newest: it is migrated when the store opens)" in cli.store_line({**base, "version": 1})
    assert "schema v3, newer than this program knows (v2)" in cli.store_line({**base, "version": 3})
    assert cli.store_line({"name": "runs", "present": False, "latest": 1}) == "  runs: not created yet"


def test_store_report_counts_the_write_ahead_log_in_the_size(tmp_path):
    from northstar_agent_memory.core import db

    conn = db.open_store("history", tmp_path)
    try:
        entry = next(e for e in cli.store_report(tmp_path) if e["name"] == "history")
        wal = tmp_path / "history.db-wal"
        assert entry["size"] == (tmp_path / "history.db").stat().st_size + (wal.stat().st_size if wal.exists() else 0)
        assert entry["version"] == entry["latest"] == 1
    finally:
        conn.close()


# --- doctor: the route, the programs and the logins (no model is called) --------------------------------------

EMAIL = "someone@example.com"
CLAUDE_STATUS = (
    '{"loggedIn": true, "authMethod": "claude.ai", "apiProvider": "firstParty", "email": "%s", '
    '"orgId": "org-123", "orgName": "Some Org", "subscriptionType": "max"}' % EMAIL
)
CODEX_SECRETS = ("sk-codex-secret-1", "id-token-secret", "access-token-secret", "refresh-token-secret", "account-secret")


def program(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\n")
    path.chmod(0o755)
    return path


@pytest.fixture
def programs(tmp_path):
    """Claude Code and Codex named in settings, and a login file for Codex that holds secrets."""
    claude, codex = program(tmp_path / "apps" / "claude"), program(tmp_path / "apps" / "codex")
    write_settings(f'[harness]\nclaude_binary = {json.dumps(str(claude))}\ncodex_binary = {json.dumps(str(codex))}\n')
    return claude, codex


@pytest.fixture
def codex_home(tmp_path, monkeypatch):
    home = tmp_path / "codex-home"
    home.mkdir()
    (home / "auth.json").write_text(
        json.dumps({"auth_mode": "chatgpt", "OPENAI_API_KEY": CODEX_SECRETS[0],
                    "tokens": {"id_token": CODEX_SECRETS[1], "access_token": CODEX_SECRETS[2],
                               "refresh_token": CODEX_SECRETS[3], "account_id": CODEX_SECRETS[4]}})
    )
    monkeypatch.setenv("CODEX_HOME", str(home))
    return home


def answer_with(monkeypatch, process):
    calls = []

    def run(argv, **kwargs):
        calls.append({"argv": argv, **kwargs})
        return process

    monkeypatch.setattr(harness, "run_process", run)
    return calls


def test_doctor_shows_the_route_the_programs_and_the_logins(capsys, monkeypatch, programs, codex_home):
    claude, codex = programs
    monkeypatch.setenv("ANTHROPIC_API_KEY", SECRET)
    calls = answer_with(monkeypatch, Process(0, CLAUDE_STATUS, ""))
    assert cli.run(["doctor"]) == 0
    captured = capsys.readouterr()
    out = captured.out
    assert "route: harness (hidden model calls run through Claude Code and Codex on your own plans: no API key, no dollar bill)" in out
    assert 'change it with route.default = "harness" or "api" in' in out
    assert f"harness runs start in an empty folder, with hooks off and no saved transcript: {harness_cwd()} (a call stops after 600 s)" in out
    assert f"  claude: {claude}  (from settings)\n    login: signed in with your claude.ai plan, plan max\n" in out
    assert f"  codex: {codex}  (from settings)\n    login: auth_mode chatgpt\n" in out
    # a local command only, run as a call would run it: on the plan login, never on a key
    (call,) = calls
    assert call["argv"] == [str(claude), "auth", "status"] and "ANTHROPIC_API_KEY" not in call["env"]
    for secret in (EMAIL, "org-123", "Some Org", SECRET, *CODEX_SECRETS):
        assert secret not in out and secret not in captured.err


def test_doctor_says_what_is_signed_out_and_how_to_sign_in(capsys, monkeypatch, programs):
    claude, _ = programs
    answer_with(monkeypatch, Process(1, '{"loggedIn": false, "authMethod": "none"}', ""))
    assert cli.run(["doctor"]) == 0
    out = capsys.readouterr().out
    assert f"    login: not signed in; sign in once with `{cli.sign_in_command(claude)}`" in out
    assert "    login: no auth.json; use `codex login status` to check the active credential store." in out
    assert "`codex login --device-auth`" in out


def test_doctor_says_when_claude_code_cannot_say_whether_it_is_signed_in(capsys, monkeypatch, programs):
    def timed_out(argv, **kwargs):
        raise subprocess.TimeoutExpired(argv, 30)

    monkeypatch.setattr(harness, "run_process", timed_out)
    assert cli.run(["doctor"]) == 0
    assert "    login: unknown (`auth status` did not answer)" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("status", "shown"),
    [
        ('{"loggedIn": true, "authMethod": "api_key"}', "signed in with an API key, not your plan: calls would be billed to the key"),
        ('{"loggedIn": true, "authMethod": "api_key_helper"}', "signed in with an API key helper, not your plan"),
        ('{"loggedIn": true, "authMethod": "third_party"}', "signed in with a cloud provider, not your plan"),
        ('{"loggedIn": true, "authMethod": "oauth_token"}', "signed in with an OAuth token for your plan"),
        ('{"loggedIn": true}', "signed in\n"),
    ],
)
def test_doctor_warns_when_the_login_is_not_the_plan(capsys, monkeypatch, programs, status, shown):
    answer_with(monkeypatch, Process(0, status, ""))
    assert cli.run(["doctor"]) == 0
    assert f"    login: {shown}" in capsys.readouterr().out


def test_doctor_says_when_a_program_is_not_found(capsys):
    assert cli.run(["doctor"]) == 0  # nothing is installed in the isolated environment
    out = capsys.readouterr().out
    assert "  claude: not found (Claude Code was not found: put `claude` on PATH or set harness.claude_binary in" in out
    assert "  codex: not found (Codex was not found: put `codex` on PATH or set harness.codex_binary in" in out
    assert "login:" not in out  # no program to ask, and the Codex login is only asked of a Codex that is there


def test_doctor_shows_the_time_limit_from_settings(capsys):
    write_settings("[harness]\ntimeout_s = 90\n")
    assert cli.run(["doctor"]) == 0
    assert "(a call stops after 90 s)" in capsys.readouterr().out


def test_doctor_with_an_unknown_route_fails_plainly(capsys):
    write_settings('[route]\ndefault = "cloud"\n')
    assert cli.run(["doctor"]) == 1
    assert "error: route 'cloud' is not one of harness, api" in capsys.readouterr().err


def test_a_run_with_an_unknown_route_is_reported_plainly_not_as_a_traceback(capsys):
    write_settings('[route]\ndefault = "cloud"\n')
    assert stub_run("--limit", "2", "--run-id", "bad-route", dataset="pilot", systems="B1") == 1
    assert "error: route 'cloud' is not one of harness, api" in capsys.readouterr().err


def test_filevault_status_reads_fdesetup(monkeypatch):
    monkeypatch.undo()  # the autouse fixture replaced it
    ok = subprocess.CompletedProcess([], 0, stdout="FileVault is Off.\n", stderr="")
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: ok)
    assert cli.filevault_status() == "FileVault is Off."

    def gone(*a, **k):
        raise FileNotFoundError

    monkeypatch.setattr(subprocess, "run", gone)
    assert cli.filevault_status().startswith("unknown")


def test_main_exits_with_the_command_status(capsys):
    with pytest.raises(SystemExit) as stop:
        cli.main(["doctor"])
    assert stop.value.code == 0
    assert "northstar" in capsys.readouterr().out


def test_the_package_entry_point_runs_the_cli(capsys, monkeypatch):
    monkeypatch.setattr("sys.argv", ["northstar", "doctor"])
    with pytest.raises(SystemExit) as stop:
        northstar_agent_memory.main()
    assert stop.value.code == 0


# --- models check ------------------------------------------------------------------------------------------


def test_models_check_lists_what_a_key_reaches(capsys, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", SECRET)
    monkeypatch.setattr(cli, "model_ids", lambda family: ["claude-opus-5-5", "claude-x"] if family == "anthropic" else ["gpt-a"])
    assert cli.run(["models", "check"]) == 0
    out = capsys.readouterr().out
    assert "anthropic: 2 models reachable" in out and "claude-opus-5-5  <- configured for answerer" in out
    assert "openai: 1 models reachable" in out and "gpt-a" in out
    assert "Nothing was changed" in out and SECRET not in out
    assert not (data_root() / "settings.toml").exists()


def test_models_check_says_when_a_key_is_missing(capsys):
    assert cli.run(["models", "check", "--family", "openai"]) == 1
    out = capsys.readouterr().out
    assert "openai: no key" in out and "northstar-openai" in out and "OPENAI_API_KEY" in out


def test_models_check_warns_about_a_configured_model_that_is_not_listed(capsys, monkeypatch):
    monkeypatch.setattr(cli, "model_ids", lambda family: ["claude-haiku-5-5"])
    cli.run(["models", "check", "--family", "anthropic"])
    assert "WARNING: claude-opus-5-5 is configured for" in capsys.readouterr().out


def test_models_check_never_prints_an_error_message(capsys, monkeypatch):
    class AuthError(Exception):
        status_code = 401

    def fail(family):
        raise AuthError(f"Incorrect API key provided: {SECRET}")

    monkeypatch.setattr(cli, "model_ids", fail)
    assert cli.run(["models", "check", "--family", "anthropic"]) == 1
    out = capsys.readouterr().out
    assert "AuthError, HTTP 401" in out and SECRET not in out


# --- eval lme prepare --------------------------------------------------------------------------------------


def test_prepare_verifies_selects_and_writes_the_manifest(tiny_selection, capsys):
    manifest = json.loads((eval_root() / "lme_manifest.json").read_text())
    assert len(manifest["dev"]) == 5 and manifest["test"] == []
    assert manifest["meta"]["sha256"] == lme.sha256_of(TINY) and manifest["meta"]["file"].endswith("lme_tiny.json")
    assert manifest["meta"]["seed"] == northstar_config.load()["eval"]["seed"]


def test_the_test_split_loads_too(tiny_selection, no_port, capsys):
    args = ["eval", "run", "--dataset", "lme", "--split", "test", "--answerer-family", "anthropic", "--judge-family", "openai", "--dry-run"]
    assert cli.run(args) == 1  # the tiny selection has no test items; loading the manifest still works
    assert "split has no items" in capsys.readouterr().err


def test_prepare_prints_counts_by_type(monkeypatch, capsys):
    monkeypatch.setitem(lme.SHA256, TINY.name, lme.sha256_of(TINY))
    settings = data_root() / "settings.toml"
    settings.parent.mkdir(parents=True)
    settings.write_text("[eval.longmemeval]\nper_type_dev = 1\nper_type_test = 0\nabstention_dev = 1\nabstention_test = 0\n")
    assert cli.run(["eval", "lme", "prepare", "--file", str(TINY)]) == 0
    out = capsys.readouterr().out
    assert "checksum matches" in out and "dev: 5 items" in out and "knowledge-update (abstention) 1" in out


def test_prepare_refuses_a_file_that_is_not_the_published_one(capsys):
    assert cli.run(["eval", "lme", "prepare", "--file", str(TINY)]) == 1  # no checksum is published for this name
    assert "no published checksum" in capsys.readouterr().err
    assert not (eval_root() / "lme_manifest.json").exists()


def test_prepare_refuses_a_changed_file(tmp_path, monkeypatch, capsys):
    changed = tmp_path / lme.S_FILE
    changed.write_bytes(b"[]")
    assert cli.run(["eval", "lme", "prepare", "--file", str(changed)]) == 1
    assert "is not the published" in capsys.readouterr().err


def test_prepare_needs_a_file(capsys, tmp_path):
    assert cli.run(["eval", "lme", "prepare", "--file", str(tmp_path / "missing.json")]) == 1
    assert "is not a file" in capsys.readouterr().err


# --- eval run: the dry run -----------------------------------------------------------------------------------


def test_a_dry_run_prints_the_estimate_and_calls_no_model(tiny_selection, no_port, capsys):
    args = ["eval", "run", "--dataset", "lme", "--split", "dev", "--answerer-family", "anthropic", "--judge-family", "openai", "--dry-run"]
    assert cli.run(args) == 0
    out = capsys.readouterr().out
    assert "dry run: 5 lme dev items, systems none, B0, B1, B2, B3, B4; no model is called" in out
    for system in runner.SYSTEMS:
        assert f"\n{system} " in out
    assert "not priced" not in out  # both families have models and prices
    assert not (eval_root() / "runs").exists()


def test_a_dry_run_says_which_models_have_no_price(tiny_selection, no_port, capsys):
    write_settings('[models.openai]\njudge = ""\n')
    args = ["eval", "run", "--dataset", "lme", "--split", "dev", "--answerer-family", "anthropic", "--judge-family", "openai", "--dry-run"]
    assert cli.run(args) == 0
    assert "not priced: openai judge: no model configured" in capsys.readouterr().out


def test_a_dry_run_on_the_pilot_warns_when_over_budget(no_port, capsys):
    args = ["eval", "run", "--dataset", "pilot", "--systems", "B0", "--answerer-family", "anthropic", "--judge-family", "anthropic",
            "--allow-same-family", "--dry-run", "--budget-usd", "0.0001"]
    assert cli.run(args) == 0
    out = capsys.readouterr().out
    assert "59 pilot dev items" in out and "more than the run budget of $0.00" in out


def test_a_dry_run_honours_limit(no_port, capsys):
    args = ["eval", "run", "--dataset", "pilot", "--systems", "B1", "--answerer-family", "stub", "--judge-family", "stub",
            "--allow-same-family", "--limit", "7", "--dry-run"]
    assert cli.run(args) == 0
    assert "7 pilot dev items" in capsys.readouterr().out


def test_the_family_rule_holds_on_the_command_line(no_port, capsys):
    args = ["eval", "run", "--dataset", "pilot", "--answerer-family", "openai", "--judge-family", "openai", "--dry-run"]
    assert cli.run(args) == 1
    assert "family rule" in capsys.readouterr().err


def test_bad_input_is_reported_plainly(no_port, capsys):
    base = ["eval", "run", "--dataset", "lme", "--answerer-family", "anthropic", "--judge-family", "openai", "--dry-run"]
    assert cli.run(base) == 1
    assert "eval lme prepare" in capsys.readouterr().err
    assert cli.run([*base[:-1], "--systems", "B7", "--dry-run"]) == 1  # the systems are checked after the data
    assert cli.run(["eval", "run", "--dataset", "pilot", "--split", "test", "--answerer-family", "anthropic",
                    "--judge-family", "openai", "--dry-run"]) == 1
    assert "development set" in capsys.readouterr().err


# --- eval run: end to end ---------------------------------------------------------------------------------------


def stub_run(*extra, dataset="lme", systems="B1,B3,B4"):
    return cli.run(["eval", "run", "--dataset", dataset, "--systems", systems, "--answerer-family", "stub", "--judge-family", "stub",
                    "--allow-same-family", *extra])


def test_a_run_writes_results_resumes_and_reports(tiny_selection, ports, capsys):
    assert stub_run("--run-id", "tiny1", "--workers", "2", "--budget-usd", "1.5") == 0
    out = capsys.readouterr().out
    assert "15 answered, 15 judged, 0 already done, 0 failed" in out
    run_dir = eval_root() / "runs" / "tiny1"
    assert f"results: {run_dir}" in out
    assert ports.seen == [{"run_id": "tiny1", "mode": "record", "budget": 1.5}]
    assert len(runner.load_predictions(run_dir)) == len(runner.load_judgements(run_dir)) == 15

    calls = len(ports.calls)
    assert stub_run("--run-id", "tiny1") == 0
    assert "0 answered, 0 judged, 15 already done" in capsys.readouterr().out
    assert len(ports.calls) == calls

    assert cli.run(["eval", "report", "--run", "tiny1"]) == 0
    report_out = capsys.readouterr().out
    assert "# Run tiny1" in report_out and "| B3 |" in report_out and "Provisional" in report_out
    assert (run_dir / "report.md").exists() and (run_dir / "report.json").exists()
    assert cli.run(["eval", "report", "--run", str(run_dir)]) == 0


def test_a_run_on_the_pilot_asks_each_probe_at_its_checkpoint(ports, capsys):
    assert stub_run("--limit", "4", "--run-id", "pilot1", dataset="pilot", systems="B1,B3") == 0
    assert "8 answered, 8 judged" in capsys.readouterr().out
    run_json = runner.load_run(eval_root() / "runs" / "pilot1")
    assert run_json["dataset"] == "scenario:pilot" and len(run_json["items"]) == 4


def test_replay_only_asks_for_a_port_that_never_calls_a_model(tiny_selection, ports):
    stub_run("--replay-only", "--run-id", "tiny2", systems="B1")
    assert ports.seen[0]["mode"] == "replay"


def test_a_stopped_run_says_how_to_resume(tiny_selection, monkeypatch, capsys):
    from northstar_agent_memory.models.port import BudgetExceeded

    def broke(req):
        raise BudgetExceeded("the run budget is used")

    monkeypatch.setattr(cli, "build_port", lambda config, **k: StubModel(broke))
    assert stub_run("--run-id", "tiny3", "--workers", "1", systems="B1") == 2
    out = capsys.readouterr().out
    assert "stopped early: BudgetExceeded" in out and "--run-id tiny3" in out


def test_a_missing_model_is_an_error_not_a_traceback(tiny_selection, ports, capsys):
    write_settings('[models.openai]\njudge = ""\n')
    args = ["eval", "run", "--dataset", "lme", "--answerer-family", "anthropic", "--judge-family", "openai"]
    assert cli.run(args) == 1
    assert "no model is configured for openai.judge" in capsys.readouterr().err
    assert ports.calls == []


# --- eval judge-check ---------------------------------------------------------------------------------------------


def test_judge_check_runs_and_saves_its_result(tiny_selection, ports, capsys):
    args = ["eval", "judge-check", "--judge-family", "stub", "--generator-family", "anthropic", "--n", "4", "--run-id", "chk1"]
    code = cli.run(args)
    captured = capsys.readouterr()
    out = captured.out
    assert not captured.err, captured.err
    saved = json.loads((eval_root() / "runs" / "chk1" / runner.JUDGE_CHECK_FILE).read_text())
    assert (code == 0) == saved["passed"]
    assert "judge check chk1: stub judge on anthropic answers, 4 items" in out and "wrong answers" in out
    assert "95% upper bound" in out and "at least 60 wrong answers needed" in out
    assert "INSUFFICIENT: " in out  # four items cannot give 60 wrong answers; the generic stub judge also accepts them all
    assert code == 1 and saved["passed"] is False and saved["result"] == "insufficient"
    assert saved["judge_model"] == "stub-judge" and saved["prompt_hash"] == jd.prompt_hash() and saved["judge_batch_size"] == 8


def test_judge_check_obeys_the_family_rule(no_port, capsys):
    assert cli.run(["eval", "judge-check", "--judge-family", "openai", "--generator-family", "openai", "--dataset", "pilot"]) == 1
    assert "another family" in capsys.readouterr().err


# --- eval normal-use ----------------------------------------------------------------------------------------------


def test_normal_use_writes_a_report_with_no_model_call(no_port, tmp_path, capsys):
    out_file = tmp_path / "nu" / "report.json"
    assert cli.run(["eval", "normal-use", "--projects-dir", str(CLAUDE_CODE), "--out", str(out_file)]) == 0
    out = capsys.readouterr().out
    assert "no model was called" in out and f"written to {out_file}" in out
    data = json.loads(out_file.read_text())
    assert data["window"]["sessions"] == 6 and data["weeks"]


def test_normal_use_writes_under_the_data_root_by_default(no_port, capsys):
    assert cli.run(["eval", "normal-use", "--projects-dir", str(CLAUDE_CODE), "--since", "2026-01-01"]) == 0
    files = list((eval_root() / "normal_use").glob("claude-code-*.json"))
    assert len(files) == 1


def test_normal_use_needs_a_folder(no_port, tmp_path, capsys):
    assert cli.run(["eval", "normal-use", "--projects-dir", str(tmp_path / "nope")]) == 1
    assert "is not a folder" in capsys.readouterr().err


def test_report_for_an_unknown_run_fails_plainly(capsys):
    assert cli.run(["eval", "report", "--run", "nothing-here"]) == 1
    assert "run.json is missing" in capsys.readouterr().err


# --- systems -----------------------------------------------------------------------------------------------------


def test_the_default_systems_hold_none_and_b3(no_port, capsys):
    run_parser = cli.build_parser().parse_args(["eval", "run", "--dataset", "pilot", "--answerer-family", "stub", "--judge-family", "stub"])
    assert cli.parse_systems(run_parser.systems) == ["none", "B0", "B1", "B2", "B3", "B4"]
    assert cli.parse_systems("b3, NONE ,b1,B3") == ["B3", "none", "B1"]  # one spelling each, no repeats
    with pytest.raises(cli.CliError, match="some of none, B0"):
        cli.parse_systems("B7")


# --- held-out ----------------------------------------------------------------------------------------------------


@pytest.fixture
def clean_tree(monkeypatch):
    monkeypatch.setattr(runner, "git_state", lambda: ("c0ffee0123", False))


def write_judge_check(name="chk0", **edits):
    meta = {"judge_model": "stub-judge", "n_positives": 70, "n_negatives": 70, "true_accept_rate": 1.0, "false_accept_rate": 0.0,
            "false_accept_upper95": 0.05, "false_accept_by_kind": {"vague": 0.0}, "n_by_kind": {"vague": 70}}
    check = {"judge_family": "stub", "generator_family": "anthropic", "judge_model": "stub-judge", "prompt_hash": jd.prompt_hash(),
             "bar": 0.1, "passed": True, "result": "passed", "checked_at": "2026-10-28T10:00:00+00:00", "meta": meta, **edits}
    runner.write_json(eval_root() / "runs" / name / runner.JUDGE_CHECK_FILE, check)


def held_out_args(*extra, split="test", systems="B1,B3"):
    return ["eval", "run", "--dataset", "lme", "--split", split, "--systems", systems, "--answerer-family", "stub",
            "--judge-family", "stub", "--allow-same-family", *extra]


def test_a_run_on_the_test_split_needs_held_out(tiny_test_selection, no_port, capsys):
    assert cli.run(held_out_args("--run-id", "h0")) == 1
    err = capsys.readouterr().err
    assert "needs --held-out" in err and "clean git work tree" in err
    assert not (eval_root() / "runs" / "h0").exists()


def test_a_dry_run_on_the_test_split_needs_no_flag(tiny_test_selection, no_port, capsys):
    assert cli.run(held_out_args("--dry-run")) == 0
    assert "5 lme test items" in capsys.readouterr().out


def test_held_out_goes_only_with_the_test_split(tiny_selection, no_port, capsys):
    assert cli.run(held_out_args("--held-out", split="dev")) == 1
    assert "--held-out goes with --split test" in capsys.readouterr().err


def test_a_held_out_run_needs_a_clean_tree_and_a_passing_judge_check(tiny_test_selection, ports, monkeypatch, capsys):
    write_judge_check()
    monkeypatch.setattr(runner, "git_state", lambda: ("c0ffee0123", True))
    assert cli.run(held_out_args("--held-out", "--run-id", "h1")) == 1
    assert "clean git work tree" in capsys.readouterr().err
    monkeypatch.setattr(runner, "git_state", lambda: ("c0ffee0123", False))
    write_judge_check(prompt_hash="0" * 16)
    (eval_root() / "runs" / "chk0" / runner.JUDGE_CHECK_FILE).unlink()
    write_judge_check("chk1", passed=False)
    assert cli.run(held_out_args("--held-out", "--run-id", "h1")) == 1
    assert "no passing judge check" in capsys.readouterr().err
    assert ports.calls == [] and not (eval_root() / runner.HELD_OUT_LEDGER).exists()


def test_a_held_out_run_is_logged_and_keeps_its_check(tiny_test_selection, ports, clean_tree, capsys):
    write_judge_check()
    assert cli.run(held_out_args("--held-out", "--run-id", "h2")) == 0
    out = capsys.readouterr().out
    assert "10 answered, 10 judged" in out and "held-out ledger" in out
    run_dir = eval_root() / "runs" / "h2"
    run_json = runner.load_run(run_dir)
    assert run_json["held_out"] is True and run_json["fingerprint"]["git_commit"] == "c0ffee0123"
    assert (run_dir / runner.JUDGE_CHECK_FILE).exists()
    (entry,) = runner.read_jsonl(eval_root() / runner.HELD_OUT_LEDGER)
    assert entry["run_id"] == "h2" and entry["systems"] == ["B1", "B3"] and entry["split"] == "test"
    assert cli.run(["eval", "report", "--run", "h2"]) == 0
    assert "held-out run, code c0ffee0123" in capsys.readouterr().out


# --- privacy ------------------------------------------------------------------------------------------------------


@pytest.fixture
def repo(tmp_path):
    """A folder that is a git work tree: it holds a .git."""
    root = tmp_path / "repo"
    (root / ".git").mkdir(parents=True)
    return root


def test_a_path_in_a_git_work_tree_is_found_even_when_it_does_not_exist(repo, tmp_path):
    assert cli.inside_git_work_tree(repo) and cli.inside_git_work_tree(repo / "a" / "b" / "report.json")
    assert not cli.inside_git_work_tree(tmp_path / "elsewhere" / "report.json")
    linked = tmp_path / "linked"  # a linked work tree holds a .git file
    linked.mkdir()
    (linked / ".git").write_text("gitdir: /somewhere/else\n")
    assert cli.inside_git_work_tree(linked / "sub")
    (repo / "link").symlink_to(tmp_path)  # a path is judged after it is resolved
    assert not cli.inside_git_work_tree(repo / "link" / "elsewhere")
    assert cli.inside_git_work_tree(tmp_path / "elsewhere" / ".." / "repo" / "x")


def test_normal_use_refuses_an_out_path_in_a_git_work_tree(no_port, repo, capsys):
    out_file = repo / "docs" / "usage.json"
    assert cli.run(["eval", "normal-use", "--projects-dir", str(CLAUDE_CODE), "--out", str(out_file)]) == 1
    err = capsys.readouterr().err
    assert "inside a git work tree" in err and "--allow-repo-path" in err
    assert not out_file.exists()
    assert cli.run(["eval", "normal-use", "--projects-dir", str(CLAUDE_CODE), "--out", str(out_file), "--allow-repo-path"]) == 0
    assert out_file.exists()


def test_normal_use_refuses_the_data_root_inside_a_git_work_tree(no_port, repo, monkeypatch, capsys):
    monkeypatch.setenv("NORTHSTAR_HOME", str(repo / "home"))
    assert cli.run(["eval", "normal-use", "--projects-dir", str(CLAUDE_CODE)]) == 1
    assert "inside a git work tree" in capsys.readouterr().err
    assert not (repo / "home").exists()


def test_a_report_path_in_a_git_work_tree_is_refused(repo, capsys):
    run_dir = repo / "run"
    runner.write_json(run_dir / runner.RUN_FILE, {"run_id": "x"})
    assert cli.run(["eval", "report", "--run", str(run_dir)]) == 1
    assert "inside a git work tree" in capsys.readouterr().err
    assert not (run_dir / "report.md").exists()


def test_a_run_folder_in_a_git_work_tree_is_refused(repo, monkeypatch, capsys):
    monkeypatch.setenv("NORTHSTAR_HOME", str(repo / "home"))
    monkeypatch.setattr(cli, "build_port", lambda *a, **k: pytest.fail("a port was built"))
    assert stub_run("--run-id", "r", "--limit", "2", dataset="pilot") == 1
    assert "inside a git work tree" in capsys.readouterr().err
    assert not (repo / "home").exists()


def test_normal_use_refuses_the_home_folder(no_port, tmp_path, monkeypatch, capsys):
    home = tmp_path / "home"
    (home / "Library").mkdir(parents=True)
    (home / "Library" / "notes.jsonl").write_text("{}\n")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    assert cli.run(["eval", "normal-use", "--projects-dir", str(home)]) == 1
    err = capsys.readouterr().err
    assert "whole home folder" in err
    assert cli.run(["eval", "normal-use", "--projects-dir", "~"]) == 1
    assert cli.run(["eval", "normal-use", "--projects-dir", "/"]) == 1
    capsys.readouterr()
    assert cli.run(["eval", "normal-use", "--projects-dir", str(home / "Library"), "--out", str(tmp_path / "o.json")]) == 0  # a folder below it is fine


def test_normal_use_says_how_many_transcript_files_before_it_reads(no_port, tmp_path, monkeypatch, capsys):
    from northstar_agent_memory.eval import normal_use

    def fail(*a, **k):
        assert f"{len(list(CLAUDE_CODE.rglob('*.jsonl')))} transcript files" in capsys.readouterr().out  # printed before reading
        raise RuntimeError("stop here")

    monkeypatch.setattr(normal_use, "analyse", fail)
    with pytest.raises(RuntimeError):
        cli.run(["eval", "normal-use", "--projects-dir", str(CLAUDE_CODE), "--out", str(tmp_path / "o.json")])


def test_normal_use_with_no_transcripts_is_an_error(no_port, tmp_path, capsys):
    (tmp_path / "empty").mkdir()
    assert cli.run(["eval", "normal-use", "--projects-dir", str(tmp_path / "empty")]) == 1
    captured = capsys.readouterr()
    assert "0 transcript files" in captured.out and "no transcript files" in captured.err


def test_the_gitignore_keeps_personal_files_out_of_a_commit():
    ignore = (Path(__file__).parent.parent / ".gitignore").read_text().splitlines()
    for pattern in ("*.sqlite", "*.sqlite-wal", "*.sqlite-shm", "runs/", "normal_use/", "settings.toml"):
        assert pattern in ignore


def test_a_plan_limit_stops_a_run_on_the_harness_route_cleanly_and_says_how_to_resume(tiny_selection, monkeypatch, capsys, programs):
    limit = json.dumps(
        {"type": "result", "subtype": "success", "is_error": True, "result": "You've hit your session limit · resets 3pm",
         "stop_reason": None, "session_id": "s", "total_cost_usd": 0, "usage": {}, "modelUsage": {}, "uuid": "u"}
    )
    calls = answer_with(monkeypatch, Process(1, limit, ""))
    args = ["eval", "run", "--dataset", "lme", "--systems", "B1", "--answerer-family", "anthropic", "--judge-family", "openai",
            "--workers", "1", "--run-id", "limit1"]
    assert cli.run(args) == 2
    out = capsys.readouterr().out
    assert "stopped early: PlanLimitReached: Claude Code: your plan or workspace refused the call for usage or spend" in out
    assert "resume with: northstar eval run ... --run-id limit1" in out
    assert len(calls) == 1 and calls[0]["argv"][0] == str(programs[0])  # the first refusal ended the run: nothing else was tried
    from northstar_agent_memory.models.budget import CostLedger

    assert CostLedger(eval_root() / "cost-ledger.sqlite").entries() == []  # a refused call used no tokens


# --- capture -----------------------------------------------------------------------------------------------
# Every folder, session and settings file below is invented and lives under tmp_path; no test names the real
# ~/.claude, and the data root is the throwaway one from conftest.

from datetime import datetime, timezone

from northstar_agent_memory.capture import install as capture_install
from northstar_agent_memory.capture import spool
from northstar_agent_memory.core.history import SQLiteHistoryStore

SESSION_ID = "5e55a0a0-0000-4000-8000-000000000001"
NOW = datetime(2026, 3, 2, 9, 0, 0, tzinfo=timezone.utc).timestamp()
PROMPT = "Keep the 1-minute readings for 7 days, please."
REPLY = "Done: older readings become hourly averages."


@pytest.fixture
def cap(tmp_path):
    """An invented personal folder with a repository in it, an invented work folder, and the settings that name the first."""
    personal = tmp_path / "personal"
    repo = personal / "energy-dash"
    (repo / ".git").mkdir(parents=True)
    work = tmp_path / "work" / "billing"
    work.mkdir(parents=True)
    write_settings(f'[capture]\npersonal_paths = [{json.dumps(str(personal))}]\n')
    settings = tmp_path / "claude-home" / "settings.json"  # stands in for ~/.claude/settings.json
    settings.parent.mkdir()
    return type("Cap", (), {"personal": personal, "repo": repo, "work": work, "settings": settings, "tmp": tmp_path})


def spooled(cap, event, at, session=SESSION_ID, cwd=None, **payload):
    spool.append(spool.make_record(event, session, payload, cwd=str(cwd or cap.repo), now=NOW + at))


def a_session_in_the_spool(cap):
    spooled(cap, "SessionStart", 0, source="startup", model="claude-opus-5-5")
    spooled(cap, "UserPromptSubmit", 5, prompt=PROMPT)
    spooled(cap, "Stop", 20, last_assistant_message=REPLY)


def lines_of(path, *rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    return path


def transcript_rows(cwd, session=SESSION_ID):
    def when(n):
        return f"2026-03-02T09:00:{n:02d}.000Z"

    base = {"isSidechain": False, "cwd": str(cwd), "sessionId": session}
    return [
        {**base, "type": "user", "uuid": f"{session[:4]}-1", "timestamp": when(1), "message": {"role": "user", "content": PROMPT}},
        {**base, "type": "assistant", "uuid": f"{session[:4]}-2", "timestamp": when(2),
         "message": {"id": "msg_1", "role": "assistant", "model": "claude-opus-5-5", "content": [{"type": "text", "text": REPLY}],
                     "usage": {"input_tokens": 1, "output_tokens": 1}}},
    ]


def history_counts():
    with SQLiteHistoryStore() as store:
        return tuple(store.conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("source", "message"))


def run_capture(*args):
    return cli.run(["capture", *args])


# status


def test_status_on_a_fresh_machine_says_what_is_missing_and_creates_nothing(capsys):
    assert run_capture("status") == 0
    out = capsys.readouterr().out
    assert "personal folders: none set, so nothing is captured" in out
    assert "hooks: not installed" in out
    assert "spool: 0 records waiting" in out
    assert "ingester: not running; last ingest never" in out
    assert "history.db: no history yet" in out and "capture log, last error: none" in out
    assert not (data_root() / "spool").exists() and not (data_root() / "capture").exists() and not (data_root() / "history.db").exists()


def test_status_shows_the_spool_the_oldest_record_and_no_chat_text(cap, capsys):
    a_session_in_the_spool(cap)
    assert run_capture("status") == 0
    out = capsys.readouterr().out
    assert f"personal folders (1): {cap.personal.resolve()}" in out
    assert "spool: 3 records waiting, the oldest from 2026-03-02T09:00:00.000Z (1 files," in out
    assert PROMPT not in out and REPLY not in out


def test_status_after_an_ingest_counts_sources_and_messages_and_dates_the_last_ingest(cap, capsys):
    a_session_in_the_spool(cap)
    assert run_capture("ingest") == 0
    assert "ingested 3 records: 2 messages, 1 new sources" in capsys.readouterr().out
    assert run_capture("status") == 0
    out = capsys.readouterr().out
    assert "spool: 0 records waiting" in out and "last ingest never" not in out
    assert "history.db: 1 sources, 2 messages" in out and "claude-code: 1 sources, 2 messages" in out
    assert PROMPT not in out


def test_status_shows_the_last_error_in_the_capture_log(cap, capsys):
    spool.log("hook", "ValueError: no good", level="error")
    spool.log("ingest", "all fine", level="info")
    assert run_capture("status") == 0
    assert "capture log, last error: " in (out := capsys.readouterr().out) and "ValueError: no good" in out and "all fine" not in out


def test_status_says_when_an_ingester_holds_the_lock(cap, capsys):
    fd = spool.try_lock(spool.lock_path())
    try:
        assert run_capture("status") == 0
    finally:
        spool.unlock(fd)
    assert "ingester: running now" in capsys.readouterr().out


def test_status_counts_unreadable_spool_lines(cap, capsys):
    a_session_in_the_spool(cap)
    with next(iter(spool.spool_files())).open("ab") as fh:
        fh.write(b"not a record\n")
    run_capture("status")
    assert "1 unreadable lines" in capsys.readouterr().out


# install and uninstall: a settings file


def test_install_needs_a_path_and_never_defaults_to_the_real_settings(capsys):
    with pytest.raises(SystemExit):
        cli.run(["capture", "install"])
    with pytest.raises(SystemExit):
        cli.run(["capture", "install", "--settings", "a", "--plugin-dir", "b"])
    with pytest.raises(SystemExit):
        cli.run(["capture", "uninstall"])
    src = Path(cli.__file__).read_text() + Path(capture_install.__file__).read_text()
    assert ".claude/settings" not in src and "Path.home" not in Path(capture_install.__file__).read_text()


def test_a_dry_run_install_prints_what_would_change_and_writes_nothing(cap, capsys):
    original = json.dumps({"model": "opus", "env": {"A": "1"}}, indent=2) + "\n"
    cap.settings.write_text(original)
    assert run_capture("install", "--settings", str(cap.settings), "--dry-run") == 0
    out = capsys.readouterr().out
    assert "dry run: nothing is written" in out and f"settings file: {cap.settings}" in out
    for name in capture_install.EVENTS:
        assert f"add    {name}:" in out
    assert "backup:" in out and "no other key in the settings file changes" in out
    assert cap.settings.read_text() == original and not list(cap.settings.parent.glob("*backup*"))
    assert capture_install.recorded_installs() == []


def test_install_merges_keeps_a_backup_records_it_and_status_sees_it(cap, capsys):
    original = json.dumps({"model": "opus", "env": {"A": "1"}, "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "/x/notify"}]}]}}, indent=2) + "\n"
    cap.settings.write_text(original)
    assert run_capture("install", "--settings", str(cap.settings)) == 0
    out = capsys.readouterr().out
    assert "check: " in out and "starts the hook" in out and "installed: new Claude Code sessions run the hooks" in out
    data = json.loads(cap.settings.read_text())
    assert data["model"] == "opus" and data["env"] == {"A": "1"} and data["hooks"]["Stop"][0]["hooks"][0]["command"] == "/x/notify"
    assert set(capture_install.northstar_events(data)) == set(capture_install.EVENTS)
    (backup,) = cap.settings.parent.glob("settings.json.northstar-backup-*")
    assert backup.read_text() == original
    assert run_capture("status") == 0
    out = capsys.readouterr().out
    assert f"hooks: settings {cap.settings.resolve()}: all {len(capture_install.EVENTS)} events" in out


def test_a_second_install_says_so_and_changes_nothing(cap, capsys):
    run_capture("install", "--settings", str(cap.settings))
    first = cap.settings.read_text()
    capsys.readouterr()
    assert run_capture("install", "--settings", str(cap.settings)) == 0
    assert "already installed: nothing changed" in capsys.readouterr().out
    assert cap.settings.read_text() == first and not list(cap.settings.parent.glob("*backup*"))


def test_install_into_invalid_json_is_refused_plainly(cap, capsys):
    cap.settings.write_text("{oops")
    assert run_capture("install", "--settings", str(cap.settings)) == 1
    err = capsys.readouterr().err
    assert err.startswith("error: ") and "not valid JSON" in err and "Traceback" not in err
    assert cap.settings.read_text() == "{oops" and capture_install.recorded_installs() == []


def test_an_install_whose_command_does_not_start_is_refused_but_a_dry_run_still_shows_the_plan(cap, capsys, monkeypatch):
    monkeypatch.setattr(capture_install, "check_command", lambda python, timeout_s=20.0: (False, "the interpreter is gone"))
    assert run_capture("install", "--settings", str(cap.settings)) == 1
    captured = capsys.readouterr()
    assert "check FAILED: the interpreter is gone" in captured.out and "does not start" in captured.err
    assert not cap.settings.exists()
    assert run_capture("install", "--settings", str(cap.settings), "--dry-run") == 0
    assert "add    Stop:" in capsys.readouterr().out and not cap.settings.exists()


def test_the_hook_command_in_the_file_is_the_project_interpreter_with_no_uv(cap):
    run_capture("install", "--settings", str(cap.settings))
    entries = [h for hooks in capture_install.northstar_events(json.loads(cap.settings.read_text())).values() for h in hooks]
    assert {e["command"] for e in entries} == {capture_install.project_python()}
    assert all(Path(e["command"]).is_absolute() and e["args"][:3] == ["-P", "-m", "northstar_agent_memory.capture.hook"] for e in entries)
    assert not any("uv" in e["command"].split("/")[-1:] for e in entries)


def test_uninstall_gives_back_the_original_and_status_says_nothing_is_left(cap, capsys):
    original = json.dumps({"model": "opus", "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "/x/audit"}]}]}}, indent=2) + "\n"
    cap.settings.write_text(original)
    run_capture("install", "--settings", str(cap.settings))
    capsys.readouterr()
    assert run_capture("uninstall", "--settings", str(cap.settings), "--dry-run") == 0
    assert "dry run: nothing is written" in capsys.readouterr().out and "no Northstar hooks" not in cap.settings.read_text()
    assert capture_install.northstar_events(json.loads(cap.settings.read_text()))  # still installed
    assert run_capture("uninstall", "--settings", str(cap.settings)) == 0
    out = capsys.readouterr().out
    assert f"removed {len(capture_install.EVENTS)} Northstar hooks; nothing else in the file changed" in out
    assert "what was captured stays in history.db until you excise it" in out
    assert cap.settings.read_text() == original
    assert capture_install.recorded_installs() == []
    run_capture("status")
    assert "hooks: not installed" in capsys.readouterr().out


def test_uninstall_mentions_records_still_waiting_in_the_spool(cap, capsys):
    run_capture("install", "--settings", str(cap.settings))
    a_session_in_the_spool(cap)
    capsys.readouterr()
    run_capture("uninstall", "--settings", str(cap.settings))
    assert "3 spool records are still waiting: `northstar capture ingest` writes them" in capsys.readouterr().out


def test_uninstall_of_invalid_json_or_a_missing_file_is_an_error(cap, capsys):
    assert run_capture("uninstall", "--settings", str(cap.settings)) == 1
    assert "nothing to remove" in capsys.readouterr().err
    cap.settings.write_text("[1]")
    assert run_capture("uninstall", "--settings", str(cap.settings)) == 1
    assert cap.settings.read_text() == "[1]"


def test_status_flags_hooks_that_were_removed_by_hand_and_an_interpreter_that_is_gone(cap, capsys, monkeypatch):
    monkeypatch.setattr(capture_install, "project_python", lambda root=None: str(cap.tmp / "gone" / "python"))
    monkeypatch.setattr(capture_install, "check_command", lambda python, timeout_s=20.0: (True, "stubbed"))
    run_capture("install", "--settings", str(cap.settings))
    capsys.readouterr()
    run_capture("status")
    assert "is gone: install again" in capsys.readouterr().out
    cap.settings.write_text("{}")
    run_capture("status")
    assert "no Northstar hooks in it any more" in capsys.readouterr().out


def test_install_warns_when_no_personal_folder_is_set(cap, capsys):
    (data_root() / "settings.toml").unlink()
    run_capture("install", "--settings", str(cap.settings))
    assert "no personal folders are set, so nothing is captured yet" in capsys.readouterr().out


def test_a_plugin_install_is_refused_while_a_settings_install_has_hooks_and_nothing_is_written(cap, capsys):
    assert run_capture("install", "--settings", str(cap.settings)) == 0
    capsys.readouterr()
    folder = cap.tmp / "plugin"
    for extra in ([], ["--dry-run"]):
        assert run_capture("install", "--plugin-dir", str(folder), *extra) == 1
        captured = capsys.readouterr()
        assert "capture is already installed as a settings" in captured.err and "twice" in captured.err
        assert f"northstar capture uninstall --settings {cap.settings.resolve()}" in captured.err
        assert not folder.exists() and "check:" not in captured.out
    assert [i["kind"] for i in capture_install.recorded_installs()] == ["settings"]
    assert run_capture("uninstall", "--settings", str(cap.settings)) == 0  # take the first out, and the second is welcome
    assert run_capture("install", "--plugin-dir", str(folder)) == 0
    assert [i["kind"] for i in capture_install.recorded_installs()] == ["plugin"]


def test_a_settings_install_is_refused_while_a_plugin_has_hooks(cap, capsys):
    folder = cap.tmp / "plugin"
    assert run_capture("install", "--plugin-dir", str(folder)) == 0
    capsys.readouterr()
    before = cap.settings.exists()
    assert run_capture("install", "--settings", str(cap.settings)) == 1
    err = capsys.readouterr().err
    assert "capture is already installed as a plugin" in err and "claude plugin uninstall northstar@northstar-local" in err
    assert cap.settings.exists() == before == False
    assert [i["kind"] for i in capture_install.recorded_installs()] == ["plugin"]


def test_a_plugin_whose_hooks_are_gone_no_longer_blocks_a_settings_install(cap, capsys):
    folder = cap.tmp / "plugin"
    run_capture("install", "--plugin-dir", str(folder))
    (folder / "hooks" / "hooks.json").unlink()
    capsys.readouterr()
    assert run_capture("install", "--settings", str(cap.settings)) == 0


# install: encryption at rest (PL-3), and the stamp the hook looks for


def test_install_checks_encryption_leaves_the_stamp_and_status_and_doctor_report_it(cap, capsys):
    assert not spool.stamp_path().exists()
    run_capture("status")
    assert "encryption stamp: NOT valid, so the hooks write nothing: no encryption stamp" in capsys.readouterr().out
    assert run_capture("install", "--settings", str(cap.settings)) == 0
    out = capsys.readouterr().out
    assert "encryption at rest: " in out and f"encryption stamp written: {spool.stamp_path()}" in out
    assert spool.encryption_stamp()[0]
    run_capture("status")
    assert "encryption stamp: valid (checked " in capsys.readouterr().out
    assert cli.run(["doctor"]) == 0
    doctor = capsys.readouterr().out
    assert "encryption stamp: valid (checked " in doctor


def test_doctor_says_when_the_stamp_belongs_to_another_data_folder(cap, capsys):
    run_capture("install", "--settings", str(cap.settings))
    stamp = json.loads(spool.stamp_path().read_text())
    stamp["data_root"] = "/somewhere/else"
    spool.stamp_path().write_text(json.dumps(stamp))
    capsys.readouterr()
    assert cli.run(["doctor"]) == 0
    assert "encryption stamp: NOT valid, so the hooks write nothing: the encryption stamp is for another data folder" in capsys.readouterr().out


def test_install_is_refused_on_a_volume_that_is_not_encrypted_and_writes_nothing(cap, capsys, monkeypatch):
    from northstar_agent_memory.core import db

    def refuse(root=None):
        raise db.EncryptionRequired(f"{root} is not on an encrypted volume: turn FileVault on")

    monkeypatch.setattr(db, "require_encryption", refuse)
    folder = cap.tmp / "plugin"
    for args in (("--settings", str(cap.settings)), ("--plugin-dir", str(folder)), ("--settings", str(cap.settings), "--dry-run")):
        assert run_capture("install", *args) == 1
        err = capsys.readouterr().err
        assert "not known to be encrypted at rest" in err and "turn FileVault on" in err
    assert not cap.settings.exists() and not folder.exists() and not spool.stamp_path().exists()
    assert capture_install.recorded_installs() == []


def test_a_dry_run_install_leaves_no_stamp(cap, capsys):
    assert run_capture("install", "--settings", str(cap.settings), "--dry-run") == 0
    assert not spool.stamp_path().exists()


def test_a_failed_install_leaves_no_stamp(cap, capsys):
    cap.settings.write_text("{oops")
    assert run_capture("install", "--settings", str(cap.settings)) == 1
    assert not spool.stamp_path().exists()


def test_install_in_a_plugin_folder_is_refused_for_an_interpreter_the_marketplace_would_lose(cap, capsys, monkeypatch):
    monkeypatch.setattr(capture_install, "project_python", lambda root=None: "python")
    monkeypatch.setattr(capture_install, "check_command", lambda python, timeout_s=20.0: (True, "stubbed"))
    assert run_capture("install", "--plugin-dir", str(cap.tmp / "plugin")) == 1
    assert "absolute path of an interpreter" in capsys.readouterr().err and not (cap.tmp / "plugin").exists()


# install: a plugin folder


def test_install_to_a_plugin_folder_writes_the_files_and_prints_the_commands(cap, capsys):
    folder = cap.tmp / "northstar-plugin"
    assert run_capture("install", "--plugin-dir", str(folder), "--dry-run") == 0
    out = capsys.readouterr().out
    assert "new     hooks/hooks.json" in out and not folder.exists() and capture_install.recorded_installs() == []
    assert f"claude --plugin-dir {folder.resolve()}" in out  # the commands are shown for a dry run too
    assert run_capture("install", "--plugin-dir", str(folder)) == 0
    out = capsys.readouterr().out
    assert "plugin folder written" in out and "claude plugin install northstar@northstar-local --scope user" in out
    assert json.loads((folder / ".claude-plugin" / "plugin.json").read_text())["name"] == "northstar"
    assert set(json.loads((folder / "hooks" / "hooks.json").read_text())["hooks"]) == set(capture_install.EVENTS)
    run_capture("status")
    assert f"hooks: plugin {folder.resolve()}: all {len(capture_install.EVENTS)} events" in capsys.readouterr().out


def test_a_plugin_folder_holding_another_plugin_is_refused(cap, capsys):
    folder = cap.tmp / "p"
    lines_of(folder / ".claude-plugin" / "plugin.json", {"name": "other"})
    assert run_capture("install", "--plugin-dir", str(folder)) == 1
    assert "something other than Northstar" in capsys.readouterr().err


# ingest


def test_ingest_drains_the_spool_into_history_and_a_second_run_finds_nothing(cap, capsys):
    a_session_in_the_spool(cap)
    assert run_capture("ingest") == 0
    assert history_counts() == (1, 2)
    capsys.readouterr()
    assert run_capture("ingest") == 0
    assert "ingested 0 records: 0 messages" in capsys.readouterr().out and history_counts() == (1, 2)


def test_ingest_says_so_when_another_ingester_is_running(cap, capsys):
    a_session_in_the_spool(cap)
    fd = spool.try_lock(spool.lock_path())
    try:
        assert run_capture("ingest") == 0
    finally:
        spool.unlock(fd)
    assert "another ingester is running now; nothing done" in capsys.readouterr().out and not (data_root() / "history.db").exists()


def test_ingest_does_nothing_in_a_hidden_run(cap, capsys, monkeypatch):
    a_session_in_the_spool(cap)
    monkeypatch.setenv("NORTHSTAR_HIDDEN_RUN", "1")
    assert run_capture("ingest") == 0
    assert "one of Northstar's own runs" in capsys.readouterr().out and not (data_root() / "history.db").exists()


def test_ingest_reports_an_unencrypted_volume_plainly(cap, capsys, monkeypatch):
    a_session_in_the_spool(cap)

    def refuse(*a, **k):
        raise core_db.EncryptionRequired("the data folder is not encrypted at rest")

    monkeypatch.setattr(capture_ingest, "run", refuse)
    assert run_capture("ingest") == 1
    assert "not encrypted at rest" in capsys.readouterr().err


# backfill


def projects_folder(cap):
    """An invented folder laid out like ~/.claude/projects: one personal session, one work session, one own run."""
    root = cap.tmp / "projects"
    lines_of(root / "-p-energy-dash" / f"{SESSION_ID}.jsonl", *transcript_rows(cap.repo))
    other = "5e55a0a0-0000-4000-8000-000000000002"
    lines_of(root / "-w-billing" / f"{other}.jsonl", *transcript_rows(cap.work, other))
    return root


def test_a_backfill_dry_run_counts_sessions_in_and_out_of_scope_and_writes_nothing(cap, capsys):
    root = projects_folder(cap)
    assert run_capture("backfill", "--from", str(root), "--dry-run") == 0
    out = capsys.readouterr().out
    assert "dry run: counting only; nothing is written" in out
    assert "Backfill: 1 sessions in scope, 1 out of scope" in out
    assert "Messages: 2 would be written, 0 already stored" in out
    assert PROMPT not in out
    assert not (data_root() / "history.db").exists()
    assert not list((data_root() / "capture").glob("dry-run-*"))  # the scratch folder is removed


def test_a_backfill_dry_run_against_an_existing_history_changes_no_row(cap, capsys):
    root = projects_folder(cap)
    a_session_in_the_spool(cap)
    run_capture("ingest")
    before = history_counts()
    capsys.readouterr()
    assert run_capture("backfill", "--from", str(root), "--dry-run") == 0
    out = capsys.readouterr().out
    assert history_counts() == before == (1, 2)
    assert "1 sessions in scope" in out and "Messages: 0 would be written, 2 already stored" in out  # live capture's two turns match


def test_a_real_backfill_writes_and_a_later_dry_run_sees_it_as_stored(cap, capsys):
    root = projects_folder(cap)
    assert run_capture("backfill", "--from", str(root)) == 0
    out = capsys.readouterr().out
    assert "Backfill: 1 sessions in scope, 1 out of scope" in out and "Messages: 2 written" in out
    assert history_counts() == (1, 2)
    assert run_capture("backfill", "--from", str(root), "--dry-run") == 0
    assert "Messages: 0 would be written, 2 already stored" in capsys.readouterr().out
    assert history_counts() == (1, 2)


def test_a_backfill_refuses_a_missing_folder_the_home_folder_and_a_setup_with_no_personal_folders(cap, capsys, monkeypatch):
    assert run_capture("backfill", "--from", str(cap.tmp / "nope")) == 1
    assert "is not a folder" in capsys.readouterr().err
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: cap.tmp))
    assert run_capture("backfill", "--from", str(cap.tmp)) == 1
    assert "whole home folder" in capsys.readouterr().err
    (data_root() / "settings.toml").unlink()
    assert run_capture("backfill", "--from", str(projects_folder(cap)), "--dry-run") == 1
    assert "no personal folders are set" in capsys.readouterr().err


def test_a_backfill_needs_its_folder(capsys):
    with pytest.raises(SystemExit):
        cli.run(["capture", "backfill"])


# doctor


def test_doctor_has_a_capture_section_and_creates_nothing(cap, capsys):
    a_session_in_the_spool(cap)
    run_capture("install", "--settings", str(cap.settings))
    capsys.readouterr()
    before = sorted(p.name for p in data_root().rglob("*"))
    assert cli.run(["doctor"]) == 0
    out = capsys.readouterr().out
    assert "capture (Claude Code):" in out
    assert f"personal folders (1): {cap.personal.resolve()}" in out
    assert f"hooks: settings {cap.settings.resolve()}: all {len(capture_install.EVENTS)} events" in out
    assert "spool: 3 records waiting" in out and "ingester: not running" in out and "capture log, last error: none" in out
    assert "history.db:" not in out  # the long form is `capture status`
    assert sorted(p.name for p in data_root().rglob("*")) == before
    assert PROMPT not in out


def test_doctor_on_a_fresh_machine_says_hooks_are_not_installed(capsys):
    assert cli.run(["doctor"]) == 0
    out = capsys.readouterr().out
    assert "personal folders: none set" in out and "hooks: not installed" in out
