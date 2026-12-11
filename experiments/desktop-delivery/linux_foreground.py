"""Exercise the installed CLI's foreground queue and loopback reader on a native Linux user account."""
import argparse
import json
import os
from pathlib import Path
import platform
import secrets
import subprocess
import tempfile
import time
import urllib.request

from northstar_agent_memory.core.history import SQLiteHistoryStore
from northstar_agent_memory.transcript import Message, Source


def enqueue_fixture(cli, base):
    """Create a private enrolled profile and one uncached synthetic user message."""
    for name in ("NORTHSTAR_TEST_MODE", "CREDENTIALS_DIRECTORY"):
        os.environ.pop(name, None)
    root = base / "profile/data"
    work = base / "work"
    work.mkdir()
    key = base / "secret/vault.key"
    key.parent.mkdir(mode=0o700)
    fd = os.open(key, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o400)
    with os.fdopen(fd, "wb") as sink:
        sink.write(secrets.token_bytes(32))
    os.environ.update(NORTHSTAR_HOME=str(base / "profile"), NORTHSTAR_VAULT_KEY_FILE=str(key))
    env = dict(os.environ)

    def run(*words):
        return subprocess.check_output([str(cli), *words], cwd=work, env=env, text=True, timeout=40)

    run("capture", "enroll", "--vault")
    project = json.loads(run("desk", "init", str(work)))["project"]
    token = "CHECK-" + secrets.token_hex(5).upper()
    source = Source("linux-fixture", app="synthetic", started_at="2026-12-01T09:00:00Z")
    source.messages = [Message("m1", source.id, 0, "user", "We decided to use assembly code " + token + ".", source.started_at)]
    with SQLiteHistoryStore(root) as db:
        db.add_source_from_transcript(source, scope=project)
    return env, root, work, project, token, run


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("cli",type=Path)
    p.add_argument("receipt",type=Path)
    args=p.parse_args()
    assert platform.system()=="Linux" and os.getuid()!=0
    if args.receipt.exists():raise FileExistsError(args.receipt)
    with tempfile.TemporaryDirectory(prefix="ns-worker-",dir=Path.home()) as folder:
        base=Path(folder)
        env,root,work,project,token,run=enqueue_fixture(args.cli,base)
        checks={}
        for stage in ("start","restart"):
            proc=subprocess.Popen([str(args.cli),"desk","worker"],cwd=work,env=env,
                                  stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            try:
                for _ in range(120):
                    status=json.loads(run("desk","status"))
                    if status["running"] and (status["last_worker"] or {}).get("pid")==proc.pid:break
                    if proc.poll() is not None:raise RuntimeError("worker exited early")
                    time.sleep(.2)
                else:raise TimeoutError("worker status")
                checks[stage+"_foreground"]=True
                if stage=="start":
                    checks["background_processed_source"] = status["last_worker"]["projects"][project].get("processed")==1
                    answer=json.loads(run("desk","read","--project",project,"recall","--args",'{"query":"Which assembly code did we decide on?"}'))
                    checks["cited_assembly_code"]=any(token in r["text"] and r["message_id"]=="m1" for r in answer["items"])
                run("desk","stop")
                checks[stage+"_clean_stop"]=proc.wait(timeout=10)==0 and not json.loads(run("desk","status"))["running"]
            finally:
                if proc.poll() is None:proc.terminate();proc.wait(timeout=10)
        reader=subprocess.Popen([str(args.cli),"desk","map","--project",project,"--no-browser"],cwd=work,
                                env=env,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True)
        try:
            url=reader.stdout.readline().strip()
            address,secret=url.split("#")
            req=urllib.request.Request(address+"api",method="POST",data=json.dumps({"name":"overview","args":{}}).encode(),
                                       headers={"Authorization":"Bearer "+secret,"Content-Type":"application/json"})
            with urllib.request.urlopen(req,timeout=5) as r:
                checks["loopback_reader_authenticated"]=r.status==200 and bool(json.load(r))
        finally:
            reader.terminate();reader.wait(timeout=10)
        checks["sqlcipher_database_nonplaintext"]=(root/"history.db").read_bytes()[:16]!=b"SQLite format 3\0"
        record={"platform":platform.platform(),"python":platform.python_version(),"uid":os.getuid(),"test_mode":False,"model_calls":0,
                "user_service_manager_live_tested":False,"checks":checks}
        args.receipt.write_text(json.dumps(record,indent=2),encoding="utf-8")
        print(record)
        assert all(checks.values())


if __name__=="__main__":
    main()
