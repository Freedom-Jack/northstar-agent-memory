"""Install and open a project-bound per-user desktop launcher."""

import argparse
import ctypes
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import secrets
import shlex
import stat
import subprocess
import sys
import tempfile
import time
import webbrowser

from . import operations, policy
from .paths import xdg_home
from .reader_ui import has_display, make_server, serve


def programs_folder():
    if sys.platform.startswith("linux"):
        return xdg_home("XDG_DATA_HOME",".local/share")/"applications"
    if sys.platform=="darwin":
        return Path.home()/"Applications"
    if os.name!="nt":
        raise ValueError("no native desktop launcher for this operating system")
    buffer=ctypes.create_unicode_buffer(32768)
    # CSIDL_PROGRAMS is this user's Programs directory, including redirected Start Menus.
    if ctypes.windll.shell32.SHGetFolderPathW(None,2,None,0,buffer):
        raise OSError("Windows could not locate the current user's Programs folder")
    return Path(buffer.value)


def _shortcut(action,file,**fields):
    script=r"""
$ErrorActionPreference='Stop'
[Console]::InputEncoding=[Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
$p=[Console]::In.ReadToEnd() | ConvertFrom-Json
$s=(New-Object -ComObject WScript.Shell).CreateShortcut($p.file)
if($p.action -eq 'write'){
  $s.TargetPath=$p.target
  $s.Arguments=$p.arguments
  $s.Description=$p.marker
  $s.WorkingDirectory=$p.cwd
  $s.Save()
}
@{target=$s.TargetPath;arguments=$s.Arguments;marker=$s.Description;cwd=$s.WorkingDirectory}|ConvertTo-Json -Compress
"""
    # Use the system component; a project-local PowerShell executable is never selected.
    exe=Path(os.environ["SystemRoot"])/"System32/WindowsPowerShell/v1.0/powershell.exe"
    result=subprocess.run([str(exe),"-NoProfile","-NonInteractive","-Command",script],
                          input=json.dumps({"action":action,"file":str(file),**fields}),capture_output=True,
                          encoding="utf-8",timeout=20,creationflags=subprocess.CREATE_NO_WINDOW)
    if result.returncode:
        raise OSError("Windows could not inspect or save the Start Menu shortcut")
    return json.loads(result.stdout)


def _safe_entry(path):
    if path.is_symlink() or path.is_junction() or (path.exists() and (
            getattr(path.lstat(),"st_file_attributes",0) & stat.FILE_ATTRIBUTE_REPARSE_POINT or
            path.is_file() and path.stat().st_nlink!=1)):
        raise ValueError("refusing a linked launcher entry")


def _windows(folder,name,marker,command,remove):
    link=folder/(name+".lnk")
    _safe_entry(link)
    args=subprocess.list2cmdline(command[1:])
    fields={"target":command[0],"arguments":args,"marker":marker,"cwd":str(Path(command[0]).parent)}
    if link.exists():
        old=_shortcut("read",link)
        if old["marker"]!=marker:
            raise ValueError("the Start Menu name is occupied by a different shortcut")
        if remove:
            link.unlink()
            return link,"removed"
        if Path(old["target"])==Path(fields["target"]) and old["arguments"]==args and Path(old["cwd"])==Path(fields["cwd"]):
            return link,"already_installed"
    elif remove:
        return link,"absent"
    with tempfile.TemporaryDirectory(dir=folder) as stage:
        staged=Path(stage)/"Northstar.lnk"
        _shortcut("write",staged,**fields)
        check=_shortcut("read",staged)
        if check["marker"]!=marker or Path(check["target"])!=Path(fields["target"]) or check["arguments"]!=args:
            raise OSError("Windows did not retain the requested shortcut target")
        if link.exists():
            _safe_entry(link)
            if _shortcut("read",link)["marker"]!=marker:
                raise ValueError("the Start Menu entry changed during installation")
            os.replace(staged,link)
        else:
            staged.rename(link)  # on Windows rename refuses to replace an existing destination
    return link,"installed"


