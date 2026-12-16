# Result: 20261215-205617-1130

**Status: complete for every stage this machine supports.**
- All four checkpoints ran, including real native protection on this Mac and protected delivery and execution for 09.
- Not run: the protected reader (the protocol limits the vault flag to turns, catalog and advance), other platforms, installed assistants and human benefit.

## Identity

| Version | Commit | src tree | Check |
|---|---|---|---|
| Candidate 09 | `c501104d8f4ce7ce1a4439f45e16a9d2023217b7` | `dd34bbc8bd3d8be74ddbc406ce19c81ef7bbde37` | verified; tests `2250e330…`, uv.lock `cbee58e3…` |
| Baseline 08 | `ec8aff9a00c28d85fc0bae712cf457f14270f707` | `47bc8db407d48a3c58a506898a422e81014e583c` | verified; direct parent of 09 |

The sandbox denied writes to both checkouts in every batch. Both were clean, ignored files included, before and after the regression and at return. Imports resolved to each checkout's own `src`.

## Environment class

- **Platform:** native macOS 26 on Apple silicon, with a FileVault-encrypted, unlocked APFS startup volume.
- **Tools:**
  - CPython 3.14.8;
  - uv 0.13.15 (`--locked --offline`, environments outside the checkouts);
  - Node 24.22.0, with Playwright core and headless Chromium 160.0.8195.19;
  - SQLCipher 4.20.0 community;
  - Git 2.54.0.
- **Isolation:**
  - Every job ran in a sandbox profile with an executable allowlist that excludes all real assistant binaries.
  - Each job had an empty environment, a scratch home, temp folder and `NORTHSTAR_HOME`, and no keychain.
  - Network was loopback only, and writes only to the job's new output folder.
  - The isolation probes passed before any scored job.
- **Runners:** 21 batches, each an immutable driver copy with a digest manifest, an exit record and artifact digests per job. No runner was edited while running.
- **Inputs:** synthetic fixtures only. No model, account, vendor program, paid call or personal profile was used.

## Stage status

| Stage | Status | Headline |
|---|---|---|
| Checkpoint one: history permission and owner control | done | Clean denominator 198 rows per host: all four official checks 141 (09) vs 136 (08); incorrect grants 33 vs 40, every one disclosing; false blocks 7 vs 9; missing hints 18 vs 13. 09 fixes 8 of the 10 R1–R11 failures that 08 had, but fails 11 rows that 08 passed. On two held-out sets, 09 equals 08 and the literal classifier. |
| Checkpoint two: native protection and execution | done | Native gates 5/5; probe 22/22 in two temp areas. Protected 09: turns 12/12, all 14 catalog variants as the repository tests expect on both hosts (independently verified), and practice and work files recomputed correct. Ordinary mode keeps `read_off`. First protected pass was load-confounded and rerun. |
| Checkpoint three: reader | done (protected reader not run) | Official journey 56/56 on both versions, no page errors; 09 interaction median 1.81 s vs 2.34 s. The diagnostic probe gives 13/19 on both, with the same six gaps. |
| Checkpoint four: offline regression on 09 | done | One full run: 4,388 passed, 2 failed, 43 skipped (of 4,433). All 28 of 08's native failures now pass. The 2 new failures are non-platform 09 regressions (a practice return that stays open; an outline lead-in kept as a step), deterministic and passing on 08. Skips are unchanged from 08. |

Details and minimal reproductions are in `artifacts/findings.md`. Denominators by revision, arm, driver, host and condition are in `artifacts/results.csv`, requirement coverage in `artifacts/coverage.csv`, and reader timing, errors, provenance and revocation order in `artifacts/reader.csv`.

## Denominators

- **Preferences:** 16 sets, 198 scored rows per host; both hosts identical on every row.
  - Same session vs new session: 30/30 runs identical.
  - The 08-round English cycling runs whose logs were damaged are kept apart, labelled excluded, and replaced by rows rebuilt this round. The rebuilt rows are identical to them.
- **Reproductions:** R1–R11 (11 per arm); N1–N13 (13 per arm, post-hoc).
- **Upgrade:** 3 cases × 2 hosts, plus 2 control arms.
- **Execution:**
  - turns: 12 openings;
  - catalog: 14 variants × 2 hosts × (09 ordinary, 09 protected, 08 ordinary);
  - advance: 2 modes × 2 hosts × 3 arms;
  - course probes: 42 + 42 + 43 cases.
- **Reader:** 56 official checks, 19 diagnostic checks, per version.
- **Regression:** 4,433 tests on 09, against 4,408 on 08 (reused). 25 tests are new in 09 and not comparable.

## Matched changes, 09 vs 08

Same data, same drivers (byte-identical between versions), both hosts identical.

- **Fixed in 09.**
  - R1–R11: 9/11 correct, against 1/11.
  - 11 incorrect grants turned into refusals (reworded subject, relayed or pasted exception, omitted subject, the override leak, negated permission).
  - 6 false blocks after an owner decision now read (radio revoke, garden and Chinese cycling change of mind, English theatre near name, once and after withdraw).
  - Dependency rules: forecasts, quotes and tentative completions no longer unlock dependents (route probe 08 set 34/42 vs 29/42).
  - Native protection works on this Mac. 08's 28 platform test failures pass, and protected delivery, catalog execution and advance act with independently verified outputs.
  - Fewer library opens per answer, and faster reader interactions.
