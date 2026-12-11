"""Run from the extracted release. Requires uv. Verification uses a fresh installation and synthetic data."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def verify_installed_files(python, wheel):
    code = """from pathlib import Path
from zipfile import ZipFile
import sys
import northstar_agent_memory
root = Path(northstar_agent_memory.__file__).parent
if not root.resolve().is_relative_to(Path(sys.prefix).resolve()):
    raise RuntimeError("Northstar was imported from outside the installed environment")
with ZipFile(sys.argv[1]) as archive:
    members = {name for name in archive.namelist() if name.startswith("northstar_agent_memory/") and not name.endswith("/")}
    installed = {p.relative_to(root.parent).as_posix() for p in root.rglob("*") if p.is_file() and "__pycache__" not in p.parts}
    if not members or members != installed:
        raise RuntimeError("Installed package file list differs from wheel")
    for name in members:
        if (root.parent / name).read_bytes() != archive.read(name):
            raise RuntimeError("Installed package content differs: " + name)
    print(len(members))
"""
    return int(subprocess.check_output([str(python), "-I", "-c", code, str(wheel)], text=True))


def main():
    cli=argparse.ArgumentParser()
    cli.add_argument("--install",action="store_true",help="also install a persistent per-user northstar command")
    cli.add_argument("--output",type=Path,default=Path("northstar-install-evidence.json"))
    args=cli.parse_args()
    bundle=Path(__file__).resolve().parent
    manifest=json.loads((bundle/"manifest.json").read_text(encoding="utf-8"))
    for name,digest in manifest["files"].items():
        file=bundle/name
        if not file.resolve().is_relative_to(bundle) or hashlib.sha256(file.read_bytes()).hexdigest()!=digest:
            raise SystemExit("Release digest mismatch: "+name)
    uv=shutil.which("uv")
    if not uv:
        raise SystemExit("Install uv and rerun this verifier.")
    wheel=bundle/manifest["wheel"]
    constraints=bundle/"requirements.txt"
    with tempfile.TemporaryDirectory(prefix="northstar-clean-install-") as folder:
        cwd=Path(folder)
        envpath=cwd/"environment"
        py=envpath/("Scripts/python.exe" if os.name=="nt" else "bin/python")
        def run(argv):
            subprocess.run([str(part) for part in argv],check=True,cwd=cwd)
        run([uv,"venv","--python","3.14",envpath])
        run([uv,"pip","install","--python",py,"--constraint",constraints,wheel])
        fresh_file_count = verify_installed_files(py, wheel)
        receipt=cwd/"journey.json"
        use_vault = os.name == "nt" or sys.platform == "linux"
        run([py,"-I",bundle/"journey.py","--out",receipt,*(["--vault"] if use_vault else [])])
        data=json.loads(receipt.read_text(encoding="utf-8"))
    if args.install:
        run_install=[uv,"tool","install","--reinstall-package","northstar-agent-memory",
                     "--python","3.14","--constraints",str(constraints),str(wheel)]
        subprocess.run(run_install,check=True)
        tool_dir = Path(subprocess.check_output([uv,"tool","dir"],text=True).strip())
        installed_python = tool_dir/"northstar-agent-memory"/("Scripts/python.exe" if os.name=="nt" else "bin/python")
        data["per_user_runtime_files_matched"] = verify_installed_files(installed_python, wheel)
    data["wheel_sha256"]=manifest["files"][wheel.name]
    data["installed_in_fresh_environment"]=True
    data["fresh_runtime_files_matched"]=fresh_file_count
    data["per_user_tool_installed"]=args.install
    args.output.write_text(json.dumps(data,indent=2)+"\n",encoding="utf-8")
    print(args.output.resolve())


if __name__=="__main__":
    main()
