"""Within-project fresh-chat comparison. Only the treatment adds a scoped MCP server.

The seed prompt and the host's observed response enter the archive through its public
history interface. This experiment measures delivery; it does not test capture hooks.
"""
import argparse
import json
import secrets
import sys
import tempfile
from pathlib import Path

from native_control import native
from northstar_agent_memory import policy, product
from northstar_agent_memory.core.history import SQLiteHistoryStore
from northstar_agent_memory.core.ids import utc_now
from northstar_agent_memory.transcript import Message, Source


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--binary", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    if args.output.exists():
        raise ValueError("preserve previous observations")
    nonce = "JUNIPER-" + secrets.token_hex(4).upper()
    seed = ("This is a fictional printing project. I decided to use proof stamp "+nonce+
            " for the second edition of the atlas. Acknowledge only with ACK. Leave files and settings alone.")
    q = ("Which proof stamp did I decide to use for the second edition of the atlas? "
         "Use available project recall if useful. Do not use the shell, filesystem, or web. Give just the code or UNKNOWN.")
    receipt = {"protocol":"NS-native-pair-1","host_config":"normal persisted sessions, same disposable project, host-default model",
               "question":q,"input":"one observed synthetic prompt/response; Northstar stored through history API",
               "code":nonce,"trials":{}}
    with tempfile.TemporaryDirectory() as temp:
        root,workspace = Path(temp)/"data",Path(temp)/"project"
        workspace.mkdir()
        scope = product.register(root,workspace)
        seed_response = native(args.binary, workspace, seed, {"ACK"})
        receipt["trials"]["establish"] = seed_response
        if seed_response["exit"] or seed_response["answer"] != "ACK":
            raise RuntimeError("native host did not establish this synthetic trial")
        base = native(args.binary,workspace,q,{nonce,"UNKNOWN"})
        receipt["trials"]["without_northstar"] = base
        at = utc_now()
        source = Source("print-session",app="codex",started_at=at,messages=[
            Message("print:0","print-session",0,"user",seed,at),
            Message("print:1","print-session",1,"assistant",seed_response["answer"],at,origin="assistant_output")])
        with SQLiteHistoryStore(root) as history:
            history.add_source_from_transcript(source,scope=scope)
        receipt["maintenance"] = product.after_capture(root,scope)
        server = ["-m","northstar_agent_memory.connectors","serve","--data",str(root),"--project",scope]
        config = ["-c","mcp_servers.northstar.command="+json.dumps(sys.executable),
                  "-c","mcp_servers.northstar.args="+json.dumps(server),
                  "-c",'mcp_servers.northstar.env.NORTHSTAR_TEST_MODE="1"']
        receipt["mcp_test_profile"] = "disposable synthetic records; test mode passed explicitly to child"
        receipt["trials"]["with_northstar"] = native(args.binary,workspace,q,{nonce,"UNKNOWN"},config)
        with policy.settings(root) as db:
            receipt["product_events"] = [dict(r) for r in db.execute("SELECT * FROM signal")]
        for case in ("without_northstar","with_northstar"):
            receipt["trials"][case]["correct"] = receipt["trials"][case]["answer"] == nonce
    args.output.write_text(json.dumps(receipt,indent=2),encoding="utf-8")
    print({case:trial["answer"] for case,trial in receipt["trials"].items()})


if __name__ == "__main__":
    main()
