"""Focus traces, captured at the production model boundary, plus three thread-local controls."""
import json
import re
import os
from unittest.mock import patch
from lab import project_at, ingest, call, timed
from inference import read, compact
from northstar_agent_memory import policy
from northstar_agent_memory.connectors.hooks import callback
from northstar_agent_memory.models.port import ModelError


def tail(rows, cap=1200):
    result = list(rows)
    while len(compact(result)) > cap:
        result.pop(0)
    return result


def project(turns):
    # A constrained prototype for goals with an explicit ordered list. No syllabus is assumed.
    changes = [(i,v) for i,(r,v) in enumerate(turns) if r=="u" and re.match("我的(新)?目标是",v)]
    start, goal = changes[-1] if changes else (-1, "")
    recent = turns[start+1:]
    brief = {"目标":goal,"进度":tail(recent,230)}
    match = re.search("依次(?:练习|检查|探究)(.+?)。",goal)
    names = re.split("[、和]",match[1]) if match else []
    evidence = {k:[] for k in names}
    instructions = []
    events = []
    for n,(who,text) in enumerate(recent):
        if who != "u":
            continue
        if re.search("暂停|探索|只想|深挖|先别|先不要|别催",text):
            instructions.append(text)
            continue
        key = next((k for k in names if k in text),None)
        if not key:
            continue
        reply = recent[n+1][1] if n+1 < len(recent) and recent[n+1][0]=="a" else ""
        stage = "讨论"
        if re.search("练习|我(?:先|用|做|在|画|答|缩|继续)|再试",text):
            stage = "练过"
        if stage == "练过" and re.search("验收结果通过|已核验，全部满足评分标准",reply):
            stage = "表现"
        ref = start+2+n
        evidence[key].append((stage,ref))
        events.append([ref,key,stage,text,reply])
    states = {}
    for k,marks in evidence.items():
        if not marks:
            states[k] = "未知"
        else:
            states[k] = max(marks,key=lambda t:["讨论","练过","表现"].index(t[0]))
    session = {"当前目标":goal,"用户限制":instructions,"最高已有证据和行号":states,
               "事件（行号、主题、状态、原话、回应）":events[-8:],"最近":recent[-2:]}
    while len(compact(session))>1200:
        session["事件（行号、主题、状态、原话、回应）"].pop(0)
    return {"ordinary":tail(turns),"brief":brief,"session":session}


def probe_hooks(folder):
    root,p,work = project_at(folder)
    events = []
    def step(thread,turn,question,answer):
        for typ,key,text in [("UserPromptSubmit","prompt",question),("Stop","last_assistant_message",answer)]:
            output = callback(root,p,work,"codex","fixed-reader",dict(cwd=str(work),session_id=thread,
                              turn_id=turn,hook_event_name=typ, **{key:text}))
            events.append([thread,turn,typ,output])
    with patch.dict(os.environ, {"NORTHSTAR_HIDDEN_RUN":"0"}):
        step("t1","1","我的目标是准备产品面试。","好的。")
        step("t2","2","我的目标是完成地理作业。","没问题。")
        step("t1","3","开始吧。","请重述一下目标。")
        step("t1","4","好，就按你说的做。","好。")
        step("t2","5","开始吧。","请重述一下目标。")
    return events


def run(folder, times):
    cases = {}
    for row in read("threads.json"):
        k = row["id"]
        root,p,_ = project_at(folder/k)
        current = [[*r] for r in row["turns"]] + [["u",row["request"]],["a",row["answer"]]]
        batch = [("main","",[(n if n<len(current)-2 else 100+n, "user" if w=="u" else "assistant", text)
                              for n,(w,text) in enumerate(current)])]
        if row["other"]:
            batch.append(("parallel","",[(70+i,"user" if w=="u" else "assistant",text)
                                          for i,(w,text) in enumerate(row["other"])]))
        ingest(root,p,batch)
        args = {"request":row["request"],"answer":row["answer"]}
        got = timed(times,"local_focus",call,root,p,"focus","fixed-reader",**args)
        # Inspect the actual object at PlanPort.complete. Invoke no provider, consume no plan budget.
        requests = []
        class Capture:
            def __init__(self,*a):
                pass
            def complete(self,request):
                requests.append({"system":request.system,"schema":request.schema,
                                 "body":json.loads(request.messages[0]["content"])})
                raise ModelError("simulated unavailability")
        with policy.settings(root) as db:
            db.execute("INSERT OR REPLACE INTO preferences VALUES(?, 'model', 'openai')",(p,))
        with patch("northstar_agent_memory.focus.PlanPort",Capture):
            sim = call(root,p,"focus","fixed-reader",**args)
        spec = requests[0] if requests else None
        words = [{key:value for key,value in x.items() if key!="id"} for x in spec["body"]["evidence"]] if spec else []
        # The control must not use any parallel session. Use only the authorized original source for this thread.
        prior = call(root,p,"source","fixed-reader",source_id="main")["messages"]
        history = [[m["speaker"][0],m["text"]] for m in prior[:-2]]
        assert history == row["turns"]
        inputs = timed(times,"project_from_in_memory_turns",project,history)
        inputs["production"] = tail(words)
        g = got["state"]["goal"]
        cases[k] = {**args,"input":inputs,"native":spec,"local_goal":g["text"] if g else "",
                    "local_suggestion":got["suggestion"],"unavailable":sim.get("assessment"),
                    "unavailable_suggestion":sim.get("suggestion")}
    return {"cases":cases,"hook_fixture":probe_hooks(folder/"hooks")}
