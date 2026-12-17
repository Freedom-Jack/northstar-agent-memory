"""Integrity and consistency check of the development record, no model, credentials or real profile."""
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from inference import HERE, read
from score import summarize


def main():
    manifest = read("manifest.json")
    for rel, expected in manifest["sha256_lf"].items():
        path = (HERE / rel).resolve()
        assert path.is_relative_to(HERE)
        assert hashlib.sha256(path.read_bytes().replace(b"\r\n",b"\n")).hexdigest()==expected, rel
    print("verified",len(manifest["sha256_lf"]),"files, LF normalized")
    assert read("scores.json")==summarize()
    packets = read("baseline/packets.json")
    alignment = read("baseline/links.json")["cases"]
    assert len(packets)==len(alignment)==20
    for qid, alternatives in packets.items():
        assert alignment[qid]["pool"]["keys"] == alignment[qid]["pool"]["views"]
        assert [p["id"] for p in alternatives["views"]] == alignment[qid]["pool"]["keys"]
        for items in alternatives.values():
            assert len(items)<=2
            for v in items:
                assert len(json.dumps(v, ensure_ascii=False, separators=(",",":")))<=450
    cases = read("baseline/focus.json")["cases"]
    assert len(cases)==20
    assert len({(c["request"],c["answer"]) for c in cases.values()})==3
    assert cases["f01"]["input"]["production"] == cases["f02"]["input"]["production"]
    assert cases["f01"]["input"]["ordinary"] != cases["f02"]["input"]["ordinary"]
    product = read("baseline/storage.json")["product"]
    assert product["before"] == product["history"]
    assert product["after"] == product["undo"] == product["restore_pre_delete"]
    for k in ("forgotten","forgotten_history","guest","guest_history","restore_guest","restore_post_delete"):
        assert not any(product[k].values())
    assert product["withdraw"]["original_access"] and not product["withdraw"]["pull"]
    assert product["stale_edit_blocked"] and product["muted"]["status"]=="read_off"
    host = read("host-receipts.json")
    assert all(host["correction"]["checks"].values()) and all(host["restart"]["checks"].values())
    assert not host["native"]["native_capture_verified"]
    assert len(host["binding"][1]["hooks"])==4
    print("source budgets, paired endings, model inputs, scores, controls and host receipts checked")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("verification requires assertions")
    main()
