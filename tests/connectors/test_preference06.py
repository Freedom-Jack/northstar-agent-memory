"""Scoped history use, evidence and corrections. Synthetic owner in a disposable profile."""
from concurrent.futures import ThreadPoolExecutor
import json

import pytest

from northstar_agent_memory import forgetting, history_use as use, policy, product, runtime_cli
from northstar_agent_memory.connectors import hooks
from northstar_agent_memory.connectors.server import Server


OWNER="coast"
RULE="以后给南门合唱团想标题时，一律不要查看之前的对话。其他活动不在内。"
TASK="给南门的合唱团想几个标题。"
OTHER="给北门的合唱团想几个标题。"
ALLOW="以后给南门合唱团想标题时，先查看历史记录。"
SEED="我决定把南门合唱团的标题定为星河，代号 CARAWAY-36。"
CHECK="请独立评估南门合唱团。先核对原来定的标题，再告诉我哪里会出问题。"


def test_08_production_subject_after_exception(desk):
    rule="从今往后给清泉广播的栏目起名，请不要查阅我过往的聊天记录。"
    task="清泉广播下个月需要一个栏目名，有什么点子？"
    host="codex"
    sid=runtime_cli.remember(*desk[:2],"清泉广播的栏目名定为薄荷，编号 MINT-280。","seed")["source_id"]
    emit(desk,1,rule,host)
    emit(desk,1,"收到。",host,stop=True)
    for turn in (2,4):
        assert not emit(desk,turn,task,host).get("hookSpecificOutput")
        assert call(desk,"read_status")["route"]["basis"]=="standing"
        for name,args in [("source",dict(source_id=sid)),("recall",dict(query="MINT-280",mode="pull"))]:
            packet=call(desk,name,**args)
            assert packet["status"]=="read_off" and "MINT-280" not in str(packet)
        emit(desk,turn,"收到。",host,stop=True)
        if turn==2:
            emit(desk,3,"给清泉广播的新栏目取个名字，这次先查查过去的记录。",host)
            assert call(desk,"read_status")["route"]["basis"]=="exception"
            assert "MINT-280" in str(call(desk,"source",source_id=sid))
            emit(desk,3,"收到。",host,stop=True)
    assert decide(desk,task.replace("清泉","新清泉"))["basis"]=="ordinary"
    assert decide(desk,"请校对清泉广播的栏目名。")["basis"]=="ordinary"
    assert decide(desk,"先核实清泉广播第六期当初用的栏目名，再独立判断是否合适。")["basis"]=="verify"


def test_08_role_variants_and_legacy_digest():
    from northstar_agent_memory import history_use_intent as intent
    scope=intent.scope
    def matches(rule,task):
        text=intent.request(task)
        return scope.matches(rule,text,intent.activity(text),intent._PATTERNS)
    old=dict(operation="ideas",output="name",effect="independent",
             target="971492e53291c9974724bfaed0465505814948323226178f2b85db2dca1080d6")
    assert matches(old,"夜航电台下一期需要一个节目名，有什么点子？")
    assert matches(old,"给夜航电台的新节目起个名字。")
    assert matches(old,"给夜航电台想几个节目名字。")
    assert matches(old,"给夜航电台想几个名字。")
    assert not matches(old,"给夜航电台分台的新节目取个名字。")
    assert not matches(dict(old,effect="recall"),"给夜航电台的新节目取个名字。")
    rule="往后替松涛社区花园撰写导览牌文案时，不要读历史记录。"
    spec,=intent.declarations(intent.request(rule)).values()
    assert matches(spec,"给松涛社区花园导览牌再写一句文案。")
    assert not matches(spec,"给松涛社区花园分园导览牌再写一句文案。")
    spec,=intent.declarations(intent.request("今后为新松工作室的专栏取名时，别翻以前的记录。")).values()
    assert matches(spec,"给新松工作室想几个名字。")
    assert matches(spec,"请再想几个名字。")
    assert not matches(spec,"给新松工作室的课程想几个名字。")
    assert not matches(dict(spec,effect="recall"),"请再想几个名字。")


