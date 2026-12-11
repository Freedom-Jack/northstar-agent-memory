import http.client
import os
from pathlib import Path
import plistlib
import re
import shlex
import sys
import threading
import time
import urllib.parse
import urllib.request

import pytest

from northstar_agent_memory import launcher, operations, policy


@pytest.mark.skipif(os.name != "nt", reason="native Windows Shell link")
def test_shortcut_roundtrip_after_unicode_rename(tmp_path):
    folder = tmp_path / "项目测试 – Δοκιμή"
    folder.mkdir()
    path = folder / "staged.lnk"
    fields = dict(target=sys.executable, arguments='-I -m example "Café 会话 Ω 🚀"',
                  marker="Northstar test", cwd=str(folder))
    launcher._shortcut("write", path, **fields)
    final = path.rename(folder / "Northstar 知识地图 — 今週 🧭 (a12345).lnk")
    assert launcher._shortcut("read", final) == fields


@pytest.mark.skipif(os.name!="nt",reason="native Windows Shell link")
def test_native_windows_install_inspect_refuse_collision_and_remove(tmp_path):
    root=tmp_path/"data"
    project=policy.register(root,tmp_path)
    folder=tmp_path/"Start Menu"
    options={"folder":folder}
    installed=launcher.install(root,project,**options)
    path=Path(installed["path"])
    assert installed["status"]=="installed" and path.is_file()
    current=launcher._shortcut("read",path)
    assert current["target"].lower().endswith("pythonw.exe") and project in current["arguments"]
    assert "#" not in current["arguments"] and "token" not in current["arguments"].lower()
    assert launcher.install(root,project,**options)["status"]=="already_installed"
    launcher._shortcut("write",path,**{**current,"marker":"Unrelated shortcut"})
    with pytest.raises(ValueError,match="different shortcut"):
        launcher.install(root,project,remove=True,**options)
    assert launcher._shortcut("read",path)["marker"]=="Unrelated shortcut"
    launcher._shortcut("write",path,**current)
    assert launcher.install(root,project,remove=True,**options)["status"]=="removed" and not path.exists()
    assert launcher.install(root,project,remove=True,**options)["status"]=="absent"


def test_mac_bundle_layout_shell_quoting_and_ownership(tmp_path):
    root=tmp_path/"data"
    project=policy.register(root,tmp_path)
    session="personal ' map; echo example"
    options={"folder":tmp_path/"Applications","platform":"darwin","python":sys.executable}
    created=launcher.install(root,project,session,**options)
    app=Path(created["path"])
    info=plistlib.loads((app/"Contents/Info.plist").read_bytes())
    body=(app/"Contents/MacOS"/info["CFBundleExecutable"]).read_text()
    assert shlex.split(body.splitlines()[1])[1:]==[sys.executable,"-I","-m","northstar_agent_memory.launcher",
                                                  "--data",str(root),"--project",project,"--session",session]
    assert launcher.install(root,project,session,**options)["status"]=="already_installed"
    other=app/"other"
    other.write_text("user file")
    with pytest.raises(ValueError,match="unrelated"):
        launcher.install(root,project,session,remove=True,**options)
    assert other.read_text()=="user file"
    other.unlink()
    assert launcher.install(root,project,session,remove=True,**options)["status"]=="removed"


def test_browser_one_use_exchange_and_hidden_server_idle_shutdown(tmp_path,monkeypatch):
    root=tmp_path/"data"
    project=policy.register(root,tmp_path)
    monkeypatch.setenv("NORTHSTAR_HOME",str(tmp_path))
    with policy.settings(root) as db:
        db.execute("INSERT INTO preferences VALUES(?, 'model', 'openai')",(project,))
    observed={}
    finished=threading.Event()
    def open_browser(uri):
        assert uri.startswith("file:") and "#" not in uri and "ticket=" not in uri
        file=Path(urllib.request.url2pathname(urllib.parse.urlsplit(uri).path))
        page=file.read_text(encoding="utf-8")
        url=re.search('action="([^"]+)"',page)[1]
        ticket=re.search('name="ticket" value="([^"]+)"',page)[1]
        parts=urllib.parse.urlsplit(url)
        def visit():
            conn=http.client.HTTPConnection(parts.hostname,parts.port,timeout=3)
            try:
                conn.request("POST","/launch","ticket=wrong")
                resp=conn.getresponse();observed["wrong"]=resp.status;resp.read()
                conn.request("POST","/launch","ticket="+ticket)
                resp=conn.getresponse();observed["exchange"]=resp.status;token=resp.getheader("Location").split("#")[1];resp.read()
                assert token not in uri and token not in page
                conn.request("POST","/launch","ticket="+ticket)
                resp=conn.getresponse();observed["replay"]=resp.status;resp.read()
                conn.request("POST","/api",'{"name":"overview"}',{"Authorization":"Bearer "+token})
                resp=conn.getresponse();observed["map"]=(resp.status,b'"topics"' in resp.read())
            finally:
                conn.close();finished.set()
        threading.Thread(target=visit,daemon=True).start()
        return True
    try:
        start=time.monotonic()
        launcher.open_map(root,project,"desktop",open_browser=open_browser,idle_seconds=.8,launch_seconds=5)
        assert finished.is_set() and time.monotonic()-start<10
        assert observed=={"wrong":403,"exchange":303,"replay":403,"map":(200,True)}
        with policy.settings(root) as db:
            assert not db.execute("SELECT 1 FROM sqlite_master WHERE name='plan_usage'").fetchone()
    finally:
        operations.stop(root)
