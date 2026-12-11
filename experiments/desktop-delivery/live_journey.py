"""Exercise two real plan-backed host sessions, background extraction, reader correction and encrypted recovery."""

import argparse
import hashlib
import json
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from northstar_agent_memory import __version__, operations
from northstar_agent_memory.connectors.codex_run import run_turn
from northstar_agent_memory.core import vault
from northstar_agent_memory.reader_ui import make_server


def desk(home, *args):
    child = subprocess.run([sys.executable, "-I", "-m", "northstar_agent_memory.runtime_cli", "desk", *map(str,args)],
                           cwd=home,env={**os.environ,"NORTHSTAR_HOME":str(home)},capture_output=True,
                           encoding="utf-8",errors="replace",timeout=80)
    if child.returncode:
        raise RuntimeError("desk " + args[0] + " failed: " + child.stderr[-400:])
    return json.loads(child.stdout)


def background_receipt(root, sources):
    """Audit completed model work directly. Do not start, call, or feed the worker from the experiment."""
    deadline = time.monotonic() + 140
    while time.monotonic() < deadline:
        if (root/"notebook.db").exists():
            with closing(vault.connect(root/"notebook.db",root=root,read_only=True)) as conn:
                present = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='unit'").fetchone()
                if present:
                    observed = conn.execute("""SELECT source_id,state,model,input_tokens,output_tokens,attempts,error
                        FROM unit WHERE source_id IN ({})""".format(",".join("?" for _ in sources)),sources).fetchall()
                    if any(row[-1] for row in observed):
                        raise RuntimeError("background extraction failed: "+",".join({r[-1] for r in observed if r[-1]}))
                    done = [r for r in observed if r[1]=="done" and r[3]>0 and r[4]>0]
                    if (len(observed)==2*len(sources) and all(r[1]=="done" for r in observed)
                            and {r[0] for r in done}==set(sources)):
                        return [{"source":sources.index(r[0])+1,"model_requested":r[2],"input_tokens":r[3],
                                 "output_tokens":r[4],"attempts":r[5]} for r in sorted(done,key=lambda v:sources.index(v[0]))]
        time.sleep(.7)
    raise RuntimeError("timed out waiting for completed, metered background units for both speakers of each source")


def lookup_and_correct(root,project,source_id,original,updated):
    server,url = make_server(root,project,"human-reader")
    thread = threading.Thread(target=server.serve_forever,daemon=True)
    thread.start()
    base,token = url.split("/#")
    def post(name,**args):
        req = urllib.request.Request(base+"/api",data=json.dumps({"name":name,"args":args}).encode(),
                                     headers={"Content-Type":"application/json","Authorization":"Bearer "+token,"Origin":base})
        with urllib.request.urlopen(req,timeout=30) as response:
            return json.load(response)
    try:
        with urllib.request.urlopen(base+"/",timeout=10) as page:
            assert page.status==200 and b"reader.js" in page.read()
        view = post("overview")
        assert original in json.dumps(view)
        matches = post("recall",query="Which shipment identifier did we decide to use?",mode="pull")["items"]
        decision = next(item for item in matches if item["kind"]=="decision" and item["source_id"]==source_id and original in item["text"])
        messages = post("source",source_id=source_id,message_id=decision["message_id"])["messages"]
        assert messages[0]["speaker"]=="user" and original in messages[0]["text"]
        corrected = post("correct",item_id=decision["id"],action="replace",text="We decided to use shipment identifier "+updated+".",
                         reason="The fictional manifest was amended.",expected_version=decision["version"])["item"]
        assert corrected["version"]==decision["version"]+1
        return corrected["version"]
    finally:
        server.shutdown()
        server.server_close()
        thread.join(5)


