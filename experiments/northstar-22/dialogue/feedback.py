"""Reopen synthetic f16 progress spans through the real loopback reader (Windows)."""
import argparse
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import build_opener, ProxyHandler, Request

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from study import save, direction_eval
from fixtures import setup, conversation, goals
from northstar_agent_memory import sessions, reader_ui, policy, reasoning
from northstar_agent_memory.core import vault


def check(root, project, turns, url):
    endpoint, secret = url.split("#")
    assert endpoint.startswith("http://127.0.0.1:")
    local = build_opener(ProxyHandler({}))
    accepted, denied = {}, {}

    def post(name, *, authenticated=True, **args):
        headers = {"Content-Type": "application/json"}
        if authenticated:
            headers["Authorization"] = "Bearer " + secret
        request = Request(endpoint + "api", headers=headers,
                          data=json.dumps(dict(name=name, args=args), ensure_ascii=False).encode())
        try:
            response = local.open(request, timeout=40)
        except HTTPError as exc:
            response = exc
        with response:
            assert response.headers.get("Cache-Control") == "no-store"
            return response.status, json.load(response)

    def ok(name, **args):
        code, data = post(name, **args)
        assert code == 200, (name, code, data.get("error"))
        return data

    def open_span(label, ref, expected, attribution=None):
        data = ok("direction_evidence", source_id="main", ref=ref)
        assert data["text"] == expected, label
        if attribution:
            assert data["attribution"] == attribution
        accepted[label] = dict(version=ref["version"], speaker=ref["speaker"],
                               exact=True, attribution=data.get("attribution"))

    def reject(label, ref, source="main", **extra):
        code, data = post("direction_evidence", source_id=source, ref=ref, **extra)
        assert code in (400, 403) and not set(data) - {"error"}, (label, code)
        assert not any(t in data.get("error", "") for t in sensitive), label
        denied[label] = code

    review = ok("direction", source_id="main")
    topic = review["state"]["coverage"]["排版"]
    first = topic["best"]["result"]
    latest = topic["latest"]["result"]
    replacement = "验收结果通过，十人里有八人读对。"
    sensitive = [turn[1] for turn in turns] + [replacement]
    assert first["speaker"] == latest["speaker"] == "assistant"
    assert first["origin"] == latest["origin"] == "assistant_output"
    assert first["item_id"] != latest["item_id"]
    map_ids = {r["id"] for group in ok("overview")["topics"]
               for section in ("ideas", "questions", "contextual", "passages", "changes")
               for r in group[section]}
    assert {first["item_id"], latest["item_id"]}.isdisjoint(map_ids)
    open_span("best_activity", topic["best"]["activity"], turns[1][1])
    open_span("best_feedback", first, turns[2][1])
    open_span("latest_feedback", latest, turns[6][1])
    open_span("latest_activity", topic["latest"]["activity"], turns[5][1])
    open_span("substring", dict(first, start=first["start"]+2), turns[2][1][2:])
    reject("missing_bearer", first, authenticated=False)
    reject("history", first, as_of="2026-09-01")
    reject("wrong_conversation", first, source="other")
    reject("forged_source", dict(first, source_id="other"), source="other")
    for label, changes in {
        "mixed_item": dict(item_id=latest["item_id"]),
        "mixed_turn": dict(turn_id=latest["turn_id"]),
        "mixed_message": dict(message_id=latest["message_id"]),
        "mixed_role": dict(speaker="user"), "mixed_origin": dict(origin="typed"),
        "bad_version": dict(version=999), "bool_version": dict(version=True),
        "negative": dict(start=-1), "bool_start": dict(start=False),
        "bool_end": dict(end=True), "empty": dict(end=first["start"]),
        "oversize": dict(end=first["end"]+1), "decimal": dict(start=0.0)
    }.items():
        reject(label, dict(first, **changes))

    ok("correct", item_id=first["item_id"], action="replace", expected_version=1, text=replacement)
    reject("old_edition", first)
    if review["suggestion"]:
        reply = ok("respond", source_id="main", offer_id=review["suggestion"]["id"], reply="好")
        assert reply["status"] == "stopped"
    current = ok("direction", source_id="main")["state"]["coverage"]["排版"]["best"]["result"]
    assert current["item_id"] == first["item_id"] and current["version"] == 2
    assert current["speaker"] == "assistant"
    open_span("user_correction", current, replacement, "user_corrected")
    policy.select_sources(root, project, ["other"], reader="r")
    reject("source_revoked", current)
    policy.select_sources(root, project, None, reader="r")
    open_span("after_regrant", current, replacement, "user_corrected")
    policy.set_control(root, project, "read", False, session="r")
    reject("reader_muted", current)
    policy.set_control(root, project, "read", True, session="r")
    with patch.dict(os.environ, NORTHSTAR_DIRECTION="0"):
        reject("direction_disabled", current)
    ok("correct", item_id=current["item_id"], action="retract", expected_version=2)
    reject("retracted", current)
    open_span("independent_feedback", latest, turns[6][1])
    return dict(case="f16", synthetic=True, encrypted=True, transport="loopback HTTP", model_calls=0,
                feedback_excluded_from_map=True, accepted=accepted, denied=denied,
                superseded_offer_stopped=True if review["suggestion"] else None)


def run():
    if not __debug__ or sys.platform != "win32":
        raise RuntimeError("requires Windows and Python assertions")
    for name in list(os.environ):
        if name.startswith(("NORTHSTAR_", "OPENAI_", "ANTHROPIC_", "CODEX_API_")):
            os.environ.pop(name)
    turns = goals()["f16"]
    records = [conversation(turns), conversation([["u", "我想学习写作。"]], "other")]
    sources = [Path(__file__), Path(reader_ui.__file__), Path(sessions.__file__)]
    hashes = {p.name: direction_eval.digest(p) for p in sources}
    with patch.object(reasoning, "interpret", side_effect=AssertionError("unexpected model call")), \
            tempfile.TemporaryDirectory(prefix="ns22-feedback-") as base:
        root, project, _ = setup(Path(base) / "trial", records, plan=False)
        os.environ.pop("NORTHSTAR_REASONING", None)
        os.environ["NORTHSTAR_TRAJECTORY"] = "1"
        assert sessions.trajectory_enabled() and vault.enrolled(root) and not reasoning.allowed(root, project)
        server, url = reader_ui.make_server(root, project, "r")
        with server:
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                report = check(root, project, turns, url)
            finally:
                server.shutdown()
                worker.join(5)
        assert not worker.is_alive()
    assert all(hashes[p.name] == direction_eval.digest(p) for p in sources)
    return dict(report, sources=hashes)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    result = run()
    if args.out:
        save(result, args.out)
    print(len(result["accepted"]), "exact spans,", len(result["denied"]), "denials")
