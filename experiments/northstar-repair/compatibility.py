"""Recheck the published Stage 2 exercises against the current checkout with reasoning disabled.

Windows, synthetic profiles and local dependencies only. No --live option.
The frozen checkout and its archive have a separate integrity check.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import traceback
from xml.etree import ElementTree


ROOT = Path(__file__).resolve().parents[2]
OLD = ROOT / "experiments" / "northstar-stage2"
SRC = ROOT / "src" / "northstar_agent_memory"
MANIFEST = "cc7f7777fd4813ff9fe3b7d0527d120ae17bcd331c69c9f2737c94ac44eaba34"


def digest(path):
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def verify_exercises():
    assert digest(OLD / "manifest.json") == MANIFEST
    manifest = json.loads((OLD / "manifest.json").read_text(encoding="utf-8"))
    files = [key for key in manifest["files"] if key.startswith(("experiments/", "tests/product/"))]
    for key in files:
        assert digest(ROOT / key) == manifest["files"][key]["sha256_lf"], key
    return [key for key in files if key.startswith("tests/product/")]


def same_result(report, actual, expected):
    def checksum(data):
        encoded = json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        return hashlib.sha256(encoded.encode()).hexdigest()
    report["normalized_sha256"] = {"previous": checksum(expected), "current": checksum(actual)}
    changed = [k for k in set(expected) | set(actual)
               if k not in expected or k not in actual or expected[k] != actual[k]]
    report["changed_sections"] = sorted(changed)
    assert actual == expected, changed


def replay(temp, edge, report):
    for key in list(os.environ):
        if key.startswith(("NORTHSTAR_", "OPENAI_", "ANTHROPIC_", "CODEX_")):
            del os.environ[key]
    os.environ.update(NORTHSTAR_HOME=str(temp / "synthetic"), NORTHSTAR_NO_KEYCHAIN="1",
                      CODEX_HOME=str(temp / "empty-codex"), PYTEST_DISABLE_PLUGIN_AUTOLOAD="1")
    controls = verify_exercises()
    sys.path.insert(0, str(OLD))
    import check
    import host

    assert Path(check.__file__).resolve() == OLD / "check.py"
    assert Path(host.__file__).resolve() == OLD / "host.py"
    report["start"] = host.identity()
    assert report["start"]["checkout"]
    browser = ["--browser", "msedge"] if edge else []

    def run(*args):
        proc = subprocess.run([sys.executable, "-B", "-I", "-X", "utf8", *args], cwd=ROOT,
                              capture_output=True, encoding="utf-8", timeout=480)
        if proc.returncode:
            # Diagnostics stay in the terminal. Never publish private paths in the receipt.
            print(proc.stderr[-1800:] or proc.stdout[-1800:], file=sys.stderr)
            raise RuntimeError("subprocess failed")
        return proc.stdout

    def paired(row):
        # The frozen runner verifies the exact prompts against six saved model inputs.
        rows = json.loads(run(OLD / "paired.py"))
        row["frozen_inputs"] = [r["name"] for r in rows]
        assert len(set(row["frozen_inputs"])) == 6

    def direction(row):
        path = temp / "directions.json"
        run(OLD / "direction_eval.py", "--save", path, "--check", OLD / "direction-checked.json")
        data = check.read(path)
        row.update(summary=data["summary"], traces=len(data["traces"]), replies=data["replies"])

    def product(row):
        path = temp / "product.json"
        run(OLD / "direction_product.py", "--save", path, "--check", OLD / "direction-product.json")
        row["summary"] = check.read(path)["summary"]

    def knowledge(row):
        path = temp / "knowledge.json"
        run(OLD / "knowledge.py", path)
        actual = check.knowledge(check.read(path))
        expected = check.knowledge(check.read(OLD / "knowledge-retest.json"))
        # Keep the old normalization exactly. Compare source identity separately from outputs.
        row["comparison_sha256_lf"] = {
            "previous": expected.pop("comparison_sha256_lf"), "current": actual.pop("comparison_sha256_lf")}
        assert row["comparison_sha256_lf"]["current"] == digest(SRC / "comparison.py")
        row.update(methods=actual["summary"], api_cases=len(actual["api"]), provider_calls=actual["provider_calls"])
        same_result(row, actual, expected)

    def legacy(row):
        path = temp / "replay.json"
        run(OLD / "replay.py", "--save", path)
        actual = check.read(path)
        row.update(working=actual["working"], unchanged_links=actual["links_unchanged"],
                   unchanged_packets=actual["packets_unchanged"], legacy12=actual["legacy12"])
        same_result(row, actual, check.read(OLD / "after.json"))

    def rollback(row):
        path = temp / "rollback.json"
        run(OLD / "rollback.py", "--out", path)
        row["result"] = data = check.read(path)
        assert data["passed"] and data["checks"] == check.read(OLD / "rollback.json")["checks"]

    def trial(row):
        row["result"] = data = json.loads(run(OLD / "trial.py", "--check", *browser))
        reference = check.read(OLD / "trial.json")
        if not edge:
            reference.pop("browser")
        assert data == reference

    def transport(row):
        path = temp / "host.json"
        try:
            run(OLD / "host.py", "--out", path, *browser)
        finally:
            if path.exists():
                row["result"] = check.read(path)
        data = row["result"]
        assert data["mode"] == "simulated_codex_real_stdio" and data["passed"]
        assert data["candidate"] == host.identity() and data["attempts"] == 3 and data["model"] is None
        assert all(not turn["pushed_count"] for turn in data["turns"].values())

    def regression(row):
        path = temp / "tests.xml"
        run("-m", "pytest", "-q", "--tb=short", "-p", "no:cacheprovider", "--junitxml", path, *controls)
        cases = ElementTree.parse(path).findall(".//testcase")
        row["passed_by_module"] = dict(Counter(c.get("classname") for c in cases))
        assert cases and all(len(c) == 0 for c in cases)
        assert len(row["passed_by_module"]) == len(controls)

    for step in (paired, direction, product, knowledge, legacy, rollback, trial, transport, regression):
        name = step.__name__
        print(name, flush=True)
        row = report["steps"][name] = {"passed": False}
        start = time.monotonic()
        try:
            step(row)
            row["passed"] = True
        except Exception as error:
            row["error"] = type(error).__name__
            traceback.print_exc()
        row["seconds"] = round(time.monotonic() - start, 3)
        row["runtime_sha256_lf_after_step"] = host.identity()["runtime_sha256_lf"]
        print(name, row["passed"], row["seconds"], flush=True)
    assert verify_exercises() == controls
    report["end"] = host.identity()
    report["stable_checkout"] = all(
        row["runtime_sha256_lf_after_step"] == report["start"]["runtime_sha256_lf"]
        for row in report["steps"].values()) and report["end"] == report["start"]
    report["passed"] = report["stable_checkout"] and all(row["passed"] for row in report["steps"].values())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--edge", action="store_true", help="include the two original Edge journeys")
    args = parser.parse_args()
    if not __debug__ or sys.platform != "win32" or args.out.exists():
        parser.error("requires Windows, assertions and a new output path")
    report = {"script_sha256_lf": digest(Path(__file__)), "old_manifest_sha256_lf": MANIFEST,
              "python": sys.version, "edge": args.edge, "synthetic": True, "reasoning": False,
              "live": False, "steps": {}}
    with tempfile.TemporaryDirectory(prefix="ns-compat-") as folder:
        replay(Path(folder), args.edge, report)
    with args.out.open("x", encoding="utf-8") as out:
        json.dump(report, out, ensure_ascii=False, indent=2)
        out.write("\n")
    print("stable", report["stable_checkout"], "passed", report["passed"])
    return int(not report["passed"])


if __name__ == "__main__":
    raise SystemExit(main())
