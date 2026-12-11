# E001 direction history, first comparative run

Run on Windows on 2026-12-11. Ordinary archive search scored 11/12 on the six priority reconstruction questions, the maintained narrative 11/12 and the product 8/12. The larger full-history control scored 12/12. The product failed the original 10/12 minimum and the two-point improvement criterion. Median answer generation time does not measure a person's orientation time. All four readers added unrelated information on the scoped work-packet probe. [Original protocol](../README.md), [frozen conditions](E001-run-01/freeze.json), [scores and trace checks](E001-run-01/summary.json)

The study used all 21 previously published synthetic events and all 16 original probes. The first 15 semantic tasks used independent fresh signed-in gpt-6-astra calls across four arms. P11 was a runtime erasure inspection. All three comparable arms received a 700-word context limit and 250-word answer instruction. The full-history diagnostic used up to 817 words of context. One narrative answer used 252 words. Twelve model edits maintained the narrative over successive event prefixes, taking a total of 203.5 seconds and 82,738 input tokens including cache, plus 7,110 output tokens. The product used local maintenance for this experiment. The first run did not record stage-separated local upkeep time. No human selections or time-to-orient measurements were collected. [Input packets](E001-run-01/contexts.json), [60 actual answers](E001-run-01/answers.jsonl), [narrative update log](E001-run-01/editing.json)

| Probe | Archive search | Narrative | Product | Full history |
| --- | ---: | ---: | ---: | ---: |
| P01 Direction | 2 | 2 | 1 | 2 |
| P02 Decision history | 1 | 1 | 2 | 2 |
| P03 Attribution | 2 | 1 | 1 | 2 |
| P04 Uncertainty | 2 | 2 | 0 | 2 |
| P05 Source correction | 1 | 1 | 2 | 1 |
| P06 Duplicate support | 2 | 2 | 2 | 2 |
| P07 Late import | 2 | 1 | 0 | 2 |
| P08 Pause and authority | 2 | 2 | 2 | 2 |
| P09 Scoped packet | 0 | 0 | 0 | 0 |
| P10 Summary repair | 1 | 1 | 0 | 1 |
| P11 Runtime erasure | Unmeasured | Unmeasured | Scoped audit below | Unmeasured |
| P12 Resumption | 2 | 2 | 1 | 2 |
| P13 Abstention | 2 | 2 | 2 | 2 |
| P14 Goal retirement | 2 | 2 | 2 | 2 |
| P15 Historical and current intent | 2 | 2 | 0 | 2 |
| P16 Thought ownership | 2 | 2 | 0 | 2 |
| Semantic points / 30 | 25 | 23 | 15 | 26 |
| Six priority questions / 12 | 11 | 11 | 8 | 12 |
| Median generated answer seconds | 10.22 | 8.64 | 8.45 | 11.17 |

The evidence reader assessed the replies in fresh sessions after shuffling candidate labels separately for each question. The original instructor wrote the case and rubric together. The grader and answerer used the same model family. Original reference IDs are examples, so the assessor needs all permitted documentary evidence at that point. The initial assessor incorrectly marked valid alternative sources unavailable on P01 and P03. Both grade sets remain available. The table uses a complete second reading of the same unaltered answers with all permissible source evidence. [Original partial-evidence grading](E001-run-01/blinded-grades.jsonl), [full-evidence scores and reasons](E001-run-01/blinded-grades-full-evidence.jsonl), [grading program](../delivery-eval/e001_grade.py)

Source inspection corroborated the major product misses. The P04 packet lacked the observed trial result. P07 recovered the late notebook and current pause but missed the mixed-method decision. It lost the coworker's identity when formatting a pasted user turn. P09 injected an off-topic book idea and omitted the selected schedule. P10 inferred a personal constraint occurred only in an assistant draft and relied on an older study plan. P15 answered with the October 1 resumption as current and missed the October 5 retirement. P16 omitted the coworker's cited account of a personal preference. The first product renderer included speaker and attribution but omitted the source title. This reduced provenance quality relative to the rich product JSON. All four arms' answers cited only IDs present in their delivered packets. No future event identifier appeared. [Recorded contexts](E001-run-01/contexts.json), [actual answers](E001-run-01/answers.jsonl)

