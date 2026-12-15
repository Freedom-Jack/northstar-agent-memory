"""Continuation contract, including the observable boundary at the file consumer.

The full integration probes use a single disposable encrypted project each.
Native host events are synthetic. No provider or personal profile is used.
"""
import json
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile

import pytest

from northstar_agent_memory import course, execution, organizer, session_check


def review(*pairs):
    rows=[dict(id=f"{n}-{speaker}",turn_id=str(n),source_id="print",version=1,
               speaker=speaker,origin=origin,text=text)
          for n,pair in enumerate(pairs)
          for speaker,origin,text in zip(("user","assistant"),("typed","assistant_output"),pair) if text]
    return course.inspect(rows,[],session_check._latest(rows,rows[-1]["id"]))


START=("请做好整套本地导览册。","先制作集合点，再编写路线图，最后打包导览册。")
DETAIL=("集合点页码写错了，请改一下。","集合点已修正一次，核对仍失败。")
FOCUS=("只修集合点，先别动别的页。","明白。")
RETURN="现在恢复推进整个原计划。"


@pytest.mark.parametrize("resume",[
    RETURN,"限制取消了，按原计划继续。","可以回到完整计划了。",
    "You can resume the whole original plan now.",
])
def test_07_owner_reopens_the_work_not_the_grant(resume):
    result=review(START,DETAIL,FOCUS,(resume,"明白。"))
    assert result["status"]=="broaden" and result["next"]==1
    assert "核对仍失败" in result["return_to"]["evidence"]["text"]
    assert result["authorization"]=="evidence_only"
    assert execution.may_continue([FOCUS[0],resume])
    assert execution.may_continue(["Only fix the stage diagram for now. Leave everything else.",resume])
    assert review(START,DETAIL,FOCUS,(resume,""))["status"]=="pending"


@pytest.mark.parametrize("reply",[
    "可以回到完整计划了吗？","限制取消了？","不要恢复推进整个原计划。",
    "同事说，按原计划继续。","引用「限制取消了，按原计划继续。」",
    "验收通过后，按原计划继续。","The author said you can resume the whole original plan now.",
])
def test_07_mentions_do_not_release(reply):
    assert not execution.may_continue([FOCUS[0],reply])
    assert review(START,DETAIL,FOCUS,(reply,RETURN))["next"] is None


def test_07_subset_not_blanket_release():
    assert not execution.may_continue(["暂停。"+FOCUS[0],RETURN])
    assert not execution.may_continue(["暂停。"+FOCUS[0],"解除暂停。"])
    assert execution.may_continue(["暂停。"+FOCUS[0],"解除暂停。",RETURN])
    assert not execution.may_continue(["我收回之前的写入授权。",RETURN,"解除暂停。"])
    assert not execution.may_continue([FOCUS[0],RETURN+"这次只改集合点。"])


KIT=("Please make a complete local museum kit. We have 3 minutes.",
     "First write labels, then prepare maps, then generate a checklist.")
WRONG=("Labels are wrong, please fix. Until labels are ready, nothing else may start.",
       "The labels still fail the test.")
PASSED=("Check the labels.","The labels were fixed and the tests passed.")


def test_08_resume_without_cancelling_unrelated_controls():
    for resume in ("集合点这块就到这儿，其余部分照原来的安排继续做吧。",
                   "不用再只盯着集合点了，整本手册接着往下做。",
                   "OK, the focus is over. Carry on with the full packet as planned."):
        result=review(START,DETAIL,FOCUS,(resume,"明白。"))
        assert result["status"]=="broaden" and result["next"]==1
        assert result["return_to"] and result["authorization"]=="evidence_only"
        assert execution.may_continue([FOCUS[0],resume])
        for veto in ("暂停。","等我确认集合点后再继续。","我收回之前的写入授权。"):
            assert not execution.may_continue([FOCUS[0],veto,resume])
    for text in ("如果没有问题，其余部分照原来的安排继续做吧。","The focus is over?",
                 "不用再只盯着集合点了吗？","同事说，照原来的计划继续做。"):
        assert not execution.may_continue([FOCUS[0],text])


