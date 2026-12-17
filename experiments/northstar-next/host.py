"""Optional live check, using two ephemeral Codex threads and a fresh Windows vault."""
import os
import sys
import shutil
import tempfile
import secrets
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from northstar_agent_memory import product
from northstar_agent_memory.core import vault
from northstar_agent_memory.models.harness_codex import require_codex_subscription
from northstar_agent_memory.connectors.codex_run import run_turn


def main():
    if sys.platform != "win32":
        raise RuntimeError("this demonstration requires Windows vault enrollment")
    with tempfile.TemporaryDirectory(prefix="ns-two-turn-") as d:
        root, work = Path(d) / "data", Path(d) / "fictional"
        work.mkdir()
        os.environ["NORTHSTAR_HOME"] = d
        for key in ("OPENAI_API_KEY", "CODEX_API_KEY", "CODEX_ACCESS_TOKEN", "NORTHSTAR_TEST_MODE"):
            os.environ.pop(key, None)
        vault.enroll(root)
        require_codex_subscription({"harness":{"require_plan_login":True,"isolate_codex_config":True,
                                               "profile_root":str(root)}}, Path(shutil.which("codex.exe")))
        project = product.register(root, work)
        session = "synthetic"
        def call(name, **args):
            return product.tool_call(root, project, name, args, session=session)
        old, new = ["LANTERN-" + secrets.token_hex(5) for _ in range(2)]
        def words(marker):
            return "I decided to use " + marker + " for the fictional greenhouse label."
        delivered = []
        a = run_turn(root, project, work, session, words(old) + " Respond simply with OK.",
                     on_answer=delivered.append)
        messages = call("source",source_id=a["source_id"])["messages"]
        def entries():
            return [r for t in call("overview")["topics"] for r in t["ideas"]
                    if r["source_id"] == a["source_id"] and r["kind"] == "decision"]
        row, = entries()
        check = {"captured_both": [m["speaker"] for m in messages] == ["user","assistant"],
                 "exact_answer": messages[-1]["text"] == a["answer"], "old_in_map": old in row["text"]}
        call("correct", item_id=row["id"], action="correct", expected_version=row["version"],
             text=words(new), reason="Synthetic label correction.")
        check["updated_in_map"] = [r["text"] for r in entries()] == [words(new)]
        prompt = ("Call Northstar recall in pull mode for fictional greenhouse label. "
                  "Reply with the exact current label code alone, excluding historical versions.")
        b = run_turn(root, project, work, session, prompt, on_answer=delivered.append)
        check.update(new_threads=bool(a["host_thread"]) and a["host_thread"] != b["host_thread"],
                     two_delivered=delivered == [a["answer"],b["answer"]],
                     no_push=b["pushed_count"] == 0,
                     used_recall=any(c["tool"] == "recall" and c["success"] for c in b["calls"]),
                     new_answer_only=b["answer"].strip() == new and old not in b["answer"])
        print(json.dumps({"checks":check, "calls":b["calls"],"push_count":b["pushed_count"],
                          "seconds":[x["elapsed_seconds"] for x in (a,b)],"usage":[x["usage"] for x in (a,b)]},
                         indent=2))


if __name__ == "__main__":
    main()
