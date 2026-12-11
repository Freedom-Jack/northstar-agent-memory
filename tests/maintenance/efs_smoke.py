"""Opt-in Windows test. Encrypt only the new disposable Northstar profile created here."""

import json
import os
import tempfile
from pathlib import Path

from northstar_agent_memory import cli, policy
from northstar_agent_memory.core import db
from northstar_agent_memory.paths import data_root


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="northstar-native-efs-") as temporary:
        base = Path(temporary).resolve()
        os.environ["NORTHSTAR_HOME"] = str(base)
        root = data_root()
        policy.register(root,base)
        before = db.windows_efs_tree(root)
        exit_status = cli.run(["capture","enroll","--efs"])
        after = db.windows_efs_tree(root)
        print(json.dumps({"initially_efs":before,"after_enrollment_efs":after,"exit_status":exit_status}))
        raise SystemExit(int(exit_status!=0 or not after))
