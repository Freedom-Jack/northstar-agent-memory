"""Verify a headless encrypted map using a real opt-in, loopback-only OpenSSH tunnel.

Run with the installed release's Python. Needs Linux user/network namespace creation,
ssh, ssh-keygen, an unprivileged sshd executable, and an empty private temp directory.
No external account, authorized_keys or system service is used.
"""

import argparse
import contextlib
import fcntl
import getpass
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import secrets
import select
import socket
import socketserver
import struct
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request
import zipfile


SCRIPT = Path(__file__).resolve()


def bridge(sock, reader, writer):
    while True:
        available, _, _ = select.select([sock, reader], [], [])
        if reader in available:
            data = os.read(reader,65536)
            if not data:
                return
            sock.sendall(data)
        if sock in available:
            data = sock.recv(65536)
            if not data:
                return
            while data:
                data = data[os.write(writer,data):]


def proxy(path):
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as s:
        s.connect(path)
        bridge(s,0,1)


def api(url,name,args):
    parts = urllib.parse.urlsplit(url)
    data = json.dumps({"name":name,"args":args}).encode()
    req = urllib.request.Request(f"http://{parts.netloc}/api",data,{"Authorization":"Bearer "+parts.fragment})
    with urllib.request.urlopen(req,timeout=4) as result:
        assert result.status == 200
        return json.load(result)


def browser(path):
    from playwright.sync_api import sync_playwright
    fixture = json.loads((Path(path)/"client.json").read_text())
    with sync_playwright() as engine, engine.chromium.launch(channel="chromium",headless=True) as chromium:
        page = chromium.new_page()
        page.goto(fixture["url"])
        page.get_by_role("textbox",name="检索当前项目").fill(fixture["expected"])
        page.get_by_role("button",name="查找",exact=True).click()
        page.get_by_role("button",name="查看依据").first.click(timeout=6000)
        assert fixture["expected"] in page.get_by_role("dialog").inner_text()
        print(chromium.version)


def client(path):
    folder = Path(path)
    fixture = json.loads((folder/"client.json").read_text())
    url, expected, sid, user = (fixture[k] for k in ("url","expected","source","user"))
    port = urllib.parse.urlsplit(url).port
    # This user/network namespace has its own loopback device and no external interface.
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as device:
        request = struct.pack("16sH22x",b"lo",0)
        flags = struct.unpack("16sH22x",fcntl.ioctl(device,0x8913,request))[1]
        fcntl.ioctl(device,0x8914,struct.pack("16sH22x",b"lo",flags|1))
    try:
        socket.create_connection(("127.0.0.1",port),1).close()
    except ConnectionRefusedError:
        pass
    else:
        raise RuntimeError("there was already a server in the isolated client network")
    import shlex
    route = shlex.join([sys.executable,"-I",str(SCRIPT),"proxy",str(folder/"transport.sock")])
    cmd = ["ssh","-F","/dev/null","-N","-T","-o","BatchMode=yes","-o","ExitOnForwardFailure=yes",
           "-o","StrictHostKeyChecking=yes","-o","IdentityAgent=none","-o","IdentitiesOnly=yes",
           "-o","UserKnownHostsFile="+str(folder/"known_hosts"),"-o","GlobalKnownHostsFile=/dev/null",
           "-o","ProxyCommand="+route,"-i",str(folder/"client"),"-L",f"127.0.0.1:{port}:127.0.0.1:{port}",
           user+"@northstar-fixture"]
    with subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE) as ssh:
        try:
            deadline = time.monotonic()+8
            while time.monotonic() < deadline:
                if ssh.poll() is not None:
                    raise RuntimeError("OpenSSH client: "+ssh.stderr.read().decode()[-500:])
                try:
                    overview = api(url,"overview",{})
                    break
                except OSError:
                    time.sleep(.08)
            else:
                raise RuntimeError("tunneled map was unreachable")
            assert "topics" in overview
            assert expected in json.dumps(api(url,"source",{"source_id":sid}))
            with urllib.request.urlopen(url.split("#")[0],timeout=4) as page:
                assert page.status == 200 and b"reader.js" in page.read()
            if fixture["browser"]:
                check = subprocess.run([fixture["browser"],"-I",str(SCRIPT),"browser",path],check=True,
                                       capture_output=True,text=True,timeout=15)
                print(check.stdout.strip(),flush=True)
        finally:
            ssh.terminate()
            ssh.wait(timeout=4)
    try:
        socket.create_connection(("127.0.0.1",port),1).close()
    except ConnectionRefusedError:
        return
    raise RuntimeError("client port remained reachable after closing the tunnel")


@contextlib.contextmanager
def process(cmd,**options):
    with subprocess.Popen(cmd,stdin=subprocess.DEVNULL,**options) as proc:
        try:
            yield proc
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=5)


