# Northstar 06 offline validation

Order ID `northstar-06`. Claude Code resumes the existing offline validation assignment. Codex owns architecture, product fixes and acceptance. Reuse an active run, checkpoint or verified evidence from the earlier transfer packet. Do not repeat completed work.

## Target and entry

Read the [validation plan](https://github.com/Freedom-Jack/northstar-agent-memory/blob/aaaf7944c66ae656c8a57bf23ff44078d8fc2757/docs/CLAUDE-VALIDATION.md) and [startup instructions](https://github.com/Freedom-Jack/northstar-agent-memory/blob/aaaf7944c66ae656c8a57bf23ff44078d8fc2757/docs/CLAUDE-VALIDATION-PROMPT.md). The target is the separately supplied `Northstar-06-development` snapshot. The exchange branch carries only this work order.

1. Use the privately supplied `Northstar-06-Claude.zip` or its verified extracted folder. The original private transfer packet includes the archive under `orders/northstar-06/inputs/`. Keep it outside public Git. If unavailable, report the missing input and leave this order pending for pickup after transfer. Never substitute the public default branch.
2. Extract into a separate private scratch directory. The root `MANIFEST.json` must have SHA-256 `8f1c02baa21a3c269c7ffd12282062fe6907fe2d3e5a26f90181f831248e3a8b`. Read the startup Markdown file beside it and `candidate/docs/CLAUDE-VALIDATION.md`. Run `python -I -B verify.py` in the manifest directory. Stop and report any verification failure.
3. Use `candidate/` and the frozen `baseline05/src/` as specified in the plan. Keep inputs unchanged.

## Work and acceptance

Cover execution limits and revocation, independent progress, recovery, historical preferences, corrections, the paired 05 comparison, browser behavior and full offline regression. Use isolated synthetic inputs only. Preserve first failures, extend cases and reproduce problems where useful. Continue independent checks when one is blocked. Record the denominator, observed behavior and evidence or blocker for each item.

No product edits, live hosts, personal data, nested model runs, paid calls, commits or uploads. Distinguish simulation from live acceptance and a manual second invocation from automatic recovery.

## Return

Write a short `RESULT.md` beside this order with its ID, manifest hash, status, findings, checks, evidence and gaps. Put reviewed `REPORT.md`, `results.csv`, `coverage.csv`, `CHECKPOINT.md`, tools and minimal reproductions in `artifacts/`. Link them with relative paths and preserve earlier evidence. Keep raw logs locally. Leave the order and inputs unchanged. Do not delegate again.

Return only the report and linked artifacts under `orders/northstar-06/` by private transfer. Omit the input archive. The primary can review the return with `$offload review`.
