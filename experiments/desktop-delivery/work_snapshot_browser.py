"""Record a real browser download of a saved work artifact starting at its topic map."""

import hashlib
import json
import os
import tempfile
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

from northstar_agent_memory import product
from northstar_agent_memory.core.history import SQLiteHistoryStore
from northstar_agent_memory.core.ports import WorkEvent
from northstar_agent_memory.reader_ui import make_server
from northstar_agent_memory.transcript import Source


def main():
    with tempfile.TemporaryDirectory(prefix="northstar-work-browser-") as tmp:
        os.environ["NORTHSTAR_HOME"] = tmp
        root, workspace = Path(tmp)/"data", Path(tmp)/"sample-project"
        workspace.mkdir()
        project = product.register(root,workspace)
        original = b"synthetic survey\x00" * 6000
        with SQLiteHistoryStore(root) as history:
            history.add_source(Source("s", title="Synthetic survey"), scope=project)
            sha = history.put_blob(original, "application/octet-stream")
            history.append_work_event(WorkEvent("w","s","diagram","survey.bin","strong",sha))
        product.after_capture(root,project)
        service, url = make_server(root,project,"browser")
        th = threading.Thread(target=service.serve_forever,daemon=True)
        th.start()
        try:
            with sync_playwright() as pw, pw.chromium.launch(channel="msedge",headless=True) as browser:
                page = browser.new_page(accept_downloads=True)
                page.goto(url)
                page.get_by_role("button",name="查看依据").first.click()
                with page.expect_download() as result:
                    page.get_by_role("button",name="保存工作快照",exact=False).click()
                download = result.value
                dest = Path(tmp)/"download.bin"
                download.save_as(dest)
                matched = hashlib.sha256(dest.read_bytes()).hexdigest() == sha
                print(json.dumps({"browser":"msedge","version":browser.version,
                                  "download_name":download.suggested_filename,"bytes":dest.stat().st_size,
                                  "hash_match":matched,"synthetic":True}))
                assert download.suggested_filename=="survey.bin" and matched
        finally:
            service.shutdown()
            service.server_close()
            th.join()


if __name__ == "__main__":
    main()