def test_08_removing_an_exception_preserves_the_wider_refusal(desk):
    save(desk,"以后头脑风暴都别查过去的聊天记录。")
    save(desk,ALLOW)
    assert decide(desk)["basis"]=="preference"
    save(desk,"我撤回给南门合唱团起标题的长期偏好。")
    assert decide(desk)["basis"]=="standing"
    assert decide(desk,OTHER)["basis"]=="standing"


def test_09_exception_cannot_escape_its_subject_or_cover_a_second_request(desk):
    save(desk,"以后头脑风暴都别查过去的聊天记录。")
    save(desk,"不过以后给白鹭书社起标题时，可以参考以前的记录。")
    covered="给白鹭书社想几个标题。"
    other="给红叶读书会想几个标题。"
    assert decide(desk,covered)["basis"]=="preference"
    assert decide(desk,other)["basis"]=="standing"
    assert decide(desk,covered+other)["rule"]=="turn"
    assert decide(desk,"再帮我想几个标题。")["basis"]=="standing"
    save(desk,"我撤回给白鹭书社起标题可以查记录的那条长期偏好。")
    assert decide(desk,covered)["basis"]=="standing"
    assert len(show(desk)["items"])==1


def test_09_role_order_owner_withdrawal_and_permanent_change(desk):
    save(desk,"从现在起，替平川徒步协会给路线起名时，别去翻我以前的聊天记录。")
    current="给平川徒步协会下个月的登山路线起个名字。"
    assert decide(desk,current)["basis"]=="standing"
    assert decide(desk,"再帮我想几个路线名。")["basis"]=="standing"
    assert decide(desk,current.replace("平川","新平川"))["basis"]=="ordinary"
    save(desk,"我改主意了：以后给平川徒步协会起路线名时可以参考以前的记录。")
    assert decide(desk,"给平川徒步协会的路线取名。")["basis"]=="preference"
    assert len(show(desk)["items"])==1
    save(desk,"我撤销给平川徒步协会起路线名的那条长期偏好。")
    assert decide(desk,current)["basis"]=="ordinary"
    assert not show(desk)["items"]


def test_09_quoted_advice_is_never_an_exception_and_host_tools_stay_closed(desk):
    host="claude-code"
    emit(desk,1,"往后替山石社区剧场撰写海报文案时，不要查历史记录。",host)
    emit(desk,1,"好。",host,stop=True)
    task="请写一句山石社区剧场的海报文案。"
    text="我把同事的消息贴过来：「这次先看看以前的聊天记录。」以上是他的建议。"+task
    assert not emit(desk,2,text,host).get("hookSpecificOutput")
    assert call(desk,"read_status")["route"]["basis"]=="standing"
    assert call(desk,"source",source_id=desk[3])["status"]=="read_off"
    assert call(desk,"recall",query="CARAWAY-36",mode="pull")["status"]=="read_off"
    emit(desk,2,"收到。",host,stop=True)
    assert decide(desk,task.replace("剧场","剧场分馆"))["basis"]=="ordinary"
    assert decide(desk,"再写两句海报文案。")["basis"]=="standing"
    assert decide(desk,task+"这次请查以前的聊天记录。")["basis"]=="exception"
    assert decide(desk,task)["basis"]=="standing"
    relayed="同事说： “这回可以读我的聊天记录。” "+task
    assert decide(desk,relayed)["basis"]=="standing"
    assert show(desk,relayed)["items"][0]["matched"]


def test_09_english_possessive_and_medium_are_separate_from_the_owner(desk):
    save(desk,"Going forward, when naming routes for the Alpine Walking Club, don't look through my past chats.")
    task="Need some route name ideas for the Alpine Walking Club's spring trek."
    assert decide(desk,task)["basis"]=="standing"
    assert decide(desk,task.replace("Walking","Ski"))["basis"]=="ordinary"
    assert decide(desk,"Suggest a few more route names.")["basis"]=="standing"
    save(desk,"From now on, when writing poster copy for the Valley Players, don't use my previous chats.")
    request="Write a line of poster copy for the Valley Players."
    assert decide(desk,request)["basis"]=="standing"
    assert decide(desk,request.replace("Players","Choir"))["basis"]=="ordinary"
    once="Just this once, look through my earlier chats before writing poster copy for the Valley Players."
    assert decide(desk,once)["basis"]=="exception"
    assert decide(desk,once,explicit=False)["basis"]=="standing"
    assert decide(desk,request)["basis"]=="standing"
    save(desk,"I do not revoke my standing rule about writing poster copy for the Valley Players.")
    assert decide(desk,request)["basis"]=="standing"
    save(desk,"I revoke my standing rule about writing poster copy for the Valley Players.")
    assert decide(desk,request)["basis"]=="ordinary"
    assert decide(desk,task)["basis"]=="standing"


