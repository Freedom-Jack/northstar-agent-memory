"""Native macOS acceptance on a new file-backed APFS container; requires Playwright Chromium and uv.

Run from an extracted candidate: browser-python -I macos_journey.py --bundle . --output receipt.json
Only images created by this invocation may receive a new APFS volume or be detached.
The release verifier's temporary-profile regression is a separate test.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import platform
import plistlib
import re
import runpy
import secrets
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlsplit


HDI = "/usr/bin/hdiutil"
DISK = "/usr/sbin/diskutil"


def output(*args, env=None, secret=None):
    result = subprocess.run(list(map(str,args)),input=secret,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                            env=env,timeout=120)
    if result.returncode:
        raise RuntimeError(f"{Path(args[0]).name} {args[1]} failed ({result.returncode}): "
                           + result.stderr.decode(errors="replace")[:350])
    return result.stdout


def plist(*args):
    return plistlib.loads(output(*args))


def image_devices(image, listing):
    matches = [x for x in listing.get("images",[]) if Path(x.get("image-path","")).resolve()==image.resolve()]
    if len(matches)!=1:
        raise RuntimeError("cannot identify the single attached fixture image")
    devices = {e["dev-entry"].removeprefix("/dev/") for e in matches[0].get("system-entities",[])
               if re.fullmatch(r"/dev/disk\d+(?:s\d+)*",e.get("dev-entry",""))}
    if not devices:
        raise RuntimeError("fixture image reports no devices")
    return devices


def owned_container(listing,container,devices,plain):
    matches=[c for c in listing.get("Containers",[]) if c.get("ContainerReference")==container]
    if len(matches)!=1:
        raise RuntimeError("cannot uniquely identify fixture APFS container")
    c=matches[0]
    stores={s["DeviceIdentifier"] for s in c.get("PhysicalStores",[])}
    if not stores or not stores.issubset(devices) or not any(v.get("DeviceIdentifier")==plain for v in c.get("Volumes",[])):
        raise RuntimeError("APFS container includes an unknown physical store or lacks the fixture volume")
    return c


def crypto_fields(volume):
    names=("FileVault","Encryption","Locked","CryptoMigrationOn")
    return {name:volume.get(name) for name in names}


@contextmanager
def mounted_pair(scratch):
    suffix=secrets.token_hex(6)
    plain_name,secure_name="NorthstarPlain"+suffix,"NorthstarSecure"+suffix
    image=scratch/"acceptance.dmg"
    # A 384 MiB APFS container permits only the initial volume (-69493).
    # Leave space for both the plaintext control and encrypted test volume.
    output(HDI,"create","-size","2g","-fs","APFS","-volname",plain_name,"-type","UDIF",image)
    attached=plist(HDI,"attach","-nobrowse","-owners","on","-plist",image)
    origin=next((e["dev-entry"] for e in attached.get("system-entities",[])
                 if re.fullmatch(r"/dev/disk\d+",e.get("dev-entry",""))),None)
    try:
        devices=image_devices(image,plist(HDI,"info","-plist"))
        if origin is None or origin[5:] not in devices:
            raise RuntimeError("attached whole image device is unverified")
        plain=Path("/Volumes")/plain_name
        info=plist(DISK,"info","-plist",plain)
        container,identifier=info["APFSContainerReference"],info["DeviceIdentifier"]
        if info.get("MountPoint")!=str(plain) or not re.fullmatch(r"disk\d+",container):
            raise RuntimeError("unexpected plain volume mount point or container identifier")
        def inspect():
            return owned_container(plist(DISK,"apfs","list","-plist",container),container,
                                   image_devices(image,plist(HDI,"info","-plist")),identifier)
        original=inspect()
        plain_info=next(v for v in original["Volumes"] if v["DeviceIdentifier"]==identifier)
        if plain_info.get("FileVault") is not False:
            raise RuntimeError("plain control volume is not positively identified as unencrypted")
        passphrase=secrets.token_urlsafe(32).encode()+b"\n"
        output(DISK,"apfs","addVolume",container,"APFS",secure_name,"-stdinpassphrase",secret=passphrase)
        secure=Path("/Volumes")/secure_name
        result=plist(DISK,"info","-plist",secure)
        if result.get("MountPoint")!=str(secure) or result.get("APFSContainerReference")!=container:
            raise RuntimeError("encrypted volume mounted outside the verified container")
        secure_info=next(v for v in inspect()["Volumes"] if v["DeviceIdentifier"]==result["DeviceIdentifier"])
        facts=crypto_fields(secure_info)
        if facts!={"FileVault":True,"Encryption":True,"Locked":False,"CryptoMigrationOn":False}:
            raise RuntimeError("APFS encryption/lock/migration evidence differs: "+json.dumps(facts))
        yield plain,secure,{"plain":crypto_fields(plain_info),"secure":facts}
    finally:
        if origin is not None and origin[5:] in image_devices(image,plist(HDI,"info","-plist")):
            output(HDI,"detach",origin)


def home_env(home):
    # No inherited real profile, provider login, key file, or temporary-volume exemption.
    env={k:os.environ[k] for k in ("TMPDIR","LANG","LC_ALL") if k in os.environ}
    env.update(HOME=str(home),PATH="/usr/bin:/bin:/usr/sbin:/sbin",PYTHONUTF8="1",NORTHSTAR_NO_KEYCHAIN="1",
               CODEX_HOME=str(home/".codex"),CLAUDE_CONFIG_DIR=str(home/".claude"))
    return env


def released_image(image):
    if not image.exists():
        return True
    images=plist(HDI,"info","-plist").get("images",[])
    return not any(Path(row.get("image-path","")).resolve()==image.resolve() for row in images)


def cli(python,env,*args,refused=False):
    executable=python.parent/("northstar.exe" if os.name=="nt" else "northstar")
    result=subprocess.run([str(executable),*map(str,args)],
                          env=env,capture_output=True,timeout=45)
    if refused:
        if not result.returncode or not re.search(rb"encrypt|filevault|apfs|protect",result.stderr+result.stdout,re.I):
            raise RuntimeError("expected a storage protection refusal from "+str(args[:2]))
        return
    if result.returncode:
        raise RuntimeError("installed CLI failed "+str(args[:2])+": "+result.stderr.decode(errors="replace")[:350])
    return json.loads(result.stdout)


def open_app(python,env,app,root,project,phrase,scratch):
    from playwright.sync_api import sync_playwright
    transfer=scratch/"handoff.json"
    browser_hook=scratch/"browser_handoff.py"
    browser_hook.write_text("from pathlib import Path\nimport json,os,sys\n"
                            "p=Path(sys.argv[1]); stage=p.with_suffix('.tmp')\n"
                            "stage.write_text(json.dumps([os.getppid(),sys.argv[2]])); stage.replace(p)\n")
    # LaunchServices starts the actual installed .app. Its ordinary browser command
    # supplies a single-use private bootstrap file to this test's real Chromium.
    browser_cmd=shlex.join([str(python),"-I",str(browser_hook),str(transfer),"%s"])
    launch_env={**env,"NORTHSTAR_HOME":"","NORTHSTAR_TEST_MODE":"","BROWSER":browser_cmd}
    overrides=[part for name,value in launch_env.items() for part in ("--env",name+"="+value)]
    output("/usr/bin/open","-n","-g",*overrides,app,env=launch_env)
    deadline=time.monotonic()+35
    while not transfer.exists() and time.monotonic()<deadline:
        time.sleep(.1)
    if not transfer.exists():
        raise RuntimeError("LaunchServices did not produce a private browser handoff")
    pid,uri=json.loads(transfer.read_text())
    proc=output("/bin/ps","-p",str(pid),"-o","command=").decode()
    if not all(word in proc for word in ("northstar_agent_memory.launcher",str(root),project)):
        raise RuntimeError("browser handoff did not originate in the fixture launcher")
    try:
        address=urlsplit(uri)
        if address.scheme!="file" or address.fragment or address.query:
            raise RuntimeError("launcher handed the browser an unexpected address")
        with sync_playwright() as engine, engine.chromium.launch(headless=True) as chromium:
            page=chromium.new_page()
            page.goto(uri)
            box=page.get_by_role("textbox",name="检索当前项目")
            box.fill(phrase)
            page.get_by_role("button",name="查找",exact=True).click()
            page.get_by_role("button",name="查看依据").first.click()
            assert phrase in page.get_by_role("dialog").inner_text()
            page.once("dialog",lambda prompt:prompt.accept("We decided to keep two synthetic maps."))
            page.get_by_role("button",name="更正",exact=True).click()
            page.get_by_text("We decided to keep two synthetic maps.",exact=True).first.wait_for()
            return chromium.version
    finally:
        # Terminate only the observed direct parent of this test's browser callback.
        current = subprocess.run(["/bin/ps","-p",str(pid),"-o","command="], capture_output=True, timeout=10)
        if current.returncode == 0 and current.stdout.decode() == proc:
            try:
                os.kill(pid,signal.SIGTERM)
            except ProcessLookupError:
                pass


def exercise(python,plain,secure,scratch,receipt):
    workspace=secure/"Field 记录"
    workspace.mkdir()
    good,bad=home_env(secure/"owner"),home_env(plain/"owner")
    profile=Path(good["HOME"])/"Library/Application Support/Northstar"
    plain_profile=Path(bad["HOME"])/"Library/Application Support/Northstar"
    receipt["phase"]="plain APFS refusal"
    for env,label in ((bad,b"encryption at rest: NOT satisfied"),(good,b"encryption at rest: satisfied")):
        report=output(python.parent/"northstar","doctor",env=env)
        if label not in report or b"synthetic test exemption" in report:
            raise RuntimeError("doctor did not report the actual protection state of the target volume")
    receipt["doctor_distinguished_plain_and_encrypted_destinations"]=True
    cli(python,bad,"desk","init",workspace,refused=True)
    assert not (plain_profile/"profile.db").exists()
    receipt["plain_default_profile_refused_before_db"]=True
    receipt["phase"]="encrypted default profile"
    project=cli(python,good,"desk","init",workspace)["project"]
    status=cli(python,good,"desk","status")
    assert Path(status["root"])==profile
    phrase="We decided to keep synthetic map "+secrets.token_hex(6)+"."
    sid=cli(python,good,"desk","remember","--project",project,phrase)["source_id"]
    installed=cli(python,good,"desk","launcher","--project",project)
    app=Path(installed["path"])
    assert app.parent==Path(good["HOME"])/"Applications" and app.suffix==".app"
    try:
        assert cli(python,good,"desk","launcher","--project",project)["status"]=="already_installed"
        receipt["phase"]="LaunchServices browser handoff and UI correction"
        receipt["launchservices_chromium_version"]=open_app(python,good,app,profile,project,phrase,scratch)
        changed=cli(python,good,"desk","ask","--project",project,"two synthetic maps")
        assert any("two synthetic maps" in r["text"] for r in changed["items"])
        receipt["browser_source_and_versioned_correction_visible_in_fresh_process"]=True
        receipt["phase"]="read policy"
        cli(python,good,"desk","control","--project",project,"read","off")
        assert cli(python,good,"desk","read","--project",project,"source","--args",json.dumps({"source_id":sid}))["status"]=="read_off"
        cli(python,good,"desk","control","--project",project,"read","on")
        assert cli(python,good,"desk","read","--project",project,"source","--args",json.dumps({"source_id":sid}))["source_id"]==sid
        receipt["reader_off_on"]=True
    finally:
        cli(python,good,"desk","stop")
        assert cli(python,good,"desk","launcher","--project",project,"--remove")["status"]=="removed"
        assert not app.exists()
    backup=secure/"backup"
    receipt["phase"]="backup, restore and native default erase"
    cli(python,good,"desk","backup",plain/"backup",refused=True)
    assert not (plain/"backup").exists()
    cli(python,good,"desk","backup",backup)
    cli(python,good,"desk","verify",backup)
    cli(python,good,"desk","restore",backup,plain/"restored",refused=True)
    assert not (plain/"restored").exists()
    restored=home_env(secure/"restored-owner")
    target=Path(restored["HOME"])/"Library/Application Support/Northstar"
    cli(python,good,"desk","restore",backup,target)
    assert cli(python,good,"desk","read","--project",project,"overview")==cli(python,restored,"desk","read","--project",project,"overview")
    assert cli(python,restored,"desk","read","--project",project,"source","--args",json.dumps({"source_id":sid}))["source_id"]==sid
    cli(python,restored,"desk","erase","--confirm","ERASE-NORTHSTAR")
    cli(python,good,"desk","erase","--confirm","ERASE-NORTHSTAR")
    assert not target.exists() and not profile.exists() and (backup/"backup-manifest.json").exists()
    receipt["default_root_erase_protected_backup_restore_and_plain_destination_refusal"]=True


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    receipt={"system":platform.platform(),"machine":platform.machine(),"status":"not_run",
             "boundary":"Disposable APFS images, LaunchServices, explicitly selected test Chromium, synthetic sources; no vendor accounts."}
    try:
        if sys.platform!="darwin":
            raise RuntimeError("this journey requires native macOS")
        bundle=args.bundle.resolve(strict=True)
        manifest=json.loads((bundle/"manifest.json").read_text())
        for name,digest in manifest["files"].items():
            file=(bundle/name).resolve(strict=True)
            if not file.is_relative_to(bundle) or hashlib.sha256(file.read_bytes()).hexdigest()!=digest:
                raise RuntimeError("release manifest verification failed")
        wheel=bundle/manifest["wheel"]
        receipt["wheel_sha256"]=manifest["files"][wheel.name]
        receipt["status"]="running"
        verify_installed_files=runpy.run_path(str(bundle/"verify_release.py"))["verify_installed_files"]
        scratch=tempfile.TemporaryDirectory(prefix="northstar-mac-",delete=False)
        folder=Path(scratch.name)
        try:
            receipt["phase"]="install the manifest-matched release"
            uv=shutil.which("uv")
            if not uv:
                raise RuntimeError("uv is required for the isolated install")
            output(uv,"venv","--python","3.14",folder/"env")
            python=folder/"env/bin/python"
            output(uv,"pip","install","--python",python,"--constraint",bundle/"requirements.txt",wheel)
            receipt["installed_files"]=verify_installed_files(python,wheel)
            receipt["phase"]="attach owned disk image and qualify both APFS volumes"
            with mounted_pair(folder) as (plain,secure,facts):
                receipt["apfs"]=facts
                exercise(python,plain,secure,folder,receipt)
        finally:
            if released_image(folder/"acceptance.dmg"):
                scratch.cleanup()
            else:
                receipt["retained_fixture"]=str(folder)
                raise RuntimeError("synthetic disk image still attached; retained the fixture directory")
        receipt["phase"]="complete"
        receipt["status"]="passed"
    except Exception as error:
        if receipt["status"]=="running":
            receipt["status"]="failed"
        receipt["reason"]=re.sub(r"(https?://127\.0\.0\.1:\d+/#)[^\s'\"<>]+",r"\1[redacted]",str(error))[:750]
        print(receipt.get("phase","preflight"), receipt["reason"], file=sys.stderr)
    args.output.write_text(json.dumps(receipt,ensure_ascii=True,indent=2)+"\n")
    return 0 if receipt["status"]=="passed" else 1


if __name__=="__main__":
    sys.exit(main())
