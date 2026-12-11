# Independent delivery review

Review date 2026-12-11. The reviewer authored the external evaluation adapter and synthetic rubric, and did not author the production retrieval, maintenance, connectors, host UI or backup implementation. This separation still falls short of an independent human trial.

## Evidence examined directly

- Read the execution brief, archive acceptance contract, local charter and roadmap. Compared the original local checkout `e71eaf9` with the upstream tree and used `git ls-remote origin refs/heads/master` to verify `18dd7698c7ffefba7e430b900029246d9ea33b5d` independently. The upstream tree contained the working six-store core, capture and evaluation harness.
- Traced project registration, source selection, maintenance, active/history reads, cited packets, explicit assistant pulls, session muting, focus proposal and acceptance through the actual Python entry points. Ran real Windows product calls against isolated persistent SQLite files. Checked the frozen input and output for each arm. Observed an actual Codex MCP-backed success and one earlier failed MCP-backed attempt.
- Audited LongMemEval release annotations against the authors' documentation and the locally verified file. Future and label removal is measured on the complete release, while the model comparison uses only newly written synthetic material.
- Examined local SQLite backup and rebuild code. The backup acquires write reservations before copying databases, validates the copy and publishes it after verification. The rebuild recreates notebook indexes. A code read alone gives no runtime recovery verdict. Actual restore, migration, power-loss and per-platform results require the separate lifecycle evidence.

## Defects identified during independent review

| Observation | Response and evidence |
| --- | --- |
| Two Windows timezone evaluations failed because `Pacific/Auckland` had no zoneinfo data. | The installation gained the conditional tzdata dependency. Reran both failed cases successfully, then ran the evaluation and Codex harness suites, 516 passed and 3 skipped at that point. |
| The npm CLI rejected the configured model with an explicit version error. Native desktop Codex supported it. | Reran the same arithmetic request through Northstar's actual harness using the desktop executable. It returned 17 on gpt-6-astra. The controlled runs retain model and usage receipts. |
| Native MCP invocation in normal host settings produced tool errors on the first paired attempt. The synthetic DB test flag had not reached the subprocess. | Preserved the failure. The second protocol run explicitly passed the disposable test flag to that MCP server. The control answered UNKNOWN, the treatment returned the fresh random label. This exemption is inappropriate for an actual personal profile. |
| The first two prospective waves missed evidence despite passing some local regressions. | Kept all originally frozen cases, measurements and thresholds. Repaired failures were rerun separately and kept out of all prospective aggregate counts. See the [results](README.md). |
| A previously superseded decision could reappear as a raw excerpt after narrowing the selected sources to its original source. | The independent reproducer archived two API inputs, observed supersession v2, narrowed to A, and found retired A in a raw pull. After the fix, all five delivery regression tests passed, including the original reproducer. Rerunning the frozen D3 inputs produced byte-identical packets and source IDs on all twelve. Tests also cover the earlier as-of cutoff before a hidden-source correction. [Targeted tests](../../tests/eval/test_delivery.py), [D3 parity](evidence/current-parity.json) |

## Acceptance limits

Correctness in one synthetic Codex project does not establish automatic native hooks on every host. The ChatGPT Chat and Claude Desktop Chat surfaces require their own authenticated live evidence, and Windows behavior cannot establish macOS behavior. The scoped native-control result used the user's normal host configuration. The synthetic fixed-answerer result deliberately isolated the host config.

Short exact answers isolate source routing and task correctness. They give limited information about narrative explanations, memory-induced agreement, repetition across a week, human sensemaking or notification burden. A second authorized model family was unavailable for calibrated LongMemEval semantic judging here. An isolated Claude installation reported no signed-in account. The existing historical Stage 0 measurements and this release's deterministic LongMemEval audit have different evidentiary roles.

Subsequent account-free development trial, December 11. A local Qwen 4B judge met the existing observed-rate calibration rule with 49/50 positive accepts and 10/103 false accepts. The 95% Wilson upper bound on false acceptance reached 16.96%. On the separate D3 record, this judge agreed with all 48 exact-answer outcomes across 12 shared synthetic questions. Neither trial generated or scored public final-split answers. [Independent-family trial and limits](local-judge-trial.md)
