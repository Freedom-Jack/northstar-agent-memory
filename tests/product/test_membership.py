"""Human decisions about grouping evidence must not alter the statements or other relations."""
import sys
from time import sleep

import pytest

from northstar_agent_memory import membership, operations, policy, product, workspace
from northstar_agent_memory.core import db, vault
from northstar_agent_memory.core.ids import utc_now
from northstar_agent_memory.forgetting import forget_source
from northstar_agent_memory.maintenance.store import database
from northstar_agent_memory.runtime_cli import remember


GOAL = "我希望观众能在散场时自己找到指定的接驳车。"
RESULT = "实测三名观众都顺利找到了各自的接驳车。"
RAW = "站前那把紫色阳伞下。"


@pytest.fixture
def desk(tmp_path,monkeypatch):
    root = tmp_path/"profile"/"data"
    monkeypatch.setenv("NORTHSTAR_HOME",str(root.parent))
    monkeypatch.setenv("NORTHSTAR_WORKSPACE","1")
    if sys.platform=="win32" and not db._is_test_run(root):
        vault.enroll(root)
    return root,policy.register(root,tmp_path)


def visible(desk, **args):
    groups = workspace._read(*desk,args,"guest")
    return [row for group in groups.values() for row in group["rows"]]


def sample(desk,item=RESULT):
    for title,body in (("散场安排",GOAL),("傍晚速记",item)):
        assert remember(*desk,body,"writer",title=title)["maintenance"]["status"]=="ok"
    rows = visible(desk)
    return next(r for r in rows if r["text"]==GOAL),next(r for r in rows if r["text"]==item)


def write(desk,rows,action="accept",*,prior=None,**extra):
    a,b = rows
    args = dict(goal_id=a["id"],goal_version=a["version"],item_id=b["id"],item_version=b["version"],action=action)
    result = membership.write(*desk,"guest",{**args,**extra},rows,prior or policy.delivery_token(*desk,"guest"))
    assert result=={"status":"ok"}


def read(desk, rows=None, **args):
    return membership.read(*desk,"guest",visible(desk,**args) if rows is None else rows,**args)


@pytest.mark.parametrize("item",[RAW,RESULT])
def test_disposition_snapshot_reset_and_forgetting(desk,item):
    a,b = sample(desk,item)
    assert b["status"]==("archive" if item==RAW else "active")
    ids = a["id"],b["id"]
    assert not read(desk)
    with database(desk[0]) as c:
        assert not c.execute("SELECT 1 FROM sqlite_master WHERE name='workspace_membership'").fetchone()
    prior = policy.delivery_token(*desk,"guest")
    before = utc_now()
    sleep(.01)
    write(desk,(a,b))
    assert not read(desk,as_of=before)
    assert read(desk)=={ids:"accept"}
    assert not product.tool_call(*desk,"relations",{},session="guest")["relations"]
    assert not product.tool_call(*desk,"candidates",{},session="guest")["relations"]
    included = utc_now()
    sleep(.01)
    with pytest.raises(PermissionError):
        write(desk,(a,b),"exclude",prior=prior)
    write(desk,(a,b),"exclude")
    assert read(desk)=={ids:"exclude"}
    assert read(desk,as_of=included)=={ids:"accept"}
    write(desk,(a,b),"reset")
    assert not read(desk)
    with database(desk[0]) as c:
        assert c.execute("SELECT count(*) FROM workspace_membership").fetchone()[0]==3
        if item==RAW:
            assert not c.execute("SELECT 1 FROM passage WHERE uid=?",("m:"+b["message_id"],)).fetchone()
    write(desk,(a,b))
    operations.rebuild(desk[0])
    assert read(desk)=={ids:"accept"}
    forget_source(*desk,b["source_id"])
    assert not read(desk,as_of=included)
    with database(desk[0]) as c:
        assert not c.execute("SELECT 1 FROM workspace_membership").fetchone()


def test_versions_even_after_undo_and_identity_changes(desk):
    a,b = sample(desk)
    write(desk,(a,b))
    assert not read(desk,[a,{**b,"text":"不同的原话"}])
    when = utc_now()
    sleep(.01)
    product.tool_call(*desk,"correct",dict(item_id=b["id"],action="replace",expected_version=1,
                     text="实测有人问了引导员才找到接驳车。"),session="guest")
    assert not read(desk)
    assert not read(desk,[a,b])
    assert read(desk,as_of=when)
    with pytest.raises(ValueError):
        write(desk,(a,b))
    product.tool_call(*desk,"correct",dict(item_id=b["id"],action="undo",expected_version=2),session="guest")
    assert not read(desk)
    restored = next(row for row in visible(desk) if row["id"]==b["id"])
    write(desk,(a,restored))
    assert read(desk)=={(a["id"],b["id"]):"accept"}