def journey(worker_model):
    if os.name != "nt":
        raise ValueError("this scenario measures the Windows current-user vault")
    started = time.monotonic()
    checks = {}
    receipt = {"scenario":"AC14 live Codex, automatic plan maintenance, human reader and encrypted restore",
               "started_utc":datetime.now(timezone.utc).isoformat(),"version":__version__,"platform":sys.platform,
               "script_sha256":hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),"data":"synthetic",
               "consent":"explicit desk init, OpenAI subscription, only this temporary project",
               "budget":{"normal_codex_turns":2,"daily_background_focus_and_lookup_attempts":6,"API_keys_used":False},
               "checks":checks}
    with tempfile.TemporaryDirectory(prefix="northstar-full-live-") as folder:
        base=Path(folder)
        home,workspace=base/"profile",base/"fictional-atlas"
        home.mkdir()
        workspace.mkdir()
        os.environ["NORTHSTAR_HOME"]=str(home)
        root=home/"data"
        config=desk(home,"init",workspace,"--model","openai","--daily-calls",6)
        project=config["project"]
        assert config["model"]=="openai" and config["daily_calls"]==6
        receipt["sqlcipher"]=vault.enroll(root)
        if worker_model:
            (root/"settings.toml").write_text('[models.openai]\nworker_small='+json.dumps(worker_model)+'\n',encoding="utf-8")
        binary=shutil.which("codex.exe")
        receipt["codex_version"]=subprocess.check_output([binary,"--version"],encoding="utf-8").strip()
        code="ATLAS-"+secrets.token_hex(5).upper()
        second_code="FIELD-"+secrets.token_hex(4).upper()
        fixed="ATLAS-"+secrets.token_hex(5).upper()
        displayed=[]
        try:
            first=run_turn(root,project,workspace,"host-one","We decided to use shipment identifier "+code+
                           " for the fictional atlas. Acknowledge briefly.",on_answer=displayed.append)
            checks["worker_started_by_capture"]=operations.running(root)
            sources=[first["source_id"]]
            background_receipt(root,sources)
            second=run_turn(root,project,workspace,"host-two","I decided that field notes use tag "+second_code+
                            ".\nUse Northstar overview to find our earlier shipment identifier, open its original source "
                            "with Northstar source, and reply with only the earlier shipment identifier.",on_answer=displayed.append)
            sources.append(second["source_id"])
            receipt["background_units"]=background_receipt(root,sources)
            checks["two_new_model_threads"]=bool(first["host_thread"]) and first["host_thread"]!=second["host_thread"]
            checks["answers_delivered"]=displayed==[first["answer"],second["answer"]]
            checks["host_recovered_unseen_identifier"]=code in second["answer"]
            checks["real_host_opened_map_and_source"]={"overview","source"}<={c["tool"] for c in second["calls"] if c["success"]}
            checks["two_distinct_sources_with_completed_model_extraction"]=len(set(sources))==2 and len(receipt["background_units"])==2
            receipt["host_turns"]=[{"seconds":r["elapsed_seconds"],"usage":r["usage"],"calls":r["calls"]} for r in (first,second)]
            version=lookup_and_correct(root,project,sources[0],code,fixed)
            checks["authenticated_reader_opened_map_and_original_then_corrected"]=version>=2
            def lookup(profile_home):
                answer=desk(profile_home,"ask","--project",project,"Which shipment identifier did we decide to use?")
                return [r for r in answer["items"] if r["kind"]=="decision" and r["source_id"]==sources[0]]
            before=lookup(home)
            checks["fresh_process_sees_corrected_decision"]=any(fixed in r["text"] and r["version"]==version for r in before)
            usage=desk(home,"status")["model_usage"]
            receipt["plan_meter"]=[{k:r[k] for k in ("calls","inp","out")} for r in usage]
            checks["within_plan_allowance"]=bool(usage) and 2<=sum(r["calls"] for r in usage)<=6
        finally:
            stopped=desk(home,"stop")
            if stopped["running"]:
                raise RuntimeError("the dedicated synthetic worker did not stop")
        checks["worker_stopped"]=True
        backup=base/"backup"
        files=desk(home,"backup",backup)["files"]
        checks["backup_verified"]=files==desk(home,"verify",backup)["verified_files"]
        restored_home=base/"restored"
        desk(home,"restore",backup,restored_home/"data")
        checks["restored_fresh_process_matches_prior_state"]=lookup(restored_home)==before
        checks["original_source_preserved_after_correction"]=code in json.dumps(desk(restored_home,"read","--project",project,"source",
                                             "--args",json.dumps({"source_id":sources[0]}))["messages"])
        checks["profile_snapshot_restored_canaries_absent_at_rest"]=all(
            all(value.encode() not in f.read_bytes() for value in (code,second_code,fixed))
            for tree in (root,backup,restored_home/"data") for f in tree.rglob("*") if f.is_file())
        receipt.update({"backup_files":files,"elapsed_seconds":round(time.monotonic()-started,2),"passed":all(checks.values())})
    return receipt


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--worker-model",help="an available subscription worker model; omitted uses the installed defaults")
    parser.add_argument("--receipt",type=Path,help="new file for aggregate results")
    args=parser.parse_args()
    if args.receipt and args.receipt.exists():
        raise FileExistsError(args.receipt)
    report=journey(args.worker_model)
    output=json.dumps(report,indent=2,ensure_ascii=False)
    if args.receipt:
        args.receipt.write_text(output+"\n",encoding="utf-8")
    print(output)
    raise SystemExit(int(not report["passed"]))
