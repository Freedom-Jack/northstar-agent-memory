"""Synthetic, source-first decision lifecycle through the local maintenance journal."""
import pytest
from time import sleep

from northstar_agent_memory import maintenance as notebook
from northstar_agent_memory.core.history import SQLiteHistoryStore
from northstar_agent_memory.core.ids import utc_now
from northstar_agent_memory.maintenance.store import add_revision,database,key
from northstar_agent_memory.transcript import Message, Source


SCOPE = "project:local"
PAPER = "我决定给修伞摊的伞挂手写纸签，因为便宜，丢了也好补。"
RAIN = "昨天雨一大，三把伞上的号码都洇掉了。"
METAL = "修伞摊以后改挂刻号铝牌，手写纸签就不用了。"
WEEKDAY = "天文台开放夜，我决定平日留出两张机动票，因为志愿者常带新人来。"
WEEKEND = "天文台开放夜，我决定周末留出两张机动票，因为现场经常有人临时缺席。"
TRIAL = "实测周末连续三晚有人排队，场内却一直空着两把椅子。"
OPEN = "天文台周末那两张机动票不留了，排队的人直接进，平日照旧。"


def record(root, sid, day, *turns, scope=SCOPE, process=True):
    stamp = f"2026-02-{day:02}T06:00:00Z"
    messages = []
    for i, line in enumerate(turns):
        role, text = ("user",line) if isinstance(line,str) else line
        messages.append(Message(f"{sid}:{i}", sid, i, role, text, stamp,
                                origin="assistant_output" if role=="assistant" else "typed"))
    with SQLiteHistoryStore(root) as history:
        history.add_source_from_transcript(Source(sid,app="synthetic",started_at=stamp,messages=messages),scope=scope)
    if process:
        batch = notebook.maintain(root,scopes=[scope])
        assert not batch["errors"] and batch["pending"] == 0 and batch["calls"] == 0


def read(root, **options):
    return notebook.records(root,scopes=[SCOPE],**options)


def decisions(root, **options):
    return [r["text"] for r in read(root,**options) if r["kind"]=="decision"]


def test_replacement_with_preceding_reason_and_corrections(tmp_path):
    record(tmp_path,"start",1,PAPER)
    record(tmp_path,"switch",2,RAIN+METAL)
    current, = read(tmp_path)
    assert current["text"] == METAL
    assert current["context_evidence"]["text"] == RAIN
    assert current["predecessor_evidence"][0]["message_id"] == "start:0"
    assert not read(tmp_path,source_ids=["start"])
    restricted, = read(tmp_path,source_ids=["switch"])
    assert not restricted.get("predecessor_evidence")
    assert PAPER not in str(restricted)
    assert notebook.maintain(tmp_path,scopes=[SCOPE])["processed"] == 0
    for version,action,text,expected in [
        (1,"replace","我现在改挂铜牌。",["我现在改挂铜牌。"]),
        (2,"retract","",[]),(3,"undo","",["我现在改挂铜牌。"]),(4,"undo","",[METAL])]:
        notebook.correct(tmp_path,scope=SCOPE,item_id=current["id"],action=action,text=text,expected_version=version)
        assert decisions(tmp_path)==expected
        assert (RAIN in str([r.get("context_evidence") for r in read(tmp_path)]))==(expected==[METAL])
    notebook.purge_source(tmp_path,scope=SCOPE,source_id="switch")
    assert not read(tmp_path,include_history=True)