- **New in 09.**
  - English theatre: reworded requests after a standing refusal are granted and disclosed (N1, N2).
  - A broad Chinese rule is not applied at all (N6).
  - On unseen wording, a later owner decision (one-time permission, override, permanent change) is ignored and the read refused (N3, N4, N10, N12). This is the 08 regression class, fixed only on the development wording.
  - The development change-of-mind row lost its recall route and hint (N5).
  - Two verified dependencies stay blocked (route probe D3, DP2).
  - After 09 reopens 08 data, the garden owner view shows a placeholder activity and scope.
  - Two offline tests that pass on 08 fail on 09: a verified practice re-answer leaves the return open, and an outline lead-in ("these parts:") is kept as a step.
- **Unchanged and open in both.**
  - Held-out pottery sets: 7 incorrect grants per language, equal to the literal classifier.
  - A narrow exception under a broad rule never applies in English (N8).
  - A question about permission is read as permission (N9).
  - A qualifier change still reads (N11).
  - Verify-then-judge is refused or loses its hint (N13, R10).
  - Late and early tool calls return evidence after an upgrade and in both controls.
  - Partial adoption has no original-quote link.
  - The rare characters are missing from the quote dialog.
  - A homonym leaks into an answer.

## Deviations

1. **Wheels:** four locked macOS wheels were fetched from the public package host. Each was hash-verified, installed only into the disposable 09 environment, with no source build and no global cache change.
2. **pytest:** `--rootdir`/`-c` (same configuration), `-p no:cacheprovider`, `--junitxml` and `-rs` were added. An earlier focused batch without the root setting crashed before running any test and was replaced.
3. **Wildcard bind:** the sandbox cannot block binding a wildcard address; outbound traffic was refused.
4. **Protected catalog first pass:** stopped under heavy load. The 15-minute signal lifetime expired mid-run (findings 2f). All protected catalog and advance jobs were rerun at low concurrency; the first-pass results are excluded. Three focused tests hit by the same load were rerun alone and pass.
5. **Post-hoc runs:** upgrade controls, a logging copy of the upgrade probe and the N1–N13 reproductions, all labelled post-hoc.
6. **Timings:** only the serial reader timings are reported as comparable.
7. **Recheck:** the two new regression failures were rechecked alone on both versions (13 cases each). Nothing was written into either checkout, so no cleanup was needed.

## Blockers and gaps

- Protected reader: the protocol does not allow the flag there.
- Windows and Linux: no platform available.
- Installed assistants and real long-term benefit: outside the order.
- Specification conflict: another reader sees owner evidence. The upgrade expectation and the development set row 另一读者 disagree.

## Unresolved risks

1. **Disclosure against a standing rule (both versions).** Reworded requests (word order, time, medium, omitted subject, multiple products, pasted relay) read history and disclose. 09's gains do not carry over to held-out sets.
2. **Owner decisions ignored (09, on unseen wording).** Later permissions and permanent changes do not lift a standing rule. This is fail-safe for disclosure but wrong for the owner.
3. **Broad rule plus narrow exception.** 09 drops the Chinese broad rule; both versions never apply the English exception; 08 leaks its exception to other subjects.
4. **Signal lifetime counted from the offer.** Combined with three system-tool calls per protected store open, a slow machine turns an approved run into a hold.
5. **Reader fidelity.** Partial adoption cannot be traced to the original quote; the rare characters are absent from the quote dialog; a homonym leaks. Human usefulness is untested.

## Run cost and speed-ups (addendum after the return)

Added after the verified return, at the owner's request. These are suggestions for Computer A: product and order changes that would make validation cheaper. Nothing in this run was changed by them.

1. **Storage gate cost.**
   - On macOS, every 09 store open runs `fdesetup`, `df` and two `diskutil` calls (`core/db.py`), with no caching.
   - `diskutil` takes about 0.1 s at rest. Beside about 30 parallel jobs it took about 1.5 s per call, and preference cases then took 4–5 min each.
   - The single 09 regression took 45 min, against 4 min for 08.
   - Suggestion: cache the volume check per process and volume, and re-check only on failure.
2. **Signal lifetime.**
   - `sessions.TTL` (15 min) is counted from the offer's creation, not from the last verified step.
   - Under load, approved protected catalog runs and three focused tests held instead of completing. Reruns cost about 50 min.
   - Suggestion: count from the last verified step, or make the lifetime configurable for test harnesses.
3. **Order scope.**
   - The two host labels gave identical results on every set and arm in 09, as they did in 08.
   - Suggestion: once identity is shown, run one host per set, and reuse unchanged matched results more aggressively.
4. **Not CPU-bound.**
   - The machine has 18 cores. The limits were the system-tool calls on each store open and the signal lifetime.
   - The load average during the heavy phase was not recorded.

## Next action

The order's author decides the fixes for risks 1–5 and whether to adopt the speed-ups above. No follow-on work was started.
