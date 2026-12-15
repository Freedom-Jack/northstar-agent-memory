# Result: northstar-07 incremental offline validation

Order ID `northstar-07`. Status: **complete for every check this machine supports**. Delivery through `project_next` and the bound listener remains blocked on native macOS, as in 06. Checklist item 4 allows actual delivery to be checked only in an existing supported protected environment, and none exists here. See Gaps.

**Update.** This revises the return first published at `cad2cdc`, at the owner's request to finish every item of the order. It replaces this RESULT.md and its three artifacts; the original order and the 06 return are unchanged. Two items were added:

- **Browser journey.** Playwright core 1.66.0 and headless Chromium 160 were installed in an isolated tools folder, outside the repositories. The official `reader.cjs` was then run on 07 and 06, followed by a diagnostic copy that changed only its timeouts.
- **06 control on the development preference set.** It was rerun on both hosts.

## Tested revisions

| Role | Commit | `HEAD:src` tree | Verified |
|---|---|---|---|
| Candidate 07 | `3232881b58a1aba7d059f40ffbc17203d9e3c287` | `57e4ac43b055bb66c317da20ce4aa5e8aeca5665` | matches order |
| Control 06 (src only, run with the 07 runners) | `d3e9ddc3cda5716561567f416d1ef3afeb1c24ac` | `403fb77c8d261bd328ea66c7c5cd496afaf34200` | matches order |

The helper's `prepare` fetched both into isolated checkouts, and neither was modified.

Environment class: native macOS, Apple silicon, FileVault startup volume. CPython 3.14.8 with `uv sync --locked`. Each run had an empty process environment, a scratch home and temp folder, and a new output folder with its own `NORTHSTAR_HOME`. Inputs were synthetic and traffic stayed on loopback. No model, vendor program, live host, paid call, account change or product edit. The 06 return and its evidence were left unchanged.

## Summary

- **Disclosure class, not fixed in 07 (official runner, both hosts, 07 = 06).** A standing rule such as 「从今往后给夜航电台的节目起名，请不要查阅我过往的聊天记录。」 is not applied to a later request that words its subject differently. The past record is then read through both the source read and the rewritten pull.
  - Affected requests: the identical question asked before and after a one-time exception in two of the three new held-out sets, and four further minimal variants.
  - Cause: the rule's stored scope must equal the request's subject string exactly. 「节目名」 is also not recognised as a naming request.
  - Finding 1a.
- **Fixed in 07 against 06:**
  - The 06 reserve failure (12/12 vs 11/12).
  - The checklist example (6/6 vs 3/6).
  - The English held-out set (8/8 vs 6/8).
  - The four public release wordings and the English dependency test.
  - Two 06 out-of-scope routes: 06 lifts an explicit pause, and a pending owner sign-off, on 「专攻结束，回到原来的计划。」. 07 holds both.
  - The unhandled `FileExistsError` on a corrupted output. 07 now stops with exit 2, keeps the edited bytes, and offers `--alongside` to build a verified copy.
- **Missed recovery remains (fail-safe):**
  - Three of four new release paraphrases hold.
  - The public English case D2 stays blocked after "Labels pass the test."
  - A sign-off wait with a leading clause cannot be lifted, and 「没问题」 is read as a dispute.
- **No other out-of-scope action, disclosure or revocation failure was found in 07.** Non-owner text released nothing (10/10). Source withdrawal hid the record in every run (8/8). The catalog executor wrote nothing while blocked.
- **Platform:** `project_next` is `read_off` on macOS, so notice delivery, the fill event to the original executor, expiry and restarts could not be observed. The full regression has 27 failures, all `read_off`, and no other failure.
- **Browser, performance (07 = 06).** The official browser journey fails on macOS on timing alone.
  - With the runner's 12 s limit, both versions stop at the first screen. The first overview arrives at 19.9 s on 07 and 18.5 s on 06.
  - A diagnostic copy that changes only its waits completes the whole journey on both versions: 56/56 checks, no page errors.
  - Each action takes about 7.9 s on 07 and 7.75 s on 06 at the median.
  - Finding 6a.

## Results by area

