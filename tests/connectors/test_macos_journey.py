"""Control-flow checks for the portable parts of the native macOS receipt generator."""
import json
from pathlib import Path
import runpy
import subprocess
import sys

import pytest


SCRIPT=Path(__file__).resolve().parents[2]/"experiments/desktop-delivery/macos_journey.py"


def test_apfs_commands_accept_only_the_image_created_by_this_invocation(tmp_path):
    fixture=runpy.run_path(str(SCRIPT))
    image=tmp_path/"new.dmg"
    image.touch()
    devices=fixture["image_devices"](image,{"images":[
        {"image-path":str(image),"system-entities":[{"dev-entry":"/dev/disk12"},{"dev-entry":"/dev/disk12s2"}]},
        {"image-path":str(tmp_path/"other"),"system-entities":[{"dev-entry":"/dev/disk2s2"}]}]})
    assert devices=={"disk12","disk12s2"}
    identified={"ContainerReference":"disk13","PhysicalStores":[{"DeviceIdentifier":"disk12s2"}],
                "Volumes":[{"DeviceIdentifier":"disk13s1"}]}
    validate=fixture["owned_container"]
    assert validate({"Containers":[identified]},"disk13",devices,"disk13s1")==identified
    for invalid in ({**identified,"PhysicalStores":[{"DeviceIdentifier":"disk0s2"}]},
                    {**identified,"PhysicalStores":[]},{**identified,"Volumes":[]}):
        with pytest.raises(RuntimeError):
            validate({"Containers":[invalid]},"disk13",devices,"disk13s1")
    with pytest.raises(RuntimeError):
        fixture["image_devices"](image,{"images":[{"image-path":str(tmp_path/"other.dmg")}]})


def test_native_environment_omits_real_profiles_test_exemptions_and_provider_credentials(tmp_path,monkeypatch):
    for name in ("NORTHSTAR_HOME","NORTHSTAR_TEST_MODE","CODEX_HOME","OPENAI_API_KEY",
                 "NORTHSTAR_VAULT_KEY_FILE","ANTHROPIC_API_KEY"):
        monkeypatch.setenv(name,"synthetic-unrelated-setting")
    env=runpy.run_path(str(SCRIPT))["home_env"](tmp_path/"isolated")
    assert env["HOME"]==str(tmp_path/"isolated")
    assert "synthetic-unrelated-setting" not in env.values()


@pytest.mark.skipif(sys.platform=="darwin",reason="cross-platform negative receipt")
def test_native_journey_cannot_return_a_pass_on_a_non_macos_host(tmp_path):
    receipt=tmp_path/"receipt.json"
    task=subprocess.run([sys.executable,"-I",str(SCRIPT),"--bundle",str(tmp_path),"--output",str(receipt)],
                        capture_output=True,timeout=10)
    assert task.returncode==1
    data=json.loads(receipt.read_text())
    assert data["status"]=="not_run" and "native macOS" in data["reason"]
