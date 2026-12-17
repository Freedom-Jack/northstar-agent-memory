"""One small, offline new-checkout check. No host, enrollment, import or full regression."""
from __future__ import annotations

import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
BASE = "25e050f330e83f28f4f85ae014376850fc23c387"


def require(ok, message):
    if not ok:
        raise SystemExit(message)


def main():
    require(sys.version_info >= (3, 14), "Use Python 3.14 with the project lock.")
    require(Path(sys.prefix).resolve() == (ROOT / ".venv").resolve(), "Use this clone's .venv.")
    for rel in ("PROJECT_HANDOFF.md", "AGENTS.md", "CLAUDE.md", "README.md", "ROADMAP.md",
                "docs/GOAL.md", "docs/ACCEPTANCE.md", "uv.lock", "experiments/continuity/linked12.py"):
        require((ROOT / rel).is_file(), "Missing " + rel)
    for name in ("pytest", "sqlcipher3", "northstar_agent_memory"):
        require(importlib.util.find_spec(name), "Missing dependency: " + name)
    actual = Path(importlib.util.find_spec("northstar_agent_memory").origin).resolve()
    require(actual == (ROOT / "src/northstar_agent_memory/__init__.py").resolve(),
            "The package did not resolve to this checkout.")
    git = shutil.which("git")
    require(git, "Git must be on PATH.")
    subprocess.run([git, "merge-base", "--is-ancestor", BASE, "HEAD"], cwd=ROOT, check=True)
    subprocess.run([git, "show", "-s", "--format=HEAD=%H", "HEAD"], cwd=ROOT, check=True)
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(
           ("NORTHSTAR_", "OPENAI_", "ANTHROPIC_", "NS_EXPERIMENT_", "PYTEST_", "PYTHONPATH"))
           and k.upper() not in {"CREDENTIALS_DIRECTORY", "CODEX_HOME", "CLAUDE_CONFIG_DIR"}}
    env["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    env["PYTHONUTF8"] = "1"
    subprocess.run([sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider",
                    "--tb=short",
                    "tests/product/test_reopen11.py::test_resume_is_a_request_not_an_object_or_a_question",
                    "tests/product/test_reopen11.py::test_plan_and_worker_resolve_the_same_complete_object",
                    "tests/product/test_3b_state.py::test_11_an_ordinal_reply_can_be_found_without_matching_any_subject_words",
                    "tests/connectors/test_changed_reader.py::test_11_reader_opens_a_verified_change_with_both_original_voices"],
                   cwd=ROOT, env=env, check=True)
    if node := shutil.which("node"):
        env.pop("NODE_OPTIONS", None)
        subprocess.run([node, "--check", "src/northstar_agent_memory/ui/reader.js"], cwd=ROOT, env=env, check=True)
        print("reader.js syntax OK")
    else:
        print("reader.js syntax not checked (Node unavailable)")
    print("Checkout smoke complete. No personal data, client or real host was tested.")


if __name__ == "__main__":
    main()
