"""Linux defaults, old-profile continuity, desktop activation and a display-free reader."""

import json
import os
import secrets
import select
import shutil
import subprocess
import sys
import threading
import time
import tomllib
import urllib.request
from pathlib import Path

import pytest

from northstar_agent_memory import launcher, paths, policy
from northstar_agent_memory.capture import scope
from northstar_agent_memory.connectors import install


def linux_defaults(monkeypatch, tmp_path):
    home = tmp_path / "Home"
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    for name in ("NORTHSTAR_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME", "XDG_STATE_HOME"):
        monkeypatch.delenv(name, raising=False)
    return home


def test_xdg_defaults_overrides_and_profile_isolated_status(tmp_path, monkeypatch):
    home = linux_defaults(monkeypatch, tmp_path)
    assert paths.data_root() == home / ".local/share/northstar"
    assert paths.state_root().parent == home / ".local/state/northstar"
    assert paths.cache_root() == home / ".cache/northstar"
    monkeypatch.setenv("XDG_CACHE_HOME", "relative")
    assert paths.cache_root() == home / ".cache/northstar"
    monkeypatch.setenv("XDG_STATE_HOME", str(home/"state"))
    first_status = paths.state_root()
    monkeypatch.setenv("XDG_DATA_HOME", str(home/"other"))
    assert paths.data_root() == home / "other/northstar"
    assert launcher.programs_folder() == home / "other/applications"
    assert paths.state_root().parent == home / "state/northstar" and first_status != paths.state_root()
    monkeypatch.setenv("NORTHSTAR_HOME", str(home/"explicit"))
    assert paths.state_root() == paths.data_root() == home/"explicit/data"
    assert paths.cache_root() == home/"explicit/cache"
    with pytest.raises(ValueError, match="default Linux"):
        paths.migrate_xdg()


def test_two_distinct_linux_profiles_refuse_start_without_modifying_either(tmp_path, monkeypatch):
    home = linux_defaults(monkeypatch, tmp_path)
    modern, legacy = paths._linux_locations()
    for name, folder in (("current", modern), ("original", legacy)):
        folder.mkdir(parents=True)
        (folder/"sentinel").write_text(name)
    for resolver in (paths.data_root, paths.migrate_xdg):
        with pytest.raises(ValueError, match="two distinct Linux"):
            resolver()
    assert [(p/"sentinel").read_text() for p in (modern, legacy)] == ["current", "original"]
    assert not (home/".local/state").exists()


@pytest.mark.skipif(sys.platform != "linux", reason="native Unix symlink continuity")
def test_legacy_link_idempotent_active_old_and_new_share_same_data_and_lock(tmp_path, monkeypatch):
    linux_defaults(monkeypatch, tmp_path)
    modern, legacy = paths._linux_locations()
    assert paths.migrate_xdg()["status"] == "xdg_default" and not modern.exists()
    legacy.mkdir(parents=True)
    assert paths.data_root() == legacy and paths.state_root() == legacy
    (legacy/"worker.lock").write_text("old client")
    assert paths.migrate_xdg()["status"] == "linked"
    assert paths.migrate_xdg()["status"] == "already_linked"
    assert (modern/"worker.lock").samefile(legacy/"worker.lock")
    (modern/"worker.lock").write_text("new client")
    assert (legacy/"worker.lock").read_text() == "new client"
    assert paths.data_root() == legacy


@pytest.mark.skipif(sys.platform != "linux", reason="Linux worker with XDG data and state directories")
def test_worker_status_is_private_and_separate_from_authoritative_data(tmp_path, monkeypatch):
    from northstar_agent_memory import operations

    linux_defaults(monkeypatch, tmp_path)
    root = paths.data_root()
    project = policy.register(root,tmp_path)
    destination = paths.state_root()/"worker.status.json"
    destination.parent.mkdir(parents=True, mode=0o700)
    unrelated = tmp_path/"unrelated"
    unrelated.write_text("keep")
    destination.with_suffix(".tmp").symlink_to(unrelated)
    worker = threading.Thread(target=operations.worker,args=(root,))
    worker.start()
    try:
        deadline = time.monotonic()+5
        while not destination.is_file() and time.monotonic()<deadline:
            time.sleep(.05)
        assert json.loads(destination.read_text())["projects"][project] == {"status":"idle"}
        assert destination.stat().st_mode & 0o077 == 0
        assert unrelated.read_text() == "keep"
        assert (root/"worker.lock").is_file() and not (root/"worker.status.json").exists()
    finally:
        operations.stop(root)
        worker.join(timeout=5)
        assert not worker.is_alive()


