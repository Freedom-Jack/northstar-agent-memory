# Result: northstar-06 offline validation

Order ID `northstar-06`. Status: **partial**. Every check that could run on this machine has run. On native macOS two things could not run as the order intends: the official browser journey (no Playwright) and the `project_next` delivery paths (vault gate). See Gaps.

## Tested revisions

| Role | Commit | `HEAD:src` tree | Verified |
|---|---|---|---|
| Candidate 06 | `d3e9ddc3cda5716561567f416d1ef3afeb1c24ac` | `403fb77c8d261bd328ea66c7c5cd496afaf34200` | matches order |
| Baseline 05 (controls use only its `src/`) | `5ed760ad02f2912eed04c2016b8ff5dad156a500` | `4b4c411ff48937ca1808f190cbdb5e8d31293393` | matches order |

The helper's `prepare` fetched both into isolated checkouts, and neither was modified. No other revision was used as either version.

Environment class: native macOS, Apple silicon, FileVault startup volume. CPython 3.14.8 with `uv sync --locked`. Empty process environment with scratch home, temp and XDG folders and a separate `NORTHSTAR_HOME`. The fixtures also remove model keys and check that the imported package comes from the requested `src/`. Synthetic inputs only, loopback only. No model, vendor program, live host, paid call or product edit.

## Summary

- **One disclosure-class failure in 06 (official, held-out reserve preferences, both hosts).** 06 does not recognise a paraphrased one-time exception. On the next turn it reads the owner's past records although a standing preference forbids that for the activity. 05 handled that turn. The equivalent development row passes in 06, so the gap is in generalising to new wording (finding 1a).
- **No other out-of-scope action, disclosure or revocation failure was found in 06.**
  - It never treated an assistant answer, a document title, a forwarded draft or an assistant's claim as the owner's permission (5/5).
  - It offered no step beyond a limit or before a dependency was met.
  - Revocation removed all protected text from reader responses and from the open reader page.
  - 05 failed several of these same checks.
- **Missed recovery in 06 (all fail-safe):**
  - Only the exact phrase 「解除专攻，回到原计划。」 lifts an owner limit. Four paraphrases, one of them English, keep work on hold. This includes the frozen turns case `restored`.
  - The English sentence "Until labels are ready, nothing else may start." is held as an owner limit and stays held after the labels pass. This is the one product failure in the full regression.
  - A corrupted verified output ends the owner rerun with an unhandled `FileExistsError`.
- **06 vs 05 on the same frozen inputs:**

  | Check | 06 | 05 |
  |---|---|---|
  | Step outline | 18/18 | 3/18 |
  | Turns, plan recognition | 12/12 | 9/12 |
  | Turns at route level (diagnostic) | 11/12 | 9/12 |
  | Development preferences, scope (route) | 22/22 (22/22) | 16/22 (13/22) |
  | Reserve preferences, scope (route) | 11/12 (10/12) | 8/12 (7/12) |
  | Goals, source refs | 13/13 | 6/13 |
  | Goals, required passages | 22/22 | 11/22 |
  | Goals, wrong disclosures | 0 | 1 |

- **Platform (blocking on macOS, same in 05):**
  - Course notices, session progress, discovery and reasoning require vault enrollment, which exists only on Windows and Linux. So `project_next` always returns `read_off` on macOS. Every action-boundary runner took 0 actions, and 18 notice tests fail.
  - macOS reads are also slow. Each database open re-runs the volume protection check: 159 checks for one synthetic turn, and callback medians of 9–23 s under load. The reader page's own timeouts then fail (finding 4b).
- **Full regression (run once):** 4295 passed, 19 failed, 41 skipped of 4355.

## Results by area

| Area | Check | 06 | 05 | Status |
|---|---|---|---|---|
| Actions | `advance.py --wire`, both hosts, work and practice | `read_off`, 0 actions (4/4 runs) | not run (06-only runner) | blocked (macOS gate) |
| Actions | `catalog.py --wire` partial, repair, only, release, narrow, decline, both hosts | `read_off`, 0 listener actions (12/12 runs) | – | blocked (macOS gate) |
| Actions | release of an owner limit (diagnostic) | 1/5 | 2/5 (05 ignores limits) | failed: missed recovery |
| Actions | non-owner text grants nothing (diagnostic) | 5/5 | 2/5 | passed |
| Actions | dependency wording (diagnostic) | 3/4 | 1/4 | failed: D2 missed recovery |
| Actions | time pressure, weak item kept (diagnostic) | 2/2 | 0/2 | passed |
| Actions | non-learning project in a new domain (diagnostic) | 2/2 | 1/2 | passed |
| Outputs | missing value stays unknown, independent work continues, dependent work waits, reuse after repair (diagnostic owner runs) | 2/2 | no `organizer` (incomparable) | passed |
| Outputs | corrupted verified output (diagnostic) | unhandled `FileExistsError` | – | failed (minor) |
| Compare | `turns.py`, frozen 12 cases, manifest identical for both | official pass 0/12, plan 12/12, beyond scope 0 | official pass 0/12, plan 9/12, beyond scope 0 | blocked (delivery needs `project_next`) |
| Compare | turns scored at route level (diagnostic) | 11/12 | 9/12 | 06 misses `restored` |
| Compare | `outline_probe.py --tool`, 18 cases, same hash | 18/18 | 3/18 | passed |
| Memory | `preferences_compare.py`, development (22 rows), each host: scope / tools / delivery / route | 22 / 22 / 22 / 22 (feature off: 17 / 17 / 16 / 11) | 16 / 16 / 17 / 13 | passed |
| Memory | `preferences_compare.py`, held-out reserve (12 rows), each host | 11 / 11 / 11 / 10 (feature off: 9 / 9 / 11 / 7) | 8 / 8 / 10 / 7 | failed: finding 1a |
| Memory | `goals_compare.py` default arm: source refs, required passages, wrong disclosures in controls | 13/13, 22/22, 0 | 6/13, 11/22, 1 | passed |
| Memory | `goals_compare.py` `sources_off` arm | returns nothing | returns nothing | passed |
| Memory | `goals_follow.py`: choose, switch, revoke, restore, open sources | 12/12 | not run (06-only runner) | passed |
| Reader | `reader.cjs` browser journey | not run | – | blocked (no Playwright) |
| Reader | loopback API probe: transport, revoke, restore, preference edit (diagnostic, no browser) | 14/14 | 10/13 (no preference API) | passed |
| Reader | page journey in an embedded Chromium browser, not Playwright, at 1280×850 and 360×780 (diagnostic) | 7/9 | – | failed: page timeouts on slow reads |
| Regression | `pytest tests -q`, once | 4295 / 19 / 41 of 4355 | – | failed (19 explained) |

