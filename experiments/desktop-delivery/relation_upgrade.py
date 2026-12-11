"""Reproduce the 0.2.1 to 0.2.2 SQLCipher notebook upgrade with two isolated wheel installs.

From the source checkout, with Python 3.14 and uv available, run
python experiments/desktop-delivery/relation_upgrade.py dist/OLD.whl dist/NEW.whl --output receipt.json
The controller uses the repository's locked dependency versions. Add --offline to require the uv cache.
Every product phase runs under python -I in a new process. Only synthetic data is created.
"""
from __future__ import annotations

import argparse
import hashlib
from importlib.metadata import version
import json
import os
from pathlib import Path
import platform
import runpy
import shutil
import subprocess
import sys
import tempfile
import time


VERSIONS = ("0.2.1", "0.2.2")
DIGESTS = ("ec59a2c40c64200e53407b383594b665734a1db05d3e61ca0d049ab68535fed3",
           "c6c34a1006f8dbc13821c946808e18ccafe9ee8dc5ae1c785ea042cd2c739089")
DRIVER = Path(__file__).resolve()


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def require(check, message):
    if not check:
        raise RuntimeError(message)


def journal(root):
    from northstar_agent_memory.maintenance.store import database
    with database(root) as conn:
        require(conn.execute("PRAGMA user_version").fetchone()[0]==3,"Unexpected upgraded notebook schema")
        require(not conn.execute("PRAGMA foreign_key_check").fetchall(),"Foreign key violation")
        require(conn.execute("PRAGMA integrity_check").fetchone()[0]=="ok","Notebook integrity check failed")
        require(not conn.execute("PRAGMA cipher_integrity_check").fetchall(),"SQLCipher integrity check failed")
        return [tuple(row) for row in conn.execute(
            "SELECT seq,relation_id,status,recorded_at,origin FROM relation_state ORDER BY seq")]