def test_session_pause_projects_and_current_selection_override_history(desk,tmp_path):
    a,b = sample(desk,RAW)
    write(desk,(a,b))
    stamp = utc_now()
    stale = policy.delivery_token(*desk,"guest")
    policy.select_sources(*desk,[a["source_id"]],reader="guest")
    assert not read(desk,as_of=stamp)
    assert not read(desk,[a,b],as_of=stamp)
    with pytest.raises(ValueError):
        write(desk,(a,b),"exclude")
    policy.select_sources(*desk,None,reader="guest")
    assert read(desk)
    with pytest.raises(PermissionError):
        write(desk,(a,b),"exclude",prior=stale)
    policy.set_control(*desk,"read",False,session="guest")
    assert not read(desk,[a,b])
    with pytest.raises(PermissionError):
        write(desk,(a,b),"exclude")
    policy.set_control(*desk,"read",True,session="guest")
    policy.set_control(*desk,"update",False)
    with pytest.raises(PermissionError):
        write(desk,(a,b),"exclude")
    policy.set_control(*desk,"update",True)
    path = tmp_path/"another"
    path.mkdir()
    other = desk[0],policy.register(desk[0],path)
    policy.grant(*other,desk[1])
    assert not read(other,[a,b])
    with pytest.raises(ValueError):
        write(other,(a,b))
    with pytest.raises(PermissionError):
        write(desk,(a,b),as_of=stamp)


def test_invalid_or_unverified_endpoints(desk):
    a,b = sample(desk,RAW)
    for replacement in ({"text":RESULT},{"speaker":"assistant"},{"role":"other"},
                        {"status":"retracted"},{"attribution":"not_adopted"},{"id":"raw:missing"}):
        with pytest.raises(ValueError):
            write(desk,(a,{**b,**replacement}))
    with pytest.raises(ValueError):
        write(desk,(a,b),goal_version=True)
    with pytest.raises(ValueError):
        write(desk,(a,b),"reset")
    with pytest.raises(ValueError):
        write(desk,(a,b),"adopt")
    assert not read(desk)


def test_backup_restore_rejects_stale_grouping(desk,tmp_path):
    a,b = sample(desk)
    write(desk,(a,b))
    backup = tmp_path/"snapshot"
    operations.backup(desk[0],backup)
    first = tmp_path/"fresh"
    assert not operations.restore(backup,first,current=desk[0])["quarantined"]
    assert read((first,desk[1]))=={(a["id"],b["id"]):"accept"}
    write(desk,(a,b),"exclude")
    assert operations.restore(backup,tmp_path/"older",current=desk[0])["quarantined"]


def test_mute_during_edit_aborts_before_append(desk,monkeypatch):
    pair = sample(desk)
    prior = policy.delivery_token(*desk,"guest")
    visible_rows = membership._visible

    def intercept(*args):
        current = visible_rows(*args)
        policy.mute_host_turn(*desk,"guest","another-chat","turn")
        policy.finish_host_turn(*desk,"guest","another-chat","turn")
        return current

    with monkeypatch.context() as during:
        during.setattr(membership,"_visible",intercept)
        with pytest.raises(PermissionError):
            write(desk,pair,prior=prior)
    assert not read(desk)
    write(desk,pair)
    policy.select_sources(*desk,[pair[0]["source_id"]])
    assert not read(desk)
    policy.select_sources(*desk,None)
    assert read(desk)


def test_no_provisional_binding_until_maintenance_has_finished(desk):
    a,b = sample(desk,RAW)
    uid = "m:"+b["message_id"]
    with database(desk[0]) as conn:
        conn.execute("DELETE FROM unit WHERE uid=?",(uid,))
    with pytest.raises(ValueError):
        write(desk,(a,b))
    assert product.after_capture(*desk)["processed"]==1
    write(desk,(a,b))
    assert read(desk)
    forget_source(*desk,a["source_id"])
    assert not read(desk,[a,b])
    with database(desk[0]) as c:
        assert not c.execute("SELECT 1 FROM workspace_membership").fetchone()


def test_stale_open_page_does_not_overwrite_another_decision(desk):
    a,b = sample(desk,RAW)
    pair = (a,b)
    write(desk,pair,"exclude",expected="auto")
    with pytest.raises(ValueError):
        write(desk,pair,expected="auto")
    assert read(desk)=={(a["id"],b["id"]):"exclude"}
    write(desk,pair,expected="exclude")
    included = utc_now()
    sleep(.01)
    with pytest.raises(ValueError):
        write(desk,pair,"reset",expected="exclude")
    write(desk,pair,"reset",expected="accept")
    assert read(desk,as_of=included)=={(a["id"],b["id"]):"accept"}
    assert not read(desk)
    write(desk,pair,"exclude",expected="auto")
