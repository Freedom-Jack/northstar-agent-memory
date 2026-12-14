# Northstar 07 incremental offline validation

Order ID `northstar-07`. Computer B / Claude Code executes the validation. Computer A / Codex owns product decisions, fixes and final review.

```text
source codex/claude-validation-06 3232881b58a1aba7d059f40ffbc17203d9e3c287
baseline codex/claude-validation-06 d3e9ddc3cda5716561567f416d1ef3afeb1c24ac
delivery github
artifact artifacts/coverage.csv
artifact artifacts/results.csv
artifact artifacts/findings.md
```

## Prepare

Use the installed pickup helper to prepare both pinned commits from the same branch. Its historical name is intentional. Verify the full HEAD of each checkout and `git rev-parse HEAD:src` before running. Candidate 07 must have source tree `57e4ac43b055bb66c317da20ce4aa5e8aeca5665`. Control 06 must have `403fb77c8d261bd328ea66c7c5cd496afaf34200`. Record both identities. Stop if the candidate differs. If the baseline is unavailable, skip only paired checks. Use the new candidate's runners and inputs, and the control's src/ for compatible comparisons. No archive, manual copying or chat history is required.

Read [the 07 checklist](https://github.com/Freedom-Jack/northstar-agent-memory/blob/3232881b58a1aba7d059f40ffbc17203d9e3c287/docs/CLAUDE-VALIDATION.md), [the 06 result](https://github.com/Freedom-Jack/northstar-agent-memory/blob/ab97b78f117a3787ad19a33ce6345c450cf49cc6/orders/northstar-06/RESULT.md) and [prior findings](https://github.com/Freedom-Jack/northstar-agent-memory/blob/ab97b78f117a3787ad19a33ce6345c450cf49cc6/orders/northstar-06/artifacts/findings.md). Do not repeat the completed 06 order. Use new private output directories and isolated synthetic fixtures. No product changes, personal history, live assistant programs, model services, paid calls, account changes, reduced protections or new delegation.

## Complete all independent work

- Check the three test files named in the checklist, the existing reserve cases and newly authored paired paraphrases under both synthetic host formats. Prioritize the persistent no-read preference after a single exception. Test same-session and cross-session use, identical final questions, unrelated activities, changed scope and revocation. Separate proactive hints, source reads and rewritten recall pulls. Preserve a positive control that can find the seeded record.
- Check owner releases, conditional holds, technical dependencies, explicit owner acceptance and vetoes. Cover the earlier English dependency failure. Test ordinary local feedback versus exclusive focus. Distinguish correct routing, notice delivery, actual execution and return to a weak area. Require observable work and correct artifacts. Do not count an explicit restart as automatic recovery.
- Exercise the catalog events, changed inputs, damaged outputs, expired opportunities and restarts. Check individual files and archive contents independently. Preserve edits and scope restrictions. Include fresh synthetic examples whose expected outcomes are written down first.
- Run the remaining offline regression on 07 once. Check the browser path where available. Probe macOS delivery support early. If the protected path returns read_off, record the precise blocked checks and continue feasible diagnostics. Do not bypass platform requirements. Keep route-level diagnostics separate from delivery and end-to-end evidence. Record performance observations separately from correctness.
- Organize batches independently, checkpoint after each batch and reuse valid evidence on resume. Keep the first failure and minimize distinct regressions. Do not wait for a product fix or repeat identical tests in a loop. Mark untested, blocked, incomparable and failed checks separately. Finish when every feasible item has evidence or an explicit blocker.

## Return automatically

As part of `/work-orders pickup`, write RESULT.md beside this order. Include order ID, status, actual commits and source trees, environment class, denominators, changes versus 06, unresolved risks and evidence links. Use artifacts/coverage.csv for requirement and platform coverage, artifacts/results.csv for matched aggregate results, and artifacts/findings.md for concise reproduction steps, expected versus actual behavior and gaps. Preserve the original 06 return.

Use the installed helper's finish action and verify the remote commit. Only the reviewed, sanitized summary and three listed attachments may be returned to orders/northstar-07/ on this repository's work-orders branch. Keep private checkpoints, machine paths, raw logs, databases, prompts, personal information and credentials local. No product pushes, release, next development round or automatic restart.
