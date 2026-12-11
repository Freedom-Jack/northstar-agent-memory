"""Create a local source/evidence companion using explicit roots and extensions only."""
from hashlib import sha256
import json
import tomllib
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[2]
EXTENSIONS={".py",".js",".css",".html",".sql",".toml",".json",".jsonl",".md",".txt",".yaml",".yml",".sh"}


def write_member(archive, name, content):
    info = ZipInfo(name, (1980, 1, 1, 0, 0, 0))
    info.create_system = 3
    info.external_attr = 0o100644 << 16
    info.compress_type = ZIP_DEFLATED
    archive.writestr(info, content)


def main():
    entries={ROOT/name for name in (
        "README.md","ROADMAP.md","pyproject.toml","uv.lock",".python-version",".gitignore","AGENTS.md",
        ".github/workflows/desktop.yml","docs/ACCEPTANCE.md","docs/DELIVERY-STATE.md",
        "docs/design/revision-2026-10-23/MEMORY-ARCHITECTURE.md",
        "docs/LOCAL-EDITION.md","docs/connector-guide.md","docs/charter.md","docs/linux-storage.md",
        "docs/HEADLESS.md","deploy/systemd/northstar-worker.service")}
    for folder in ("src","tests","decisions","experiments","research","plugin"):
        for path in (ROOT/folder).rglob("*"):
            if path.is_file() and "__pycache__" not in path.parts and path.suffix in EXTENSIONS:
                entries.add(path)
    version = tomllib.loads((ROOT/"pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    prefix = f"Northstar-{version}-source/"
    archive=ROOT/"dist"/f"Northstar-{version}-source-and-evidence.zip"
    hashes={}
    with ZipFile(archive,"w") as output:
        for file in sorted(entries, key=lambda path: path.relative_to(ROOT).as_posix()):
            name=file.relative_to(ROOT).as_posix()
            if file.is_symlink() or not file.resolve().is_relative_to(ROOT):
                raise ValueError("unexpected link: "+name)
            content=file.read_bytes()
            hashes[name]=sha256(content).hexdigest()
            write_member(output, prefix+name, content)
        instructions=(f"Northstar {version} source and evidence\n"
                      "For the entire historical documentation tree, overlay this companion on a new copy of "
                      "upstream master commit 18dd7698c7ffefba7e430b900029246d9ea33b5d.\n"
                      "Run uv sync --locked and uv run --locked pytest -q. See docs/ACCEPTANCE.md for native "
                      "integration, account requirements and historical score sheets. Synthetic evidence only.\n").encode()
        write_member(output, prefix+"REPRODUCE.txt", instructions)
        hashes["REPRODUCE.txt"]=sha256(instructions).hexdigest()
        write_member(output, prefix+"evidence-manifest.json", json.dumps(hashes,sort_keys=True,indent=2))
    print(json.dumps({"file":archive.name,"members":len(hashes),"sha256":sha256(archive.read_bytes()).hexdigest()}))


if __name__=="__main__":
    main()