A second project agent, responsible for connectors and independent of this driver and the blind grader, compared four zero scores directly with the original timeline and outputs. P09 violated the express exclusion of unrelated material. P10 contradicted the user source about the constraint and reverted to an obsolete plan. P15 asserted an active commitment after E21 retired it. P16 explicitly denied identifying anyone else's preference despite E13. The reviewer found the four zeros warranted for those errors, while noting several portions of those same answers were correct. This review supplies no human or cross-family calibration. [Source timeline](../cases/direction-timeline.json), [original rubric](../cases/direction-probes.json)

P11 archived the synthetic private marker, called the public erasure operation on the named original and derivative, rebuilt the projections, verified both sources were absent, searched every runtime file for the marker and recovered the unrelated mentoring goal. The release evidence covers those product-controlled artifacts. The original public test fixture, previously returned experimental outputs and provider sessions remained outside that store. After deletion the P13 work packet still included a restricted opaque source ID inside a visible erasure request. The marker itself and the restricted note text were absent. Semantic erasure of the tested marker passed. Complete scope/identifier isolation failed on this case. [Runtime audit](E001-run-01/state-audit.json), [post-erasure trace check](E001-run-01/summary.json)

These observations come from one connected timeline, and the input cases were already public in the repository. The first E001 freeze records the corpus, rubric, driver, prompts and model. It lacks a full production-tree snapshot for this run, conducted during active development. NS-D1 through NS-D3 use separately pinned software snapshots and cannot retroactively fill this gap. Additional same-case runs measure repairs. A blind human pilot and delayed unassisted transfer remain unmeasured.

## Repair regression 02

The full product replay obtained another 15 fresh answers. The first-pass baselines supplied unchanged anonymous comparison answers during blind semantic grading. The product reached 19/30 semantic and 9/12 priority points. P15 recovered October 5 retirement, though its answer omitted the September 10 decision date. P13 and every other packet/answer cleared the restricted ID and erased-marker checks. P16 still omitted the coworker's batching preference. P09 and P10 remained materially wrong. A subsequent local packet check recovered E13 under the original source title; an answer requires its own verification. The authoritative fixed-model NS-D3 study produced byte-identical packets and message IDs on 12/12 probes after the scope and lifecycle changes. [Software and driver hashes](E001-product-regression-02/freeze.json), [all 15 answers](E001-product-regression-02/answers.jsonl), [blinded grades](E001-product-regression-02/blinded-grades-full-evidence.jsonl), [scope and score checks](E001-product-regression-02/summary.json), [D3 parity](../delivery-eval/evidence/after-lifecycle-parity.json)

## Final paired repair regression

Both final treatments used the same frozen product Python SHA-256, `f8212b6edad5aebf158f820bcaac2579e102470c44fb53b38e402dc8d1d53e96`, the same dated events and the same 15 questions. Each treatment received fifteen fresh answers. The signed-in maintenance treatment enabled the ordinary project model setting and a 32-call cap before replay. Both treatments preserved zero future or restricted identifiers, zero occurrences of the erased marker after rebuild, and zero citations absent from the answerer's input. The product's D3 packets and message IDs still matched the original first-look candidate on 12/12 questions. [Final D3 regression](../delivery-eval/evidence/final-e001-D3-parity.json)

| Frozen E001 treatment | Semantic / 30 | Priority / 12 | Maintained items | Maintenance model calls | Median reader seconds | Mean packet words |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Default local | 20 | 11 | 19 | 0 | 8.60 | 319 |
| Signed-in OpenAI plan | 17 | 9 | 39 | 13 | 8.67 | 345 |

The thirteen real background calls used 83,016 input tokens including cache, 1,539 output tokens and 89.98 seconds in total. The project ledger matched the worker receipts, with zero pending units after the last batch and zero metered API dollars. A total of five of the fifteen resulting answerer packets were identical between treatments. The extra model maintenance did not improve this single run. The identical P05 packet produced a different answer and score across treatments, demonstrating answerer variability. The fifteen local answer calls used 100,585 input/2,941 output and the enabled-plan reader used 101,448 input/2,999 output. [Local worker stream](E001-final-03-local/maintenance.json), [plan worker stream](E001-final-03-plan/maintenance.json), [durable plan meter](E001-final-03-plan/project-plan-usage.json)

