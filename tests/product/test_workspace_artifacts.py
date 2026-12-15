"""One synthetic source with real session commits and two versions of the same saved work."""
import base64
import hashlib
import os
from pathlib import Path
import subprocess
import time

import pytest

from northstar_agent_memory import policy, product
from northstar_agent_memory.capture.work_events import record_commits, repo_root
from northstar_agent_memory.core.history import SQLiteHistoryStore
from northstar_agent_memory.core.ids import utc_now
from northstar_agent_memory.core.ports import WorkEvent
from northstar_agent_memory.transcript import Source

SID = "synthetic-session"
TITLE = "河岸植物图录"
FILE = "field-caption.txt"
LABELS = ("Add violet captions", "Mark successful trial as an example")
SNAPSHOTS = ("第一版｜堤边，紫色小花。\n".encode(), "第二版｜堤边，紫色小花，花期三月。\n".encode())


def git(repo, *args):
    return subprocess.run(["git","-c","commit.gpgsign=false","-c","core.autocrlf=false",
                           "-c","init.defaultBranch=main","-C",str(repo),*args],
                          check=True,capture_output=True,stdin=subprocess.DEVNULL,
                          encoding="utf8",timeout=20).stdout.strip()


def capture(tmp_path, monkeypatch):
    root = tmp_path/"data"
    repo = tmp_path/"throwaway"
    repo.mkdir()
    # Ignore inherited repository bindings and all global Git settings. No hooks or remotes.
    for key in tuple(os.environ):
        if key.startswith("GIT_"):
            monkeypatch.delenv(key)
    for key,value in dict(GIT_CONFIG_NOSYSTEM="1",GIT_CONFIG_GLOBAL=os.devnull,GIT_TERMINAL_PROMPT="0",
                          GIT_AUTHOR_NAME="Synthetic Archivist",GIT_AUTHOR_EMAIL="archive@example.invalid",
                          GIT_COMMITTER_NAME="Synthetic Archivist",GIT_COMMITTER_EMAIL="archive@example.invalid",
                          NORTHSTAR_WORKSPACE="1").items():
        monkeypatch.setenv(key,value)
    git(repo,"init","--quiet","--template=")
    assert repo_root(repo).resolve()==repo.resolve() and not git(repo,"remote")
    pid = policy.register(root,repo)
    shas = []
    for i,content in enumerate(SNAPSHOTS):
        at = f"2026-03-14T10:{10+i*10}:00Z"
        monkeypatch.setenv("GIT_AUTHOR_DATE",at)
        monkeypatch.setenv("GIT_COMMITTER_DATE",at)
        (repo/FILE).write_bytes(content)
        git(repo,"add","--",FILE)
        git(repo,"commit","--quiet","-m",LABELS[i])
        shas.append(git(repo,"rev-parse","HEAD"))
        with SQLiteHistoryStore(root) as history:
            if i==0:
                history.add_source(Source(SID,kind="chat",app="claude-code",title=TITLE,
                                          started_at="2026-03-14T10:00:00Z"),scope=pid)
            result = record_commits(history,SID,repo,session_started_at="2026-03-14T10:00:00Z",
                                    config={"capture":{"personal_paths":[str(repo)]}},data_root=root)
            assert result.recorded==1 and not result.error
            sha = history.put_blob((repo/FILE).read_bytes(),"text/plain")
            assert history.append_work_event(WorkEvent(
                "shot"+str(i),SID,"file_version",FILE,"strong",sha,occurred_at=at,
                meta={"label":"植物图注初稿"} if i==0 else {}))
        assert product.after_capture(root,pid)["processed"]==2
        if i==0:
            cutoff = utc_now()
            time.sleep(.02)
    assert len(set(shas))==2
    return root,pid,shas,cutoff


@pytest.fixture
def gallery(tmp_path,monkeypatch):
    return capture(tmp_path,monkeypatch)


def call(gallery,name,**args):
    return product.tool_call(*gallery[:2],name,args,session="visitor")


def read_views(gallery,**args):
    overview = call(gallery,"overview",**args)
    handoff = call(gallery,"handoff",**args)
    assert set(handoff["state"])=={"work"}
    entry, = call(gallery,"workspace",**args)["works"]
    assert entry["title"]==TITLE
    detail = call(gallery,"workspace",work_id=entry["id"],**args)["detail"]
    assert detail["assessment"]=="no_goal"
    assert all(r["role"]=="artifact" for r in detail["rows"])
    return ([r for topic in overview["topics"] for r in topic["ideas"]],
            handoff["state"]["work"],detail["rows"])


def test_work_display_is_evidence_never_a_decision_or_test(gallery):
    _,_,shas,cutoff = gallery
    assert call(gallery,"workspace")["works"][0]["summary"]==LABELS[1]
    assert LABELS[1] not in str(call(gallery,"workspace",as_of=cutoff))
    for size,args in ((2,{}),(1,{"as_of":cutoff})):
        for rows in read_views(gallery,**args):
            assert len(rows)==size*2
            assert {r["source_id"] for r in rows}=={SID}
            assert all(r["kind"]=="work" and r["attribution"]=="work_event" for r in rows)
            for i,sha in enumerate(shas[:size]):
                commit, = [r for r in rows if r["text"]==sha]
                assert commit["work_label"]==LABELS[i] and LABELS[i] in commit["display"]
                assert commit["work_kind"]=="commit" and commit["evidence_strength"]=="medium"
                shot, = [r for r in rows if r["message_id"]=="shot"+str(i)]
                assert shot["text"]==FILE and shot["work_kind"]=="file_version"
                assert shot["evidence_strength"]=="strong"
                if i==0:
                    assert shot["work_label"]=="植物图注初稿" and shot["work_label"] in shot["display"]
                else:
                    assert not shot.get("work_label") and Path(FILE).stem in shot["display"]


def test_work_source_bytes_history_and_current_authority(gallery):
    root,pid,shas,cutoff = gallery
    at = call(gallery,"source",source_id=SID,as_of=cutoff)
    assert {r["ref"] for r in at["work"]}=={shas[0],FILE}
    for i,sha in enumerate(shas):
        raw = call(gallery,"source",source_id=SID)
        commit, = [r for r in raw["work"] if r["ref"]==sha]
        assert commit["git"]["commit"]==sha and commit["label"]==LABELS[i]
        shot, = call(gallery,"source",source_id=SID,message_id="shot"+str(i),snapshot_offset=0)["work"]
        assert shot["ref"]==FILE
        snapshot = shot["snapshot"]
        assert base64.b64decode(snapshot["chunk"]["data"],validate=True)==SNAPSHOTS[i]
        assert snapshot["sha256"]==hashlib.sha256(SNAPSHOTS[i]).hexdigest()
    with pytest.raises(PermissionError):
        call(gallery,"source",source_id=SID,message_id="shot1",snapshot_offset=0,as_of=cutoff)
    for who in ("visitor",None):
        policy.select_sources(root,pid,[],reader=who)
        for args in ({},{"as_of":cutoff}):
            assert not call(gallery,"overview",**args)["topics"]
            assert not call(gallery,"handoff",**args)["state"]
            assert not call(gallery,"workspace",**args)["works"]
            with pytest.raises(PermissionError):
                call(gallery,"source",source_id=SID,message_id="shot0",snapshot_offset=0,**args)
        policy.select_sources(root,pid,None,reader=who)
        assert len(call(gallery,"source",source_id=SID)["work"])==4