@pytest.mark.parametrize("order",["123","132","312","321","231"])
def test_change_is_local_to_condition_in_any_import_order(tmp_path,order):
    turns = {"1":("week",1,WEEKDAY),"2":("weekend",2,WEEKEND),"3":("change",3,TRIAL,OPEN)}
    for key in order:
        record(tmp_path,*turns[key])
    assert decisions(tmp_path)==[WEEKDAY,OPEN]
    current, = [r for r in read(tmp_path) if r["text"]==OPEN]
    assert current["context_evidence"]["message_id"]=="change:0"
    assert current["context_evidence"]["text"]==TRIAL
    assert [r["message_id"] for r in current["predecessor_evidence"]]==["weekend:0"]
    assert decisions(tmp_path,source_ids=["week","weekend"])==[WEEKDAY]
    observation = next(r for r in read(tmp_path) if r["text"]==TRIAL)
    notebook.correct(tmp_path,scope=SCOPE,item_id=observation["id"],action="replace",text="待复查。")
    assert TRIAL not in str([r for r in read(tmp_path) if r["text"]==OPEN])


@pytest.mark.parametrize("other",[
    "如果我改挂塑料板，手写纸签就不用了。", "朋友替我决定修伞摊改用铁牌。",
    "小林代我宣布：修伞摊以后改挂刻号铝牌，手写纸签就不用了。",
    "别把修伞摊改挂刻号铝牌。","我没说修伞摊改挂铁牌。","修伞摊的夜间送货决定我撤销了。",
    "修伞摊的定价改为按工时计。", "我还没决定修伞摊是否改挂新牌。",
    "修伞摊的手写纸签暂时不用了，明天恢复。", "我朋友说我决定改挂铁牌。",
    "请翻译这句话：修伞摊以后改挂铝牌，手写纸签就不用了。"
])
def test_negative_cases_keep_earlier_choice(tmp_path,other):
    record(tmp_path,"base",1,PAPER)
    record(tmp_path,"case",3,other)
    assert PAPER in decisions(tmp_path)
    if "定价" not in other:
        assert decisions(tmp_path)==[PAPER]


@pytest.mark.parametrize("withdraw",[
    "I take back my decision to glaze the bowl.",
    "I've withdrawn my decision to glaze the bowl.",
    "I am no longer going to glaze the bowl.",
    "I revoke my earlier choice to glaze the bowl."
])
def test_withdrawal_is_not_new_policy_and_undo_is_durable(tmp_path,withdraw):
    first = "I decided to glaze the bowl because the finish looked dull."
    other = "I decided to photograph the bowl before shipping."
    record(tmp_path,"one",1,first,other)
    record(tmp_path,"cancel",3,withdraw)
    assert decisions(tmp_path)==[other]
    target, = [r for r in read(tmp_path,include_history=True) if r["status"]=="retracted"]
    assert target["change_evidence"]["message_id"]=="cancel:0"
    notebook.correct(tmp_path,scope=SCOPE,item_id=target["id"],action="undo",expected_version=target["version"])
    assert not any(r["kind"]=="decision_change" for r in read(tmp_path))
    record(tmp_path,"else",2,"I decided to bind the atlas.")
    assert decisions(tmp_path)==[first,other,"I decided to bind the atlas."]


@pytest.mark.parametrize("line",[
    "My supervisor announced on my behalf that I withdraw my decision to glaze the bowl.",
    "My coworker withdrew my decision to glaze the bowl.",
    "If I stopped glazing the bowl, what would happen?",
    "I did not withdraw my decision to glaze the bowl.",
    "I withdraw my decision to polish the bowl.",
    "I take back my decision to glaze the vase.",
])
def test_english_reported_and_neighbouring_actions(tmp_path,line):
    first = "I decided to glaze the bowl."
    record(tmp_path,"one",1,first)
    record(tmp_path,"case",3,line)
    assert decisions(tmp_path)==[first]


def test_backfilled_older_event_never_cancels_future_decision(tmp_path):
    record(tmp_path,"latest",6,PAPER)
    record(tmp_path,"earlier",1,"我撤回修伞摊挂手写纸签的决定。")
    assert decisions(tmp_path)==[PAPER]
    record(tmp_path,"parallel",4,RAIN+METAL,scope="project:elsewhere")
    assert decisions(tmp_path)==[PAPER]


