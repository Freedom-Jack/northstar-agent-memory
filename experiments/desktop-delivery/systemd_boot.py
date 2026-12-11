"""Enable the shipping unit before a coordinated guest restart, then observe it without starting it."""
import argparse
import hashlib
from importlib.metadata import distribution
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import tempfile
import time
from zipfile import ZipFile

from linux_foreground import enqueue_fixture
from northstar_agent_memory.maintenance import records


def ctl(*words, require=True):
    p = subprocess.run(["systemctl", "--user", *words], text=True, capture_output=True, timeout=30)
    if require and p.returncode:
        raise RuntimeError(f"systemctl {words}: {p.returncode} {p.stderr.strip()}")
    return p.stdout.strip()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def guest():
    # An isolated WSL distro can restart while another keeps the WSL VM's kernel running.
    return {"boot_id_sha256": digest(Path("/proc/sys/kernel/random/boot_id").read_bytes().strip()),
            "pid_namespace": os.readlink("/proc/self/ns/pid"),
            "pid1_start_ticks": int(Path("/proc/1/stat").read_text().split(")")[1].split()[19])}


def service_paths(base):
    name = "northstar-boot-" + base.name.removeprefix("ns-boot-") + ".service"
    unit = Path.home() / ".config/systemd/user" / name
    return unit, unit.with_suffix(".service.d") / "90-synthetic-profile.conf"


def prepare(bundle):
    unit_bytes = (bundle / "deploy/systemd/northstar-worker.service").read_bytes()
    wheel, = bundle.glob("northstar_agent_memory-*.whl")
    package = distribution("northstar-agent-memory")
    with ZipFile(wheel) as archive:
        files = [n for n in archive.namelist() if n.startswith("northstar_agent_memory/") and n.endswith(".py")]
        if not files or not all(archive.read(n) == package.locate_file(n).read_bytes() for n in files):
            raise RuntimeError("shipping wheel differs from this Python installation")
    base = Path(tempfile.mkdtemp(prefix="ns-boot-", dir=Path.home()))
    unit, drop = service_paths(base)
    env, root, _, project, token, _ = enqueue_fixture(Path.home() / ".local/bin/northstar", base)
    if records(root, scopes=[project]):
        raise RuntimeError("initial source was already indexed")
    state = {"guest_before": guest(), "project": project, "token_hash": digest(token.encode()),
             "unit_sha256": digest(unit_bytes), "wheel_sha256": digest(wheel.read_bytes()), "modules": len(files),
             "linger_preexisting": (Path("/var/lib/systemd/linger") / Path.home().name).is_file()}
    unit.parent.mkdir(exist_ok=True, parents=True)
    with unit.open("xb") as out:
        out.write(unit_bytes)
    drop.parent.mkdir()
    drop.write_text("[Service]\n" + "".join(f'Environment="{k}={env[k]}"\n'
                    for k in ("NORTHSTAR_HOME", "NORTHSTAR_VAULT_KEY_FILE")))
    ctl("daemon-reload")
    ctl("enable", unit.name)
    state["enabled_before"] = ctl("is-enabled", unit.name) == "enabled"
    state["inactive_before"] = ctl("show", unit.name, "-p", "ActiveState", "--value") == "inactive"
    state["no_main_pid_before"] = ctl("show", unit.name, "-p", "MainPID", "--value") == "0"
    (base / "state.json").write_text(json.dumps(state))
    if not all(state[k] for k in ("enabled_before", "inactive_before", "no_main_pid_before")):
        raise RuntimeError("service must be enabled but inactive before the guest restart")
    print(json.dumps({"profile": str(base), "unit": unit.name, "enabled": True, "active": False,
                      "preexisting_linger": state["linger_preexisting"], "has_queued_source": True}))


