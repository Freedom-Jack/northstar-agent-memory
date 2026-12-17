"""Offline replay on the candidate. Preserve the incompatible legacy assertions and fixtures."""
import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
OLD = HERE.parent/"northstar-next"
BASE = HERE.parents[1]
sys.path.insert(0,str(OLD))
import generate, lab, score, storage, supplement
from northstar_agent_memory import forgetting
from northstar_agent_memory.core.working import SQLiteWorkingStore


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def legacy_run(script):
    return subprocess.check_output([sys.executable,"-B","-I","-X","utf8",str(script)],cwd=BASE,
                                   encoding="utf-8",timeout=180)


def current_storage(tmp):
    # 0.2.3 dereferences overview.topics even for a denied restore. Keep that failure visible.
    result = {}
    try:
        storage.lifecycle(tmp/"legacy",{})
    except KeyError as exc:
        result["legacy_renderer_missing_field"] = exc.args[0]
    assert result["legacy_renderer_missing_field"] == "topics"
    denied = {}
    def read_or_stop(profile,project,tool,*args,**kwargs):
        receipt = lab.call(profile,project,tool,*args,**kwargs)
        if profile.name in ("restored","cleared"):
            assert receipt=={"items":[],"status":"read_off"}
            denied.setdefault(profile.name,{})[tool] = receipt
            if tool=="source":
                raise PermissionError("isolated")
            if tool=="overview":
                return {"topics":[], "relations":[]}
        return receipt
    # Supply empty view fields only to the old renderer, after recording the actual denial.
    with patch.object(storage,"call",read_or_stop):
        current = storage.lifecycle(tmp/"adapter",{})
    assert set(denied)=={"restored","cleared"}
    assert not current["after"]["confirmed_edges"] and current["history"]["confirmed_edges"]==1
    assert not current["forgotten_history"]["original_access"]
    old = read(OLD/"baseline/storage.json")
    result["actual_denials"] = denied
    result["changed_views"] = {k:{"before":v,"candidate":current[k]} for k,v in old["product"].items()
                               if current[k]!=v}
    for name,n in (("single",1),("dual",2)):
        result[name+"_micro_unchanged"] = storage.micro(tmp,{},n)==old[name]
    return result


def working(tmp):
    root,p,_ = lab.project_at(tmp/"working")
    a,b = "我的目标是核对蓝色相册。","我的目标是校对绿色目录。"
    lab.ingest(root,p,[("a","",[(1,"user",a)]),("b","",[(2,"user",b)])])
    with closing(SQLiteWorkingStore.open(root,is_user_turn=lambda m:m=="a-0")) as store:
        tid = store.open_thread("synthetic",scope=p,project=p,goal_text=a,goal_message_id="a-0")
        store.start_session("alpha",app="codex",project=p,thread_id=tid,started_at=lab.stamp(1))
    focus = lab.call(root,p,"focus","alpha",request="从哪里开始？",answer="先看材料。")
    assert focus["state"]["goal"] is None and focus["status"]=="select_conversation"
    forgetting.forget_source(root,p,"a")
    with closing(SQLiteWorkingStore.open(root)) as store:
        assert a not in "\n".join(store.conn.iterdump())
    return {"no_trusted_thread":focus,"working_literal_after_forget":False}


def run(tmp):
    for flag in ("NORTHSTAR_DIRECTION","NORTHSTAR_COMPARE"):
        os.environ.pop(flag,None)
    result = {}
    for suite in ("links","focus"):
        generate.generate(suite,tmp,OLD/"first")
    for suite in ("links","packets","focus"):
        a,b = [score.normalize(suite,read(folder/(suite+".json"))) for folder in (OLD/"baseline",tmp)]
        if suite!="focus":
            assert a==b
            result[suite+"_unchanged"] = True
            continue
        def compact(data):
            def summarize(case):
                items = case["native"]["body"]["evidence"] if case["native"] else []
                return dict(goal=case["local_goal"],model_input_goals=[r["text"] for r in items if r["kind"]=="goal"])
            return {**{k:summarize(data["cases"][k]) for k in ("f05","f10")},"hook":data["hook_fixture"]}
        assert {k for k,v in a["cases"].items() if v!=b["cases"][k]}=={"f05","f10"}
        result["legacy_focus"] = {"before":compact(a),"candidate":compact(b)}
    result["storage"] = current_storage(tmp)
    result["working"] = working(tmp)
    result["legacy12"] = legacy_run(OLD/"legacy12.py").strip().splitlines()
    assert result["legacy12"]==(OLD/"legacy12.txt").read_text(encoding="utf-8").strip().splitlines()
    for tag in ("probe","anchors"):
        file = HERE/"review"/("northstar-review-"+tag+".py")
        actual = json.loads(legacy_run(file))
        reference = read(file.with_suffix(".json"))
        result[tag+"_changed_sections"] = [k for k in actual if actual[k]!=reference[k]]
        if tag=="probe":
            result["legacy_recipe_diagnostic"] = actual["revision"]
            assert actual["revision"]["withdraw"]["pull"]==[]
            assert all("MAP-251" not in text for text in actual["revision"]["correct"]["pull"])
    return result


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save",type=Path)
    args = parser.parse_args()
    if not __debug__:
        raise RuntimeError("enable assertions")
    with lab.temporary() as tmp:
        data = run(tmp)
    if args.save:
        with args.save.open("x",encoding="utf-8") as out:
            json.dump(data,out,ensure_ascii=False,indent=2)
            out.write("\n")
    else:
        assert read(HERE/"after.json")==data
    print("candidate differs as documented, review and legacy fixtures preserved")
