"""Fresh synthetic transcripts, maintenance on an 01 store and two host callback replays."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace


def profile(folder, fresh=True):
    from northstar_agent_memory.core import vault
    os.environ["NORTHSTAR_HOME"] = str(folder)
    root = folder/"data"
    if fresh and (sys.platform=="win32" or sys.platform.startswith("linux")):
        vault.enroll(root, create_key=sys.platform.startswith("linux"))
    return root


def state(src, a):
    from northstar_agent_memory import maintenance,policy,product
    from northstar_agent_memory.core.history import SQLiteHistoryStore
    from northstar_agent_memory.transcript import Message, Source
    assert Path(maintenance.__file__).resolve().is_relative_to(src.resolve())
    morning="陶艺课晨班，我决定用棉布包泥，因为取用方便。"
    evening="陶艺课晚班，我决定用棉布包泥，因为下课后要保湿。"
    pair=[morning,evening]
    gear="图书流动车春季社区巡回开放日，我决定在北线用树脂卡登记借书，因为出示简单。"
    base="校友会成立二十周年纪念巡展的巡回摄影服务中心，我决定夜班用棉绳绑展板。"
    cases=[
     ("omit",pair,"晨班那层棉布以后就免了，晚班还是原来的办法。",[evening],[]),
     ("only",pair,"晨班棉布粘进了泥里。现在晨班只裹蜡纸，晚班照常。",[evening],["只裹蜡纸"]),
     ("action",pair,"我撤回陶艺课晨班用棉布擦桌子的决定。",pair,[]),
     ("voice",pair,"主任撤回了陶艺课晨班用棉布包泥的决定。我这边还照旧。",pair,[]),
     ("exception",pair,"周日晨班改用蜡纸包泥，其余日期照旧。",pair,["周日晨班改用蜡纸"]),
     ("long_owner",[gear],"黄琳撤回了图书流动车春季社区巡回开放日北线用树脂卡登记借书的决定。",[gear],[]),
     ("long_object",[base],"我撤回校友会成立二十周年纪念巡展的巡回摄影服务中心夜班用棉绳绑座椅的决定。",[base],[]),
     ("long_action",[gear],"我撤回图书流动车春季社区巡回开放日北线用树脂卡登记归还的决定。",[gear],[]),
     ("confirmed",[gear],"我撤回图书流动车春季社区巡回开放日北线用树脂卡登记借书的决定。",[],[]),
     ("english",["I decided to rinse filters with vinegar."],"The lab coordinator withdrew my decision to rinse filters with vinegar.",["I decided to rinse filters with vinegar."],[]),
     ("condition",pair,"要是晨班那层棉布免了，晚班照常就好。",pair,[]),
     ("other_course",pair,"书法课晨班棉布改用宣纸。",pair,["书法课晨班棉布改用宣纸"]),
    ]
    with a.out.open("x",encoding="utf8") as f:
     for slug,earlier,new,expected,contains in cases:
        folder=a.root/slug
        if a.mode!="upgrade":folder.mkdir(parents=True)
        db=profile(folder,a.mode!="upgrade")
        if a.mode=="upgrade":
            pid=policy.projects(db)[0]["id"]
            product.after_capture(db,pid)
        else:
            pid=policy.register(db,folder)
            for i,line in enumerate([*earlier,new]):
                sid=f"{slug}-{i}"
                when=f"2026-07-0{i+1}T00:00:00Z"
                msg=Message(sid+"-u",sid,0,"user",line,when,origin="typed")
                with SQLiteHistoryStore(db) as h:
                    h.add_source_from_transcript(Source(sid,app="synthetic",started_at=when,messages=[msg]),scope=pid)
                product.after_capture(db,pid)
        packet=product.tool_call(db,pid,"handoff",{},session="fresh")
        got=[r["text"] for r in packet.get("state",{}).get("decision",[])]
        passed=set(got).intersection(earlier)==set(expected) and all(any(w in s for s in got) for w in contains)
        f.write(json.dumps(dict(case=slug,previous=earlier,change=new,desired=expected,plus=contains,observed=got,passed=passed,packet=packet),ensure_ascii=False)+"\n")
        f.flush()
        print(slug,passed,got,flush=True)


def callbacks(src, build, path):
    CHOICE = "我决定用竹片制作灯箱骨架。"
    SKIP = (
        "我之前的安排先放一边，这次从零重新想，灯箱用什么材料？",
        "之前我们用的是竹片。这次重新考虑，别拿我的历史做参考。",
    )
    REVIEW = "我之前的决定值得重新考虑吗？请用原话核实。"
    def record(host, key, where):
        workspace = where / "work"
        workspace.mkdir(parents=True)
        root = profile(where)
        from northstar_agent_memory import product, policy
        from northstar_agent_memory.connectors.hooks import callback
        assert Path(product.__file__).resolve().is_relative_to(src)
        pid = policy.register(root, workspace)
        reader = "synthetic-review"
        def send(chat, action, prompt):
            return callback(root,pid,workspace,host,reader,dict(hook_event_name=action,session_id=chat,
                cwd=str(workspace),prompt=prompt,last_assistant_message="收到。",**{key:"turn-1"}))
        def query(tool, **args):
            return product.tool_call(root,pid,tool,args,session=reader)
        send("start","UserPromptSubmit",CHOICE)
        send("start","Stop","")
        send("start","SessionEnd","")
        assert CHOICE in str(query("handoff"))
        for i, prompt in enumerate((*SKIP, REVIEW)):
            chat = f"review-{i}"
            before = send(chat,"UserPromptSubmit",prompt)
            push = query("recall",query=prompt,mode="push")
            handoff = query("handoff")
            browser = query("workspace",query="灯箱材料") if build=="02" and i<2 else None
            after = send(chat,"Stop","")
            restored = query("handoff")
            yield dict(host=host,prompt=prompt,expected_off=i<2,hook=before,stop=after,push=push,
                       handoff=handoff,workspace=browser,after_stop_choice=CHOICE in str(restored))
            send(chat,"SessionEnd","")

    with tempfile.TemporaryDirectory(prefix="northstar-02-intent-") as d:
        observed = [row for host,key in [("codex","turn_id"), ("claude-code","prompt_id")]
                    for row in record(host,key,Path(d)/host)]
        report = dict(build=build,file_sha256={p:hashlib.sha256((src/"northstar_agent_memory"/p).read_bytes()).hexdigest()
                           for p in ("memory_intent.py","connectors/hooks.py","product.py")}, observed=observed)
    with path.open("x",encoding="utf8") as f:
        json.dump(report,f,ensure_ascii=False,indent=2)
    for r in observed:
        print(r["host"],r["prompt"],bool(r["hook"]),len(r["push"].get("items",[])),
              CHOICE in str(r["handoff"]),r["after_stop_choice"])

def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("old",type=Path,help="Path to the restored 01 src folder")
    parser.add_argument("output",type=Path,help="A new output directory")
    args = parser.parse_args()
    prev = args.old.resolve(strict=True)
    current = Path(__file__).resolve().parents[2]/"src"
    assert prev != current
    args.output.mkdir(parents=True)
    with tempfile.TemporaryDirectory(prefix="northstar-boundaries-") as area:
        for mode in ("old","upgrade","current","01","02"):
            src = prev if mode in ("old","01") else current
            root = Path(area)/("old" if mode=="upgrade" else mode)
            ext = ".jsonl" if mode not in ("01","02") else ".json"
            path = args.output/(mode+ext)
            subprocess.run([sys.executable,"-B","-I","-X","utf8",__file__,"--worker",
                            str(src),mode,str(root),str(path)],check=True)


if __name__=="__main__":
    if sys.argv[1:2]==["--worker"]:
        folder,mode,root,out = sys.argv[2:]
        for key in list(os.environ):
            if key.startswith(("NORTHSTAR_", "CODEX_", "OPENAI_", "ANTHROPIC_")) or key=="CREDENTIALS_DIRECTORY":
                del os.environ[key]
        sys.path.insert(0,folder)
        os.environ.update(NORTHSTAR_TEST_MODE="1",NORTHSTAR_NO_KEYCHAIN="1",
                          NORTHSTAR_HOME=str(Path(root)/"profile"))
        if mode in ("01","02"):
            callbacks(Path(folder),mode,Path(out))
        else:
            state(Path(folder),SimpleNamespace(mode=mode,root=Path(root),out=Path(out)))
    else:
        run()