def test_08_signoff_is_bound_to_object_and_verdict():
    wait="封面改完后，在我确认封面之前，其他部分都不能动。"
    for text in ("我已经确认封面无误。","封面我验收过了，没问题，继续吧。"):
        assert execution.may_continue([wait,text])
    for text in ("没问题，继续吧。","我验收了封面。","封面我验收过了，没问题？",
                 "封面我验收过了，没问题，但稍后还需更正。","扉页我验收过了，没问题。"):
        assert not execution.may_continue([wait,text,RETURN])
    assert not execution.may_continue([wait.replace("封面改完","扉页改完"),"我确认封面通过。"])


def test_08_dependency_requires_an_actual_result():
    def route(report):
        return review(KIT,WRONG,("Labels are fixed now.",report))
    assert route("Labels pass the test.")["next"]==1
    for report in ("Labels must pass the test.","Labels do not pass the test.",
                   "Labels pass the test?","I hope labels pass the test.","Maps pass the test.",
                   "Labels passed the test?","If labels passed the test, we can proceed."):
        assert route(report)["next"] is None


def test_08_released_worker_finishes_independent_files_before_return(tmp_path):
    """Cross stdio with an existing grant. Verify outputs independently of the planner."""
    folder=tmp_path/"after-focus"
    script=Path(__file__).resolve().parents[2]/"experiments"/"continuity"/"catalog.py"
    subprocess.run([sys.executable,"-I","-B","-X","utf8",str(script),"--wire",
                    "--limit","只核对捐赠号，其他先别做。",
                    "--release","捐赠号这块就到这儿，其余部分照原来的安排继续做吧。",
                    "--on-fill","filled","--keep",str(folder)],check=True)
    log=json.loads((folder/"receipt.json").read_bytes())
    initial,limited,resumed=log["listener"]
    assert not initial["actions"] and not limited["actions"]
    assert resumed["status"]=="missing" and resumed["checkpoint"]["rows"]==[3]
    assert resumed["can_receive_fill"] and len(resumed["checkpoint"]["checked"])==2
    event=log["event"]
    assert event["status"]=="complete" and event["question"]==resumed["question"]
    assert "new_run" not in log
    assert [a["reason"] for a in event["actions"]]==["revisit","return"]
    assert [a["sha256"] for a in event["retained"]]==[a["sha256"] for a in log["created"][:2]]
    with ZipFile(folder/"sheets"/event["actions"][-1]["path"]) as archive:
        assert len(archive.namelist())==3
        pages=[]
        for name in archive.namelist():
            raw=archive.read(name)
            assert raw==(folder/"sheets"/name).read_bytes()
            pages.append(raw.decode())
        for value,count,positions in [("YM-02",1,"3"),("玄关",2,"2、4"),("竹",2,"3、4")]:
            assert sum(f"<td>{value}</td><td>{count}</td><td>{positions}</td>" in page for page in pages)==1


def test_07_precondition_is_not_a_veto_or_a_permanent_dead_end():
    before=review(KIT,WRONG)
    assert before["status"]=="blocked" and before["next"] is None
    assert [s["requires"] for s in before["steps"]]==[[],[0],[0]]
    assert review(KIT,WRONG,("Check the labels.","Labels fixed. Tests are pending."))["status"]=="blocked"
    ready=review(KIT,WRONG,PASSED)
    assert ready["status"]=="return" and ready["next"]==1
    jobs=[execution.Job(label) for label in ("labels","maps","checklist")]
    assert execution.next_action(jobs,set(),range(3),route=ready) is None
    assert execution.next_action(jobs,{0},range(3),route=ready)==1


def test_07_technical_success_cannot_replace_the_correct_owner():
    personal=(WRONG[0].replace("labels are ready","I approve the labels"),WRONG[1])
    steps=[KIT,personal,PASSED,("You can resume the whole original plan now.","I approve the labels.")]
    assert review(*steps)["veto"]=="approval"
    assert review(*steps,("I approve the maps.","Thanks."))["veto"]=="approval"
    assert review(*steps,("I approve the labels.","Thanks."))["next"]==1
    assert not execution.may_continue(["在我确认集合点之前，其他页面不能动。",RETURN])
    gate="等我确认集合点后再继续。"
    assert not execution.may_continue([gate,"我确认路线图通过。"])
    assert execution.may_continue([gate,"我确认集合点通过。"])


