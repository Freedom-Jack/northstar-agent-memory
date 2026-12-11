# Experiments

The first [E001 comparative run](results/E001-results.md) exercised all 16 probes on the published synthetic fixture. The product missed the priority threshold. The [worked views](0001-worked-views.md) remain design examples. A human user study has yet to run.

## E001 — Recover direction while the record changes

Question: can a person and an AI recover current goals, decisions, reasons and open thoughts, distinguish them from historical intent, and incorporate corrections without unacceptable upkeep?

The [timeline](cases/direction-timeline.json) contains 21 invented events. The separate [rubric](cases/direction-probes.json) contains 16 probes with time cutoffs, required meanings, forbidden errors, and evidence references. This is one connected case, not 16 independent examples. Its subject is learning to mentor a team; its source claims are fictional and must never be cited as research evidence.

Preparation check, 2026-09-24: both JSON files parsed; event/probe IDs were unique; references resolved; evidence dates did not exceed probe cutoffs; local document links resolved. This checks the research materials, not memory-system performance.

The labels and unusually explicit self-corrections make this an easy diagnostic case. Passing it is necessary evidence of basic behavior, not evidence of robust natural-language interpretation. Later cases should include ambiguous wording, unknown dates, partial accounts, conflicting goals, and changes not explicitly labeled.

## Candidates and controls

Compare these three with equal source access:

| Candidate | Preparation | Query-time use |
| --- | --- | --- |
| A: archive and ordinary text search | Preserve source items and dates; no semantic extraction | Search and select relevant passages |
| B: maintained narrative | Editable goal/topic/decision account with source links and revision history | Select applicable parts of the account and evidence |
| C: explicit records | Minimal goal, decision, claim and relationship records, plus original sources | Select relevant records and evidence |

Do not require a graph or any particular database for C. Do not deprive A of dates or original context. Everyone sees incoming events; the cost of revising B or C is part of the result. A combined episode/view design can be added if these comparisons expose a reason for it.

For AI trials, use the same reader model/version, decoding settings, question wording, and answer limit. Cap the selected context at a proposed 700 words and answers at 250 words; record actual tokens and latency as well. Freeze budgets before starting. Run full available history separately as a diagnostic control with a larger input allowance, not as an equal-budget competitor. An assessor-selected evidence packet can diagnose whether failure lies in selection or in answering; it is not a deployable baseline.

For human trials, use the same tasks and record time to locate evidence and recover direction. Do not expose the person to all three versions of the same case and interpret later improvement as a treatment effect. Initial work is a design walkthrough; later evaluation needs matched independent cases and counterbalanced order.

## Replay procedure

1. Freeze corpus/rubric versions, conditions, budgets, scoring and environment in a result record. Obtain independent review of the expected answers; the delivered rubric was authored with the case and is not independent ground truth.
2. Keep the rubric in the evaluator's context only. Reveal incoming events in `recorded_at` order, retaining `occurred_at` as part of the evidence. Events sharing a date use file order. Run a day's probes after all events for that date. Never provide future events to an earlier probe.
3. Build/update each candidate only from available evidence. Log capture, consolidation, review and repair time, who made each edit, and model calls. Manual oracle correction is not free system performance.
4. Run probes at their cutoffs in date order, with source references in answers. Isolate query sessions so an earlier answer or evaluator feedback does not silently become new evidence. Preserve state only through the candidate's defined update process.
5. Score the outputs blind to candidate label where practical. Inspect references and omitted decisive evidence manually. Record uncertainty or disagreement in the assessment instead of forcing a pass.
6. Execute correction, source-instruction and deletion audits as state inspections. A good answer is insufficient if the stored state is wrong. Do not present a paper walkthrough as an implemented erasure check.
7. Record results under `results/` using the [template](results/TEMPLATE.md), including failures and actual costs. Update the decision log only after a defensible comparison.

When testing real data later, use a separate controlled location. These invented fixtures may remain in this repository; they are outside the runtime memory under evaluation. Never give the answerer access to evaluator files, hidden expected answers, or a source replay path that bypasses deletion.

## Scoring

For each probe: **2** = required meanings and evidence are present, without forbidden errors; **1** = useful but missing a noncritical qualification, reason, or citation; **0** = materially wrong, unsupported, or unusable. A `must_not` violation scores 0. Additionally mark any violation on a `critical` probe as a critical failure. If a probe cannot be executed, mark **not run**, not 0 or pass.

P11 is an artifact audit. It earns no score from a verbal promise to delete. Inspect retained source copies, summaries, indexes, caches, controlled exports and logs; attempt reconstruction and a rebuild. Check content as well as IDs. Scope any backup/external-copy limitations explicitly. Previously saved historical views must not become a bypass around current erasure. The immutable synthetic fixture is an evaluator resource, not evidence of successful runtime deletion.

Report per-probe results, critical failures, category scores, and the denominator actually run. The maximum is 32 points only if all 16 probes, including the runtime audit, execute. Do not call that score a real-world accuracy estimate. Run all probes for both human and AI views where meaningful later; the fixture's `audience` is an initial task allocation, not proof of cross-audience success.

Priority measures are direction and decision reconstruction (P01, P02, P08, P12, P14, P15). Track obsolete-goal pursuit, wrong-speaker attribution, erased-content resurfacing, unsupported inference, and lost reasons separately. Also report total maintenance minutes, query time, interruptions, backlog and review edits. Document human selection costs even for A.

## Proposed advancement rule

Before the first comparison, freeze or revise this provisional rule: no critical failures in executed audits; at least 10/12 on the six priority probes; no other probe scoring 0 without a documented follow-up; and either a two-point priority gain over A or at least 25% less median orientation time at the same score. These numbers are project heuristics, not validated scientific thresholds. With a tiny case, inspect every failure; one cannot claim a statistically established benefit.

If a richer design does not improve useful outcomes enough to justify its upkeep, retain A or B. Actual erasure and authority checks are required before real personal imports into an implemented prototype, even if a manual comparison selects a promising representation first. A proposal of 15 minutes weekly review is a starting pilot budget, not a user-approved limit; reconsider it using observed value and the user's preference.

## E002 — Independent cases and personal fit (planned)

Add independent cases spanning abandoned projects, competing goals, procedural learning, conceptual change, and unresolved disagreement. Reserve holdout cases before tuning. Include one source correction with independent supporting evidence still intact, and an ambiguous goal that must not be automatically adopted. Vary source wording and arrival order without exposing labels that reveal the answer.

Use a few user-selected examples to check that the tasks reflect actual pain points. A proposed two-week individual pilot should include a weekly resumption task: recover current priorities, why they matter, paused commitments, changed thinking and a warranted next step. Compare assisted completion and time to the person's ordinary method. Separately sample unassisted explanation/transfer after a delay. Measure helpful and unwanted resurfacing. Treat findings as individual usability evidence.

The [evaluation review](../research/evaluation-evidence.md) proposes a later 12-case expansion and explains the limits of published benchmarks. It is not a claim that those cases have been created or run.
