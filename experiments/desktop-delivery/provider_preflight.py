"""Exercise the real Codex CLI's subscription check without issuing a model request."""
import argparse
import json
import os
from pathlib import Path
import platform
import subprocess
import tempfile

from northstar_agent_memory import config
from northstar_agent_memory.models.harness_codex import require_codex_subscription
from northstar_agent_memory.models.port import NoCredentials


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("binary",type=Path)
    p.add_argument("receipt",type=Path)
    args=p.parse_args()
    if args.receipt.exists():raise FileExistsError(args.receipt)
    with tempfile.TemporaryDirectory(prefix="northstar-login-check-") as folder:
        base=Path(folder)
        os.environ["NORTHSTAR_HOME"]=str(base/"profile")
        cfg=config.load()
        cfg.setdefault("harness", {})["isolate_codex_config"] = True
        version=subprocess.check_output([args.binary,"--version"],text=True,stderr=subprocess.DEVNULL).strip()
        require_codex_subscription(cfg,args.binary)
        isolated=base/"codex"
        isolated.mkdir()
        os.environ["CODEX_HOME"]=str(isolated)
        outcomes={}
        for mode in ("no_login","saved_api_key"):
            if mode=="saved_api_key":
                (isolated/"auth.json").write_text(json.dumps({
                    "auth_mode":"apikey","OPENAI_API_KEY":"synthetic-northstar-nonbillable-key"
                }),encoding="utf-8")
            try:
                require_codex_subscription(cfg,args.binary)
            except NoCredentials:
                outcomes[mode]="refused"
            else:
                raise AssertionError(f"unexpected subscription acceptance: {mode}")
        receipt={"platform":platform.platform(),"version":version,"active_local_chatgpt_login":"accepted",
                 "isolated_negative_controls":outcomes,"model_requests":0,"credential_values_saved_to_receipt":False}
        args.receipt.write_text(json.dumps(receipt,indent=2),encoding="utf-8")
        print(receipt)


if __name__=="__main__":
    main()
