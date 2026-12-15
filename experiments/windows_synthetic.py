"""Run a synthetic experiment in a disposable Windows workspace, including its children."""
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile


def main():
    if sys.platform != "win32" or len(sys.argv) < 2:
        raise SystemExit("Usage on Windows: python -B experiments/windows_synthetic.py experiments/example.py [args]")
    experiments = Path(__file__).resolve().parent
    script = Path(sys.argv[1]).resolve(strict=True)
    if script.suffix != ".py" or experiments not in script.parents or script == Path(__file__).resolve():
        raise SystemExit("Expected a synthetic experiment script under experiments/")
    # Do not import the candidate package before a pinned-version experiment selects it.
    paths = runpy.run_path(str(experiments.parent / "src/northstar_agent_memory/paths.py"))
    parent = paths["windows_test_parent"]()
    parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=parent, prefix="probe-") as scratch:
        area = Path(scratch)
        env = dict(os.environ, TEMP=scratch, TMP=scratch, TMPDIR=scratch,
                   NORTHSTAR_HOME=str(area / "home"), NORTHSTAR_EVAL_HOME=str(area / "eval"),
                   NORTHSTAR_NO_KEYCHAIN="1", PYTHONDONTWRITEBYTECODE="1")
        env.pop("NORTHSTAR_TEST_MODE", None)
        return subprocess.call([sys.executable, "-B", str(script), *sys.argv[2:]], env=env)


if __name__ == "__main__":
    raise SystemExit(main())
