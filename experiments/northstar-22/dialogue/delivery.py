"""Windows DPAPI/SQLCipher, synthetic local user and assistant turns, no external calls."""
import argparse
import os
from pathlib import Path
import sys
import tempfile
import time
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from study import scenarios, save, compact, size, direction_eval, GOLD
from fixtures import conversation, setup, lab
from northstar_agent_memory import sessions, policy, product, trajectory, compression, reasoning
from northstar_agent_memory.core import vault
from northstar_agent_memory.forgetting import forget_source


def exercise(folder, turns, mode):
    times = {}
    passes = []
    process = product.after_capture
    def empty_queue(root, project):
        for _ in range(32):
            batch = process(root,project)
            assert batch["calls"]==0 and not batch["errors"]
            passes.append([batch["processed"],batch["pending"]])
            if not batch["pending"]:
                return batch
        raise RuntimeError("maintenance stalled")
    records = [conversation(turns),conversation([["u","我想学习写作。"]],"other")]
    before = time.perf_counter()
    with patch.object(product,"after_capture",empty_queue):
        root,p,_ = setup(folder,records,plan=False)
    times["enroll_ingest"] = time.perf_counter()-before
    os.environ.pop("NORTHSTAR_REASONING",None)
    os.environ["NORTHSTAR_TRAJECTORY"]="1"
    assert sessions.trajectory_enabled() and vault.enrolled(root) and not reasoning.allowed(root,p)
    args = root,p,"r","main"
    actual = sessions._messages(*args)[1]
    original = lab.call(root,p,"source","r",source_id="main")["messages"]
    assert [[r["speaker"][0], r["text"]] for r in original] == turns, mode
    removed = {r["id"] for r in original} - {r["id"] for r in actual}
    retired = []
    if removed:
        # The authorized active view omits retired passages. Confirm that every
        # missing utterance is explicitly retired; never restore it into the planner.
        history = product._records(root,[p],{},p,"r",history=True)
        latest = {r["id"]:r for r in history if r["message_id"] in removed}
        retired = [{k:r[k] for k in ("message_id","kind","status","version","via_message_id")}
                   for r in latest.values()]
        assert removed=={r["message_id"] for r in retired if r["status"]=="superseded"},(mode,retired)
    assert [[r["speaker"][0],r["text"]] for r in actual]==[
        [r["speaker"][0],r["text"]] for r in original if r["id"] not in removed],mode
    assert all(r["source_id"]=="main" and r["version"]==1 for r in actual)
    assert all(r["origin"]==("typed" if r["speaker"]=="user" else "assistant_output") for r in actual)
    assert not sessions.review(*args,requested=False)["suggestion"]
    shadow = trajectory.report(actual,requested=False)
    row = dict(maintenance=passes,rows=len(actual),chars=size(actual),exact=not removed,
               original_exact=True,current_exact=True,retired=retired,
               shadow=(shadow["suggestion"] or {}).get("target"),auto_delivered=False)
    def reply(offer,text):
        return sessions.respond(*args,offer["id"],text)
    if mode in GOLD:
        row["shadow_step"] = (shadow["suggestion"] or {}).get("exercise")
        return row
    for name in ("review","practice"):
        before = time.perf_counter()
        report = sessions.review(*args,practice=name=="practice")
        times[name] = time.perf_counter()-before
        suggestion, state = report["suggestion"], report["state"]
        d = state["diagnostics"]
        audit = compact(report,shadow,d["kept_rows"],d["kept_chars"])
        audit["timing"] = state["timing"]
        if suggestion:
            assert "exercise" not in suggestion
            assert sessions.respond(root,p,"r","other",suggestion["id"],"好")["status"]=="stopped"
            assert sessions.respond(root,p,"other","main",suggestion["id"],"好")["status"]=="stopped"
            answer = reply(suggestion, "好，开始吧。")
            assert answer["status"]=="started" and answer["exercise"]
            assert reply(suggestion,"好")["status"]=="stopped"
            audit.update(answer=answer["exercise"],cross_source=False,cross_reader=False,replayed=False)
        row[name] = audit
    if row["review"]["step"]:
        before = time.perf_counter()
        offer = sessions.review(*args)["suggestion"]
        assert reply(offer, "先不要。")["status"]==reply(offer,"好")["status"]=="stopped"
        row["declined"] = True
        times["decline"] = time.perf_counter()-before
    if mode == "m2":
        guards = {}
        def ticket():
            return sessions.review(*args)["suggestion"]
        offer = ticket()
        sessions.cancel(*args)
        guards["cancel"] = reply(offer,"好")["status"]
        offer = ticket()
        with policy.settings(root) as db:
            db.execute("UPDATE direction_offer SET created=0")
        guards["expired"] = reply(offer,"好")["status"]
        offer = ticket()
        policy.select_sources(root,p,[],reader="r")
        policy.select_sources(root,p,None,reader="r")
        guards["regrant"] = reply(offer,"好")["status"]
        offer = ticket()
        guards["mixed"] = reply(offer,"好，但先换个方向。")["status"]
        for label, words in [("switch","先换个方向。"), ("refuse_en","No, skip this one."),
                             ("ambiguous_en","Yes, but not yet."), ("question","可以吗？")]:
            offer = ticket()
            guards[label] = reply(offer,words)["status"]
            assert reply(offer,"好")["status"]=="stopped"
        offer = ticket()
        with patch.dict(os.environ,NORTHSTAR_TRAJECTORY="0"):
            guards["disabled"] = reply(offer,"好")["status"]
        offer = ticket()
        policy.select_sources(root,p,["other"],reader="r")
        try:
            ticket()
        except PermissionError:
            guards["unselected_source"] = "stopped"
        else:
            raise AssertionError("source outside reader scope accepted")
        policy.select_sources(root,p,None,reader="r")
        assert reply(offer,"好")["status"]=="stopped"
        offer = ticket()
        forget_source(root,p,"main")
        guards["forget"] = reply(offer,"好")["status"]
        assert set(guards.values())=={"stopped"}
        row["guards"] = guards
    row["seconds"] = {key: round(t,4) for key,t in times.items()}
    return row


def run():
    assert __debug__ and sys.platform=="win32"
    for k in list(os.environ):
        if k.startswith(("NORTHSTAR_","OPENAI_","ANTHROPIC_","CODEX_API_")):
            os.environ.pop(k)
    rows = {}
    source = [Path(m.__file__) for m in (trajectory,compression,sessions)]
    hashes = {p.name:direction_eval.digest(p) for p in source}
    examples = scenarios()
    keys = list(GOLD) + ["m2","chars","rows","both"] + [f"m{i}" for i in range(15) if i != 2]
    with patch.object(reasoning,"interpret",side_effect=AssertionError("unexpected semantic interpretation")):
        for key in keys:
            with tempfile.TemporaryDirectory(prefix="ns22-dialogue-") as base:
                result = exercise(Path(base)/"trial",examples[key],key)
                rows[key] = result
                print(key,result["rows"],result["shadow"],result.get("practice",{}).get("step",{}).get("target"),flush=True)
    return dict(synthetic=True,network_calls=0,sources=hashes,
                same_source_at_end={p.name:hashes[p.name]==direction_eval.digest(p) for p in source},cases=rows)


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out",type=Path,required=True)
    args = parser.parse_args()
    save(run(), args.out)
