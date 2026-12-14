# Northstar 06 offline validation

Order ID `northstar-06`. The worker carries out the offline validation. The primary owns architecture, product fixes and acceptance.

```text
source dev/06 303d2ad0a6d0c1e211b18768cd26b506a3e276a8
delivery github
artifact artifacts/coverage.csv
artifact artifacts/results.csv
artifact artifacts/findings.md
```

## Run

Use the installed helper's `prepare` action to obtain [Northstar 06](https://github.com/Freedom-Jack/northstar-agent-memory/tree/303d2ad0a6d0c1e211b18768cd26b506a3e276a8) automatically. Verify the candidate commit and `git rev-parse HEAD:src` against `403fb77c8d261bd328ea66c7c5cd496afaf34200`. No manual download, archive or separate startup prompt is required.

Read [the validation checklist](inputs/validation.md). Reuse verified checkpoints and ongoing work. Complete every independent item, including full available offline regression. The public candidate contains the 06 product source and the existing public suite. Record any missing original fixtures, runner or frozen 05 comparison as a gap. Never substitute the default branch or describe fresh probes as the original suite.

Use only isolated synthetic inputs. No product edits, personal data, live hosts, nested model runs, paid calls or product pushes. Preserve first failures and denominators. Distinguish simulation from live acceptance and a second invocation from automatic recovery.

## Return automatically

As part of `/work-orders pickup`, write `RESULT.md` beside this order. Include the ID, actual tested commits, status, findings, coverage, evidence, failures and unresolved items. Include sanitized coverage, aggregate outcomes and minimal reproduction notes as useful. Link included files with relative paths.

The owner authorizes the installed helper's `finish` action to push the reviewed public summary and only the listed safe attachments to `orders/northstar-06/` on this repository's `work-orders` branch. Verify the remote commit. No other upload is authorized. Keep raw logs, personal details, machine paths, prompts, local tools and private checkpoints out of the return. Preserve prior evidence and do not delegate again.
