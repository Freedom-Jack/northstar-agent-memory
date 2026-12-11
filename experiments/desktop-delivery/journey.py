"""Exercise an installed Northstar without a checkout on its import path. Synthetic material only."""
from __future__ import annotations

import argparse
from http.client import HTTPConnection
import json
import os
import platform
from queue import Queue
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit


def correct_through_reader(private, project, source, decision):
    """Use the installed headless CLI, an unauthenticated rejection, then an authenticated client."""
    command = [sys.executable, "-I", "-m", "northstar_agent_memory.runtime_cli", "desk", "map",
               "--project", project, "--no-browser"]
    with subprocess.Popen(command, cwd=private, stdout=subprocess.PIPE, text=True, encoding="utf-8") as process:
        try:
            lines = Queue()
            threading.Thread(target=lambda: lines.put(process.stdout.readline()), daemon=True).start()
            address = urlsplit(lines.get(timeout=30).strip())
            assert address.hostname == "127.0.0.1" and address.fragment
            def request(name, args, authorized=True):
                client = HTTPConnection(address.hostname, address.port, timeout=15)
                try:
                    headers = {"Content-Type": "application/json"}
                    if authorized:
                        headers["Authorization"] = "Bearer " + address.fragment
                    client.request("POST", "/api", json.dumps({"name":name, "args":args}), headers)
                    response = client.getresponse()
                    assert response.status == (200 if authorized else 403), response.status
                    return json.loads(response.read())
                finally:
                    client.close()
            request("overview", {}, authorized=False)
            assert request("overview", {})["topics"]
            record = request("source", {"source_id":source, "message_id":decision["message_id"]})
            assert "码头" in record["messages"][0]["text"]
            request("correct", {"item_id":decision["id"], "action":"replace",
                    "text":"我们决定采用离线平板，并保留一份纸质备份。", "expected_version":1})
        finally:
            process.terminate()
            process.wait(timeout=10)


