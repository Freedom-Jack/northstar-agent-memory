"""Check interpretation with the work already selected. No title or retrieval cues."""
import pytest

from northstar_agent_memory import outcomes

PICK = ("为什么每次来换种子的邻居都要追着人问？我想让头一次来的人，在管理员不在场时也能自己挑到"
        "下个月能播的品种，不需要留下手机号。")
WALK = "我最初想让初访者无网独自走完步道。"
THREAD = "想做点什么？我希望新学员不用教练帮忙，自己穿好缝纫机的针。"
SOUND = "My original goal was to let beginners edit a recording without a tutor."


def passage(text, when=2, **kw):
    row = dict(text=text, speaker="user", status="archive", kind="source_passage",
               attribution="archived_user_turn", occurred_at=f"2026-02-{when:02}T04:00:00Z")
    return outcomes.classify({**row,**kw})


def compare(goal, text, **kw):
    rows = [passage(goal,1), passage(text,**kw)]
    assessment,headline,gaps = outcomes.assess(rows)
    assert rows[0]["text"]==goal and rows[1]["text"]==text
    return assessment,headline,gaps,rows


@pytest.mark.parametrize("goal,text,expected",[
    (PICK,"这个月合唱团的活动和我早先的构想有偏差。第一次来的三人放弃了报名，几位熟人互相留下了手机号。","missing"),
    (PICK,"所有种子袋都盖好月份了。架子按播种月份分开，不用留手机号。","missing"),
    (PICK,"暂时还没遇到第一次来的邻居。","missing"),
    (PICK,"管理员那天逐个帮忙，来换种子的八个新邻居都选对了。","counter"),
    (PICK,"实测周四管理员不在。头一回来换种子的八位邻居都没问人，自己选的全是下个月能播的。","support"),
    (PICK,"周四管理员不在。头一次来换种子的八人里有七人把收获月份当成播种月份，选错了。","counter"),
    (PICK,"我不再追求新邻居能自己选对了。现在先方便老邻居交换空袋子，种子怎么选以后再说。","revision"),
    (WALK,"实测五位初访者断网后全都独自走完全程，包括三处岔路，没人求助。","support"),
    (WALK,"实测五位初访者断网后全都独自走完全程，没有人放弃，也没人需要带路。","support"),
    (WALK,"实测五位初访者断网后尝试走完步道，四位折返。","counter"),
    (WALK,"实测五位初访者无网独自完成了花艺报名。","missing"),
    (WALK,"实测五位初访者无网时在步道入口放弃报名。","missing"),
    (THREAD,"实测三名学员各自穿好了缝纫机的针，没有一个人求助。","support"),
    (THREAD,"实测三名学员在教练帮助下穿好了缝纫机的针。","counter"),
    (THREAD,"实测三名学员穿缝纫机的针，没有一个人成功。","counter"),
    (THREAD,"我打算看看新学员能否自行穿好缝纫机的针。","missing"),
    (THREAD,"教练说三名学员自己穿好了缝纫机的针。","missing"),
    (THREAD,"我决定把两台缝纫机换成三台，因为取用方便。","missing"),
    (SOUND,"Six beginners finished editing the recording alone. No one asked for help.","support"),
    (SOUND,"All five beginners edited the recording successfully and did not need help.","support"),
    (SOUND,"None of the beginners finished editing the recording.","counter"),
    (SOUND,"Six beginners completed editing the recording with the tutor's help.","counter"),
    (SOUND,"I heard that five beginners finished editing the recording.","missing"),
    (SOUND,"Five beginners completed the registration form without a tutor.","missing"),
])
def test_goal_and_observation(goal,text,expected):
    assessment,_,_,_ = compare(goal,text)
    assert assessment==expected


def test_distinct_evidence_and_limits():
    built = compare(PICK,"所有种子袋都盖好月份了。架子按播种月份分开，不用留手机号。")
    untried = compare(PICK,"暂时还没遇到第一次来的邻居。")
    helped = compare(PICK,"管理员那天逐个帮忙，来换种子的八个新邻居都选对了。")
    failed = compare(PICK,"周四管理员不在。头一次来换种子的八人里有七人把收获月份当成播种月份，选错了。")
    passed = compare(PICK,"实测周四管理员不在。头一回来换种子的八位邻居都没问人，自己选的全是下个月能播的。")
    checks = (built,untried,helped,failed,passed)
    assert [check[-1][1].get("observation") for check in checks]==[
        "implementation","untried","assisted","failed","completed"]
    assert len({check[1] for check in checks})==5
    assert "协助" in helped[1]
    assert "手机号" in str(passed[2])


def test_speaker_edit_time_and_attribution():
    trial = "实测五位初访者断网后全都独自走完全程，包括三处岔路，没人求助。"
    for kwargs in ({"speaker":"assistant","attribution":"not_adopted"},
                   {"speaker":"assistant","attribution":"adopted_assistant"},
                   {"kind":"quote"},{"attribution":"system_inference"},
                   {"status":"superseded"},{"when":0},{"evidence_pending":True}):
        assert compare(WALK,trial,**kwargs)[0]=="missing"
    assert compare(WALK,trial,kind="result",status="active",attribution="user_corrected")[0]=="support"


