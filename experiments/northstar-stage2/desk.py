"""Check the project-local Windows executable in a real temporary trial vault, without any vendor program."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from host import identity
import trial


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save",type=Path)
    args = parser.parse_args()
    if not __debug__ or sys.platform!="win32" or args.save and args.save.exists():
        raise RuntimeError("requires Windows, assertions and a fresh result file")
    cli = HERE.parents[1]/".venv"/"Scripts"/"northstar.exe"
    report = {"candidate":identity(),"model_calls":0,"commands":[]}
    with tempfile.TemporaryDirectory(prefix="northstar-desk-") as tmp:
        root,project = trial.seed(Path(tmp))
        work = Path(tmp)/"fictional"
        assert root==Path(os.environ["NORTHSTAR_HOME"])/"data" and cli.is_file()
        env = dict(os.environ,PYTHONUTF8="1")
        for key in ("OPENAI_API_KEY","CODEX_API_KEY","CODEX_ACCESS_TOKEN","ANTHROPIC_API_KEY"):
            env.pop(key,None)
        def run(name,*params):
            proc = subprocess.run([str(cli),"desk",name,"--project",".","--session",trial.READER,*params],
                                  cwd=work,env=env,capture_output=True,encoding="utf-8",timeout=35)
            report["commands"].append(dict(name=name,exit=proc.returncode))
            if proc.returncode:
                raise RuntimeError(name+" returned "+str(proc.returncode))
            return json.loads(proc.stdout)
        pair = run("compare",trial.SHORT)
        assert [r["text"] for r in pair["items"]]==[trial.OLD,trial.OTHER]
        report["sources"] = [r["source_id"] for r in pair["items"]]
        def offer():
            data = run("next","practice")
            assert data["state"]["goal"]["text"]==trial.GOAL
            return data["suggestion"]["id"]
        action = offer()
        response = run("respond","practice",action,"好")
        assert response["status"]=="started" and "超时" in response["exercise"]
        report["exercise"] = response["exercise"]
        assert not run("respond","practice",action,"好")["exercise"]
        action = offer()
        assert not run("respond","practice",action,"不，先停下")["exercise"]
        assert not run("respond","practice",action,"行，开始吧")["exercise"]
        action = offer()
        assert run("cancel-next")["cancelled"]==1
        assert not run("respond","practice",action,"好")["exercise"]
        env.update(NORTHSTAR_COMPARE="0",NORTHSTAR_DIRECTION="0")
        assert trial.OLD in str(run("ask","交付障碍"))
        report["ordinary_recall_after_disable"] = True
    assert not Path(tmp).exists()
    report["passed"] = True
    if args.save:
        with args.save.open("x",encoding="utf-8") as stream:
            json.dump(report,stream,ensure_ascii=False,indent=2)
            stream.write("\n")
    print("verified",len(report["commands"]),"local desk commands across processes")


if __name__=="__main__":
    main()