def journey(browser=None, vault=False):
    from northstar_agent_memory import __version__,product,policy,operations
    from northstar_agent_memory.core.history import SQLiteHistoryStore
    from northstar_agent_memory.reader_ui import make_server
    from northstar_agent_memory.runtime_cli import remember
    from northstar_agent_memory.forgetting import forget_source
    start=time.perf_counter()
    evidence={}
    with tempfile.TemporaryDirectory(prefix="northstar-accept-") as tmp:
        private=Path(tmp)
        os.environ["NORTHSTAR_HOME"]=str(private/"northstar")
        if sys.platform=="darwin":
            os.environ["NORTHSTAR_TEST_MODE"]="1"
            evidence["storage_mode"]="synthetic temporary regression; native encrypted APFS is a separate journey"
        from northstar_agent_memory.paths import data_root
        root=data_root()
        project_path=private/"潮汐记录"
        project_path.mkdir()
        def cli(*args):
            proc=subprocess.run([sys.executable,"-I","-m","northstar_agent_memory.runtime_cli","desk",*args],
                     capture_output=True,text=True,encoding="utf-8",cwd=private,timeout=45)
            if proc.returncode:
                raise RuntimeError(proc.stderr)
            return json.loads(proc.stdout)
        if sys.platform == "linux" and vault:
            os.environ.pop("NORTHSTAR_TEST_MODE", None)
            secret = private / "synthetic-vault-key"
            with open(os.open(secret, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o400), "wb") as key:
                key.write(secrets.token_bytes(32))
            os.environ["NORTHSTAR_VAULT_KEY_FILE"] = str(secret)
        if vault:
            from northstar_agent_memory.core import vault as protection
            evidence["sqlcipher"]=protection.enroll(root)
        project=cli("init",str(project_path))["project"]
        def call(name,**args):
            return product.tool_call(root,project,name,args,session="reader")
        def note(text):
            return remember(root,project,text,"reader")
        source=note("# 潮汐观测\n我们的目标是让岸边记录离线可读。\n我们决定采用双份纸质记录，因为冬季码头没有网络。\n未决问题是结冰时刻如何记录。")["source_id"]
        lookup=call("recall",query="为什么选纸质记录",mode="pull")["items"]
        decision=next(row for row in lookup if row["kind"]=="decision")
        assert "码头" in call("source",source_id=source,message_id=decision["message_id"])["messages"][0]["text"]
        assert len(call("overview")["topics"])==1
        evidence["capture_to_map_to_source"]=True
        if browser:
            from playwright.sync_api import sync_playwright
            server,url=make_server(root,project,"reader")
            thread=threading.Thread(target=server.serve_forever,daemon=True)
            thread.start()
            try:
                with sync_playwright() as pw:
                    with pw.chromium.launch(channel=browser,headless=True) as chromium:
                        page=chromium.new_page()
                        errors=[]
                        page.on("pageerror",lambda error:errors.append(str(error)))
                        page.goto(url)
                        page.get_by_role("button",name="潮汐观测").click()
                        page.reload()
                        page.get_by_role("button",name="潮汐观测").click()
                        page.get_by_label("查看此日期的历史状态").fill("2001-01-01")
                        page.get_by_text("本项目暂时没有已整理的内容。",exact=False).wait_for()
                        page.get_by_label("查看此日期的历史状态").fill("")
                        page.get_by_role("button",name="潮汐观测").click()
                        page.get_by_role("textbox",name="检索当前项目").fill("纸质记录")
                        page.get_by_role("button",name="查找",exact=True).click()
                        page.get_by_role("button",name="查看依据").first.click()
                        assert "因为冬季码头没有网络" in page.get_by_role("dialog").inner_text()
                        page.once("dialog",lambda dlg:dlg.accept("我们决定采用离线平板，并保留一份纸质备份。"))
                        page.get_by_role("button",name="更正",exact=True).click()
                        page.get_by_text("我们决定采用离线平板，并保留一份纸质备份。",exact=True).wait_for()
                        assert not errors,errors
                        evidence["browser"]={"engine":browser,"version":chromium.version,"topic_search_source_correct":True,
                                             "reload_and_as_of":True}
            finally:
                server.shutdown()
                server.server_close()
                thread.join(5)
        else:
            correct_through_reader(private, project, source, decision)
            evidence["headless_reader"]={"unauthenticated_status":403,"source_read":True,"correction":True}
        got=cli("ask","--project",project,"离线平板")
        assert "离线平板" in got["items"][0]["text"]
        old=call("overview")["topics"][0]["changes"]
        assert any("双份纸质" in row["text"] for row in old)
        evidence["correction_visible_in_fresh_process"]=True
        policy.set_control(root,project,"read",False,session="reader")
        assert call("source",source_id=source)["status"]=="read_off"
        policy.set_control(root,project,"read",True,session="reader")
        policy.set_control(root,project,"update",False)
        queued=note("We decided to label the archive Tidebook.")
        assert queued["maintenance"]["status"]=="paused"
        try:
            cli("control","--project",project,"update","on")
            assert cli("status")["running"]
            until=time.monotonic()+20
            while time.monotonic()<until:
                if any("Tidebook" in r["text"] and r["kind"]=="decision" for r in call("recall",query="Tidebook")["items"]):
                    break
                time.sleep(.1)
            else:
                raise AssertionError("worker did not drain the queued record")
        finally:
            assert not cli("stop")["running"]
        evidence["worker_pause_restart_catchup"]=True
        bkp=private/"backup"
        result=cli("backup",str(bkp))
        cli("verify",str(bkp))
        if vault:
            for folder in (root,bkp):
                assert not any(b"Tidebook" in f.read_bytes() for f in folder.rglob("*") if f.is_file())
            evidence["live_and_backup_canary_absent"]=True
        restored=private/"restored"/"data"
        cli("restore",str(bkp),str(restored))
        assert product.tool_call(restored,project,"overview",{}) == call("overview")
        assert len(cli("rebuild")["verified"])>=2
        evidence["backup_restore_rebuild"]={"files":result["files"],"identical_view":True}
        cli("forget-source","--project",project,source,"--confirm",source)
        assert not any(r["source_id"]==source for r in call("recall",query="平板")["items"])
        with SQLiteHistoryStore(root) as store:
            assert store.get_source_info(source) is None
        assert call("recall",query="Tidebook")["items"]
        evidence["selective_forgetting"]=True
        cli("erase","--confirm","ERASE-NORTHSTAR")
        assert not root.exists() and (bkp/"backup-manifest.json").is_file()
        evidence["full_erasure_preserves_external_backup"]=True
    return {"environment":platform.platform(),"python":platform.python_version(),"northstar":__version__,
            "synthetic":True,"external_model_calls":0,"elapsed_s":round(time.perf_counter()-start,3),"checks":evidence}


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--browser",choices=["msedge","chrome","chromium"])
    parser.add_argument("--out",type=Path)
    parser.add_argument("--vault",action="store_true")
    args=parser.parse_args()
    result=json.dumps(journey(args.browser,args.vault),ensure_ascii=True,indent=2)
    if args.out:
        args.out.write_text(result+"\n",encoding="utf-8")
    print(result)