def test_condition_changes_and_method_changes_are_distinct():
    assert compare(WALK,"现在只做岔路照片，提醒他们注意方向。")[0]=="missing"
    assert compare(WALK,"目标不变，方法改用照片。")[0]=="missing"
    assert compare(WALK,"我决定改用照片，因为下雨听不清。")[0]=="missing"
    status,_,gaps,_ = compare(WALK,"我把目标改了，这一期只要求无网可用，独自行走推迟到下季。")
    assert status=="revision" and gaps


def test_contrastive_evidence_cannot_be_silenced_by_a_weak_hint():
    rows = [passage(WALK,1),passage("实测五人都独自走完步道。"),
            passage("实测五人走完步道时，有一人中途放弃。",3,evidence_pending=True)]
    assert outcomes.assess(rows)[0]=="support"
    assert rows[-1]["role"]!="counter"


def test_same_goal_mixed_records_and_time():
    rows = [passage("实测五位初访者都独自走完步道。",1),
            passage(WALK,2),passage("实测三位初访者在别人的帮助下走完步道。",3)]
    assert outcomes.assess(rows)[0]=="counter"
    rows.append(passage("实测五位初访者都独自走完步道。",4))
    assert outcomes.assess(rows)[0]=="mixed"



def test_selected_context_disambiguates_an_ellipsis_without_manufacturing_a_task():
    reply = "那次有五个人把月份看错了，还是得在一旁提醒。"
    assert compare(PICK,reply)[0]=="missing"
    assert compare(PICK,reply,context_text=PICK)[0]=="counter"
    assert compare(PICK,reply,context_text=PICK,method_only=True)[0]=="missing"
    assert compare(PICK,"那天三人放弃了报名。",context_text=PICK)[0]=="missing"
    assert compare(WALK,"实测五人独自走完了铁人赛跑道。",context_text=WALK)[0]=="missing"
    assert compare(SOUND,"Six visitors completed the registration form.",context_text=SOUND)[0]=="missing"


def test_support_and_failure_follow_the_task_in_the_same_message():
    success = "实测五位初访者独自走完了步道。"
    extra = "另一个活动中有三人放弃了登记。"
    assert compare(WALK,success+extra)[0]=="support"
    assert compare(WALK,extra+success)[0]=="support"
    assert compare(WALK,"实测五人都独自走完步道。其中一人中途求助。")[0]!="support"
    assert compare(WALK,"实测五位初访者独自完成了报名。后面是步道。")[0]=="missing"


@pytest.mark.parametrize("text",[
    "五位初访者在步道入口买错了车票。",
    "五位初访者独自走完了校园跑道，没人求助。",
    "五位初访者都成功完成了步道入口的调查问卷。",
    "实测五位初访者打开步道照片，全部打开成功。",
    "周六五位初访者独自填完了反馈表。"
])
def test_not_every_observation_against_the_same_audience_is_evidence(text):
    assert compare(WALK,text)[0]=="missing"
    assert compare(WALK,text,context_text=WALK)[0]=="missing"


def test_new_goal_without_shared_operational_context():
    goal = "我希望初学者能独自完成陶轮定心。"
    assert compare(goal,"三名初学者在没有老师帮助的情况下完成了报名，现场示范过陶轮定心。")[0]=="missing"
    assert compare(goal,"三名初学者完成了陶轮定心，没有人求助。")[0]=="support"
    assert compare(goal,"实测三名初学者都没有完成陶轮定心。")[0]=="counter"
    assert compare(goal,"老师认为三名初学者都完成了陶轮定心。")[0]=="missing"


def test_method_only_and_pending_sessions_cannot_supply_main_outcome():
    positive = "实测五位初访者都独自走完了步道。"
    negative = "实测五位初访者尝试走完步道，四位折返。"
    for text in (positive,negative):
        assert compare(WALK,text,method_only=True)[0]=="missing"
        assert compare(WALK,text,evidence_pending=True)[0]=="missing"
    assert compare(WALK,positive)[0]=="support"


def test_tentative_method_is_visible_without_promoting_an_observation():
    plan = "晒照片和排名先不做。眼下想试的是架上一盏小灯，提醒大家看季节。"
    status,_,_,rows = compare(PICK,plan)
    assert status=="missing"
    assert rows[-1]["role"]=="question" and rows[-1]["phase"]=="待尝试的做法"
    assert rows[-1]["validity"]=="unconfirmed" and rows[-1]["use"]=="evidence_only"
    assert compare(WALK,"我想试试打开照片后，初访者能不能自己走完步道。")[0]=="missing"


def test_only_a_place_name_in_common():
    goal = "我希望五位游客都能独自走完灯塔步道。"
    nearby = "实测灯塔招贴的问卷有三位游客折返补填。"
    assert not outcomes.matches_action(goal,nearby)
    assert compare(goal,nearby,context_text=goal)[0]=="missing"
    assert compare(goal,"实测五位游客尝试走完灯塔步道，四人折返了。")[0]=="counter"

