# Result: 20261215-160305-345

**Status: complete for every stage this machine supports.**
- Actual delivery, executor action and notification are blocked by the platform: native macOS reports `read_off` with capability `vault_enrollment_unavailable`, and no protected environment exists. They were not simulated.
- Owner execution, routing, reader testing and the regression all ran.

## Identity

| Version | Commit | src tree | Check |
|---|---|---|---|
| Candidate 08 | `ec8aff9a00c28d85fc0bae712cf457f14270f707` | `47bc8db407d48a3c58a506898a422e81014e583c` | verified |
| Baseline 07 | `3232881b58a1aba7d059f40ffbc17203d9e3c287` | `57e4ac43b055bb66c317da20ce4aa5e8aeca5665` | verified |

Neither checkout's tracked files or `src` tree changed. Both were clean, ignored files included, at return.

## Environment class

- Native macOS 26 on Apple silicon, FileVault startup volume.
- CPython 3.14.8 from locked dependencies, installed offline into environments outside the checkouts.
- Each run had an empty process environment, a scratch home and temp folder, and its own `NORTHSTAR_HOME`.
- Synthetic fixtures only, loopback only. No model, account, vendor host, paid call or personal profile.
- Reader: Node 24 with an isolated Playwright core and headless Chromium, already present from the 07 round.

## Stage status

| Stage | Status | Headline |
|---|---|---|
| Checkpoint one: refusals, exceptions, visible evidence | done | 08 fixes 9 of 07's reworded-subject reads, but adds 3 false blocks after an owner revoke or change of mind. Open in both versions: pasted and relayed exceptions, qualifier and ellipsis rewording, English word order, and local-override leaks. |
| Checkpoint two: work assignment and results | done (delivery platform-blocked) | Route-level 12/12 in both versions. The 08 owner restart after release is now complete and independently verified. Route probe 29/42 (07 26/42). |
| Checkpoint three: reader | done | Official journey: 08 complete 56/56, no page errors. 07 stops at the first screen on the original 12 s wait; that is latency, since a waits-only diagnostic copy completes 56/56. 08 answers about 3x faster and opens the library about 3x less per request. |
| Checkpoint four: offline regression on 08 | done | One full run: 4,337 passed, 28 failed, 43 skipped. All 28 failures are platform faults (`read_off`, or a silent listener): the 27 failures of 07 plus one new 08 test. No new non-platform regression, and no old defect outside the platform class. |

Details and minimal reproductions are in `artifacts/findings.md`. Denominators by arm, host and revision are in `artifacts/results.csv`, requirement coverage in `artifacts/coverage.csv`, and reader timing and fidelity, kept apart, in `artifacts/reader.csv`.

## Matched changes, 08 vs 07

Same driver, same inputs. Both hosts were identical in every set.

- **Fixed in 08.**
  - 9 incorrect grants (reworded subject, before and after the one-time exception, after a quotation, radio wording variants).
  - 3 missing hints and 1 verify-then-judge block.
  - Old 07 digests reopened by 08 decide better: radio 4/5 (07 2/5), garden 3/4 (07 2/4).
  - Owner restart after release.
  - Route probe: focus-ended release and the Chinese leading-clause approval waits.
- **New in 08.**
  - The request after "I revoke that standing preference" or "I've changed my mind: you may use my past records" is still refused (3 rows; minimal reproduction R1/R2).
  - The radio owner view of a reopened 07 digest shows placeholder activity and scope.
- **Unchanged.** All other preference rows. The development and reserve sets are clean in both versions.

## Unresolved risks

1. **Disclosure against a standing rule (both versions).**
   - A pasted colleague suggestion reads the record and pushes a hint.
   - Relayed exceptions, qualifier or time changes and subject ellipsis read the record.
   - So does English word order (4 of 6 English refusal rows).
   - A local override leaks to other subjects under a wider rule, and revoking it does not restore the wider rule.
2. **An owner decision is ignored (new in 08).** A revoke or permanent change of mind does not lift the standing rule. This is fail-safe for disclosure but wrong for the owner.
3. **Fail-safe gaps.** English near-name and one-time-exception rows are refused. Hints are missing on verify-then-judge rows. Hedged assistant claims release a dependency (both versions). English approval waits and dependencies stay on hold.
4. **Platform.** Delivery, executor action and interview practice remain unverified on macOS.
5. **Reader fidelity (both versions).**
   - An assistant suggestion that the owner adopted never appears in answers.
   - Rare characters from a long passage were not found in the original-quote dialogs checked.
   - A read in flight during a restriction can still return items, although the page hides them.
   - Human usefulness is untested.
6. **Deviations, both in findings section 5.**
   - A private runner script was edited during four preference jobs. No scored result was affected.
   - The full regression wrote ignored bytecode caches under the candidate's `src`; they were removed afterwards. Tracked files and the `src` tree were never changed.

## Next action

The order's author decides the fixes for risks 1–3 and the platform route for delivery. No automatic follow-on work was started.
