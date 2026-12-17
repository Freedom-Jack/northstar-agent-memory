"""Measure the synthetic-storage exemption without touching personal files or enrolling a drive."""

import argparse
import json
import os
from pathlib import Path
import sys
import tempfile

from northstar_agent_memory import __version__, paths
from northstar_agent_memory.core import db


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path)
    args = parser.parse_args()
    if sys.platform != "win32":
        raise SystemExit("requires Windows")
    other = Path(__file__).absolute().parent / "hypothetical-profile"
    parent = paths.windows_test_parent()
    parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=parent, prefix="northstar-storage-proof-") as directory:
        fixture = Path(directory) / "synthetic-profile"
        os.environ["NORTHSTAR_HOME"] = str(fixture)
        os.environ.pop(db.TEST_MARKER, None)
        observations = {"unmarked_temp_exempt": db._is_test_run(fixture)}
        os.environ[db.TEST_MARKER] = "1"
        observations.update(marked_temp_exempt=db._is_test_run(fixture),
                            marked_non_temp_exempt=db._is_test_run(other))
        os.environ[db.TEST_MARKER] = "false"
        observations["nonstandard_marker_exempt"] = db._is_test_run(fixture)
    passed = observations == {"unmarked_temp_exempt": False, "marked_temp_exempt": True,
                              "marked_non_temp_exempt": False, "nonstandard_marker_exempt": False}
    receipt = {"version": __version__, "runtime": sys.platform, "gate": observations, "passed": passed}
    args.receipt.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(receipt))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