def finish(base, receipt):
    if receipt.exists():
        raise FileExistsError(receipt)
    if (base.resolve() != base or base.parent != Path.home() or not re.fullmatch(r"ns-boot-[a-z0-9_]+", base.name)
            or base.stat().st_uid != os.geteuid() or base.stat().st_mode & 0o077):
        raise ValueError("expected the private owner-only directory created by prepare")
    state = json.loads((base / "state.json").read_text())
    now = guest()
    if now == state["guest_before"]:
        raise RuntimeError("still in the original WSL guest boot; prepared service preserved")
    unit, drop = service_paths(base)
    if digest(unit.read_bytes()) != state["unit_sha256"]:
        raise RuntimeError("unit changed across restart")
    os.environ.update(NORTHSTAR_HOME=str(base / "profile"), NORTHSTAR_VAULT_KEY_FILE=str(base / "secret/vault.key"))
    cli = str(Path.home() / ".local/bin/northstar")
    project = state["project"]
    checks = {"new_guest_instance": True, "enabled_before": state["enabled_before"], "inactive_before": state["inactive_before"],
              "no_main_pid_before": state["no_main_pid_before"], "no_records_before": True, "same_unit_hash": True,
              "enabled_after": ctl("is-enabled", unit.name) == "enabled"}
    for _ in range(100):
        pid = int(ctl("show", unit.name, "-p", "MainPID", "--value"))
        if pid and records(base / "profile/data", scopes=[project]):
            break
        time.sleep(.2)
    checks["active_without_explicit_start"] = pid > 0 and ctl("is-active", unit.name, require=False) == "active"
    evidence = records(base / "profile/data", scopes=[project])
    checks["queued_source_maintained_before_first_recall"] = any(r["message_id"] == "m1" for r in evidence)
    status = json.loads(subprocess.check_output([cli, "desk", "status"], text=True, timeout=30))
    checks["manager_pid_matches_owning_worker"] = (status["last_worker"] or {}).get("pid") == pid and status["running"]
    read = subprocess.check_output([cli, "desk", "read", "--project", project, "recall", "--args",
                                  '{"query":"Which assembly code did we decide on?"}'], text=True, timeout=30)
    checks["same_private_token_and_message_id"] = any(r["message_id"] == "m1" and
        any(digest(token.encode()) == state["token_hash"] for token in re.findall(r"CHECK-[0-9A-F]{10}", r["text"]))
        for r in json.loads(read)["items"])
    ctl("disable", "--now", unit.name)
    drop.unlink()
    drop.parent.rmdir()
    unit.unlink()
    ctl("daemon-reload")
    shutil.rmtree(base)
    checks["unique_unit_removed"] = not unit.exists() and not (unit.parent / "default.target.wants" / unit.name).is_symlink()
    checks["private_profile_and_key_removed"] = not base.exists()
    output = {"platform": platform.platform(), "uid": os.getuid(), "pid1": "systemd", "preexisting_linger": state["linger_preexisting"],
              "restart_scope": "dedicated WSL distro only", "before": state["guest_before"], "after": now,
              "installed_modules_compared": state["modules"], "wheel_sha256": state["wheel_sha256"],
              "unit_sha256": state["unit_sha256"], "model_calls": 0, "checks": checks}
    receipt.write_text(json.dumps(output, indent=2) + "\n")
    print(json.dumps(output, indent=2))
    if not all(checks.values()):
        raise RuntimeError("see the retained failed checks")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    cmd = parser.add_subparsers(required=True, dest="action")
    cmd.add_parser("prepare").add_argument("bundle", type=Path)
    check = cmd.add_parser("finish")
    check.add_argument("profile", type=Path)
    check.add_argument("receipt", type=Path)
    args = parser.parse_args()
    if os.getuid() == 0 or Path("/proc/1/comm").read_text().strip() != "systemd" or os.getenv("PYTHONPATH"):
        raise RuntimeError("use the non-root native wheel installation on a systemd guest")
    runtime = Path("/run/user") / str(os.getuid())
    os.environ.update(XDG_RUNTIME_DIR=str(runtime), DBUS_SESSION_BUS_ADDRESS="unix:path=" + str(runtime / "bus"))
    if args.action == "prepare":
        prepare(args.bundle)
    else:
        finish(args.profile, args.receipt)