def test_tied_time_across_sources_and_unresolved_reference(tmp_path):
    record(tmp_path,"first",1,"我决定给画室装一扇天窗。")
    record(tmp_path,"second",1,"我决定给画室保留一块黑板。")
    record(tmp_path,"undo",1,"我撤销那个决定。")
    assert not decisions(tmp_path)
    assert any(r["kind"]=="needs_confirmation" for r in read(tmp_path))


def test_unadopted_suggestion_never_becomes_a_user_decision(tmp_path):
    record(tmp_path,"suggestion",1,("assistant","我建议修伞摊用纸签。"),"我再想一下。")
    record(tmp_path,"change",3,"我撤回那个决定。")
    assert not decisions(tmp_path)
    assert not any(r["attribution"]=="adopted_assistant" for r in read(tmp_path))


@pytest.mark.parametrize("order",["12","21"])
def test_adopted_then_withdrawn_in_either_import_order(tmp_path,order):
    turns = {"1":("old",1,("assistant","书签用蜡线缝边。"),"我采纳你的建议。"),
             "2":("new",4,"我撤回采纳蜡线缝边的决定。")}
    for key in order:
        record(tmp_path,*turns[key])
    assert not any(r["attribution"]=="adopted_assistant" for r in read(tmp_path))
    assert any(r["attribution"]=="adopted_assistant" and r["status"]=="retracted"
               for r in read(tmp_path,include_history=True))


def test_previous_empty_unit_upgraded_only_if_allowed(tmp_path):
    record(tmp_path,"start",1,PAPER)
    record(tmp_path,"switch",2,RAIN+METAL,process=False)
    with database(tmp_path) as conn:
        conn.execute("INSERT INTO unit(uid,scope,source_id,message_id,state) VALUES(?,?,?,?,?)",
                     ("m:switch:0",SCOPE,"switch","switch:0","done"))
    before=utc_now()
    notebook.maintain(tmp_path,scopes=[SCOPE],source_ids=["start"])
    assert decisions(tmp_path)==[PAPER]
    notebook.maintain(tmp_path,scopes=[SCOPE])
    assert decisions(tmp_path)==[METAL]
    assert decisions(tmp_path,as_of=before)==[PAPER]
    assert notebook.maintain(tmp_path,scopes=[SCOPE])["processed"]==0


def test_each_span_receives_its_own_binding_and_superseded_undo_is_guarded(tmp_path):
    record(tmp_path,"old",1,"我决定琴房地垫用毛毡。","我决定花房地垫用亚麻。")
    record(tmp_path,"updates",2,"琴房地垫改用软木。花房地垫改用棉布。")
    new = read(tmp_path)
    assert len(new)==2
    assert [[p["message_id"] for p in n["predecessor_evidence"]] for n in new]==[["old:0"],["old:1"]]
    earlier = next(r for r in read(tmp_path,include_history=True) if r["status"]=="superseded")
    with pytest.raises(ValueError,match="替换"):
        notebook.correct(tmp_path,scope=SCOPE,item_id=earlier["id"],action="undo",expected_version=earlier["version"])
    assert read(tmp_path)==new


@pytest.mark.parametrize("order",["12","21"])
def test_later_named_choice_wins_even_if_reason_mentions_constraint(tmp_path,order):
    turns = {"1":("a",1,"帆布包里衬改用皮革，因为棉布不耐磨。"),
             "2":("b",2,"帆布包里衬我决定用亚麻，因为新样品不能用皮革。")}
    for key in order:
        record(tmp_path,*turns[key])
    assert decisions(tmp_path)==[turns["2"][2]]


def test_ambiguous_change_does_not_leak_into_adjacent_span(tmp_path):
    record(tmp_path,"one",1,"我决定上午果酱瓶贴纸质标签。","我决定下午果酱瓶贴纸质标签。","我决定货架用杉木。")
    record(tmp_path,"two",2,"果酱瓶纸质标签我撤销了。货架改用桦木。")
    assert decisions(tmp_path)==["货架改用桦木。"]
    change, = [r for r in read(tmp_path) if r["kind"]=="needs_confirmation"]
    assert {p["message_id"] for p in change["predecessor_evidence"]}=={"one:0","one:1"}