def run(wheel, sshexe, browser_python):
    dist = importlib.metadata.distribution("northstar-agent-memory")
    with zipfile.ZipFile(wheel) as archive:
        modules = [s for s in archive.namelist() if s.startswith("northstar_agent_memory/") and not s.endswith("/")]
        assert modules and all(archive.read(s)==dist.locate_file(s).read_bytes() for s in modules)
    cli = str(Path(sys.executable).parent/"northstar")
    # OpenSSH StrictModes rejects a key beneath /tmp even when its containing
    # fixture directory is 0700. Only the disposable public key goes under the
    # actual home; no path in ~/.ssh is consulted or modified.
    with (tempfile.TemporaryDirectory(prefix="northstar-ssh-map-") as tmp,
          tempfile.TemporaryDirectory(prefix=".northstar-ssh-fixture-",dir=Path.home()) as auth):
        folder = Path(tmp)
        environment = {"HOME":tmp,"PATH":"/usr/bin:/bin","XDG_CONFIG_HOME":tmp+"/config",
                       "NORTHSTAR_HOME":tmp+"/home","NORTHSTAR_VAULT_KEY_FILE":tmp+"/vault.key"}
        if "LD_LIBRARY_PATH" in os.environ:
            environment["LD_LIBRARY_PATH"] = os.environ["LD_LIBRARY_PATH"]
        if browser_python:
            environment["PLAYWRIGHT_BROWSERS_PATH"] = os.environ.get("PLAYWRIGHT_BROWSERS_PATH",str(Path.home()/".cache/ms-playwright"))
        (folder/"vault.key").write_bytes(secrets.token_bytes(32))
        (folder/"vault.key").chmod(0o400)
        def local(*args):
            p = subprocess.run([cli,*args],capture_output=True,env=environment,check=True)
            return p.stdout
        local("capture","enroll","--vault")
        workspace = folder/"synthetic-workspace"
        workspace.mkdir()
        project = json.loads(local("desk","init",str(workspace)))["project"]
        expected = "Synthetic tunnel observation "+secrets.token_hex(12)
        sid = json.loads(local("desk","remember","--project",project,expected))["source_id"]
        for key in ("host","client"):
            subprocess.run(["ssh-keygen","-q","-t","ed25519","-N","","-f",str(folder/key)],check=True)
        public = Path(auth)/"fixture.pub"
        public.write_bytes((folder/"client.pub").read_bytes())
        public.chmod(0o600)
        (folder/"known_hosts").write_text("northstar-fixture "+(folder/"host.pub").read_text())
        with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as slot:
            slot.bind(("127.0.0.1",0))
            ssh_port = slot.getsockname()[1]
        config = folder/"sshd_config"
        config.write_text("\n".join(["ListenAddress 127.0.0.1","Port "+str(ssh_port),"HostKey "+str(folder/"host"),
            "PidFile "+str(folder/"sshd.pid"),"AuthorizedKeysFile "+str(public),
            "AllowUsers "+getpass.getuser(),"PasswordAuthentication no","KbdInteractiveAuthentication no",
            "PubkeyAuthentication yes","UsePAM no","PermitTTY no","PermitUserRC no","PermitUserEnvironment no",
            "AllowTcpForwarding local","GatewayPorts no","X11Forwarding no","AllowAgentForwarding no",
            "MaxSessions 0","LogLevel VERBOSE"])+"\n")
        class Relay(socketserver.BaseRequestHandler):
            def handle(self):
                # The forwarder only transports SSH bytes between two private network namespaces.
                with socket.create_connection(("127.0.0.1",ssh_port),timeout=3) as peer:
                    peer.settimeout(None)
                    bridge(peer,self.request.fileno(),self.request.fileno())

        with process([cli,"desk","map","--project",project,"--no-browser"],env=environment,
                     stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True) as web:
            assert select.select([web.stdout],[],[],12)[0]
            url = web.stdout.readline().strip()
            assert urllib.parse.urlsplit(url).hostname == "127.0.0.1" and urllib.parse.urlsplit(url).fragment
            config.write_text(config.read_text()+"PermitOpen 127.0.0.1:"+str(urllib.parse.urlsplit(url).port)+"\n")
            (folder/"client.json").write_text(json.dumps(dict(url=url,expected=expected,source=sid,user=getpass.getuser(),
                                                          browser=str(browser_python) if browser_python else None)))
            with process([str(sshexe),"-D","-e","-f",str(config)],env=environment,
                         stdout=subprocess.DEVNULL,stderr=subprocess.PIPE) as daemon:
                time.sleep(.2)
                if daemon.poll() is not None:
                    raise RuntimeError("fixture sshd: "+daemon.stderr.read().decode()[-600:])
                with socketserver.UnixStreamServer(str(folder/"transport.sock"),Relay) as relay:
                    runner = threading.Thread(target=relay.serve_forever,daemon=True)
                    runner.start()
                    try:
                        result = subprocess.run(["unshare","-Urn",sys.executable,"-I",str(SCRIPT),"client",tmp],
                                                env=environment,capture_output=True,timeout=25)
                        if result.returncode:
                            daemon.terminate()
                            _, log = daemon.communicate(timeout=4)
                            raise RuntimeError("client fixture: "+result.stderr.decode()[-500:]+"\n"+log.decode()[-1400:])
                    finally:
                        relay.shutdown()
                        runner.join(timeout=3)
    print(json.dumps({"distribution":dist.version,"verified_installed_package_files":len(modules),
        "wheel_sha256":hashlib.sha256(wheel.read_bytes()).hexdigest(),"transport":"OpenSSH local forwarding",
        "listener":"private IPv4 loopback","client":"isolated unprivileged Linux network namespace",
        "ephemeral_keys":True,"direct_client_connection_before_and_after":"refused",
        "map_shell":"200","authorized_overview":"200","synthetic_source_round_trip":True,
        "chromium_version":result.stdout.decode().strip() or None,"browser_search_and_open_source":bool(browser_python)}))


if __name__ == "__main__":
    if len(sys.argv)==3 and sys.argv[1] in ("client","proxy","browser"):
        {"client":client,"proxy":proxy,"browser":browser}[sys.argv[1]](sys.argv[2])
    else:
        parser = argparse.ArgumentParser()
        parser.add_argument("--wheel",required=True,type=Path)
        parser.add_argument("--sshd",required=True,type=Path)
        parser.add_argument("--browser-python",type=Path,help="optional Python with Playwright and an installed Chromium")
        args = parser.parse_args()
        run(args.wheel,args.sshd,args.browser_python)