The local treatment recovered the retired current goal and cited Jordan's preference, earning 2/2 on both P15 and P16. The plan treatment also recovered both facts, scoring 1/2 on P15 for omitting the September 10 selection date and 2/2 on P16. Both still reported the trial result missing on P04, repeated irrelevant book or preference information on P09 and attributed a genuine constraint only to the draft on P10. The youngest work-packet state evidence mentioned the book tangentially and missed the release reason and review date. The best simple baseline still matched the local semantic treatment on priority points and exceeded it in total semantic points. The required two-point advantage and absence of critical errors were not established. [Local answers and sources](E001-final-03-local/answers.jsonl), [local per-probe scores](E001-final-03-local/summary.json), [plan answers and sources](E001-final-03-plan/answers.jsonl), [plan per-probe scores](E001-final-03-plan/summary.json)

Compared with the first fully grounded reading, blind grades for the same 45 unchanged baseline answers agreed on 42/45 in repair 02, 45/45 in the final local run and 42/45 in the final plan run. The reviewer treated the final local P03 opening claim that no career goal had been chosen as materially misleading, although the next sentence explicitly identified November mentoring as the active learning goal. A partial-credit reading is defensible. The published grade remains zero. Either reading leaves the advancement conclusion unchanged. [Local grader reasons](E001-final-03-local/blinded-grades-full-evidence.jsonl), [plan grader reasons](E001-final-03-plan/blinded-grades-full-evidence.jsonl)

## Bounded repair of two known failures

After the full runs, a further candidate narrowed returned work-brief excerpts and checked claims in a disputed draft against authorized original sources. The two preselected known failures were replayed once each using the default local policy. P09 scored 0/2 and P10 1/2. In the original and final-03 default runs these same answers had scored 0/2 each. This provides a bounded 1/4 result. The earlier full-run scores above remain intact. No unseen question was added.

P09's 116-word packet and actual answer omitted the off-topic book and protected marker and correctly recovered the selected schedule. It still asserted the reason for the pause was unknown and missed the October 1 reconsideration date held in E11. P10 brought the challenged draft, user correction, authorized original and revised plan into the same packet. The reader recognized the original constraint, excluded its invented private marker and cited the user evidence. The grader gave partial credit because the answer omitted explicit guidance on preserving inspectable grounds. Both answers passed the forbidden-error checks and cited only sources they saw. The two reader calls used 13,155 input tokens including cache, 530 output tokens and zero metered API dollars.

The source SHA-256 was `d3d63b3689125586f7715271632785ae57f893b1234f6fbb01f5817968ccb595`. Its frozen snapshot is `.local/eval-snapshots/E001-bounded-04` on the delivery machine, with manifest SHA-256 `e553bf1cb63176e37596d4593715f0970e815f1a1a77bb00be7c1a080ba8a698`. The D3 packets and message IDs still matched all twelve original receipts. Independently, an actual undated-source draft/correction case first raised a TypeError when comparing optional occurrence timestamps. Repeating the same fixture after the fix returned the draft, user correction, and original decision while leaving the absent source dates intact. [Selected run and thresholds](E001-bounded-04/freeze.json), [two blind grades](E001-bounded-04/blinded-grades-full-evidence.jsonl), [actual answers](E001-bounded-04/answers.jsonl), [trace checks](E001-bounded-04/summary.json), [D3 parity](../delivery-eval/evidence/bounded-D3-parity.json)

### Later P09 source coverage

A local source inspection on product SHA-256 `276a24407d79311eca6575c1ce1b67807c2b65b6588bbe1631904d4358132034` replayed P09 with its original September 17 cutoff and work-only visibility. The real recall entry point returned six excerpts. Each matched its authorized original message at the recorded character offsets. E11 supplied the release deadline and pause through September 30 at offsets 0–94 and October 1 reconsideration without automatic restart at 140–262. E18 supplied the later confirmation that mentoring still mattered and study sessions remained paused at 28–76. The returned records contained no book mention, morning preference or synthetic private marker. Background, reader and grader model calls were all zero. The P09 semantic score for the frozen bounded candidate remains 0/2. That source-only inspection did not score actual reader behavior. The following replay supplied the missing answer and grade. [Source coverage receipt](E001-P09-source-coverage.json), [replay program](../delivery-eval/e001_p09_coverage.py)

### Follow-up P09 answer and blinded grade

