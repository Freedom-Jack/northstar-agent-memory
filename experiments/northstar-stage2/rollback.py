"""Synthetic 0.2.3 profile -> candidate -> switches off. No personal profile or old writer on live data."""
from __future__ import annotations

import argparse
from contextlib import closing
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import patch
import zipfile


BASE = Path(__file__).resolve().parents[2]
SOURCE = "6c4d78d3e32c20a1cd01a976b506e33798727a83"
sys.path.insert(0, str(BASE / "src"))


def unpack_old(parent):
    """Read exactly the old tracked runtime from Git, ignoring the current index and worktree."""
    content = subprocess.check_output(["git", "archive", "--format=zip", SOURCE, "src/northstar_agent_memory"],
                                      cwd=BASE, timeout=30)
    folder = parent / "prior"
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        for obj in archive.infolist():
            if obj.is_dir():
                continue
            path = (folder / obj.filename).resolve()
            if not path.is_relative_to(folder / "src" / "northstar_agent_memory"):
                raise ValueError("unexpected archive location")
            path.parent.mkdir(exist_ok=True, parents=True)
            with path.open("xb") as stream:
                stream.write(archive.read(obj))
    return folder / "src"


LEGACY = r"""
from contextlib import closing
from pathlib import Path
import json, os, sys
src, action = sys.argv[1:3]
sys.path.insert(0, src)
from northstar_agent_memory import product, policy, operations
from northstar_agent_memory.core import vault
from northstar_agent_memory.runtime_cli import remember, decide
assert Path(product.__file__).resolve().is_relative_to(Path(src))
home = Path(os.environ["NORTHSTAR_HOME"])
root = home / "data"
if action == "seed":
    work = home / "fiction"
    work.mkdir()
    if sys.platform == "win32":
        vault.enroll(root)
    p = policy.register(root, work)
    a = remember(root, p, "# 器材\n我决定潮位计使用编号 WAVE-321，方便器材盘点。", "owner")["source_id"]
    b = remember(root, p, "# 器材\n我认为每批盘点前先查铭牌，记作 PIER-529。", "owner")["source_id"]
    relation, = product.tool_call(root, p, "candidates", {}, session="owner")["relations"]
    decide(root, p, "owner", relation["id"], True)
    current = product.tool_call(root, p, "overview", {}, session="owner")
    assert current["relations"] and "WAVE-321" in str(current)
    before = home.parent / "backup-before"
    operations.backup(root, before)
    print(json.dumps({"project": p, "a": a, "b": b, "relation": relation["id"]}))
elif action == "probe":
    p = sys.argv[3]
    # Only a throwaway copy is given to this legacy entry point.
    attempted = False
    try:
        product.tool_call(root, p, "overview", {}, session="owner")
    except ValueError as error:
        attempted = "newer notebook version" in str(error)
    with closing(vault.connect(root / "notebook.db", root=root, read_only=True)) as conn:
        conn.execute("PRAGMA query_only=ON")
        print(json.dumps({"refused_v4": attempted,
            "schema": conn.execute("PRAGMA user_version").fetchone()[0],
            "read_only_edit_check": conn.execute("SELECT count(*) FROM revision WHERE replacement LIKE '%BIND-456%'").fetchone()[0]}))
"""


def legacy(src, home, action, *args):
    result = subprocess.check_output([sys.executable, "-B", "-X", "utf8", "-I", "-c", LEGACY,
                                      str(src), action, *args], encoding="utf-8", cwd=home,
                                     env={**os.environ, "NORTHSTAR_HOME": str(home)}, timeout=90)
    return json.loads(result)