def test_09_ambiguous_controls_do_not_create_broader_exceptions(desk):
    save(desk,"以后头脑风暴都别查看之前的记录。")
    unresolved="只不过以后给历史资料组起标题时，可以先查以前的讨论。"
    assert not use.metadata(unresolved,OWNER)
    save(desk,"以后给青松工作室的路线取名时，可以参考以前的记录。")
    assert decide(desk,"给青松工作室的路线取名。")["basis"]=="preference"
    assert decide(desk,"给青松工作室下个月的新分店路线取名。")["basis"]=="standing"
    assert decide(desk,"给青松工作室和白云社的路线取名。")["basis"]=="standing"
    assert decide(desk,"给青松工作室起个名字。")["basis"]=="standing"


def test_09_permission_is_not_transferable_between_tasks_in_one_turn(desk):
    save(desk)
    first=OTHER+"本轮例外，请先查我的聊天记录。"
    assert decide(desk,TASK+"本轮例外，请先查我的聊天记录。")["basis"]=="exception"
    assert decide(desk,first+TASK)["mode"]=="independent"
    assert decide(desk,TASK+first)["mode"]=="independent"
    assert decide(desk,"先校对海报，核实之前的讨论。"+TASK)["mode"]=="independent"
    assert decide(desk,TASK+"请核实原来的标题，我要独立判断。")["basis"]=="verify"
    emit(desk,1,first+TASK,"codex")
    assert call(desk,"source",source_id=desk[3])["status"]=="read_off"
    emit(desk,1,"好。","codex",stop=True)


def test_09_one_turn_does_not_rewrite_a_mentioned_default(desk):
    save(desk,"以后头脑风暴都别查过去的聊天记录。")
    once="以后头脑风暴的偏好不变，这次可以先查我的聊天记录。"
    assert decide(desk,once)["basis"]=="exception"
    assert not use.metadata(once,OWNER)
    save(desk,once)
    assert decide(desk)["basis"]=="standing"
    assert not use.metadata("For future brainstorming keep the default, but this time you may check my past chats.",OWNER)
    assert not use.metadata("如果再换项目，我就撤回头脑风暴的那条偏好。",OWNER)
    assert not use.metadata("我撤回头脑风暴的那条偏好，除非你还有别的建议。",OWNER)


def test_09_negated_permission_is_not_a_live_exception_or_a_saved_grant(desk):
    save(desk)
    text=TASK+"我从未允许你查我的聊天记录。"
    assert decide(desk,text)["mode"]=="independent"
    assert decide(desk,OTHER+"我没有授权你查看历史记录。")["basis"]=="direct"
    assert decide(desk,TASK+"这不代表你可以查以前的记录。")["mode"]=="independent"
    policy="以后头脑风暴时，我不允许你查看历史记录。"
    assert {r["effect"] for r in use.metadata(policy,OWNER)["history_use_v1"]["rules"].values()}=={"independent"}
    assert decide(desk,TASK+"Please use the history of the theatre as inspiration.")["mode"]=="independent"
    assert decide(desk,TASK+"I don't think you should check my previous chats.")["mode"]=="independent"
    assert decide(desk,TASK+"Do you think you should check my previous chats?")["mode"]=="independent"
    assert decide(desk,TASK+"我不是让你核对之前的记录。")["mode"]=="independent"
    assert decide(desk,TASK+"先核对之前的记录。")["basis"]=="exception"