def _mac(folder,name,marker,command,remove):
    bundle=folder/(name+".app")
    info=Path("Contents/Info.plist")
    executable=Path("Contents/MacOS/Northstar")
    body=("#!/bin/sh\nexec "+shlex.join(command)+"\n").encode()
    properties={"CFBundleName":name,"CFBundleDisplayName":name,"CFBundleIdentifier":"local.northstar.map."+marker.split()[-1],
                "CFBundleExecutable":"Northstar","CFBundlePackageType":"APPL","CFBundleVersion":"1",
                "LSUIElement":True,"NorthstarLauncher":marker}
    _safe_entry(bundle)
    if bundle.exists():
        if not bundle.is_dir():
            raise ValueError("the application name is occupied")
        allowed={info,executable,*executable.parents}-{Path(".")}
        for entry in bundle.rglob("*"):
            _safe_entry(entry)
            if entry.relative_to(bundle) not in allowed:
                raise ValueError("the application contains unrelated files")
        if not (bundle/info).is_file() or plistlib.loads((bundle/info).read_bytes()).get("NorthstarLauncher")!=marker:
            raise ValueError("the application name is occupied by a different application")
        if remove:
            (bundle/executable).unlink(missing_ok=True)
            (bundle/info).unlink()
            for path in (bundle/executable.parent,bundle/info.parent,bundle):
                if path.exists():
                    path.rmdir()
            return bundle,"removed"
        if (bundle/executable).is_file() and (bundle/executable).read_bytes()==body and os.access(bundle/executable,os.X_OK):
            return bundle,"already_installed"
        (bundle/executable.parent).mkdir(exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=bundle/executable.parent,delete=False) as handle:
            handle.write(body)
            replacement=Path(handle.name)
        try:
            replacement.chmod(0o700)
            os.replace(replacement,bundle/executable)
        finally:
            replacement.unlink(missing_ok=True)
        return bundle,"installed"
    if remove:
        return bundle,"absent"
    with tempfile.TemporaryDirectory(dir=folder) as stage:
        app=Path(stage)/"Northstar.app"
        (app/executable.parent).mkdir(parents=True)
        (app/info).write_bytes(plistlib.dumps(properties))
        (app/executable).write_bytes(body)
        (app/executable).chmod(0o700)
        app.rename(bundle)
    return bundle,"installed"


def _desktop_arg(value):
    """Escape one argv member through desktop-entry string, Exec quoting and literal-percent expansion."""
    if any(ord(char)<32 or ord(char)==127 for char in value):
        raise ValueError("the desktop launcher cannot represent control characters in its arguments")
    quoted="".join("\\"+char if char in ('"','`','$','\\') else char for char in value)
    return '"'+quoted.replace("\\","\\\\").replace("%","%%")+'"'


def _linux(folder,name,marker,command,remove):
    entry=folder/("local.northstar.Map.p"+marker.split()[-1]+".desktop")
    tag="X-Northstar-Owner="+marker
    # Exec does not permit "=" in the executable field. A fixed POSIX trampoline leaves the
    # unusual Python path as an ordinary argv member without evaluating its contents.
    if "=" in command[0]:
        command=["/bin/sh","-c",'exec "$@"',"northstar",*command]
    body=("\n".join(("[Desktop Entry]","Version=1.0","Type=Application","Name="+name,
                    "Exec="+" ".join(map(_desktop_arg,command)),"Terminal=false","Categories=Utility;",tag))+"\n").encode()
    _safe_entry(entry)
    if entry.exists():
        old=entry.read_bytes()
        if not old.startswith(b"[Desktop Entry]\n") or tag.encode() not in old.splitlines():
            raise ValueError("the desktop entry name is occupied by a different application")
        if remove:
            entry.unlink()
            return entry,"removed"
        if old==body:
            return entry,"already_installed"
    elif remove:
        return entry,"absent"
    else:
        old=None
    with tempfile.NamedTemporaryFile(dir=folder,delete=False) as handle:
        staged=Path(handle.name)
        handle.write(body)
    try:
        staged.chmod(0o700)
        if old is None:
            os.link(staged,entry)
        else:
            _safe_entry(entry)
            if entry.read_bytes()!=old:
                raise ValueError("the desktop entry changed during installation")
            os.replace(staged,entry)
    finally:
        staged.unlink(missing_ok=True)
    return entry,"installed"


