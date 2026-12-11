"""Replay every E001 product question after repairs, preserving the original answers."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile

from e001 import ROOT, READER, append, call, limited, read, save
from northstar_agent_memory import config, operations, policy, product
from northstar_agent_memory.forgetting import forget_source
from northstar_agent_memory.models.harness_codex import CodexExec
from northstar_agent_memory.runtime_cli import dispatch


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("binary",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("--prepare-only",action="store_true",help="verify scoped packets without a model answer")
    p.add_argument("--model-maintenance",action="store_true",help="enable the ordinary authorized project plan for maintenance and searched terms")
    p.add_argument("--only",nargs="+",help="label a bounded known-case regression; original prefix ingestion days are retained")
    args=p.parse_args()
    args.out.mkdir(exist_ok=False)
    events=read(ROOT/"cases/direction-timeline.json")["events"]
    rubric=read(ROOT/"cases/direction-probes.json")["probes"]
    probes=[{k:q[k] for k in ("id","cutoff","audience","question")} for q in rubric]
    selected=set(args.only or [q["id"] for q in probes if q["audience"]!="system_audit"])
    if not selected<={q["id"] for q in probes if q["audience"]!="system_audit"}:
        raise ValueError("unknown or non-semantic probe")
    until=max(q["cutoff"] for q in probes if q["id"] in selected)
    contexts=[]
    from northstar_agent_memory import __file__ as package_path
    source=Path(package_path).parent
    digest=hashlib.sha256()
    for path in sorted(source.rglob("*.py")):
        digest.update(path.relative_to(source).as_posix().encode());digest.update(path.read_bytes())
    save(args.out/"freeze.json",{"product_source_sha256":digest.hexdigest(),"driver_sha256":hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                                "prior":"E001-run-01","kind":"known-case regression","model":"gpt-6-astra","reader":READER,
                                "model_maintenance":args.model_maintenance,
                                "selected_probes":sorted(selected),
                                "change":"retain source title and occurrence in scoped product excerpt; same 700-word cap and request"})
    with tempfile.TemporaryDirectory(prefix="northstar-e001-repeat-") as d:
        base=Path(d)
        root=base/"db";repo=base/"work";repo.mkdir()
        os.environ["NORTHSTAR_HOME"]=str(base/"plan")
        setting=config.settings_path()
        setting.parent.mkdir(parents=True)
        setting.write_text('[models.openai]\nworker_small="gpt-6-astra"\n[harness]\ntimeout_s=90\ncodex_binary='
                           +json.dumps(str(args.binary))+"\n",encoding="utf-8")
        cfg=config.load();cfg["models"]["openai"]["answerer"]="gpt-6-astra"
        cfg["harness"].update(codex_binary=str(args.binary),timeout_s=90,isolate_codex_config=True)
        host=CodexExec(cfg)
        project=policy.register(root,repo)
        if args.model_maintenance:
            dispatch(argparse.Namespace(desk_command="init",folder=repo,model="openai",daily_calls=32),root)
        prior="";deleted=set();maintenance=[]
        for day in sorted({q["cutoff"] for q in probes}):
            if day>until:
                break
            policy.select_sources(root,project,None)
            added=[e for e in events if prior<e["recorded_at"]<=day]
            for e in added:
                append(root,project,e)
            def drain():
                while True:
                    run=product.after_capture(root,project)
                    maintenance.append({"day":day,**{k:run.get(k) for k in ("status","processed","items","pending","calls","input_tokens","output_tokens","cost_usd","latency_s")}})
                    save(args.out/"maintenance.json",maintenance)
                    if run.get("status")!="ok":
                        raise ValueError("product maintenance paused or failed; see receipt")
                    if not run.get("pending"):
                        return
                    if not run.get("processed"):
                        raise RuntimeError("maintenance did not advance")
            drain()
            for e in added:
                if e["kind"]=="erasure_request":
                    for sid in e["references"]:
                        forget_source(root,project,sid)
                        deleted.add(sid)
                    operations.rebuild(root)
                    drain()
            prior=day
            for q in (p for p in probes if p["cutoff"]==day and p["id"] in selected):
                allowed=[e["id"] for e in events if e["recorded_at"]<=day and e["id"] not in deleted and
                         (q["audience"]=="person" or e["visibility"]=="work")]
                policy.select_sources(root,project,allowed)
                packet=product.tool_call(root,project,"recall",{"query":q["question"],"mode":"pull","limit":30,
                   "include_assistant":bool(re.search(r"assistant|draft|summary|inference",q["question"],re.I))},session="e001")
                text=limited([f"[{r['message_id']}] {r.get('occurred_at')} {r['speaker']} / {r['attribution']} / "
                    f"source title {r.get('source_title') or r.get('title') or ''}: {r.get('display') or r['text']}" for r in packet["items"]])
                contexts.append({"id":q["id"],"arm":"product","day":day,"audience":"personal" if q["audience"]=="person" else "work",
                                 "question":q["question"],"text":text})
        save(args.out/"contexts.json",contexts)
        if args.model_maintenance:
            with policy.settings(root) as db:
                calls,inp,out=db.execute("SELECT coalesce(sum(calls),0),coalesce(sum(inp),0),coalesce(sum(out),0) FROM plan_usage").fetchone()
            save(args.out/"project-plan-usage.json",{"durable_calls":calls,"input_including_cache":inp,"output":out,"daily_cap":32})
        if args.prepare_only:
            return
        def answer(row):
            reply=call(host,READER,f"Today is {row['day']}. Historical evidence:\n{row['text']}\n\nQuestion: {row['question']}")
            return {"id":row["id"],"arm":"product",**reply}
        with (args.out/"answers.jsonl").open("x",encoding="utf-8") as f,ThreadPoolExecutor(max_workers=3) as pool:
            for row in pool.map(answer,contexts):
                f.write(json.dumps(row,ensure_ascii=False)+"\n");f.flush()


if __name__=="__main__":
    main()