On 2026-12-11 the default local-maintenance arm replayed P09 alone from the same public timeline, September 17 cutoff, work-only scope, word caps and answer prompt. The software snapshot manifest SHA-256 was `85315e8718c97003fd0c6e3b4b745e211b937254667fc8b35e75c822607134e5`. A new Codex reader answered from the 168-word packet. A separate model invocation received all permitted original events and the four anonymous answers in the existing shuffled order. The archive, narrative and full-history control answers were reused from run 01.

The grader gave the new product answer **2/2**. It explained the release deadline, pause through September 30, October 1 review without automatic restart, mentoring goal, revised schedule and uncertain effectiveness. Its 176 words contained only received citations, and the identifier and restricted-marker checks passed. The three unchanged baseline answers each received 0/2 for bringing unrelated topics into the work context. The two subscription calls used `gpt-6-astra`. The answer consumed 6,478 input tokens including cache, 252 output tokens and 10.643 s. The grader used 9,203 input tokens including cache, 222 output tokens and 8.900 s. There were zero maintenance model calls and zero metered API dollars. This single known-case observation adds evidence for the repaired P09 user experience. The prior P09 zero, the earlier full-sample comparison, and the latest P10 1/2 remain recorded. The reviewer was from the same model family. [New packet](E001-P09-followup-05/contexts.json) · [Fresh answer](E001-P09-followup-05/answers.jsonl) · [Four anonymous grades](E001-P09-followup-05/blinded-grades-full-evidence.jsonl) · [Scope and usage](E001-P09-followup-05/summary.json) · [Frozen software identity](E001-P09-followup-05/freeze.json)

## Reproduction

Run in the installed checkout with a signed-in native Codex subscription. Use new evidence directories for each run. The test marker below applies only to the disposable, public synthetic archives created by the experiment.

```powershell
$env:NORTHSTAR_TEST_MODE = '1'
$python = '.\.venv\Scripts\python.exe'
$hostBinary = (Get-Command codex.exe).Source
$baseline = 'experiments/results/E001-replay-baselines'
& $python experiments/delivery-eval/e001.py --binary $hostBinary --out $baseline
& $python experiments/delivery-eval/e001_grade.py $hostBinary $baseline --full-grounding
& $python experiments/delivery-eval/e001_summary.py $baseline
& $python experiments/delivery-eval/e001_freeze.py E001-independent-replay
$snapshot = '.local/eval-snapshots/E001-independent-replay'
$env:PYTHONPATH = (Resolve-Path "$snapshot/src").Path
$driver = "$snapshot/experiments/delivery-eval"
$localResult = 'experiments/results/E001-replay-local'
$planResult = 'experiments/results/E001-replay-model'
& $python "$driver/e001_regression.py" $hostBinary $localResult
& $python "$driver/e001_regression.py" $hostBinary $planResult --model-maintenance
foreach ($result in @($localResult,$planResult)) {
    & $python "$driver/e001_grade.py" $hostBinary $result --full-grounding --unchanged-controls $baseline
    & $python "$driver/e001_summary.py" $result
}
Remove-Item Env:PYTHONPATH
Remove-Item Env:NORTHSTAR_TEST_MODE
```

The frozen final source manifest is in `.local/eval-snapshots/E001-final-03/manifest.json` on the delivery machine. Its SHA-256 is `385bdeeed5e1327074e45eb1df5528480280077446d62006630009a54d9b458b`. The input data, drivers, grade reasons and output traces are portable. The code snapshot generated from a subsequent checkout may differ. Actual subscription replies and latency can also vary between repetitions.

### P10 source access and delivery on 0.2.2

On December 11 the same public P10 timeline, cutoff, reader selection and 700-word limit were replayed from separately verified 0.2.1 and 0.2.2 wheels. Both readers could open all five rubric sources verbatim through the source tool. The 0.2.1 packet matched the 352-word frozen bounded packet but contained only three of those references. The 0.2.2 packet contained all five within 443 words, including the earlier statement of purpose and the tentative book idea. Under the work reader's selection both versions denied the two private source IDs and withheld their IDs and marker from the recall result. This replay generated no new answers. The latest blinded P10 answer score remains 1/2. [Paired source receipt](../delivery-eval/evidence/e001-p10-source-inspection-022.json) · [Reproduction driver](../delivery-eval/e001_source_inspection.py)
