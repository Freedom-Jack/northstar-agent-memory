"""Review recorded upgrade observations. Only the scoring process sees these expectations."""
import argparse
import json
from pathlib import Path


def score(folder):
    def log(phase):
        entries = {}
        for line in (folder/(phase+".jsonl")).read_text(encoding="utf8").splitlines():
            name, value = next(iter(json.loads(line).items()))
            if not name.startswith("_"):
                entries[name] = value
        assert entries["runtime"]==entries["runtime_end"], "a source tree changed during a probe"
        return entries

    earlier = log("create")
    upgrade = log("upgrade")
    reopen = log("reopen")
    rollback = log("rollback")
    migrated = log("migrated-probes")
    fresh = log("fresh-probes")
    assert upgrade["runtime"]==reopen["runtime"]==migrated["runtime"]==fresh["runtime"]
    assert earlier["runtime"]==rollback["runtime"]

    def choices(rows, *targets):
        return len(rows)==len(targets) and all(sum(word in text for text in rows)==1 for word in targets)

    today = ("刻号铝牌","排队的人直接进","平日留出")
    original = ("因为便宜","周末留出","平日留出")
    hold = {"items":[],"status":"read_off"}
    result = {
        "baseline":choices(earlier["3B"],*original),
        "unreviewed":upgrade["before_status"]=="maintenance_pending" and not upgrade["before_maintenance"],
        "review":upgrade["maintain"]["rechecked"]==6 and upgrade["maintain"]["calls"]==0,
        "repeat":not any(upgrade["repeat"].get(k) for k in ("pending","processed","rechecked","items","calls")),
        "observed":choices(upgrade["after"]["current"],*today) and not upgrade["after"]["stale"],
        "new_evidence":set(upgrade["after"]["new"])=={"pull","push","resume","compare","handoff","pool"},
        "rebuild":choices(upgrade["rebuilt"],*today),
        "guest_earlier":choices(upgrade["guest_earlier"]["current"],today[2]) and not upgrade["guest_earlier"]["stale"],
        "guest_later":choices(upgrade["guest_later"]["current"],*today[:2]) and not upgrade["earlier_ids_leaked"],
        "read_off":upgrade["guest_read_off"]==hold,
        "revoked":all(choices(upgrade[k],today[2]) for k in ("revoked","revoked_after")),
        "partial_before_later":choices(upgrade["earlier_only"],*original),
        "partial_before_earlier":choices(upgrade["later_only"],*today[:2]),
        "paused":upgrade["pause_status"]=="maintenance_pending" and not upgrade["pause_pending"]
                 and upgrade["pause_maintain"]["status"]=="paused",
        "filtered_again":choices(upgrade["split_one"],*today[:2]) and choices(upgrade["split_two"],*today),
        "purge":choices(upgrade["after_forget_rebuilt"]["current"],today[2])
                and not upgrade["after_forget_rebuilt"]["stale"] and choices(reopen["purge"],today[2]),
        "stale_restore":upgrade["restore_pre_over_changed_quarantined"] and upgrade["stale_read"]==hold,
        "purged_restore":upgrade["older_restore_quarantined"] and reopen["purged_restore_read"]==hold,
        "reopen":all(choices(reopen[k],*today) for k in ("home/data","filtered","partial","post-restore")),
        "old_code":choices(rollback["pre"],*original) and choices(rollback["post"],*today),
    }
    for key in ("reauthorized","late_enable_earlier_immediate","late_enable_later_immediate",
                "late_enable_earlier","late_enable_later","pause_done","split_done"):
        result[key] = choices(upgrade[key],*today)
    expected = {"cello":["felt pads"],"puppet":[],"later-choice":["不能烧制"],
                "quotation":["蓝色"],"speech":["number the compost"],"combined":["刻号铝牌"]}
    checks = {key:choices(migrated[key],*targets) and migrated[key]==fresh[key]
              for key,targets in expected.items()}
    return dict(old=earlier["runtime"],runtime=upgrade["runtime"],checks=result,
                upgraded_equals_fresh=checks,current=upgrade["after"],after_forget=upgrade["after_forget_rebuilt"])


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    result = score(parser.parse_args().output)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    raise SystemExit(int(not all(value for k in ("checks","upgraded_equals_fresh") for value in result[k].values())))
