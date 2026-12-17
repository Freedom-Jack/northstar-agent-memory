"""Render the throwaway Git work in the ordinary reader."""
from pathlib import Path
import sys,tempfile,runpy,threading,pytest

base=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(base/"experiments"/"threads"))
import feed
with pytest.MonkeyPatch.context() as patch, tempfile.TemporaryDirectory(prefix="ns-work-") as d:
    area=Path(d).resolve()
    root=feed.setup(area,base/"src")
    from northstar_agent_memory import reader_ui
    case=runpy.run_path(str(base/"tests"/"product"/"test_workspace_artifacts.py"))
    db,pid,refs,cut=case["capture"](root.parent,patch)
    assert root==db
    server,url=reader_ui.make_server(db,pid,"reader")
    with server:
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        try:
            print(url,flush=True)
            input()
        finally:
            server.shutdown()
            thread.join()