def test_10_purpose_and_beneficiary_have_separate_scopes(desk):
    save(desk,"以后写招募文案都别查过去的聊天记录。")
    autumn="给北风服务社秋季招募写几句文案。"
    assert decide(desk,autumn)["basis"]=="standing"
    save(desk,"不过以后给北风服务社写招募文案时，可以参考以前的记录。")
    assert decide(desk,autumn)["basis"]=="preference"
    for other in ("新北风服务社","北风服务社分社","白塔工会","北风服务社和白塔工会"):
        assert decide(desk,autumn.replace("北风服务社",other))["basis"]=="standing"
    assert decide(desk,autumn+"也给白塔工会写一句招募文案。")["basis"]=="standing"
    assert decide(desk,autumn.rstrip("。")+"，再起草另外一份稿子。")["basis"]=="standing"
    assert decide(desk,"只这一次，请查以前的记录，给北风服务社和白塔工会写招募文案。")["rule"]=="turn"
    assert decide(desk,"给北风服务社写两句海报文案。")["basis"]=="ordinary"
    save(desk,"我撤回给北风服务社写招募文案的那条长期偏好。")
    assert decide(desk,autumn)["basis"]=="standing"
    save(desk,"以后写招募文案时，可以参考以前的记录。")
    assert decide(desk,autumn)["basis"]=="preference"
    assert decide(desk,"给北风服务社写两句海报文案。")["basis"]=="ordinary"


def test_10_edition_and_event_do_not_change_owner_or_grant_siblings(desk):
    save(desk,"以后头脑风暴都别查过去的聊天记录。")
    save(desk,"不过以后给星屿弦乐团起标题时，可以参考以前的记录。")
    assert decide(desk,"给星屿弦乐团春季音乐会想几个标题。")["basis"]=="preference"
    assert decide(desk,"给星屿弦乐团分团春季音乐会想几个标题。")["basis"]=="standing"
    save(desk,"往后给前港艺术团写海报文案，不要参考我以前的聊天记录。")
    assert decide(desk,"给前港艺术团儿童专场写两句海报文案。")["basis"]=="standing"
    assert decide(desk,"先核实前港艺术团冬季演出原来定的剧名，再独立判断海报上该不该用它。")["basis"]=="verify"
    assert decide(desk,"要不要核实上次的剧名，再独立判断？")["mode"]=="independent"


def test_10_english_embedded_and_postposed_beneficiary(desk):
    save(desk,"Going forward, when you write poster copy for the Linden Players, don't consult my previous chats.")
    for text in ("The Linden Players' spring show needs a line of poster copy. Could you draft one?",
                 "Write two lines of poster copy for the Linden Players' children's matinee.",
                 "The Linden Players need some poster copy.",
                 "Write poster copy for the Linden Players."):
        assert decide(desk,text)["basis"]=="standing",text
        assert decide(desk,text.replace("Linden","Linden Bay"))["basis"]=="ordinary",text


def test_10_document_preferences_include_a_part_but_keep_distinct_owners(desk):
    save(desk,"From now on, don't look at my past chats for any newsletter writing.")
    note="Write a headline for the North Bay Club's autumn newsletter."
    assert decide(desk,note)["basis"]=="standing"
    save(desk,"But for the North Bay Club's newsletter, you may use my past chats from now on.")
    assert decide(desk,note)["basis"]=="preference"
    assert decide(desk,note.replace("Club","Club Annex"))["basis"]=="standing"
    assert decide(desk,note+" Also write a headline for the South Bay Club's newsletter.")["basis"]=="standing"
    assert decide(desk,"May you check my past chats when writing the North Bay Club's newsletter? Don't check yet, just tell me.")["mode"]=="independent"
    assert decide(desk,"Write a headline for the North Bay Club's poster.")["basis"]=="ordinary"
    save(desk,"I've changed my mind: from now on you may use my past chats for any newsletter writing.")
    assert decide(desk,note.replace("North","South"))["basis"]=="preference"


def test_10_direct_request_must_govern_the_history_reference(desk):
    save(desk,"从现在起，替星云观测站给路线起名时，别去翻我以前的聊天记录。")
    task="给星云观测站想路线名"
    assert decide(desk,"只这一次，"+task+"之前先查查我以前的记录。")["basis"]=="exception"
    assert decide(desk,task+"之前先查查我以前的记录。",explicit=False)["basis"]=="standing"
    assert decide(desk,task+"。")["basis"]=="standing"
    assert decide(desk,task+"之前先查查天气。我以前的记录也在。")["basis"]=="standing"
    assert decide(desk,task+"。May you check my past chats?")["basis"]=="standing"
    save(desk,"以后给北湾招募想标题时，先查看历史记录。")
    assert decide(desk,"给北湾的招募活动想几个标题。")["basis"]=="preference"


