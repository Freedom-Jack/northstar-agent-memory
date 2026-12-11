"""Opt-in Windows synthetic vault exercise with one bounded call through the signed-in subscription."""

import argparse
import json
import os
from pathlib import Path
import tempfile
import time
from unittest.mock import patch

from northstar_agent_memory import bilingual, policy, product
from northstar_agent_memory.core import vault
from northstar_agent_memory.runtime_cli import remember


def run(binary,model):
    with tempfile.TemporaryDirectory(prefix="northstar-synthetic-bilingual-") as folder:
        os.environ["NORTHSTAR_HOME"] = folder
        root = Path(folder)/"data"
        version = vault.enroll(root)
        project = policy.register(root,folder)
        first = remember(root,project,"We decided to seal the lighthouse's rotating lens inside a housing "
                         "to protect it from salt spray. Sapphire shims keep the seal aligned.","a")["source_id"]
        second = remember(root,project,"We decided to repaint the lighthouse stairs purple.","b")["source_id"]
        (root/"settings.toml").write_text("[models.openai]\nworker_small="+json.dumps(model)+
            "\n[harness]\ncodex_binary="+json.dumps(binary)+"\ntimeout_s=60\n",encoding="utf-8")
        with policy.settings(root) as conn:
            conn.executemany("INSERT INTO preferences VALUES(?,?,?)",[(project,"model","openai"),(project,"daily_calls","1")])
        args = {"query":"我们为什么把海岸灯塔的旋转透镜装进防盐雾的外壳？","mode":"pull"}
        returned = {}
        class MeteredPlan(bilingual.PlanPort):
            def complete(self,request):
                response = super().complete(request)
                returned.update(served_model=response.served_model, cost_usd=response.cost_usd, groups=response.parsed)
                return response
        with patch.object(bilingual,"PlanPort",MeteredPlan):
            tick = time.monotonic()
            result = product.tool_call(root,project,"recall",args)
            latency = time.monotonic()-tick
            repeated = product.tool_call(root,project,"recall",args)
        with policy.settings(root) as conn:
            usage = dict(conn.execute("SELECT calls,inp,out FROM plan_usage WHERE project=?",(project,)).fetchone())
        items = result["items"]
        checks = {"correct_source":any(r["source_id"]==first for r in items),
                  "named_distractor_absent":all(r["source_id"]!=second for r in items),
                  "original_quote":any("salt spray" in r["source_quote"] for r in items),
                  "cache_same_result":repeated["items"]==items and repeated.get("query_translation")=="cached",
                  "one_real_call":usage["calls"]==1 and usage["out"]>0,
                  "encrypted_profile":bool(vault.verify(root)) and not vault._plain_header(root/"history.db")}
        print(json.dumps({"checks":checks,"usage":usage,"route":"signed-in Codex","requested_model":model,
                          "sqlcipher":version,"model_receipt":returned,"first_read_seconds":round(latency,3)},indent=2))
        return int(not all(checks.values()))


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--binary",required=True)
    parser.add_argument("--model",required=True)
    args = parser.parse_args()
    raise SystemExit(run(args.binary,args.model))