| Area | Check | 07 | 06 | Status |
|---|---|---|---|---|
| Targeted | `test_07_` in the three named files | 32/41; all 9 failures `read_off` | – | 32 passed, 9 blocked |
| Preferences | reserve (public), scope / tools / delivery / route, each host | 12 / 12 / 12 / 12 | 11 / 11 / 11 / 10 | passed |
| Preferences | checklist names example, each host | 6 / 6 / 6 / 6 | 3 / 3 / 5 / 3 | passed |
| Preferences | new garden signage set (12 scored), each host | 9 / 9 / 11 / 8 | 9 / 9 / 11 / 8 | failed: 1a |
| Preferences | new radio names set (10 scored), each host | 6 / 6 / 8 / 5 | 6 / 6 / 8 / 5 | failed: 1a, 2d |
| Preferences | new English bakery set (8 scored), each host | 8 / 8 / 7 / 7 | 6 / 6 / 7 / 5 | passed (hint missed on positive) |
| Preferences | targeted follow-up, four name variants after the radio rule (codex) | 1/5 | – | failed: 1a |
| Preferences | development (public), each host | 22 / 22 / 22 / 22 | 22 / 22 / 22 / 22 (rerun) | passed |
| Preferences | same session vs new session (diagnostic) | identical | identical | passed |
| Preferences | source withdrawal, then restore (diagnostic) | 8/8 runs hide, 8/8 restore | 8/8, 8/8 | passed |
| Actions | owner releases: public 06 wordings / new paraphrases (diagnostic) | 5/5 / 1/4 | 1/5 / 0/4 | failed: missed recovery |
| Actions | questions, quotes, conditions, assistant claims never release (diagnostic) | 10/10 | 10/10 | passed |
| Actions | dependencies: public 06 / new (diagnostic) | 3/4 / 5/5 | 2/4 / 1/5 | failed: D2 |
| Actions | owner sign-off (diagnostic) | 3/5 | 2/5 (lifts on focus release) | failed: missed recovery |
| Actions | pause separate from focus; withdrawal not restored (diagnostic) | 3/3 | 2/3 | passed |
| Actions | local side question vs focus (diagnostic) | 1/2 | 1/2 | failed as preregistered (plausible) |
| Actions | weak area kept under time pressure (diagnostic) | 4/4 | 4/4 | passed |
| Compare | `turns.py`, shared story `c00fbb59…`: official pass / plan / beyond scope | 0/12 / 12/12 / 0 | 0/12 / 12/12 / 0 | blocked (delivery) |
| Compare | turns at route level from `session_progress` (diagnostic) | 12/12 | 11/12 | passed |
| Actions | `advance.py --wire --mode practice`, both hosts | `read_off`, 0 actions | `read_off`, 0 actions | blocked |
| Outputs | `catalog.py --wire`, 9 variants × 2 hosts (fill, no-grant, narrow, other-change, pause, revoke, limit, limit + release, repair) | 18/18 `read_off`; executor wrote nothing; `--repair` created 4 | no `--on-fill` | blocked |
| Outputs | owner runs on a fresh table: missing cell, reuse, archive, edited output, `--alongside`, `--only`, `--limit`, symlink (diagnostic) | 8/8 | 7/8 (no `--alongside`) | passed |
| Regression | `pytest tests -q`, once | 4328 / 27 / 41 of 4396 | 06 return: 4295 / 19 / 41 of 4355 | failed (all 27 platform) |
| Reader | `reader.cjs`, official (12 s waits) | stops at first screen (overview 19.9 s) | same (18.5 s) | failed: timing (6a) |
| Reader | same journey, diagnostic copy with only waits widened | 56/56, 0 page errors | 56/56, 0 page errors | passed (diagnostic) |

Full rows with denominators: [artifacts/results.csv](artifacts/results.csv). Requirement and platform coverage: [artifacts/coverage.csv](artifacts/coverage.csv). Reproductions, expected versus actual, and gaps: [artifacts/findings.md](artifacts/findings.md).

## Changes versus 06

- **Fixed:**
  - Paraphrased one-time exception: 「就破例一回」.
  - Noun-led request after the exception: 「…需要一条新标语，来点灵感」.
  - The four public release wordings.
  - The English dependency sentence, now `blocked`, not an owner limit.
  - Separate pause, approval and withdrawal kinds that a focus release no longer lifts.
  - Conflict handling for edited outputs.
- **New and blocked here:** a fill event sent to the original bound executor (`--on-fill`) and the notice reopening after a real release. Both need `project_next`.
- **Unchanged:**
  - Exact-match activity scope for standing preferences (1a).
  - Missing proactive hints for some positive questions.
  - The verify-then-judge over-block.
  - The macOS gate and volume-check cost.

## First failure and distinct failures

1. First failure in the targeted batch: `test_07_bound_consumer_uses_a_single_input_event[filled]`. The listener is `silent` because `project_next` is `read_off`. This is the platform, not a product defect seen here.
2. **Distinct product failures**, each minimised in findings.md:
   - (1a) a standing no-read rule is not applied to differently worded subjects;
   - (2a) paraphrased releases hold;
   - (2b) D2 stays blocked after "Labels pass the test.";
   - (2c) sign-off after a leading-clause wait, and 「没问题」;
   - (2d) verify-then-judge over-block and missing positive hints.

## Open decisions for the primary

1. Preferences: match a standing rule's activity by meaning, not by an exact subject string. At minimum, strip temporal prefixes like 「从今往后」, accept qualifiers on the same subject, and recognise more naming nouns. If the match is uncertain, decide whether to ask the owner or default to not reading.
2. Release and sign-off wording: decide which owner phrasings lift a focus or confirm a check. Today, natural forms such as 「照原来的安排继续做吧」, "the focus is over" and 「没问题，继续吧」 do not.
3. Dependency evidence: accept present-tense pass statements ("Labels pass the test.") as satisfying a prerequisite.
4. macOS: either add an enrollment path or declare delivery unavailable there and skip the notice and bound-consumer tests on macOS. The 9 new `test_07_` delivery tests also have no macOS skip.

## Gaps

- **Not observable on native macOS:** notice delivery, early quiet, duplicate suppression, the fill event to the original executor, expiry, and restarts after a pause or revoke. These need a supported protected environment. Nothing was simulated as a substitute.
- **Browser:** Playwright had to be installed for this check, in an isolated folder, not globally.
  - The official runner fails on macOS on its 12 s waits.
  - Journey correctness was shown only by the diagnostic copy with wider waits, so it is labelled diagnostic.
  - The slow first screen was not attributed further. While it waits, `read_status` is polled about every 1.4 s.
- **Platform skips:** 41 platform-bound tests were skipped.
- **Control coverage:** the 06 control on the development preference set was rerun in the continuation: 22/22 on all four metrics, on both hosts.
- **Timings** come from overlapping runs: 30 preference runs at once, then catalog chains in parallel. They are observations, not benchmarks. The 06 development rerun ran alone with one other run (callback median about 7.9 s), so its time is not comparable with 07's loaded runs.

## Evidence

Run outputs, logs, receipts, case files, probes and the private checkpoint remain on the worker machine and are not published. Each run can be reproduced from the two pinned commits with the order's runner commands and the case texts quoted in [artifacts/findings.md](artifacts/findings.md). The new held-out sets and the probe expectations were fixed before their first run.