def test_linux_binding_forwards_only_locations_in_host_environment(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setenv("NORTHSTAR_VAULT_KEY_FILE", str(tmp_path/"independent secret"))
    monkeypatch.delenv("CREDENTIALS_DIRECTORY", raising=False)
    project = "project:synthetic"
    for host in ("codex", "claude-code"):
        binding = install.binding(tmp_path, project, tmp_path, host, "reader")
        key, spec = next(iter(binding["mcpServers"].items()))
        assert str(tmp_path/"independent secret") not in json.dumps(binding)
        assert all("KEY" not in arg for arg in spec["args"])
        if host == "codex":
            data = install._toml_config(b"", key, spec, False)
            assert tomllib.loads(data.decode())["mcp_servers"][key]["env_vars"] == install.LINUX_MCP_ENV
            assert install._toml_config(data, key, spec, True) == b""
        else:
            assert spec["env"]["NORTHSTAR_VAULT_KEY_FILE"] == "${NORTHSTAR_VAULT_KEY_FILE}"


@pytest.mark.skipif(sys.platform != "linux", reason="native SQLCipher and Linux key permissions")
def test_linux_encrypted_stdio_client_started_with_only_configured_locations(tmp_path, monkeypatch):
    from northstar_agent_memory.core import db, vault
    from northstar_agent_memory.runtime_cli import remember

    root = paths.data_root()
    secret = tmp_path/"mounted.key"
    secret.write_bytes(secrets.token_bytes(32))
    secret.chmod(0o400)
    monkeypatch.setenv("NORTHSTAR_VAULT_KEY_FILE", str(secret))
    monkeypatch.delenv(db.TEST_MARKER)
    vault.enroll(root)
    project = policy.register(root, tmp_path)
    answer = "Synthetic private oak specimen " + secrets.token_hex(12)
    note = remember(root, project, answer, "desktop")
    binding = install.binding(root, project, tmp_path, "codex", "reader")
    spec = next(iter(binding["mcpServers"].values()))
    # Replicate Codex's declared allowlist with no inherited credential or Northstar test bypass.
    env = {k:os.environ[k] for k in ("PATH","HOME","PYTHONPATH",*spec["env_vars"]) if k in os.environ}
    request = {"jsonrpc":"2.0","method":"tools/call","id":1,
               "params":{"name":"source","arguments":{"source_id":note["source_id"]}}}
    def read():
        child = subprocess.run([spec["command"],*spec["args"]],env=env,input=json.dumps(request)+"\n",
                               text=True,capture_output=True,timeout=20)
        return child, child.stdout
    child, line = read()
    assert child.returncode == 0 and answer in json.loads(line)["result"]["content"][0]["text"]
    env.pop("NORTHSTAR_VAULT_KEY_FILE")
    child, line = read()
    assert answer not in line and (child.returncode or json.loads(line)["result"]["isError"])
    assert all(answer.encode() not in path.read_bytes() for path in root.glob("*.db"))


@pytest.mark.skipif(sys.platform != "linux", reason="native host-bound identity")
def test_linux_machine_id_and_registered_preview_identity_across_processes(tmp_path, monkeypatch):
    workspace = tmp_path/"repo"
    workspace.mkdir()
    root = paths.data_root()
    new_key = scope.machine_key()
    public_id = scope.project_id(workspace, data_root=root)
    other = subprocess.run([sys.executable,"-c",
        "from pathlib import Path; from northstar_agent_memory.capture.scope import project_id; "
        "import sys; print(project_id(Path(sys.argv[1])))",str(workspace)],
        capture_output=True, check=True, text=True, timeout=8)
    assert other.stdout.strip() == public_id
    for machine_id in (Path("/etc/machine-id"), Path("/var/lib/dbus/machine-id")):
        if machine_id.is_file() and len(machine_id.read_text().strip()) == 32:
            assert new_key != machine_id.read_text().strip() and len(new_key) == 64
            break
    monkeypatch.setattr(scope, "machine_key", scope._legacy_machine_key)
    registered = policy.register(root, workspace)
    monkeypatch.setattr(scope, "machine_key", lambda: new_key)
    assert scope.project_id(workspace, data_root=root) == registered
    assert policy.register(root, workspace) == registered
    assert [p["id"] for p in policy.projects(root)] == [registered]


@pytest.mark.skipif(sys.platform != "linux", reason="native owner-only installation ID")
def test_wsl_projects_keep_their_id_if_a_system_machine_id_appears_later(tmp_path, monkeypatch):
    monkeypatch.setattr(scope, "_os_machine_key", lambda system: None)
    before = scope.project_id(tmp_path)
    monkeypatch.setattr(scope, "_os_machine_key", lambda system: "newly-provisioned-machine-id")
    scope._local_installation_key.cache_clear()
    assert scope.project_id(tmp_path) == before


@pytest.mark.skipif(sys.platform != "linux", reason="Linux short-lived hook identity cost")
def test_new_and_current_bindings_skip_legacy_network_adapter_discovery(tmp_path, monkeypatch):
    def unexpected_probe():
        pytest.fail("a current binding spent its hook budget probing legacy network adapters")

    monkeypatch.setattr(scope, "_legacy_machine_key", unexpected_probe)
    root = paths.data_root()
    first = scope.project_id(tmp_path,data_root=root)
    assert policy.register(root,tmp_path) == first
    assert scope.project_id(tmp_path,data_root=root) == first


@pytest.mark.skipif(sys.platform != "linux", reason="native GIO consumes an actual Desktop Entry")
def test_linux_gio_exec_argv_ownership_and_uninstall(tmp_path):
    if not shutil.which("gio"):
        pytest.skip("gio is unavailable")
    workspace = tmp_path/"sp ace=项目"
    workspace.mkdir()
    root = paths.data_root()
    project = policy.register(root, workspace)
    receipt = workspace/"argv.json"
    fake = workspace/'synthetic = %u'
    # /usr/bin/env is unnecessary. Use the interpreter running this fixture.
    fake.write_text("#!"+sys.executable+"\nimport json,sys\nfrom pathlib import Path\n"
                    "Path("+repr(str(receipt))+").write_text(json.dumps(sys.argv[1:]))\n")
    fake.chmod(0o700)
    options = {"folder":tmp_path/"applications", "python":fake}
    session = 'kept %u 100% \\ $HOME `literal` "quoted"'
    installed = launcher.install(root, project, session, **options)
    entry = Path(installed["path"])
    assert installed["status"] == "installed" and entry.stat().st_mode & 0o077 == 0
    if shutil.which("desktop-file-validate"):
        subprocess.run(["desktop-file-validate",str(entry)], check=True, capture_output=True)
    subprocess.run(["gio","launch",str(entry)], check=True, capture_output=True, timeout=8)
    deadline = time.monotonic()+5
    while not receipt.exists() and time.monotonic() < deadline:
        time.sleep(0.05)
    assert json.loads(receipt.read_text()) == ["-I","-m","northstar_agent_memory.launcher","--data",
        str(root),"--project",project,"--session",session]
    assert launcher.install(root, project, session, **options)["status"] == "already_installed"
    original = entry.read_bytes()
    entry.write_text("[Desktop Entry]\nName=Other application\n")
    with pytest.raises(ValueError, match="different application"):
        launcher.install(root, project, session, remove=True, **options)
    assert "Other application" in entry.read_text()
    entry.write_bytes(original)
    assert launcher.install(root, project, session, remove=True, **options)["status"] == "removed"
    assert launcher.install(root, project, session, remove=True, **options)["status"] == "absent"


@pytest.mark.skipif(sys.platform != "linux", reason="native display-free Linux client")
def test_linux_headless_cli_publishes_private_loopback_map_without_starting_browser(tmp_path, monkeypatch):
    root = paths.data_root()
    project = policy.register(root, tmp_path)
    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    canary = tmp_path/"browser-started"
    browser = tmp_path/"test-browser"
    browser.write_text("#!/bin/sh\ntouch "+str(canary)+"\n")
    browser.chmod(0o700)
    monkeypatch.setenv("BROWSER", str(browser))
    with subprocess.Popen([sys.executable, "-m","northstar_agent_memory.runtime_cli","desk","map",
                           "--project",project],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True) as process:
        try:
            assert select.select([process.stdout], [], [], 10)[0]
            url = process.stdout.readline().strip()
            assert url.startswith("http://127.0.0.1:")
            address, token = url.split("/#")
            request = urllib.request.Request(address+"/api",b'{"name":"overview"}',
                                              {"Authorization":"Bearer "+token})
            with urllib.request.urlopen(request, timeout=5) as response:
                assert response.status == 200 and "topics" in json.load(response)
            assert not canary.exists()
        finally:
            process.terminate()
            process.wait(timeout=5)