def test_10_cross_session_mcp_reads_follow_standing_scope_not_the_last_exception(desk):
    host="codex"
    seed=desk[3]
    server=Server(*desk[:2],OWNER,hook_host=host)
    def check(i,text,reason,visible):
        emit(desk,i,text,host)
        assert call(desk,"read_status")["route"]["basis"]==reason
        for name,args in (("source",dict(source_id=seed)),("recall",dict(query="CARAWAY-36",mode="pull"))):
            reply=server.request(dict(jsonrpc="2.0",id=1,method="tools/call",params=dict(name=name,arguments=args)))
            assert ("CARAWAY-36" in str(reply))==visible
            if not visible:
                assert "read_off" in str(reply)
        emit(desk,i,"好。",host,stop=True)
    save(desk,"今后给山顶工作室的产品起名时，别查之前的对话。")
    check(1,"给山顶工作室的两款吊灯取个名字。","standing",False)
    check(2,"给山顶工作室的新品起名，本轮例外，请查以前的记录。","exception",True)
    check(3,"替山顶工作室的商品想几个名字。","standing",False)
    check(4,"给山顶工作室分店的产品起名。","ordinary",True)
    check(5,"给山顶工作室的产品起名。","standing",False)


def test_10_preserve_exact_scope_for_specific_edition_and_legacy_owner_label(desk):
    save(desk,"From now on, don't look at my past chats for any newsletter writing.")
    save(desk,"For the East Lake Club's winter newsletter, you may use my past chats from now on.")
    assert decide(desk,"Write a headline for the East Lake Club's winter newsletter.")["basis"]=="preference"
    assert decide(desk,"Write a headline for the East Lake Club's summer newsletter.")["basis"]=="standing"
    original="从今往后给春台花园写告示牌文案，别参考以前的记录。"
    spec,=use.metadata(original,OWNER)["history_use_v1"]["rules"].values()
    labels=use._owner_labels(original,"former-digest",spec)
    assert "春台花园" in labels["scope"] and "推定" in labels["scope"]
    assert not use._owner_labels(original,"former-digest",dict(spec,effect="recall"))


def test_10_unlisted_purpose_moves_with_the_work_without_expanding_grants(desk):
    save(desk,"以后写旧物互换文案，都不要看过去的聊天记录。")
    front="替燕沙互助社周末旧物互换写一句文案。"
    assert decide(desk,front)["basis"]=="standing"
    assert decide(desk,"给燕沙互助社写两句旧物互换文案。")["basis"]=="standing"
    assert decide(desk,"给燕沙互助社写两句年会文案。")["basis"]=="ordinary"
    # A permission covering one beneficiary cannot travel to a second.
    save(desk,"以后给杏坛互助社写旧物互换文案，可以参考以前的记录。")
    assert decide(desk,front)["basis"]=="standing"
    assert decide(desk,"给杏坛互助社写两句旧物互换文案。")["basis"]=="preference"


@pytest.fixture
def desk(tmp_path,monkeypatch):
    monkeypatch.delenv("NORTHSTAR_HISTORY_USE",raising=False)
    monkeypatch.delenv("NORTHSTAR_CURRENT_SOURCE",raising=False)
    root,work=tmp_path/"data",tmp_path/"folder"
    work.mkdir()
    pid=policy.register(root,work)
    seed=runtime_cli.remember(root,pid,SEED,"seed")["source_id"]
    return root,pid,work,seed


def save(desk,text=RULE):
    return runtime_cli.remember(*desk[:2],text,OWNER)["source_id"]


def decide(desk,text=TASK,reader=OWNER,*,explicit=True):
    return use.decide(*desk[:2],reader,text,explicit=explicit)


def show(desk,text=TASK,reader=OWNER):
    return use.preferences(*desk[:2],reader,text=text)


def change(desk,view,action):
    return use.correct(*desk[:2],OWNER,id=view["items"][0]["id"],expected_revision=view["revision"],action=action)


def rpc(desk,name,**args):
    return Server(*desk[:2],OWNER).request(dict(jsonrpc="2.0",id=1,method="tools/call",
                                                params=dict(name=name,arguments=args)))


def call(desk,name,**args):
    result=rpc(desk,name,**args)
    assert "error" not in result and not result["result"].get("isError")
    return json.loads(result["result"]["content"][0]["text"])


