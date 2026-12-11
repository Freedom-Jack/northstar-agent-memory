"""Build an allowlisted desktop release and record hashes for code and verification."""
import argparse
import hashlib
import json
from pathlib import Path
import tomllib
from email.parser import BytesParser
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


def sha(b):
    return hashlib.sha256(b).hexdigest()


def main():
    cli=argparse.ArgumentParser()
    cli.add_argument("wheel",type=Path)
    cli.add_argument("constraints",type=Path)
    cli.add_argument("out",type=Path)
    args=cli.parse_args()
    here=Path(__file__).resolve().parent
    wheel=args.wheel
    repo=here.parents[1]
    version=tomllib.loads((repo/"pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    package_dir="Northstar-"+version
    dist_info="northstar_agent_memory-"+version+".dist-info/"
    with ZipFile(wheel) as package:
        resources={n for n in package.namelist() if not n.endswith("/")}
        metadata=BytesParser().parsebytes(package.read(dist_info+"METADATA"))
        if metadata["Name"]!="northstar-agent-memory" or metadata["Version"]!=version:
            raise ValueError("wheel metadata differs from project metadata")
        for name in resources:
            if name.startswith("northstar_agent_memory/"):
                src=repo/"src"/name
                if not src.is_file() or src.read_bytes().replace(b"\r\n",b"\n")!=package.read(name).replace(b"\r\n",b"\n"):
                    raise ValueError("wheel and source differ: "+name)
            elif not name.startswith(dist_info):
                raise ValueError("unexpected wheel member: "+name)
        for name in ("ui/reader.js","ui/reader.html","core/vault.py","runtime_cli.py","connectors/server.py","focus.py"):
            if "northstar_agent_memory/"+name not in resources:
                raise ValueError("missing runtime file: "+name)
    inputs=[path for path in sorted((repo/"src").rglob("*")) if path.is_file() and "__pycache__" not in path.parts]
    expected={p.relative_to(repo/"src").as_posix() for p in inputs}
    actual={n for n in resources if n.startswith("northstar_agent_memory/")}
    if expected!=actual:
        raise ValueError("wheel membership differs from source: "+str(sorted(expected^actual)))
    source_digest=sha("\n".join(p.relative_to(repo).as_posix()+" "+sha(p.read_bytes()) for p in inputs).encode())
    files={wheel.name:wheel.read_bytes(),"requirements.txt":args.constraints.read_bytes()}
    for name in ("verify_release.py","journey.py","macos_journey.py"):
        files[name]=(here/name).read_bytes()
    files["README.txt"]=(f"""Northstar {version} · local personal edition

Install uv first (https://docs.astral.sh/uv/). From the extracted folder:
  uv run --no-project --python 3.14 verify_release.py --install
To test without installing a persistent command, omit --install.
This checks the wheel and runs synthetic capture, correction, worker restart, backup and restore
in a fresh temporary environment. The receipt is northstar-install-evidence.json.
For native macOS acceptance use a graphical login with uv and Playwright Chromium installed.
Run the browser environment's Python with -I macos_journey.py --bundle . --output macos-native.json
to exercise disposable plain/encrypted APFS volumes and open the project .app through LaunchServices.
Enroll once on a fresh profile before registering the project:
  Windows: northstar capture enroll --vault
  Linux:   northstar capture enroll --vault --create-key
  macOS:   use a FileVault-protected startup disk or an unlocked encrypted APFS volume.
Then, from the project you intend to authorize:
  northstar desk init .
  northstar doctor
  northstar desk start
  northstar desk map --project .
Existing-plan model access is selected per project. See docs/LOCAL-EDITION.md and docs/connector-guide.md.
Headless Linux deployment and key recovery are described in docs/HEADLESS.md and docs/linux-storage.md.
The companion {package_dir}-source-and-evidence.zip contains the source, full acceptance matrix,
synthetic evidence, offline tests and experiment scripts in their original project layout.
""").encode()
    for n in ("LOCAL-EDITION.md","connector-guide.md","HEADLESS.md","linux-storage.md"):
        files["docs/"+n]=(repo/"docs"/n).read_bytes()
    files["deploy/systemd/northstar-worker.service"]=(repo/"deploy"/"systemd"/"northstar-worker.service").read_bytes()
    manifest={"version":version,"wheel":wheel.name,"source_sha256":source_digest,"source_files":len(inputs),
              "baseline":"18dd7698c7ffefba7e430b900029246d9ea33b5d","files":{n:sha(b) for n,b in files.items()}}
    files["manifest.json"]=(json.dumps(manifest,indent=2)+"\n").encode()
    with ZipFile(args.out,"w") as output:
        for n,b in files.items():
            info=ZipInfo(package_dir+"/"+n)
            info.compress_type=ZIP_DEFLATED
            output.writestr(info,b)
    print(json.dumps({"bundle":args.out.name,"sha256":sha(args.out.read_bytes()),**manifest},indent=2))


if __name__=="__main__":
    main()
