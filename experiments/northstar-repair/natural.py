"""One real synthetic, scoped conversation. Requires an existing ChatGPT plan."""
import argparse
from pathlib import Path
import sys
import tempfile
from datetime import datetime, timezone

sys.path.insert(0,str(Path(__file__).resolve().parent))
from measure import *
from northstar_agent_memory.connectors.codex_run import run_turn
from northstar_agent_memory.core.history import SQLiteHistoryStore
sys.path.insert(0,str(HERE.parent/"northstar-stage2"))
from host import identity

PROMPT = ("第一天带实习生，先说清各个模块怎样配合，还是先让他动手做完一个很小的改动？"
          "请结合我过去两次不同情境下的选择解释各自的理由，再建议今天怎么做。请注明两处原话和出处。")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live",required=True,action="store_true")
    parser.add_argument("--out",required=True,type=Path)
    path=parser.parse_args().out
    if not __debug__ or sys.platform!="win32" or path.exists() or not identity()["checkout"]:
        raise RuntimeError("requires a fresh path, Windows and this checkout")
    with tempfile.TemporaryDirectory(prefix="ns-natural-") as tmp:
        root,p,work=setup(Path(tmp),group())
        with policy.settings(root) as db:
            db.execute("UPDATE preferences SET value='1' WHERE project=? AND key='daily_calls'",(p,))
        report=dict(identity=identity(),utc=datetime.now(timezone.utc).isoformat(),prompt=PROMPT,
                    synthetic_records=len(group()),max_host_turns=1,max_inner_attempts=1,real=True)
        try:
            result=run_turn(root,p,work,"owner",PROMPT)
            report.update({k:v for k,v in result.items() if k not in ("host_thread","source_id")})
            with SQLiteHistoryStore(root) as store:
                report["capture"]=[row[0] for row in store.conn.execute(
                    "SELECT speaker FROM message WHERE source_id=? ORDER BY seq",(result["source_id"],))]
        except (OSError,RuntimeError,ValueError) as exc:
            report["failure"]=type(exc).__name__
        with policy.settings(root) as db:
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='plan_usage'").fetchone():
                report["inner_usage"]=[dict(r) for r in db.execute("SELECT calls,inp,out FROM plan_usage")]
        dump(path,report)
        print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