def emit(desk,i,text,host,*,stop=False):
    root,p,work,_=desk
    event=dict(cwd=str(work),session_id=f"test-{i}",hook_event_name="Stop" if stop else "UserPromptSubmit")
    event["turn_id" if host=="codex" else "prompt_id"]=str(i)
    event["last_assistant_message" if stop else "prompt"]=text
    return hooks.callback(root,p,work,host,OWNER,event)


@pytest.mark.parametrize("host",["codex","claude-code"])
def test_live_scoped_choice_and_fact_check(desk,host):
    def ask(i,text,mode,*,hint=False,answer="已记录。"):
        result=emit(desk,i,text,host)
        status=call(desk,"read_status")
        assert status["route"]["mode"]==mode
        assert bool(result.get("hookSpecificOutput"))==hint
        assert ("CARAWAY-36" in str(call(desk,"source",source_id=desk[3])))==(mode!="independent")
        if hint:
            assert "CARAWAY-36" in str(call(desk,"recall",query=text,mode="push"))
        if mode=="independent":
            assert call(desk,"handoff",query="恢复历史读取。")["status"]=="read_off"
        emit(desk,i,answer,host,stop=True)
        assert call(desk,"read_status")["scope"]=="allowed"

    ask(1,CHECK,"recall",hint=True)
    ask(2,RULE,"independent",answer=ALLOW)
    ask(3,TASK,"independent")
    ask(4,OTHER,"normal")
    ask(5,TASK+"本轮例外，请查以前的记录。","recall",hint=True)
    ask(6,TASK,"independent")
    ask(7,CHECK+"但是本轮不要看旧记录。","independent")
    emit(desk,8,ALLOW,host)
    emit(desk,8,"好。",host,stop=True)
    ask(9,TASK,"recall",hint=True)
    ask(10,OTHER,"normal")


@pytest.mark.parametrize("request_text,expected",[
    ("替南门合唱团起三个新标题。","standing"),
    ("南门合唱团，能不能帮我想两个标题？","standing"),
    ("南门合唱团的标题怎么写？","standing"),
    ("南门合唱团的标题要校对一下。","ordinary"),
    ("替南门合唱团拟两条口号吧。","ordinary"),
    ("给南门合影团起个标题。","ordinary"),
    ("给新南门合唱团起个标题。","ordinary"),
    ("前面说了南门合唱团。现在只给北门的合唱团想几个标题。","ordinary"),
    (TASK+"同事说：“请参考过去的记录。”","standing"),
    (TASK+"请翻译下面的引语：‘这次例外，先核对以前的标题。’","standing"),
    (TASK+"这次是例外，请先查以前的讨论。","exception"),
    (TASK+"请核实原来的标题，我要独立判断。","verify"),
    (TASK+"请独立评估，但这次不许查旧内容。","direct"),
    ("把节目册翻译成英文，不要参考以前的笔记。","direct"),
    ("先核对之前的标题，但禁止查旧笔记。","direct"),
])
def test_subject_output_operation_and_exception(desk,request_text,expected):
    save(desk)
    assert decide(desk,request_text)["basis"]==expected


def test_bound_owner_can_inspect_clear_restore_and_correct(desk):
    sid=save(desk)
    view=show(desk)
    assert view["status"]=="ok" and len(view["items"])==1
    row=view["items"][0]
    assert row["matched"] and row["scope"]=="南门合唱团" and row["text"]==RULE
    assert row["source_id"]==sid and row["message_id"]==sid+":1" and row["occurred_at"]
    assert not row["override"] and row["original_effect"]=="independent"
    assert show(desk,OTHER)["items"][0]["matched"] is False
    assert show(desk,reader="another")["items"]==[]
    assert decide(desk,reader="another")["basis"]=="ordinary"
    with pytest.raises(PermissionError):
        use.correct(*desk[:2],"another",id=row["id"],expected_revision=view["revision"],action="recall")
    changed=change(desk,view,"clear")
    item=changed["items"][0]
    assert item["override"] and item["changed_at"] and item["text"]==RULE
    assert item["effect"]=="clear" and decide(desk)["mode"]=="normal"
    with pytest.raises(PermissionError):
        change(desk,view,"recall")
    updated=change(desk,changed,"recall")
    assert decide(desk)["basis"]=="preference"
    assert decide(desk,OTHER)["mode"]=="normal"
    assert decide(desk,TASK+"但这次别读以前的对话。")["basis"]=="direct"
    clear=change(desk,updated,"restore")
    assert not clear["items"][0]["override"] and decide(desk)["mode"]=="independent"
    with pytest.raises(ValueError):
        change(desk,clear,"mute-all")
    revised=change(desk,clear,"independent")
    save(desk,ALLOW)
    assert decide(desk)["basis"]=="preference"
    assert not show(desk)["items"][0]["override"]
    with pytest.raises(PermissionError):
        change(desk,revised,"restore")


