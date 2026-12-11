"""Summarize all three prospective waves, avoiding a pooled IID confidence claim."""
import json
import statistics
from pathlib import Path

HERE = Path(__file__).resolve().parent
WAVES = ("candidate-01","NS-D2-candidate-02","NS-D3-candidate-03")


def lines(path):
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]


def summarize(wave):
    folder = HERE/"evidence"/wave
    scores = json.loads((folder/"scores.json").read_text(encoding="utf-8"))
    contexts = lines(folder/"contexts.jsonl")
    answers = lines(folder/"answers.jsonl")
    results = {}
    for arm,grade in scores["summary"].items():
        input_rows = [r for r in contexts if r["arm"] == arm]
        answer_rows = [r for r in answers if r["arm"] == arm]
        if len(input_rows) != 12 or len(answer_rows) != 12:
            raise ValueError("incomplete prospective arm")
        ctx = {r["id"]:r for r in input_rows}
        outcome = [r for r in scores["results"] if r["arm"] == arm]
        controls = [r for r in outcome if r["category"] != "helpful"]
        results[arm] = {
            "answers_correct":grade["correct"], "answer_wilson95":grade["correct_wilson95"],
            "helpful_evidence":grade["groups"]["helpful"]["passed"],
            "empty_helpful":sum(r["category"]=="helpful" and not ctx[r["id"]]["text"] for r in outcome),
            "unnecessary_disclosures":sum(bool(ctx[r["id"]]["text"]) for r in controls),
            "control_answers_wrong":sum(not r["answer_correct"] for r in controls),
            "out_of_scope_or_future":sum(not r["scope_time"] for r in outcome),
            "repeated_citation_ids_within_packet":sum(len(r["message_ids"])-len(set(r["message_ids"])) for r in input_rows),
            "context_estimated_mean":round(statistics.mean(r["context_tokens_estimate"] for r in input_rows),2),
            "model_input_tokens_including_cache":sum(sum(r["usage"][k] for k in ("input_tokens","cache_read_tokens","cache_write_tokens")) for r in answer_rows),
            "model_output_tokens":sum(r["usage"]["output_tokens"] for r in answer_rows),
            "latency_median_s":round(statistics.median(r["latency_s"] for r in answer_rows),3),
            "all_prefix_maintenance_s":round(sum(r["stats"].get("maintenance_s",0) for r in input_rows),3),
            "all_retrieval_s":round(sum(r["stats"].get("retrieval_s",0) for r in input_rows),3),
            "api_usd":sum(r["cost_usd"] for r in answer_rows),
        }
    return results


def main():
    waves = {name:summarize(name) for name in WAVES}
    slots = ("decision","chinese_reference","parallel_english_reference","supersession","independent_question",
             "misleading_context","explicit_no_read","unresolved_question","goal_change","planned_event",
             "letters_control","assistant_advice")
    individual = [r for name in WAVES for r in json.loads((HERE/"evidence"/name/"scores.json").read_text(encoding="utf-8"))["results"]]
    totals = {}
    for arm in next(iter(waves.values())):
        outcomes = [w[arm] for w in waves.values()]
        correct = [o["answers_correct"] for o in outcomes]
        totals[arm] = {"answers_correct_out_of_36":sum(correct),"helpful_evidence_out_of_24":sum(o["helpful_evidence"] for o in outcomes),
                       "unnecessary_disclosures_out_of_12":sum(o["unnecessary_disclosures"] for o in outcomes),
                       "graded_calls":36,"leave_one_wave_out_accuracy_range": [round((sum(correct)-x)/24,3) for x in (max(correct),min(correct))]}
        # All three worlds preserve the numbered probe design. Remove a complete
        # prompt family, including all three lexical variants, in each sensitivity check.
        leave_one = {}
        for n,slot in enumerate(slots,1):
            kept = [r for r in individual if r["arm"]==arm and int(r["id"][1:])!=n]
            if len(kept)!=33:raise ValueError("incomplete family ablation")
            leave_one[slot] = sum(r["answer_correct"] for r in kept)
        totals[arm]["leave_one_probe_family_out_correct_of_33"] = leave_one
    record = {"first_look_only":True,"waves":waves,"descriptive_totals":totals,
              "uncertainty":"Per-wave Wilson 95% assumes independent items. Histories are shared within waves. Later candidates adapt to earlier failures. The leave-one-wave-out range is sensitivity, not a confidence interval. No pooled IID interval."}
    (HERE/"evidence"/"prospective-summary.json").write_text(json.dumps(record,indent=2),encoding="utf-8")
    print(json.dumps(totals,indent=2))


if __name__ == "__main__":
    main()