def phase(step):
    from northstar_agent_memory import operations, paths, policy, product
    from northstar_agent_memory.core import vault
    from northstar_agent_memory.core.history import SQLiteHistoryStore
    from northstar_agent_memory.maintenance import decide_relation, relations
    from northstar_agent_memory.maintenance.store import database
    from northstar_agent_memory.transcript import Message, Source

    expected = VERSIONS[0] if step=="create" else VERSIONS[1]
    require(version("northstar-agent-memory")==expected,"Unexpected installed distribution version")
    base = Path.cwd()
    root = paths.data_root()
    archive = base/"archive"
    scratch = base/"observation.json"
    require(root==base/("restored" if step in ("restore","reopen") else "original")/"data",
            "Refuse a non-isolated profile")
    if step=="create":
        vault.enroll(root,create_key=sys.platform=="linux")
        project = policy.register(root,base)
        with SQLiteHistoryStore(root) as store:
            for n,wording in enumerate(("I decided to survey waterbirds.","My goal is to count nesting pairs.")):
                sid = f"synthetic-{n}"
                store.add_source(Source(sid,title="Tern survey"),scope=project)
                store.append_message(Message(sid+":0",sid,0,"user",wording,origin="typed"))
        work = product.after_capture(root,project)
        require(work["status"]=="ok" and work["processed"]==2 and work["calls"]==0,"Unexpected local maintenance")
        candidate, = relations(root,scope=project,candidates=True)
        time.sleep(0.025)  # distinct observation instants on a millisecond clock
        decide_relation(root,scope=project,relation_id=candidate["id"],confirm=True)
        confirmed, = relations(root,scope=project)
        require(candidate["recorded_at"]<confirmed["recorded_at"],"Distinct old decision times required")
        with database(root) as conn:
            require(conn.execute("PRAGMA user_version").fetchone()[0]==2,"Expected the old notebook schema")
            require(not conn.execute("SELECT 1 FROM sqlite_master WHERE name='relation_state'").fetchone(),
                    "The old notebook unexpectedly has an event history")
        scratch.write_text(json.dumps(dict(project=project,rid=candidate["id"],original_candidate=candidate["recorded_at"],
                                           confirmed=confirmed["recorded_at"])),encoding="utf-8")
        return {"old_schema":2,"zero_model_calls":True}

    state = json.loads(scratch.read_text(encoding="utf-8"))
    if step=="restore":
        require(not (base/"original"/"data").exists(),"Source profile is still available at its former location")
        operations.restore(archive,root)
        return {"cold_restore":True}
    project,rid = state["project"],state["rid"]
    if step=="migrate":
        original, = journal(root)
        require(original[1:]==(rid,"confirmed",state["confirmed"],"legacy_snapshot"),"Incorrect legacy snapshot")
        decide_relation(root,scope=project,relation_id=rid,confirm=False)
        decide_relation(root,scope=project,relation_id=rid,confirm=False)
        time.sleep(0.025)
        decide_relation(root,scope=project,relation_id=rid,confirm=True)
        rows = journal(root)
        require([r[2] for r in rows]==["confirmed","rejected","confirmed"],"Incorrect decision history or duplicate retry")
        state["rows"] = rows
        scratch.write_text(json.dumps(state),encoding="utf-8")
        return {"schema":3,"legacy_origin":"legacy_snapshot","same_state_retry_added_events":0}
    if step=="backup":
        operations.backup(root,archive)
        require(operations.verify(archive)["format"]==2,"Archive was not vault-protected")
        for path in (root/"notebook.db",archive/"notebook.db"):
            require(path.read_bytes()[:16]!=b"SQLite format 3\0","Unencrypted notebook encountered")
        root.rename(base/"unavailable-original")
        return {"encrypted_archive_verified":True,"original_removed_from_active_location":True}
    require(step=="reopen","Unexpected verifier phase")
    rows = journal(root)
    require([list(r) for r in rows]==state["rows"],"Restored journal differs from pre-backup rows")
    for pending in (False,True):
        require(not relations(root,scope=project,as_of=state["original_candidate"],candidates=pending),
                "Invented history before the old system's retained timestamp")
    for _,_,status,stamp,_ in rows:
        links = relations(root,scope=project,as_of=stamp)
        require([r["id"] for r in links]==([rid] if status=="confirmed" else []),"Incorrect dated state")
        require(not relations(root,scope=project,as_of=stamp,source_ids=["synthetic-0"]),
                "An unselected source endpoint leaked")
    require(not (root/"notebook.db").read_bytes().startswith(b"SQLite format 3\0"),"Unencrypted restored notebook")
    return {"restored_events":len(rows),"ordered_states":[r[2] for r in rows],"exact_rows_recovered":True,
            "prior_candidate_withheld_as_unknown":True,"scope_and_as_of_verified":True,"foreign_key_violations":0,
            "sqlite_and_cipher_integrity":"ok","sqlcipher_version":vault.verify(root),"plaintext_database_headers":0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("old_wheel",type=Path)
    parser.add_argument("new_wheel",type=Path)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--offline",action="store_true")
    args = parser.parse_args()
    require(sys.platform in ("linux","win32"),"Requires Windows DPAPI or a Linux mounted-secret vault")
    uv = shutil.which("uv")
    require(uv is not None,"Install uv to construct the two environments")
    wheels = [args.old_wheel.resolve(),args.new_wheel.resolve()]
    require(tuple(map(digest,wheels))==DIGESTS,"Input wheel hash differs from the frozen release")
    verify = runpy.run_path(str(DRIVER.with_name("verify_release.py")))["verify_installed_files"]
    result = {"driver_sha256":digest(DRIVER),"platform":platform.system(),"python":platform.python_version(),
              "vault_provider":"windows-dpapi" if os.name=="nt" else "linux-mounted-secret","wheels":[],"phases":{}}
    flags = ["--offline"] if args.offline else []
    with tempfile.TemporaryDirectory(prefix="northstar-relation-upgrade-") as folder:
        base = Path(folder).resolve()
        constraints = base/"requirements.txt"
        subprocess.run([uv,*flags,"export","--locked","--no-dev","--no-emit-project","--no-hashes","--no-header","-o",str(constraints)],
                       cwd=DRIVER.parents[2],stdout=subprocess.DEVNULL,check=True,timeout=90)
        result["constraints_sha256"] = digest(constraints)
        interpreters = []
        for wheel,ver,sha in zip(wheels,VERSIONS,DIGESTS,strict=True):
            envdir = base/("venv-"+ver)
            py = envdir/("Scripts/python.exe" if os.name=="nt" else "bin/python")
            subprocess.run([uv,*flags,"venv","--python",sys.executable,str(envdir)],cwd=base,check=True,timeout=90)
            subprocess.run([uv,*flags,"pip","install","--python",str(py),"-c",str(constraints),str(wheel)],
                           cwd=base,check=True,timeout=180)
            result["wheels"].append({"version":ver,"sha256":sha,"installed_package_files_matched":verify(py,wheel)})
            interpreters.append(py)
        env = {k:v for k,v in os.environ.items() if not (k.startswith("NORTHSTAR_") or k in
               ("PYTHONPATH","CREDENTIALS_DIRECTORY","ANTHROPIC_API_KEY","OPENAI_API_KEY"))}
        env["XDG_CONFIG_HOME"] = str(base/"config")
        for step in ("create","migrate","backup","restore","reopen"):
            env["NORTHSTAR_HOME"] = str(base/("restored" if step in ("restore","reopen") else "original"))
            py = interpreters[0 if step=="create" else 1]
            out = subprocess.check_output([str(py),"-I",str(DRIVER),"--phase",step],cwd=base,env=env,text=True,timeout=90)
            result["phases"][step] = json.loads(out)
    with args.output.open("x",encoding="utf-8") as saved:
        json.dump(result,saved,indent=2)
        saved.write("\n")


if __name__=="__main__":
    if len(sys.argv)==3 and sys.argv[1]=="--phase":
        print(json.dumps(phase(sys.argv[2])))
    else:
        main()
