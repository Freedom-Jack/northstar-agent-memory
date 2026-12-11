"""Run the shipped worker unit against an isolated production vault on a real Linux user manager."""
import argparse
from hashlib import sha256
from importlib.metadata import distribution
import json
import os
from pathlib import Path
import platform
import secrets
import subprocess
import tempfile
import time
from zipfile import ZipFile

from linux_foreground import enqueue_fixture


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cli", type=Path, help="console entry point installed from the wheel")
    parser.add_argument("unit", type=Path, help="unit file from the extracted shipping bundle")
    parser.add_argument("wheel", type=Path, help="exact shipping wheel against which the installed package is compared")
    parser.add_argument("receipt", type=Path)
    args = parser.parse_args()
    if args.receipt.exists():
        raise FileExistsError(args.receipt)
    if platform.system() != "Linux" or os.getuid() == 0:
        raise RuntimeError("run from the unprivileged service account")
    if os.getenv("PYTHONPATH"):
        raise ValueError("run using the installed wheel, with PYTHONPATH unset")
    pid1 = Path("/proc/1/comm").read_text().strip()
    if pid1 != "systemd":
        raise RuntimeError("boot with systemd as PID 1")
    cli = args.cli.absolute()
    runtime = Path("/run/user") / str(os.getuid())
    if runtime.stat().st_uid != os.getuid():
        raise RuntimeError("runtime directory does not belong to this account")
    os.environ.update(XDG_RUNTIME_DIR=str(runtime), DBUS_SESSION_BUS_ADDRESS="unix:path=" + str(runtime / "bus"))
    unit_dir = runtime / "systemd/user"
    unit_dir.mkdir(exist_ok=True, parents=True)
    unit = unit_dir / ("northstar-acceptance-" + secrets.token_hex(8) + ".service")
    drop_dir = unit.with_suffix(".service.d")
    drop = drop_dir / "90-synthetic-profile.conf"
    content = args.unit.read_bytes()

    def ctl(*words):
        result = subprocess.run(["systemctl", "--user", *words], capture_output=True, text=True, timeout=30)
        if result.returncode:
            raise RuntimeError(f"systemctl {words} exited {result.returncode}: {result.stderr.strip()}")
        return result.stdout.strip()

    def observe(run):
        for _ in range(100):
            pid = int(ctl("show", unit.name, "--property=MainPID", "--value"))
            status = json.loads(run("desk", "status"))
            if pid and status["running"] and (status["last_worker"] or {}).get("pid") == pid:
                return pid, status["last_worker"]
            time.sleep(.2)
        raise TimeoutError("manager PID and worker status did not converge")

    package = distribution("northstar-agent-memory")
    direct_url = package.read_text("direct_url.json")
    wheel_hash = (json.loads(direct_url).get("archive_info", {}).get("hashes", {}).get("sha256") if direct_url else None)
    checks = {}
    with ZipFile(args.wheel) as archive:
        sources = [name for name in archive.namelist() if name.startswith("northstar_agent_memory/") and name.endswith(".py")]
        checks["installed_sources_match_wheel"] = bool(sources) and all(
            package.locate_file(name).read_bytes() == archive.read(name) for name in sources
        )
    if not checks["installed_sources_match_wheel"]:
        raise RuntimeError("installed product differs from the specified wheel")
    version = subprocess.check_output(["systemctl", "--version"], text=True).splitlines()[0]
    with tempfile.TemporaryDirectory(prefix="ns-manager-", dir=Path.home()) as folder:
        env, dbroot, _, project, token, run = enqueue_fixture(cli, Path(folder))
        override = cli != Path.home() / ".local/bin/northstar"
        lines = ["[Service]"]
        # This user manager is shared with other tests. Scope every change to a unique runtime-only unit.
        for key in ("NORTHSTAR_HOME", "NORTHSTAR_VAULT_KEY_FILE"):
            lines.append('Environment="' + key + "=" + env[key] + '"')
        if override:
            lines += ["ExecStart=", f'ExecStart="{cli}" desk worker']
        with unit.open("xb") as file:
            file.write(content)
        try:
            drop_dir.mkdir()
            drop.write_text("\n".join(lines) + "\n")
            ctl("daemon-reload")
            checks["packaged_fragment_loaded"] = ctl("show", unit.name, "-p", "FragmentPath", "--value") == str(unit)
            checks["owner_only_umask"] = int(ctl("show", unit.name, "-p", "UMask", "--value"), 8) == 0o077
            ctl("start", unit.name)
            first_pid, first = observe(run)
            checks["first_pid_is_manager_main_pid"] = first_pid > 0
            checks["one_pending_source_processed"] = first["projects"][project].get("processed") == 1
            ctl("restart", unit.name)
            next_pid, second = observe(run)
            checks["restart_replaced_main_pid"] = next_pid != first_pid
            checks["restart_left_no_backlog"] = second["projects"][project].get("pending") == 0
            answer = json.loads(run("desk", "read", "--project", project, "recall", "--args",
                                    '{"query":"Which assembly code did we decide on?"}'))
            checks["recall_after_restart_cites_source"] = any(token in row["text"] and row["message_id"] == "m1"
                                                             for row in answer["items"])
            checks["sqlcipher_database_nonplaintext"] = (dbroot / "history.db").read_bytes()[:16] != b"SQLite format 3\0"
            ctl("stop", unit.name)
            checks["service_inactive_after_stop"] = ctl("show", unit.name, "-p", "ActiveState", "--value") == "inactive"
            checks["stop_released_writer_lock"] = not json.loads(run("desk", "status"))["running"]
        finally:
            try:
                ctl("stop", unit.name)
            finally:
                drop.unlink(missing_ok=True)
                if drop_dir.is_dir():
                    drop_dir.rmdir()
                unit.unlink()
                ctl("daemon-reload")
    checks["actual_runtime_unit_removed"] = not unit.exists() and not drop_dir.exists()
    record = {
        "platform": platform.platform(), "uid": os.getuid(), "pid1": pid1,
        "manager_version": version, "python": platform.python_version(), "package_version": package.version,
        "wheel_hash_from_install_metadata": wheel_hash, "wheel_sha256": sha256(args.wheel.read_bytes()).hexdigest(),
        "packaged_modules_compared": len(sources), "unit_sha256": sha256(content).hexdigest(),
        "exec_path_override_for_installation": override, "model_calls": 0, "test_mode": False, "checks": checks
    }
    args.receipt.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(record, indent=2))
    if not all(checks.values()):
        raise AssertionError("systemd or product invariant failed; see receipt")


if __name__ == "__main__":
    main()
