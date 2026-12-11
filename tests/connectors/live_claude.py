"""Probe Claude Code's actual MCP configuration/health path with a disposable local profile."""

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from northstar_agent_memory import product
from northstar_agent_memory.connectors.install import binding


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--cli", required=True, type=Path, help="absolute path to a Claude Code executable")
    binary = str(p.parse_args().cli.resolve(strict=True))
    with tempfile.TemporaryDirectory(prefix="northstar-claude-bridge-") as folder:
        root = Path(folder)
        workspace = root / "workspace"
        workspace.mkdir()
        env = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN")}
        env.update(CLAUDE_CONFIG_DIR=str(root / "claude"), CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1",
                   DISABLE_AUTOUPDATER="1", NORTHSTAR_HOME=str(root))
        os.environ["NORTHSTAR_HOME"] = str(root)
        data = root / "data"
        project = product.register(data, workspace)
        spec = binding(data, project, workspace, "claude-code", "smoke")
        key, server = next(iter(spec["mcpServers"].items()))
        def call(argv, stdin=None):
            return subprocess.run([binary, *argv], cwd=workspace, env=env, input=stdin, capture_output=True,
                                  encoding="utf-8", errors="replace", timeout=40)
        addition = call(["mcp", "add-json", "--scope", "local", key, "-"], json.dumps(server))
        lookup = call(["mcp", "get", key])
        combined = (lookup.stdout + lookup.stderr).lower()
        print(json.dumps({"claude_version": call(["--version"]).stdout.strip(), "add_exit": addition.returncode,
                          "get_exit": lookup.returncode, "found_binding": key in combined,
                          "health_connected": any(line.lower().endswith(" connected") for line in lookup.stdout.splitlines() if "Status:" in line),
                          "trust_pending": "pending approval" in combined,
                          "trusted_folder_required": "not checked" in combined,
                          "reported_status": [line.strip() for line in lookup.stdout.splitlines() if "Status:" in line]}))
        return int(addition.returncode != 0 or lookup.returncode != 0 or key not in combined)


if __name__ == "__main__":
    sys.exit(main())