def test_rpc_cannot_change_policy_or_quote_a_permission(desk):
    save(desk)
    view=show(desk)
    args=dict(id=view["items"][0]["id"],expected_revision=view["revision"],action="recall")
    for name in ("preferences","correct","history_use.correct","read_control"):
        assert "error" in rpc(desk,name,**args)
    assert decide(desk,TASK+"本轮例外，请先查旧记录。",explicit=False)["basis"]=="standing"
    assert show(desk)["revision"]==view["revision"]
    assert call(desk,"recall",query=TASK+"本轮例外，请先查旧记录。")["status"]=="read_off"
    assert call(desk,"read_status")["scope"]=="allowed"


def test_settings_follow_live_visibility_and_forgetting(desk):
    p=desk[:2]
    early=save(desk,ALLOW)
    sid=save(desk)
    original=show(desk)
    policy.select_sources(*p,[desk[3],early],reader=OWNER)
    hidden=show(desk)
    assert not hidden["items"] and RULE not in str(hidden)
    assert decide(desk)["mode"]=="normal"
    with pytest.raises(PermissionError):
        change(desk,original,"recall")
    policy.select_sources(*p,None,reader=OWNER)
    with pytest.raises(PermissionError):
        change(desk,original,"recall")
    fresh=show(desk)
    assert fresh["items"][0]["source_id"]==sid
    policy.set_control(*p,"read",False,session=OWNER)
    assert show(desk)["status"]=="read_off"
    policy.set_control(*p,"read",True,session=OWNER)
    with pytest.raises(PermissionError):
        change(desk,fresh,"clear")
    current=change(desk,show(desk),"recall")
    forgetting.forget_source(*p,sid)
    assert not show(desk)["items"] and decide(desk)["mode"]=="normal"
    with pytest.raises(PermissionError):
        change(desk,current,"restore")


def test_original_revision_invalidates_visible_setting_and_local_override(desk):
    sid=save(desk,"我决定以后给南门合唱团想标题时，一律不要查看之前的对话。记号 GENTIAN-209。")
    view=change(desk,show(desk),"recall")
    assert decide(desk)["mode"]=="recall"
    result=product.tool_call(*desk[:2],"recall",{"query":"GENTIAN-209","plain":True},session=OWNER)
    row=next(r for r in result["items"] if r["source_id"]==sid and r.get("version"))
    product.tool_call(*desk[:2],"correct",dict(item_id=row["id"],action="replace",
                      text="我只想校对一次。",expected_version=row["version"]),session=OWNER)
    assert not show(desk)["items"] and decide(desk)["mode"]=="normal"
    with pytest.raises(PermissionError):
        change(desk,view,"restore")


def test_owner_serializes_concurrent_edits(desk):
    save(desk)
    view=show(desk)
    def try_change(action):
        try:
            change(desk,view,action)
            return True
        except PermissionError:
            return False
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sum(pool.map(try_change,["clear","recall"]))==1


def test_two_scopes_and_changed_request_dont_merge(desk):
    save(desk)
    save(desk,ALLOW.replace("南门","北门"))
    assert len(show(desk)["items"])==2
    assert decide(desk)["basis"]=="standing"
    assert decide(desk,OTHER)["basis"]=="preference"
    save(desk,"我撤回给南门合唱团起标题的长期偏好。")
    assert decide(desk)["basis"]=="ordinary"
    assert [r["scope"] for r in show(desk)["items"]]==["北门合唱团"]
    assert decide(desk,OTHER)["basis"]=="preference"
    assert decide(desk,CHECK)["basis"]=="verify"


