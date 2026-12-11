"""Unsigned-in native ELF host probe using disposable user homes and first-party distributions."""
import base64
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request

from northstar_agent_memory import policy
from northstar_agent_memory.connectors.install import binding, install
from northstar_agent_memory.core import vault


def fetch(url, target):
    with urllib.request.urlopen(url, timeout=55) as stream, target.open("xb") as dest:
        shutil.copyfileobj(stream, dest, 1024*1024)


def cli_tools(folder):
    def claude():
        base = "https://downloads.claude.ai/claude-code-releases/2.1.332"
        manifest, sig, key = [folder/n for n in ("manifest.json", "manifest.json.sig", "signing-key.asc")]
        fetch(base+"/manifest.json", manifest)
        fetch(base+"/manifest.json.sig", sig)
        fetch("https://downloads.claude.ai/keys/claude-code.asc", key)
        armor = key.read_text().splitlines()
        packets = "".join(line for line in armor[armor.index("")+1:] if not line.startswith(("=", "-")))
        keyring = folder/"pubkey.gpg"
        keyring.write_bytes(base64.b64decode(packets, validate=True))
        checked = subprocess.run(["/usr/bin/gpgv", "--keyring", str(keyring), "--status-fd", "1", str(sig), str(manifest)],
                                 check=True, capture_output=True, text=True)
        assert any("VALIDSIG" in l and "31DDDE24DDFAB679F42D7BD2BAA929FF1A7ECACE" in l for l in checked.stdout.splitlines())
        expected = json.loads(manifest.read_bytes())["platforms"]["linux-x64"]
        binary = folder/"claude"
        fetch(base+"/linux-x64/claude", binary)
        with binary.open("rb") as f:
            digest = hashlib.file_digest(f, "sha256").hexdigest()
        assert digest == expected["checksum"] and binary.stat().st_size == expected["size"]
        binary.chmod(0o700)
        return {"binary_sha256":digest, "anthropic_gpg_signature_verified":True}

    def codex():
        uri = "https://registry.npmjs.org/@openai/codex/0.177.1-linux-x64"
        info = json.load(urllib.request.urlopen(uri, timeout=20))["dist"]
        assert info["tarball"].startswith("https://registry.npmjs.org/@openai/codex/")
        archive = folder/"codex.tgz"
        fetch(info["tarball"], archive)
        with archive.open("rb") as f:
            digest = base64.b64encode(hashlib.file_digest(f, "sha512").digest()).decode()
        assert info["integrity"] == "sha512-"+digest
        with tarfile.open(archive, "r:gz") as tar:
            members = tar.getmembers()
            files = [m for m in members if m.isfile() and m.name.endswith("/codex")]
            assert len(files) == 1, [m.name for m in members][:40]
            binary = folder/"codex"
            with tar.extractfile(files[0]) as src, binary.open("xb") as out:
                shutil.copyfileobj(src, out)
        binary.chmod(0o700)
        with binary.open("rb") as f:
            sha = hashlib.file_digest(f, "sha256").hexdigest()
        return {"package_integrity_verified":True, "package_integrity":info["integrity"], "binary_sha256":sha}

    with ThreadPoolExecutor(max_workers=2) as pool:
        cl, cx = pool.submit(claude), pool.submit(codex)
        return {"claude":cl.result(), "codex":cx.result()}


def probe():
    if sys.platform != "linux" or os.geteuid() == 0:
        raise RuntimeError("run as a regular Linux user")
    with tempfile.TemporaryDirectory(prefix="northstar-host-acceptance-") as nm:
        root = Path(nm)
        receipts = cli_tools(root)
        ws, home = root/"workspace", root/"user"
        ws.mkdir()
        home.mkdir(mode=0o700)
        env = {"HOME":str(home), "PATH":"/usr/local/bin:/usr/bin:/bin", "LANG":"C.UTF-8", "TERM":"dumb",
               "CODEX_HOME":str(home/".codex"), "CLAUDE_CONFIG_DIR":str(home/".claude"),
               "NORTHSTAR_HOME":str(home/"northstar"), "XDG_CONFIG_HOME":str(home/".config"),
               "DISABLE_UPDATES":"1", "DISABLE_AUTOUPDATER":"1", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC":"1"}
        os.environ.clear()
        os.environ.update(env)
        folder = Path(env["NORTHSTAR_HOME"])/"data"
        vault.enroll(folder, create_key=True)
        project = policy.register(folder, ws)
        def call(exe, *args, text=None):
            return subprocess.run([str(root/exe), *args], env=env, cwd=ws, capture_output=True, input=text,
                                  text=True, errors="replace", timeout=35)
        for host, exe in (("claude-code","claude"), ("codex","codex")):
            with (root/exe).open("rb") as f:
                assert f.read(4) == b"\x7fELF"
            spec = binding(folder, project, ws, host, host)
            name = install(spec, host, ws)["server"]
            receipts[exe].update({"version":call(exe, "--version").stdout.strip(), "native_elf":True})
            if host == "claude-code":
                auth = call(exe,"auth","status")
                got = call(exe,"mcp","get",name)
                local = name+"-local"
                added = call(exe,"mcp","add-json","--scope","local",local,"-",text=json.dumps(spec["mcpServers"][name]))
                health = call(exe,"mcp","get",local)
                status = lambda r: [l.strip() for l in r.stdout.splitlines() if "Status:" in l]
                receipts[exe].update({"auth_status_exit":auth.returncode, "logged_in":json.loads(auth.stdout)["loggedIn"],
                                      "project_get_exit":got.returncode, "project_found":name in got.stdout,
                                      "project_status":status(got), "local_add_exit":added.returncode,
                                      "local_get_exit":health.returncode, "local_health":status(health)})
            else:
                config_dir = Path(env["CODEX_HOME"])
                config_dir.mkdir(parents=True, exist_ok=True)
                (config_dir/"config.toml").write_text(f'[projects.{json.dumps(str(ws))}]\ntrust_level = "trusted"\n')
                result = call(exe,"mcp","get",name,"--json")
                login = call(exe,"login","status")
                confirmed = json.loads(result.stdout) if result.returncode == 0 else {}
                receipts[exe].update({"login_status_exit":login.returncode,
                                      "logged_out_reported":"not logged in" in (login.stdout+login.stderr).casefold(),
                                      "project_get_exit":result.returncode, "project_found":confirmed.get("name")==name,
                                      "project_enabled":confirmed.get("enabled"),
                                      "registration_type":confirmed.get("transport",{}).get("type")})
        receipts.update(uid=os.geteuid(), model_calls=0, vault_sqlcipher=vault.verify(folder))
        return receipts


if __name__ == "__main__":
    print(json.dumps(probe(), indent=2))