def install(root,project,session="default",*,remove=False,folder=None,platform=None,python=None):
    root=Path(root).resolve()
    entry=next((p for p in policy.projects(root) if p["id"]==project),None)
    if not entry:
        raise ValueError("register the project before installing a launcher")
    platform=platform or sys.platform
    if platform not in ("win32","darwin","linux"):
        raise ValueError("no native desktop launcher for this operating system")
    folder=Path(folder) if folder is not None else programs_folder()
    _safe_entry(folder)
    if not remove:
        folder.mkdir(parents=True,exist_ok=True,mode=0o700)
    identity=hashlib.sha256(json.dumps([str(root),project,session],ensure_ascii=False).encode()).hexdigest()[:16]
    name="Northstar 知识地图 — "+re.sub(r'[^\w .-]',"_",entry["name"])[:64].strip(". ")+" ("+identity[:6]+")"
    executable=Path(python or sys.executable)
    if platform=="win32":
        executable=executable.with_name("pythonw.exe")
    if not remove and not executable.is_file():
        raise ValueError("the installed GUI Python interpreter is unavailable")
    command=[str(executable),"-I","-m","northstar_agent_memory.launcher","--data",str(root),"--project",project,"--session",session]
    writer={"win32":_windows,"darwin":_mac,"linux":_linux}[platform]
    path,status=writer(folder,name,"Northstar project map "+identity,command,remove)
    return {"status":status,"path":str(path),"target":str(executable),"project":project}


def open_map(root,project,session,*,open_browser=webbrowser.open,idle_seconds=900,launch_seconds=60):
    root=Path(root).resolve()
    if not (root/"profile.db").is_file() or not any(p["id"]==project for p in policy.projects(root)):
        raise ValueError("this project is no longer registered at the launcher's data path")
    if root.name=="data":
        os.environ["NORTHSTAR_HOME"]=str(root.parent)
    operations.start(root)
    ticket=secrets.token_urlsafe(32)
    server,url=make_server(root,project,session,bootstrap_ticket=ticket)
    # The OS browser command contains only this private temporary filename. The reader
    # bearer stays in the loopback server until the browser redeems the one-use ticket.
    action=url.split("/#",1)[0]+"/launch"
    page=('<!doctype html><meta charset="utf-8"><meta name="referrer" content="no-referrer">'
          '<form method="post" action="'+action+'"><input type="hidden" name="ticket" value="'+ticket+'">'
          '<button>打开 Northstar 知识地图</button></form><script>document.forms[0].submit()</script>')
    with server,tempfile.TemporaryDirectory(prefix="northstar-reader-") as scratch:
        file=Path(scratch)/"open.html"
        file.write_text(page,encoding="utf-8")
        if not open_browser(file.as_uri()):
            raise OSError("the default browser did not open the knowledge map")
        server.timeout=min(1.0,idle_seconds,launch_seconds)
        while time.monotonic()-server.last_activity < (launch_seconds if server.ticket else idle_seconds):
            server.handle_request()
            if server.ticket is None and file.exists():
                try:
                    file.unlink()
                except PermissionError:
                    pass  # a browser may briefly retain its handle during the redirect


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--data",required=True,type=Path)
    parser.add_argument("--project",required=True)
    parser.add_argument("--session",required=True)
    args=parser.parse_args()
    try:
        if sys.platform.startswith("linux") and not has_display():
            if sys.stdout is None or not sys.stdout.isatty():
                raise ValueError("use northstar desk map --project PROJECT_ID --no-browser in a terminal")
            if not (args.data/"profile.db").is_file() or not any(p["id"]==args.project for p in policy.projects(args.data)):
                raise ValueError("the project is no longer registered")
            operations.start(args.data)
            serve(args.data,args.project,args.session,open_browser=False)
        else:
            open_map(args.data,args.project,args.session)
    except (ValueError,OSError,RuntimeError) as error:
        message="Northstar could not open this project. Use northstar desk status to check the installation."
        if os.name=="nt":
            ctypes.windll.user32.MessageBoxW(None,message,"Northstar",0x10)
        elif sys.platform=="darwin":
            subprocess.run(["/usr/bin/osascript","-e",'display alert "Northstar" message "'+message+'"'])
        else:
            print("Northstar: "+str(error),file=sys.stderr)
        return 1
    return 0


if __name__=="__main__":
    raise SystemExit(main())
