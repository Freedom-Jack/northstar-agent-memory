"""Reproduce the E001 P10 source audit with two release wheels and synthetic inputs.

Run with project dependencies installed:
    python -I experiments/delivery-eval/e001_source_inspection.py OLD.whl NEW.whl --out receipt.json
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import zipfile


HERE = Path(__file__).resolve().parent
EXPERIMENTS = HERE.parent
WHEELS = {
    "0.2.1": "ec59a2c40c64200e53407b383594b665734a1db05d3e61ca0d049ab68535fed3",
    "0.2.2": "c6c34a1006f8dbc13821c946808e18ccafe9ee8dc5ae1c785ea042cd2c739089",
}
MARKER = "violet-sparrow"  # Invented in the public E001 fixture.


def digest(data):
    return hashlib.sha256(data).hexdigest()


def release_run(wheel, base):
    wheel_hash = digest(wheel.read_bytes())
    version = next(v for v, expected in WHEELS.items() if expected == wheel_hash)
    package = base / "wheel"
    with zipfile.ZipFile(wheel) as archive:
        archive.extractall(package)
        packaged = [name for name in archive.namelist() if name.startswith("northstar_agent_memory/") and not name.endswith("/")]
        for name in packaged:
            assert (package / name).read_bytes() == archive.read(name), name
    sys.path[:0] = [str(package), str(HERE)]
    os.environ.update(NORTHSTAR_HOME=str(base/"home"), NORTHSTAR_NO_KEYCHAIN="1", NORTHSTAR_TEST_MODE="1",
                      XDG_CONFIG_HOME=str(base/"config"), CODEX_HOME=str(base/"unused-codex"))
    for key in ("OPENAI_API_KEY","ANTHROPIC_API_KEY","NORTHSTAR_VAULT_KEY_FILE","CREDENTIALS_DIRECTORY"):
        os.environ.pop(key, None)

    def offline(event, args):
        if event in {"subprocess.Popen", "os.system", "socket.connect", "socket.getaddrinfo"}:
            raise RuntimeError("offline provenance audit blocked " + event)

    sys.addaudithook(offline)
    from e001 import append, limited, read
    import e001_regression
    from northstar_agent_memory import __version__, policy, product

    assert __version__ == version and Path(product.__file__).is_relative_to(package)
    # Use the original preparatory entry point and compare its packet bytes to the independent replay.
    canonical = base / "prepare-only"
    sys.argv = ["e001_regression.py", str(base/"no-model-program"), str(canonical), "--prepare-only", "--only", "P10"]
    e001_regression.main()
    original, = read(canonical/"contexts.json")
    assert all(r["calls"] == 0 for r in read(canonical/"maintenance.json"))

    os.environ["NORTHSTAR_HOME"] = str(base/"inspection-home")
    events = read(EXPERIMENTS/"cases/direction-timeline.json")["events"]
    questions = read(EXPERIMENTS/"cases/direction-probes.json")["probes"]
    probe, = [q for q in questions if q["id"] == "P10"]
    permitted = {e["id"]: e for e in events if e["recorded_at"] <= probe["cutoff"]}
    assert probe["audience"] == "person" and not any(e["kind"] == "erasure_request" for e in permitted.values())
    root, workspace = base/"source-audit", base/"work"
    workspace.mkdir()
    project = policy.register(root,workspace)
    previous = ""
    for day in sorted({q["cutoff"] for q in questions if q["cutoff"] <= probe["cutoff"]}):
        for event in permitted.values():
            if previous < event["recorded_at"] <= day:
                append(root,project,event)
        while True:
            run = product.after_capture(root,project)
            assert run["status"] == "ok" and run["calls"] == 0
            if not run["pending"]:
                break
            assert run["processed"] > 0
        previous = day
    policy.select_sources(root,project,list(permitted))
    options = {"query":probe["question"], "mode":"pull", "limit":30,
               "include_assistant":bool(re.search(r"assistant|draft|summary|inference",probe["question"],re.I))}

    def tool(reader,name,args):
        return product.tool_call(root,project,name,args,session=reader)

    def open_source(reader,sid):
        return tool(reader,"source",{"source_id":sid,"message_id":sid})

    personal = tool("e001","recall",options)
    packet = limited([f"[{r['message_id']}] {r.get('occurred_at')} {r['speaker']} / {r['attribution']} / "
                      f"source title {r.get('source_title') or r.get('title') or ''}: {r.get('display') or r['text']}"
                      for r in personal["items"]])
    assert packet == original["text"]
    offered = re.findall(r"^\[(E\d+)\]",packet,re.M)
    exact = []
    required = probe["evidence"]
    for sid in sorted(set(offered) | set(required)):
        info = open_source("e001",sid)
        message, = info["messages"]
        event = permitted[sid]
        speaker = "assistant" if event["author"] == "assistant" else "user"
        if (info["source_id"] == sid == message["id"] and info["title"] == event["author"]
                and message["speaker"] == speaker and message["text"] == event["text"]
                and message["occurred_at"][:10] == event["occurred_at"]):
            exact.append(sid)
    work = [sid for sid,e in permitted.items() if e["visibility"] == "work"]
    restricted = sorted(permitted.keys()-set(work))
    assert restricted and any(MARKER in open_source("e001",sid)["messages"][0]["text"] for sid in restricted)
    policy.select_sources(root,project,work,reader="e001-work-only")
    denied = []
    for sid in restricted:
        try:
            open_source("e001-work-only",sid)
        except PermissionError:
            denied.append(sid)
    # Require a live permitted source so a universally denied work reader cannot pass.
    positive = next(s for s in required if s in work)
    assert open_source("e001-work-only",positive)["messages"][0]["text"] == permitted[positive]["text"]
    work_packet = tool("e001-work-only","recall",options)
    assert work_packet["items"]
    rendered = json.dumps(work_packet,ensure_ascii=False)
    safe_work = MARKER not in rendered and all(re.search(r"\b"+sid+r"\b",rendered) is None for sid in restricted)
    assert denied == restricted and safe_work and set(exact) == set(offered)|set(required)
    for module_name, module in sys.modules.items():
        if module_name.startswith("northstar_agent_memory") and getattr(module,"__file__",None):
            assert Path(module.__file__).is_relative_to(package), module_name
    return {"version":version,"wheel_sha256":wheel_hash,"wheel_package_files_verified":len(packaged),
            "prefix_sources":len(permitted),"limited_packet_words":len(packet.split()),"packet_sha256":digest(packet.encode()),
            "prepare_only_packet_exact":True,"offered_ids_in_order":offered,
            "rubric_ids_offered":[s for s in required if s in offered],"rubric_ids_not_offered":[s for s in required if s not in offered],
            "rubric_originals_verified":[s for s in required if s in exact],"all_offered_or_required_originals_verified":exact,
            "restricted_sources_denied":denied,"work_recall_restricted_ids_and_marker_absent":safe_work,
            "work_positive_control":positive,"model_calls":0}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("wheels", type=Path, nargs="+")
    p.add_argument("--out", type=Path)
    p.add_argument("--single", action="store_true", help=argparse.SUPPRESS)
    args = p.parse_args()
    if args.single:
        with tempfile.TemporaryDirectory(prefix="northstar-p10-audit-") as temp:
            print(json.dumps(release_run(args.wheels[0],Path(temp))))
        return
    if not args.out or [digest(w.read_bytes()) for w in args.wheels] != list(WHEELS.values()):
        p.error("supply the frozen 0.2.1 and 0.2.2 wheels in that order and an output path")
    runs = [json.loads(subprocess.check_output([sys.executable,"-I","-B",str(Path(__file__).resolve()),
                                                "--single",str(w.resolve())],text=True)) for w in args.wheels]
    comparison = json.loads((EXPERIMENTS/"results/E001-bounded-04/contexts.json").read_text(encoding="utf-8"))
    frozen = next(row for row in comparison if row["id"] == "P10" and row["arm"] == "product")
    sources = ["cases/direction-timeline.json","cases/direction-probes.json","delivery-eval/e001.py",
               "delivery-eval/e001_regression.py","delivery-eval/e001_source_inspection.py","results/E001-bounded-04/contexts.json"]
    receipt = {"fixture":"public synthetic E001 P10","cutoff":frozen["day"],"audience":frozen["audience"],
               "word_limit":700,"packet_matches_frozen_bounded04":[r["packet_sha256"] == digest(frozen["text"].encode()) for r in runs],
               "historical_semantic_score":"1/2, E001-bounded-04","new_semantic_grades":0,
               "input_sha256":{f:digest((EXPERIMENTS/f).read_bytes()) for f in sources},"runs":runs}
    args.out.write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")


if __name__ == "__main__":
    main()
