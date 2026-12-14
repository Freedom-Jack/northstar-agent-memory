# Northstar 06 offline validation

Order ID `northstar-06`. The worker carries out the offline validation. The primary owns architecture, product fixes and acceptance.

```text
source codex/claude-validation-06 d3e9ddc3cda5716561567f416d1ef3afeb1c24ac
baseline codex/claude-validation-06 5ed760ad02f2912eed04c2016b8ff5dad156a500
delivery github
artifact artifacts/coverage.csv
artifact artifacts/results.csv
artifact artifacts/findings.md
```

## Run

Use the installed helper's `prepare` action to obtain [Northstar 06](https://github.com/Freedom-Jack/northstar-agent-memory/tree/d3e9ddc3cda5716561567f416d1ef3afeb1c24ac) and the [frozen 05 baseline](https://github.com/Freedom-Jack/northstar-agent-memory/tree/5ed760ad02f2912eed04c2016b8ff5dad156a500) automatically. Both exact commits are reachable from `codex/claude-validation-06`. Do not check out the branch tip as either version. Verify both commits. The `git rev-parse HEAD:src` tree hashes must be `403fb77c8d261bd328ea66c7c5cd496afaf34200` for 06 and `4b4c411ff48937ca1808f190cbdb5e8d31293393` for 05. No manual download, archive or separate startup prompt is required.

Read [the validation checklist](inputs/validation.md). Reuse verified checkpoints and ongoing work. Complete all independent checks including the full offline regression, paired 05/06 runs and browser checks. The candidate includes the synthetic fixtures, validation runners and tests. Use only the baseline's `src/` for controls. If a control is unavailable, record the gap and continue independent checks. Never substitute the default branch or describe fresh probes as the original suite.

Use only isolated synthetic inputs. No product edits, personal data, live hosts, nested model runs, paid calls or product pushes. Preserve first failures and denominators. Distinguish simulation from live acceptance and a second invocation from automatic recovery.

## Return automatically

As part of `/work-orders pickup`, write `RESULT.md` beside this order. Include the ID, actual tested commits, status, findings, coverage, evidence, failures and unresolved items. Include sanitized coverage, aggregate outcomes and minimal reproduction notes as useful. Link included files with relative paths.

The owner authorizes the installed helper's `finish` action to push the reviewed public summary and only the listed safe attachments to `orders/northstar-06/` on this repository's `work-orders` branch. Verify the remote commit. No other upload is authorized. Keep raw logs, personal details, machine paths, prompts, local tools and private checkpoints out of the return. Preserve prior evidence and do not delegate again.