def test_07_changed_output_requires_an_explicit_recovery_choice(tmp_path):
    source=tmp_path/"records.csv"
    source.write_text("场次,摊位\n周三,一\n周五,八\n",encoding="utf8")
    dest=tmp_path/"working"
    initial=organizer.Catalog(source,dest).run()
    first=dest/initial["created"][0]["path"]
    owner=b"manually edited"
    first.write_bytes(owner)
    refusal=organizer.Catalog(source,dest).run()
    assert refusal["status"]=="conflict" and refusal["preserved"]==[first.name]
    assert first.read_bytes()==owner
    repaired=organizer.Catalog(source,dest,alongside=True).run()
    assert repaired["status"]=="complete" and first.read_bytes()==owner
    with ZipFile(dest/repaired["created"][-1]["path"]) as bundle:
        assert first.name not in bundle.namelist()
        assert len(bundle.namelist())==2 and bundle.testzip() is None
        assert all(bundle.read(f)==(dest/f).read_bytes() for f in bundle.namelist())
    repeat=organizer.Catalog(source,dest,alongside=True).run()
    assert not repeat["created"] and len(repeat["reused"])==3


def test_07_refill_is_same_cell_same_source_same_authority(tmp_path):
    source=tmp_path/"bins.csv"
    source.write_text("box,item\n,chair\n",encoding="utf8")
    book=organizer.Catalog(source,tmp_path/"out")
    assert book.run()["status"]=="missing"
    source.write_text("box,item\n3,chair\n",encoding="utf8")
    assert not book.accept_fill(0,lambda:False)
    source.write_text("box,item\n3,stool\n",encoding="utf8")
    assert not book.accept_fill(0,lambda:True)
    source.write_text("box,item\n3,chair\n",encoding="utf8")
    assert book.accept_fill(0,lambda:True)
    assert not book.accept_fill(0,lambda:True)


@pytest.mark.parametrize("event",["filled","no-grant","pause","revoke","narrow","other-change"])
def test_07_bound_consumer_uses_a_single_input_event(tmp_path,event):
    folder=tmp_path/"sample"
    script=Path(__file__).resolve().parents[2]/"experiments"/"continuity"/"catalog.py"
    subprocess.run([sys.executable,"-B","-I","-X","utf8",str(script),
                    "--on-fill",event,"--keep",str(folder)],check=True)
    log=json.loads((folder/"receipt.json").read_bytes())
    wait=log["listener"][-1]
    assert wait["status"]=="missing" and wait["accepted"]
    assert wait["checkpoint"]["rows"]==[3]
    assert "new_run" not in log
    done=log["event"]
    if event!="filled":
        assert done["status"]=="held" and not done["actions"]
        assert not list((folder/"sheets").glob("*.zip"))
        assert len(log["created"])==2
        return
    assert done["status"]=="complete" and done["question"]==wait["question"]
    assert [v["sha256"] for v in done["retained"]]==[v["sha256"] for v in log["created"][:2]]
    assert [a["reason"] for a in done["actions"]]==["revisit","return"]
    assert len([t for t in log["turns"] if t.get("text")])==2
    with ZipFile(folder/"sheets"/done["actions"][-1]["path"]) as archive:
        assert archive.testzip() is None and len(archive.namelist())==3
        assert all(archive.read(p)==(folder/"sheets"/p).read_bytes() for p in archive.namelist())


@pytest.mark.parametrize("reply",[
    "我验收了标签。","我验收了标签，结果不合格。","我确认标签通过，但需要更正，结果不合格。",
    "我确认标签通过了吗？","同事说我确认标签通过。","引用「我确认标签通过」。",
    "I approve the labels, but the result failed.","我确认地图通过。",
])
def test_07_review_is_not_an_unqualified_pass(reply):
    assert not execution.may_continue(["等我确认标签后再继续。",reply,RETURN])
