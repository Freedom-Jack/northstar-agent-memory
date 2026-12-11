"""Exercise the desktop launch handshake with a real browser and a synthetic project."""

import json
import os
import tempfile
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

from northstar_agent_memory import launcher, operations, policy
from northstar_agent_memory.runtime_cli import remember


def main():
    with tempfile.TemporaryDirectory(prefix="northstar-desktop-opening-") as temp:
        home=Path(temp)
        root=home/"data"
        os.environ["NORTHSTAR_HOME"]=temp
        project=policy.register(root,home)
        remember(root,project,"# Field exhibit\nWe decided to record the fictional violet tag.","seed")
        proof={}
        errors=[]
        def open_browser(uri):
            proof["browser_url_only_names_local_bootstrap"]=uri.startswith("file:") and "#" not in uri
            def visit():
                try:
                    with sync_playwright() as pw, pw.chromium.launch(channel="msedge",headless=True) as browser:
                        page=browser.new_page()
                        page.goto(uri)
                        page.get_by_role("button",name="Field exhibit").click(timeout=15000)
                        page.get_by_text("We decided to record the fictional violet tag.",exact=True).first.wait_for()
                        proof.update({"browser":"Edge "+browser.version,"rendered_source_backed_item":True})
                except Exception as exc:
                    errors.append(type(exc).__name__)
            threading.Thread(target=visit,daemon=True).start()
            return True
        try:
            launcher.open_map(root,project,"launcher-test",open_browser=open_browser,idle_seconds=4,launch_seconds=25)
            proof["server_returned_after_idle"]=True
        finally:
            operations.stop(root)
        print(json.dumps({**proof,"errors":errors}))
        return int(bool(errors) or not proof.get("rendered_source_backed_item"))


if __name__=="__main__":
    raise SystemExit(main())