def test_no_change_context_from_an_unrelated_prior_turn(tmp_path):
    record(tmp_path,"one",1,PAPER)
    record(tmp_path,"next",2,"实测花台超过了预算。",METAL)
    current, = [r for r in read(tmp_path) if r["kind"]=="decision"]
    assert "context_evidence" not in current


@pytest.mark.parametrize("mode",["worker","paused","manually-edited"])
def test_separately_processed_sources_become_jointly_authorized(tmp_path,mode):
    from northstar_agent_memory import policy
    root = tmp_path/"data"
    project = policy.register(root,tmp_path)
    def visible():
        return [r for r in notebook.records(root,scopes=[project],source_ids=policy.allowed_sources(root,project))
                if r["kind"]=="decision"]
    for sid,day,text in (("one",1,PAPER),("two",2,RAIN+METAL)):
        policy.select_sources(root,project,[sid])
        record(root,sid,day,text,scope=project,process=False)
        result = notebook.maintain(root,scopes=[project],check_profile=True,source_ids=[sid])
        assert result["processed"]==1 and not result["calls"]
    assert [r["text"] for r in visible()]==[METAL]
    assert "predecessor_evidence" not in visible()[0]
    if mode=="paused":
        policy.set_control(root,project,"update",False)
    if mode=="manually-edited":
        notebook.correct(root,scope=project,item_id=visible()[0]["id"],expected_version=1,
                         action="replace",text="摊位午后开门。")
    policy.select_sources(root,project,None)
    if mode=="paused":
        assert notebook.reconcile_selection(root,scope=project)==0
        assert [r["text"] for r in visible()]==[PAPER,METAL]
        policy.set_control(root,project,"update",True)
        notebook.reconcile_selection(root,scope=project)
        assert [r["text"] for r in visible()]==[METAL]
    batch = notebook.maintain(root,scopes=[project],check_profile=True)
    assert batch["processed"]==batch["calls"]==0
    if mode=="manually-edited":
        assert [r["text"] for r in visible()]==[PAPER,"摊位午后开门。"]
        return
    assert [r["text"] for r in visible()]==[METAL]
    assert visible()[0]["predecessor_evidence"][0]["source_id"]=="one"
    assert not notebook.records(root,scopes=[project],source_ids=["one"])
    unchanged = notebook.records(root,scopes=[project],include_history=True)
    notebook.maintain(root,scopes=[project],check_profile=True)
    assert unchanged==notebook.records(root,scopes=[project],include_history=True)


def seed_v4_misclassification(root, first, text, kind, *, superseded=False):
    """Synthetic v4 journal shape, not a substitute for separate 3B binary upgrade checks."""
    record(root,"start",1,first)
    prior, = read(root)
    record(root,"other",2,text,process=False)
    uid = "m:other:0"
    pid = key(SCOPE,uid,"0",str(len(text)))
    with database(root) as conn:
        conn.execute("INSERT INTO unit(uid,scope,source_id,message_id,state) VALUES(?,?,?,?,?)",
                     (uid,SCOPE,"other","other:0","done"))
        conn.execute("INSERT INTO passage VALUES(?,?,?,?,?,?,?)",
                     (pid,uid,0,len(text),"user","2026-02-02T06:00:00Z",utc_now()))
        add_revision(conn,pid,action="extract",kind=kind,topic="Conversation",attribution="user_stated")
        if superseded:
            add_revision(conn,prior["id"],version=2,action="supersede",kind="decision",topic="Conversation",
                         attribution="user_stated",status="superseded",via_message_id="other:0")
    return pid


