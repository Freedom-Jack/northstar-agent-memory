"""Run the same five unmodified regression tests in fresh processes. Record local timing evidence."""
from pathlib import Path
import ctypes
import hashlib
import json
import os
import re
import sys

import pytest

repo = Path.cwd().resolve()
sys.path.insert(0, str(repo / "src"))
from northstar_agent_memory.capture import hook, secrets, spool

if not __debug__ or sys.platform != "win32" or not Path(sys.executable).is_relative_to(repo):
    raise RuntimeError("use the checkout's Windows environment and keep assertions")
if os.environ.get("PYTEST_DISABLE_PLUGIN_AUTOLOAD") != "1":
    raise RuntimeError("disable third-party plugins")

tests = [
    "tests/capture/test_hook.py::test_the_hook_returns_well_under_100_ms_with_the_spawn_mocked",
    "tests/capture/test_hook.py::test_the_real_process_exits_0_prints_nothing_and_leaves_one_spool_line",
    "tests/capture/test_secrets.py::test_300_kb_of_a_short_repeated_unit_scrubs_in_well_under_a_second[token ]",
    "tests/capture/test_secrets.py::test_300_kb_of_a_short_repeated_unit_scrubs_in_well_under_a_second[password=]",
    "tests/capture/test_secrets.py::test_thousands_of_secrets_in_one_text_cost_time_in_proportion",
]
out = Path(sys.argv[1]).resolve()
if out.exists():
    raise FileExistsError(out)

def ticks():
    args = [ctypes.c_ulonglong() for _ in range(3)]
    if not ctypes.windll.kernel32.GetSystemTimes(*(ctypes.byref(n) for n in args)):
        raise OSError("GetSystemTimes")
    return [n.value for n in args]


summary = {}
class Collect:
    @pytest.hookimpl(hookwrapper=True)
    def pytest_runtest_call(self, item):
        start = ticks()
        yield
        idle, kernel, user = [y-x for x,y in zip(start,ticks())]
        data = summary[item.nodeid] = dict(cpu_busy_pct=round(100*(1-idle/(kernel+user)),1) if kernel+user else None)
        if item.nodeid == tests[1]:
            root = Path(item.funcargs["tmp_path"]).resolve()
            assert spool.log_path().resolve().is_relative_to(root)
            if spool.log_path().exists():
                log = spool.log_path().read_text("utf8")
                data["watchdog"] = re.findall(r"watchdog: ended the hook after [0-9.]+ s during [A-Za-z_ -]+",log)
            data["pending"] = [("marker" if spool.is_marker(r) else "record") for r in spool.read_pending()]

    def pytest_runtest_logreport(self,report):
        if report.when == "call":
            summary[report.nodeid].update(sec=round(report.duration,4),outcome=report.outcome)
            if report.failed:
                summary[report.nodeid]["times"] = re.findall(r"assert ([0-9.]+) < ([0-9.]+)",str(report.longrepr))


files = [Path(m.__file__).resolve() for m in (hook, secrets, spool)]
assert all(f.is_relative_to(repo/"src") for f in files)
files += [repo / t.split("::")[0] for t in tests]
checks = {p.relative_to(repo).as_posix(): hashlib.sha256(p.read_bytes().replace(b"\r\n",b"\n")).hexdigest() for p in files}
rc = pytest.main(["-q","--tb=short","-p","no:cacheprovider",*tests],plugins=[Collect()])
assert len(summary)==5 and set(summary)==set(tests) and rc in (0,1)
with out.open("x", encoding="utf8", newline="\n") as f:
    json.dump(dict(exit=int(rc),checks=checks,tests=summary),f,indent=2)
    f.write("\n")
raise SystemExit(rc)
