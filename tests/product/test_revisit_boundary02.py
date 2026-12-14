"""Natural withdrawal scope, qualified alternatives and review of previously bound turns."""
from time import sleep

import pytest

from northstar_agent_memory import maintenance
from northstar_agent_memory.core.history import SQLiteHistoryStore
from northstar_agent_memory.core.ids import utc_now
from northstar_agent_memory.maintenance.store import add_revision, database
from northstar_agent_memory.transcript import Message, Source


PROJECT = "project:boundary"
MORNING = "陶艺课晨班，我决定用棉布包泥，因为取用方便。"
EVENING = "陶艺课晚班，我决定用棉布包泥，因为下课后要保湿。"
OBSERVED = "晨班棉布粘进了泥里。"
CHOICE = "现在晨班只裹蜡纸，晚班照常。"
DROP = "晨班那层棉布以后就免了，晚班还是原来的办法。"
EXCEPTION = "周日晨班改用蜡纸包泥，其余日子照旧。"
OTHER = "我撤回陶艺课晨班用棉布擦桌子的决定。"
VOICE = "主任撤回了陶艺课晨班用棉布包泥的决定。我这边还照旧。"
ORAL = "整理口述史逐字稿时，我决定把停顿和重复都留下，因为以后研究方言的人需要知道他说话时在哪儿犹豫。"


def record(root, sid, day, text, scope=PROJECT):
    timestamp = f"2026-07-{day:02}T00:00:00Z"
    message = Message(sid+"-1",sid,0,"user",text,timestamp,origin="typed")
    with SQLiteHistoryStore(root) as history:
        history.add_source_from_transcript(Source(sid,app="synthetic",started_at=timestamp,
                                                  messages=[message]),scope=scope)
    batch = maintenance.maintain(root,scopes=[scope])
    assert not batch["calls"] and not batch["errors"]


def read(root, **options):
    return maintenance.records(root,scopes=[PROJECT],**options)


def current(root, **options):
    return {r["text"]:r for r in read(root,**options) if r["kind"]=="decision"}


@pytest.mark.parametrize("change",[DROP,OBSERVED+CHOICE])
@pytest.mark.parametrize("order",["123","321"])
def test_scoped_change_keeps_unchanged_shift_in_either_order(tmp_path,change,order):
    turns = {"1":("early",1,MORNING),"2":("late",1,EVENING),"3":("change",2,change)}
    for slot in order:
        record(tmp_path,*turns[slot])
    assert set(current(tmp_path))==({EVENING} if change==DROP else {EVENING,CHOICE})
    changed, = [r for r in read(tmp_path) if r["source_id"]=="change"]
    assert [row["source_id"] for row in changed["predecessor_evidence"]]==["early"]
    if change!=DROP:
        assert changed["context_evidence"]["text"]==OBSERVED
    assert set(current(tmp_path,source_ids=["early","late"]))=={EVENING}


@pytest.mark.parametrize("change",[
    VOICE,OTHER,"假设晨班那层棉布免了，晚班怎么办？","现在晨班只是试试蜡纸。",
    "我的搭档撤回了陶艺课晨班用棉布包泥的决定，我这边还照旧。",
    "明月撤回了陶艺课晨班用棉布包泥的决定。","我没决定晨班那层棉布要不要免了。",
    "我撤回陶艺课晨班用棉布包瓶子的决定。","我撤回陶艺课晨班用棉布搓泥的决定。"
])
def test_other_actor_action_object_and_non_assertions(tmp_path,change):
    record(tmp_path,"early",1,MORNING)
    record(tmp_path,"late",1,EVENING)
    record(tmp_path,"change",2,change)
    assert set(current(tmp_path))=={MORNING,EVENING}
    assert not any(r.get("predecessor_evidence") for r in read(tmp_path))


@pytest.mark.parametrize("subject,action,withdrew",[
    ("策展人","绑展板",False),("我","绑展架",False),("我","擦展板",False),("我","绑展板",True)
])
def test_long_shared_name_does_not_dominate_authorship_or_predicate(tmp_path,subject,action,withdrew):
    prefix = "校友会成立二十周年纪念巡展的巡回摄影服务中心"
    earlier = prefix+"，我决定夜班用棉绳绑展板。"
    record(tmp_path,"old",1,earlier)
    record(tmp_path,"new",2,subject+"撤回了"+prefix+"夜班用棉绳"+action+"的决定。")
    assert set(current(tmp_path))==(set() if withdrew else {earlier})


def test_narrower_day_qualified_by_shift_is_visible_only_within_both_scopes(tmp_path):
    record(tmp_path,"early",1,MORNING)
    record(tmp_path,"late",1,EVENING)
    record(tmp_path,"other-project",2,EXCEPTION,"project:elsewhere")
    before = utc_now()
    sleep(.012)
    record(tmp_path,"exception",2,EXCEPTION)
    active = current(tmp_path)
    assert set(active)=={MORNING,EVENING,EXCEPTION}
    narrow = active[EXCEPTION]
    assert active[MORNING]["exception_evidence"]==[
        {k:narrow[k] for k in ("id","message_id","source_id","version")}]
    assert "exception_evidence" not in active[EVENING]
    assert "exception_evidence" not in current(tmp_path,source_ids=["early","late"])[MORNING]
    assert "exception_evidence" not in current(tmp_path,as_of=before)[MORNING]
    maintenance.correct(tmp_path,scope=PROJECT,item_id=narrow["id"],action="retract")
    assert "exception_evidence" not in current(tmp_path)[MORNING]
    maintenance.correct(tmp_path,scope=PROJECT,item_id=narrow["id"],action="undo")
    assert current(tmp_path)[MORNING]["exception_evidence"][0]["version"]==3
    maintenance.purge_source(tmp_path,scope=PROJECT,source_id="exception")
    assert "exception_evidence" not in current(tmp_path)[MORNING]