@pytest.mark.parametrize("first,text,kind,expected,superseded",[
    ("我决定仓库门牌用蓝色，因为醒目。","值班员说我决定仓库门牌改用红色。","decision",
     "我决定仓库门牌用蓝色，因为醒目。",True),
    ("I decided to number the compost bins.","The gardener says I switched to colours for the compost bins.",
     "decision","I decided to number the compost bins.",False),
    ("陶片编号改用釉下印章，因为铅笔经不起水洗。","陶片编号我决定用铅笔写，因为样品不能烧制。",
     "constraint","陶片编号我决定用铅笔写，因为样品不能烧制。",False),
    (PAPER,"实测三把伞的号码都洇掉了。"+METAL,"result",METAL,False),
])
def test_review_previously_misclassified_v4_turn(tmp_path,first,text,kind,expected,superseded):
    seed_v4_misclassification(tmp_path,first,text,kind,superseded=superseded)
    before = utc_now()
    prior = decisions(tmp_path,as_of=before)
    assert prior!=[expected] and notebook.review_pending(tmp_path,scope=SCOPE)
    assert not notebook.review_pending(tmp_path,scope=SCOPE,source_ids=["start"])
    sleep(.012)
    batch = notebook.maintain(tmp_path,scopes=[SCOPE])
    assert batch["rechecked"]==1 and not batch["calls"]
    assert not notebook.review_pending(tmp_path,scope=SCOPE)
    assert decisions(tmp_path)==[expected]
    assert decisions(tmp_path,as_of=before)==prior
    if kind=="result":
        choice, = [r for r in read(tmp_path) if r["kind"]=="decision"]
        assert choice["context_evidence"]["text"]=="实测三把伞的号码都洇掉了。"
    history = read(tmp_path,include_history=True)
    assert any(r["action"]=="review" for r in history)
    notebook.maintain(tmp_path,scopes=[SCOPE])
    assert read(tmp_path,include_history=True)==history


def test_review_does_not_overwrite_a_manually_corrected_legacy_turn(tmp_path):
    pid = seed_v4_misclassification(tmp_path,PAPER,"实测三把伞的号码都洇掉了。"+METAL,"result")
    notebook.correct(tmp_path,scope=SCOPE,item_id=pid,action="replace",text="原始记录有误，未做观察。")
    history = read(tmp_path,include_history=True)
    notebook.maintain(tmp_path,scopes=[SCOPE])
    assert read(tmp_path,include_history=True)==history
    assert not notebook.review_pending(tmp_path,scope=SCOPE)


@pytest.mark.parametrize("size",[1,101])
def test_opening_project_filter_reviews_only_one_local_batch(tmp_path,size):
    from northstar_agent_memory import policy
    root = tmp_path/"data"
    project = policy.register(root,tmp_path)
    record(root,"first",1,PAPER,scope=project)
    record(root,"later",2,RAIN+METAL,*(["其他内容。"]*(size-1)),scope=project,process=False)
    with database(root) as conn:
        conn.executemany("INSERT INTO unit(uid,scope,source_id,message_id,state) VALUES(?,?,?,?,?)",
                         [(f"m:later:{i}",project,"later",f"later:{i}","done") for i in range(size)])
    policy.select_sources(root,project,["first"])
    assert notebook.review_pending(root,scope=project)
    policy.set_control(root,project,"update",False)
    policy.select_sources(root,project,None)
    assert notebook.review_pending(root,scope=project)
    policy.select_sources(root,project,["first"])
    policy.set_control(root,project,"update",True)
    assert notebook.review_pending(root,scope=project)
    policy.select_sources(root,project,None)
    assert notebook.review_pending(root,scope=project)==(size>100)
    with database(root) as conn:
        assert conn.execute("SELECT count(*) FROM decision_scan_v1 WHERE uid LIKE 'm:later:%'").fetchone()[0]==min(size,100)
    batch = notebook.maintain(root,scopes=[project],check_profile=True)
    assert batch["calls"]==0 and batch.get("rechecked",0)==max(0,size-100)
    assert not notebook.review_pending(root,scope=project)
    current, = notebook.records(root,scopes=[project])
    assert current["text"]==METAL
