"""Exercise a disposable Linux LUKS2 image. Takes no device or mountpoint argument."""

import json
import os
from pathlib import Path
import pwd
import secrets
import subprocess
import sys
import tempfile

from northstar_agent_memory import policy
from northstar_agent_memory.core import db, linux_storage


def run(*args, key=None):
    return subprocess.run(list(map(str, args)), input=key, capture_output=True, check=True, timeout=60)


def main():
    if sys.platform != "linux" or os.geteuid() != 0:
        raise ValueError("requires root inside a disposable Linux acceptance guest")
    for name in ("NORTHSTAR_TEST_MODE", "NORTHSTAR_HOME", "NORTHSTAR_VAULT_KEY_FILE"):
        os.environ.pop(name, None)
    with tempfile.TemporaryDirectory(prefix="northstar-luks-proof-", dir="/var/tmp") as location:
        base = Path(location)
        image, mount = base/"ephemeral.img", base/"mnt"
        token = "northstar-acceptance-" + secrets.token_hex(12)
        mapper = Path("/dev/mapper")/token
        if os.path.lexists(mapper):
            raise RuntimeError("temporary mapper name already used")
        with image.open("xb") as empty:
            empty.truncate(64*1024*1024)
        mount.mkdir()
        key = secrets.token_bytes(32)
        run("cryptsetup", "--batch-mode", "--type", "luks2", "--pbkdf-memory", "32768",
            "--pbkdf-parallel", "1", "--iter-time", "500", "--key-file", "-", "luksFormat", image, key=key)
        run("cryptsetup", "--key-file", "-", "open", image, token, key=key)
        try:
            device = mapper.stat().st_rdev
            sysfs = Path("/sys/dev/block")/f"{os.major(device)}:{os.minor(device)}"
            slaves = list((sysfs/"slaves").iterdir())
            if (not mapper.is_block_device() or not token == (sysfs/"dm/name").read_text().strip()
                    or len(slaves) != 1 or not (slaves[0]/"loop/backing_file").is_file()
                    or not Path((slaves[0]/"loop/backing_file").read_text().strip()).samefile(image)):
                raise RuntimeError("refuse to format a mapper without the exact disposable backing inode")
            run("mkfs.ext4", "-q", mapper)
            run("mount", "-o", "nodev,nosuid", mapper, mount)
            try:
                if mount.stat().st_dev != device:
                    raise RuntimeError("mount does not match verified disposable mapper")
                assert linux_storage.luks_device(mount)
                db.require_encryption(mount)
                project = policy.register(mount/"data", mount)
                profile = policy.projects(mount/"data")
                assert [r["id"] for r in profile] == [project]
                rejected = False
                try:
                    db.require_encryption(base)
                except db.EncryptionRequired:
                    rejected = True
                assert rejected
                base.chmod(0o711)
                user = pwd.getpwnam("northstar")
                regular = run("runuser", "-u", user.pw_name, "--", sys.executable, "-I", "-c",
                              "from northstar_agent_memory.core.linux_storage import luks_device;"
                              "from pathlib import Path; import sys; print(luks_device(Path(sys.argv[1])))", mount)
                return {"ephemeral_backing_bytes":image.stat().st_size, "loop_backing_inode_matched": True,
                        "luks2_mounted": True, "root_volume_gate": True, "project_registration_reopened": True,
                        "adjacent_plain_storage_rejected": rejected, "uid_1000_gate":regular.stdout.strip() == b"True"}
            finally:
                run("umount", mount)
        finally:
            run("cryptsetup", "close", token)


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