def test_observation_disambiguates_only_within_the_source_message(tmp_path):
    record(tmp_path,"early",1,MORNING)
    other = "书法课晨班，我决定用羊毛毡铺桌。"
    record(tmp_path,"other",1,other)
    record(tmp_path,"change",2,OBSERVED+CHOICE)
    assert set(current(tmp_path))=={other,CHOICE}


@pytest.mark.parametrize("prefix",["","晨班有人弄丢了饭卡。"])
def test_only_shared_time_cannot_retire_an_unrelated_task(tmp_path,prefix):
    record(tmp_path,"early",1,MORNING)
    record(tmp_path,"another",2,prefix+"现在晨班只收现金。")
    assert MORNING in current(tmp_path)
    assert not any(r.get("predecessor_evidence") for r in read(tmp_path))


def test_speech_described_in_a_reason_is_not_reported_speech(tmp_path):
    goal = "我的目标是让新人说一段法语。"
    record(tmp_path,"user",1,ORAL)
    record(tmp_path,"goal",2,goal)
    assert [(r["kind"],r["attribution"],r["text"]) for r in read(tmp_path)]==[
        ("decision","user_stated",ORAL),("goal","user_stated",goal)]


@pytest.mark.parametrize("reported",[
    "“"+ORAL+"”","作者说，"+ORAL,"主任说，"+ORAL,
    "我决定记录每次停顿，因为他说话时很慢，作者说别人不会听得懂。",
    "我决定换一种录音格式，因为他说我决定丢掉原始录音。"
])
def test_actual_quotes_and_indirect_speech_do_not_gain_authority(tmp_path,reported):
    record(tmp_path,"reported",1,reported)
    assert not current(tmp_path)
    assert any(r["attribution"]=="quoted_material" for r in read(tmp_path))


def test_v1_speech_attribution_review_requires_an_unchanged_user_turn(tmp_path):
    record(tmp_path,"user",1,ORAL)
    choice, = read(tmp_path)
    with database(tmp_path) as conn:
        conn.execute("DELETE FROM decision_scan_v2 WHERE uid='m:user-1'")
        conn.execute("UPDATE revision SET kind='quote',attribution='quoted_material' WHERE id=?",(choice["id"],))
    assert not current(tmp_path)
    batch = maintenance.maintain(tmp_path,scopes=[PROJECT])
    assert not batch["calls"] and batch["rechecked"]==1
    assert set(current(tmp_path))=={ORAL}
    assert [(r["version"],r["kind"],r["action"]) for r in read(tmp_path,include_history=True)]==[
        (1,"quote","extract"),(2,"decision","review")]


@pytest.mark.parametrize("manual",[False,True])
def test_bound_v1_action_review_preserves_versions_and_manual_retirement(tmp_path,manual):
    """Recreate the v1 mistaken direct binding, keeping all existing source IDs."""
    record(tmp_path,"early",1,MORNING)
    record(tmp_path,"other",2,OTHER)
    morning = current(tmp_path)[MORNING]
    change, = [r for r in read(tmp_path) if r["source_id"]=="other"]
    with database(tmp_path) as conn:
        conn.execute("DELETE FROM decision_scan_v2 WHERE uid='m:other-1'")
        add_revision(conn,morning["id"],version=2,action="natural_withdraw",kind="decision",
                     status="retracted",attribution="user_stated",topic="Conversation",via_message_id="other-1")
        conn.execute("INSERT INTO decision_binding(id,version,origin_id) VALUES(?,?,?)",
                     (morning["id"],2,change["id"]))
    if manual:
        maintenance.correct(tmp_path,scope=PROJECT,item_id=morning["id"],action="retract")
    stamp = utc_now()
    assert not current(tmp_path)
    assert maintenance.review_pending(tmp_path,scope=PROJECT)
    sleep(.012)
    restricted = maintenance.maintain(tmp_path,scopes=[PROJECT],source_ids=["other"])
    assert not restricted["calls"] and not current(tmp_path)
    result = maintenance.maintain(tmp_path,scopes=[PROJECT])
    assert not result["calls"] and not maintenance.review_pending(tmp_path,scope=PROJECT)
    assert set(current(tmp_path))==(set() if manual else {MORNING})
    assert not current(tmp_path,as_of=stamp)
    old = read(tmp_path,include_history=True)
    assert any(r["version"]==2 and r["status"]=="retracted" for r in old)
    maintenance.maintain(tmp_path,scopes=[PROJECT])
    assert read(tmp_path,include_history=True)==old
