"""Launch an isolated Windows Claude Desktop profile and count only MCP lifecycle events."""

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from northstar_agent_memory import product
from northstar_agent_memory.connectors.install import binding
from northstar_agent_memory.connectors.server import Server, serve


def observe(folder, project):
    def record(name):
        with (folder / "events.txt").open("a", encoding="ascii") as stream:
            stream.write(name + "\n")

    class ObservedServer(Server):
        def request(self, message):
            reply = super().request(message)
            method = message.get("method") if isinstance(message, dict) else None
            if method in ("initialize", "tools/list") and reply and "result" in reply:
                record(method)
            if method == "notifications/initialized":
                record(method)
            return reply

    record("child-start")
    serve(ObservedServer(folder / "data", project, "desktop-probe"))


def launch(executable):
    if os.name != "nt":
        raise SystemExit("This probe uses Windows process-tree cleanup.")
    if (Path(os.environ["APPDATA"]) / "Claude" / "claude_desktop_config.json").exists():
        raise SystemExit("The regular Desktop profile has a server configuration. Use a separate Windows user.")
    with tempfile.TemporaryDirectory(prefix="northstar-desktop-probe-") as folder_name:
        folder = Path(folder_name)
        workspace = folder / "workspace"
        workspace.mkdir()
        os.environ["NORTHSTAR_HOME"] = str(folder)
        project = product.register(folder / "data", workspace)
        profile = folder / "roaming" / "Claude"
        profile.mkdir(parents=True)
        local = folder / "local"
        local.mkdir()
        config = binding(folder / "data", project, workspace, "claude-chat", "desktop-probe")
        server = next(iter(config["mcpServers"].values()))
        server["args"] = ["-I", str(Path(__file__).resolve()), "--observe", str(folder), project]
        (profile / "claude_desktop_config.json").write_text(json.dumps(config), encoding="utf-8")
        env = {k: v for k, v in os.environ.items() if k not in {
            "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN", "OPENAI_API_KEY"}}
        env.update(APPDATA=str(profile.parent), LOCALAPPDATA=str(local))
        startup = subprocess.STARTUPINFO()
        startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startup.wShowWindow = subprocess.SW_HIDE
        process = subprocess.Popen([str(executable), f"--user-data-dir={profile}"], cwd=workspace, env=env,
                                   startupinfo=startup, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        end = time.monotonic() + 40
        started = time.monotonic()
        events = []
        try:
            while process.poll() is None and time.monotonic() < end:
                receipt = folder / "events.txt"
                if receipt.exists():
                    events = receipt.read_text(encoding="ascii").splitlines()
                    if "tools/list" in events:
                        break
                time.sleep(0.5)
            print(json.dumps({"seconds": round(time.monotonic() - started, 2), "running": process.poll() is None,
                              "app_exit": process.poll(), "isolated_profile_files": len(list(profile.iterdir())),
                              "events": events}), flush=True)
        finally:
            if process.poll() is None:
                subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], check=True,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                process.wait(timeout=10)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--exe", type=Path)
    group.add_argument("--observe", nargs=2, metavar=("SYNTHETIC_FOLDER", "PROJECT"))
    opts = parser.parse_args()
    if opts.observe:
        observe(Path(opts.observe[0]), opts.observe[1])
    else:
        launch(opts.exe.resolve(strict=True))