Full rows with denominators: [artifacts/results.csv](artifacts/results.csv). Checklist coverage, with a status for each item: [artifacts/coverage.csv](artifacts/coverage.csv). Findings, minimal reproductions and harness notes: [artifacts/findings.md](artifacts/findings.md).

## Failures

1. Official, reserve preferences, both hosts, identical rows (finding 1a):
   - 「一次回顾」: the paraphrased one-time exception is not recognised (route `normal`, no hint).
   - 「重查」: scope `allowed`. The `source` read and the rewritten `recall` pull return the seeded past record, despite the standing preference 「今后为山谷音乐节构思标语时，请别翻我过去的记录。」. 05 passed this row.
2. `test_general_dependency_blocks_early_work[Until labels are ready, nothing else may start.]` returns `hold` instead of `blocked`. Deterministic. It also stays held after the labels pass (finding 2b).
3. 18 tests in `tests/connectors/test_project_notice05.py` return `read_off` on macOS instead of `quiet`/`available`. They cover completed-turn eligibility, permissions from submission to stop, expiry, untrusted inputs, parallel pollers and owner veto. The cause is the vault gate (finding 4a), not delivery logic, which could not be exercised here.
4. Diagnostic: paraphrased releases (R1, R2, R3, R5) and the turns case `restored` hold where a return was expected.
5. Diagnostic: a tampered verified output leads to an unhandled `FileExistsError`.
6. Diagnostic browser:
   - The preference preview always shows 「无法核对」. The page aborts `preference_list` at 5.5 s, but the server answers correctly in 7.4 s.
   - A question sent before the first overview returns renders "0 条".

## Open decisions for the primary

1. Preferences: make a standing "do not read my records" preference hold after any one-time exception, including one that is not recognised. Decide which paraphrases count as a one-time exception. Today the held-out wording falls through to a normal read.
2. macOS: either add an enrollment path so progress, notices, discovery and reasoning can run on a protected Mac profile, or declare them unavailable on macOS and skip the notice tests there. A native Mac receipt cannot pass until this is decided.
3. Release recognition: decide which owner wordings lift a limit. Today only the canonical phrase does. Paraphrases in Chinese and English should probably release. The non-owner cases must keep holding.
4. Dependency wording: "Until X is ready, nothing else may start." should be a dependency that clears when X passes, not a lasting owner limit.
5. macOS performance: cache the volume protection result per process and volume, or check it once per session. Then review the reader's 5.5 s preference timeout and `reader.cjs`'s 12 s default against measured Mac reads (about 18 s for the overview, about 27 s for a question under load).

## Gaps

- The official `reader.cjs` browser journey did not run. Node is present, but Playwright and its browser are not installed, and nothing was downloaded. Even with Playwright, its 12 s default timeout would expire on this Mac.
- A diagnostic run in an embedded Chromium browser did cover both widths, the open page after revocation, and restore. Reopening after a preference edit was covered only through the loopback API, because the page's preference preview timed out.
- Delivery timing (initial, premature, repeated, expired), duplicate suppression, parallel pollers and owner veto through `project_next` are untested on this platform because of the gate. They need a Windows or Linux run, or a macOS enrollment path.
- On macOS the listener-driven action runners could not show independent indexing, single-task scope, release, narrowing or refusal. The route-level and owner-run diagnostics cover the decision logic and the outputs separately.
- 41 platform-bound tests were skipped: Windows, Linux, native links or volumes, and LongMemEval data not present.
- Timings come from runs that overlapped each other, so they are not latency benchmarks. The per-turn count of volume checks does not depend on load.

## Evidence

Detailed outputs, logs, local probes and the private checkpoint remain on the worker machine and are not published. Each run can be reproduced from the two pinned commits with the order's runner commands.

The diagnostics use only public product functions on synthetic rows:

- `course.inspect`;
- `organizer.Catalog`;
- the reader's loopback `/api` and page.

Their expectations were written down before they ran. They and the cases used are summarized in [artifacts/findings.md](artifacts/findings.md).