def run():
    from northstar_agent_memory import operations, policy, product, sessions
    from northstar_agent_memory.connectors.server import Server
    from northstar_agent_memory.core import vault
    from northstar_agent_memory.forgetting import forget_source
    from northstar_agent_memory.maintenance import store
    from northstar_agent_memory.runtime_cli import remember
    checks = {}
    report = {"legacy_source": SOURCE, "platform": sys.platform, "synthetic": True,
              "script_sha256_lf": hashlib.sha256(Path(__file__).read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
              "checks": checks}
    with tempfile.TemporaryDirectory(prefix="northstar-rollback-") as tmp:
        base = Path(tmp).resolve()
        home = base / "synthetic"
        home.mkdir()
        root, old = home / "data", base / "backup-before"
        os.environ["NORTHSTAR_HOME"] = str(home)
        for key in ("OPENAI_API_KEY", "CODEX_API_KEY", "CODEX_ACCESS_TOKEN", "ANTHROPIC_API_KEY",
                    "NORTHSTAR_COMPARE", "NORTHSTAR_DIRECTION", "NORTHSTAR_TEST_MODE"):
            os.environ.pop(key, None)
        if sys.platform != "win32":
            os.environ["NORTHSTAR_TEST_MODE"] = "1"
        src = unpack_old(base)
        seed = legacy(src, home, "seed")
        project = seed["project"]
        if sys.platform == "win32":
            report["sqlcipher"] = vault.verify(root)
            checks["encrypted"] = operations.verify(old)["format"] == 2

        def call(name, *, data=root, reader="owner", **args):
            return product.tool_call(data, project, name, args, session=reader)

        def schema():
            with closing(vault.connect(root / "notebook.db", root=root, read_only=True)) as conn:
                return conn.execute("PRAGMA user_version").fetchone()[0]

        checks["v3_original"] = schema() == 3
        checks["snapshot_not_a_live_profile"] = call("overview", data=old)["status"] == "read_off"
        same = base / "same-v3"
        checks["matching_pre_upgrade_restore"] = not operations.restore(old, same, current=root)["quarantined"]
        checks["independent_restored_migration"] = call("relations", data=same)["relations"][0]["id"] == seed["relation"]
        with patch.object(store, "BOUND_RELATIONS", store.BOUND_RELATIONS + "\nSELECT * FROM simulated_interruption;"):
            try:
                call("overview")
            except Exception as err:
                if "simulated_interruption" not in str(err):
                    raise
                checks["interrupted_migration_still_v3"] = schema() == 3
        assert checks.get("interrupted_migration_still_v3")
        os.environ.update(NORTHSTAR_COMPARE="1", NORTHSTAR_DIRECTION="1")
        view = call("overview")
        checks["v4_migration_preserved_relation"] = schema() == 4 and view["relations"][0]["id"] == seed["relation"]
        item = next(r for t in view["topics"] for r in t["ideas"] if r["source_id"] == seed["a"])
        call("correct", item_id=item["id"], action="replace", text="我决定订书机编号 BIND-456。",
             reason="盘点对象改变", expected_version=1)
        checks["expired_after_edit"] = not call("overview")["relations"]
        policy.select_sources(root, project, [], reader="guest")
        forget_source(root, project, seed["b"])
        goal = remember(root, project, "我的目标是全面准备 AI 系统设计面试。", "owner")["source_id"]
        offer = sessions.review(root, project, "owner", goal)["suggestion"]
        assert offer and offer["id"]
        checks["pending_before_rollback"] = True
        os.environ.pop("NORTHSTAR_COMPARE")
        os.environ.pop("NORTHSTAR_DIRECTION")
        policy.set_control(root, project, "update", False)
        policy.set_control(root, project, "capture", False)
        checks["switches_off"] = ("compare" not in Server(root, project, "owner").tools
                                  and not sessions.enabled() and not call("overview").get("compare_enabled"))
        checks["pending_disabled"] = not sessions.respond(root, project, "owner", goal, offer["id"], "好")["exercise"]
        checks["read_only_capture"] = remember(root, project, "合成测试。", "owner")["status"] == "capture_off"
        try:
            call("correct", item_id=item["id"], action="undo", expected_version=2)
        except PermissionError:
            checks["read_only_edit"] = True
        assert checks.get("read_only_edit")
        checks["read_only_maintenance"] = product.after_capture(root, project)["status"] == "paused"
        after = base / "backup-after"
        operations.backup(root, after)
        stale = base / "restore-pre-upgrade"
        checks["stale_restore_quarantined"] = (operations.restore(old, stale, current=root)["quarantined"]
                                               and call("overview", data=stale)["status"] == "read_off")
        fresh = base / "restore-current" / "data"
        checks["matching_restore_allowed"] = not operations.restore(after, fresh, current=root)["quarantined"]
        with policy.settings(fresh) as conn:
            checks["pending_discarded"] = not conn.execute("SELECT 1 FROM direction_offer").fetchone()
        operations.rebuild(fresh)
        for key, folder in (("candidate", root), ("rebuild", fresh)):
            hits = call("recall", data=folder, query="BIND-456 WAVE-321 PIER-529")["items"]
            checks[key + "_revision"] = ("WAVE-321" not in str(hits) and "PIER-529" not in str(hits)
                                        and any(row["version"] == 2 and "BIND-456" in row["text"] for row in hits))
            checks[key + "_original"] = "WAVE-321" in str(call("source", data=folder, source_id=seed["a"]))
            checks[key + "_selection"] = not call("overview", data=folder, reader="guest")["topics"]
            try:
                call("source", data=folder, source_id=seed["b"])
            except PermissionError:
                checks[key + "_erasure"] = True
            assert checks.get(key + "_erasure")
        result = legacy(src, fresh.parent, "probe", project)
        checks["legacy_refused_disposable_v4"] = result["refused_v4"] and result["schema"] == 4
        checks["read_only_revision_still_present"] = result["read_only_edit_check"] == 1
        checks["original_backup_still_verified"] = bool(operations.verify(old))
        if sys.platform == "win32":
            checks["markers_not_in_plaintext"] = all(
                word not in path.read_bytes() for tree in (root, old, after, fresh, stale)
                for path in tree.rglob("*") if path.is_file() for word in (b"PIER-529", b"WAVE-321", b"BIND-456"))
    report["passed"] = all(checks.values())
    return report


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="new receipt file only")
    args = parser.parse_args()
    if args.out and args.out.exists():
        raise FileExistsError(args.out)
    result = run()
    output = json.dumps(result, ensure_ascii=False, indent=2)
    if args.out:
        with args.out.open("x", encoding="utf-8") as stream:
            stream.write(output + "\n")
    print(output)
    raise SystemExit(int(not result["passed"]))