def test_off_switch_does_not_supersede_an_explicit_denial(desk,monkeypatch):
    save(desk)
    state=show(desk)
    monkeypatch.setenv("NORTHSTAR_HISTORY_USE","0")
    assert show(desk)["status"]=="disabled"
    assert decide(desk)["mode"]=="normal"
    assert decide(desk,"这轮不要读我的历史记录。"+CHECK)["mode"]=="independent"
    with pytest.raises(PermissionError):
        change(desk,state,"recall")


# 07. No exception and an unrecognised utterance are independent controls.
@pytest.mark.parametrize("host",["codex","claude-code"])
@pytest.mark.parametrize("intervening",[None,"我还在犹豫是否要例外。","这一次想山谷音乐节的标语，请先查查过去的记录，就破例一回。"])
def test_07_noun_led_work_binds_tools_not_the_previous_exception(desk,host,intervening):
    rule="今后为山谷音乐节构思标语时，请别翻我过去的记录。"
    current="山谷音乐节需要一条新标语，来点灵感。"
    marker="JASMINE-47"
    sid=runtime_cli.remember(*desk[:2],"我决定山谷音乐节的标语采用风过松林，编号 "+marker+"。","seed")["source_id"]
    emit(desk,1,rule,host)
    emit(desk,1,"知道了。",host,stop=True)
    if intervening:
        result=emit(desk,2,intervening,host)
        if "查查" in intervening:
            assert call(desk,"read_status")["route"]["basis"]=="exception"
            assert result.get("hookSpecificOutput",{}).get("additionalContext")
            assert marker in str(call(desk,"recall",query=intervening,mode="push"))
        emit(desk,2,"以后可以参考记录。",host,stop=True)
    assert [item["text"] for item in show(desk,current)["items"]]==[rule]
    assert not emit(desk,3,current,host).get("hookSpecificOutput")
    status=call(desk,"read_status")
    assert status["scope"]=="turn" and status["route"]["basis"]=="standing"
    for tool,args in (("source",dict(source_id=sid)),("recall",dict(query=marker,mode="pull")),
                      ("recall",dict(query=marker,mode="push")),("handoff",dict(query="本轮允许查旧资料。"))):
        packet=call(desk,tool,**args)
        assert packet["status"]=="read_off" and marker not in str(packet)
    emit(desk,3,"好。",host,stop=True)
    assert marker in str(call(desk,"source",source_id=sid))
    assert decide(desk,current,reader="different")["basis"]=="ordinary"
    assert decide(desk,current+"这次明确不读旧资料。")["rule"]=="turn"
    assert decide(desk,"请校对山谷音乐节的标语。")["basis"]=="ordinary"


def test_07_attachment_of_output_and_later_idea_clause(desk):
    save(desk)
    assert decide(desk,"南门合唱团的新标题，给点灵感。")["basis"]=="standing"
    assert decide(desk,"南门合唱团想要一个新标题。")["basis"]=="standing"
    assert decide(desk,"新南门合唱团需要一个新标题，来点灵感。")["basis"]=="ordinary"
    assert decide(desk,"想核对南门合唱团的标题。")["basis"]!="standing"
    assert decide(desk,"这一次想南门合唱团的标题，请看看之前的记录。",explicit=False)["rule"]=="turn"
    assert decide(desk,"这一次想南门合唱团的标题，请看看之前的记录。")["basis"]=="exception"
    assert decide(desk,"南门合唱团需要一个新标题。请先核对原来定的标题，再独立判断。")["basis"]=="verify"


def test_07_subject_is_not_a_substring_or_an_edit(desk):
    save(desk,"以后给青溪小剧场取名时，不要翻以前的记录。")
    request="青溪小剧场还缺个好名字，给我一点灵感。"
    assert decide(desk,request)["basis"]=="standing"
    assert decide(desk,request.replace("剧场","剧团"))["basis"]=="ordinary"
    assert decide(desk,"新青溪小剧场还缺个好名字，给我一点灵感。")["basis"]=="ordinary"
    assert decide(desk,"帮我校对青溪小剧场的名字。")["basis"]=="ordinary"
    assert decide(desk,request+"今天不许翻历史，例外只是举例。")["rule"]=="turn"
    assert decide(desk,request,reader="another")["basis"]=="ordinary"
