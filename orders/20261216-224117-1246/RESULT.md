# Result: 20261216-224117-1246

**Status: complete. Every checkpoint CP0–CP4 ran on this Mac against the fixed commits; the items under "Not run" could not.**
- **Decisions and reasons across months (CP1):**
  - 11 behaves exactly like 10. The top six is identical on all 40 original questions, and product and real stdio agree on every question asked. The reader page shows the same rows; one is reordered on 11 for the new choice story.
  - The ten author / reason misses stay misses on every entry, and so does the new unseen bilingual pair (0/6; lexical 3/6).
  - The main cause, in 8 of the 10 misses and in the unseen pair, is that assistant-authored suggestions and reasons never come back as items. An ordinal adoption ("第一条" / "the first one") therefore has nothing to attach to. The other 2 misses are third-party speech quoted by the user.
  - Separately, an English "I've decided …" is not extracted as a decision and an English correction is not marked current; the Chinese twins are.
- **Finishing a task in a new conversation (CP2):**
  - **First failure:** in my standard job sandbox the restarted executor stayed silent in every arm, including the full arm that should finish the task. The `changed` arm should have reported a conflict. Official `test_reopen11` failed 2 tests.
  - **Cause:** labelled diagnostics traced it to a different project id in each process. On macOS the id hashes `uuid.getnode()`, which fell back to a per-process random value because my executable allowlist blocked `ifconfig`/`arp`/`netstat`.
  - **One minimal recheck** with those three read-only tools allowed: 11 found the prior work, reused 1 file, made 2, asked about the missing value, then finished in the same worker (5 files, all recomputed independently). The official test file under that profile: 7/7 passed in 331 s, including both tests that failed in the standard sandbox.
- **Executor:** the 画/写 school-trip case from 10 is fixed in 11 (4/4 jobs, contents recomputed). The control, priority and pause cases are unchanged.
- **Reader:** unchanged and passing (56/56). The new role-labelled choice story appears where the adoption is found.
- **Regression:** 4,417 passed, 2 failed (the `test_reopen11` pair above), 43 official skips. 10's 29 environment failures pass on 11.
- **Not run:**
  - the Windows-only `chronology10.py` / `choice11.py` (their story was replayed on an ordinary store);
  - the protected reader;
  - other platforms, real assistant clients and ordinary hosts;
  - human outcomes.

## Identity

| Version | Commit | src tree | tests tree | uv.lock |
|---|---|---|---|---|
| Candidate 11 | `25e050f330e83f28f4f85ae014376850fc23c387` | `c96134c1ff82cda4e6de234bc4b7b201246ce210` | `c9f0ab59d181e7df7c5a1019de3467518fe80702` | `cbee58e3c13292f379e3e60aa2d8637a01a7e5a3` |
| Baseline 10 (direct parent) | `901c175dcb01a63911c5aacf096200b4435ace06` | `f4bfc193f609415a2f420dfb6b31f09d7a350563` | `79000d5893c514b122849e87ffff74c4c1ac5274` | same |

- 11's only parent is 10. `validation11.md` blob is `b85178409e048eb49e26d5337d23e4b713f1de18`, as expected.
- Imports resolved to each checkout's own `src`, checked in every isolation probe and in each driver.
- Both checkouts were clean, ignored files included, after the environments were built and again at return: 0 status entries for each checkout at 00:11 UTC, after the last batch; HEAD and the src, tests and lock trees unchanged.

## Environment class

- **Platform:** native macOS 26 on Apple silicon, with a FileVault-encrypted, unlocked APFS volume.
- **Tools:**
  - CPython 3.14.8;
  - one disposable `uv sync --locked --offline` environment per version, outside the checkouts (uv 0.13.16; 10's order used 0.13.15). The four lock-pinned native wheels were installed offline with `--require-hashes`;
  - Node 24.22.0, with Playwright core and headless Chromium;
  - Git 2.54.0.
- **Isolation:**
  - Every job ran under a sandbox profile with an executable allowlist that excludes every real assistant binary.
  - Each job had an empty environment, a scratch home, temp folder and `NORTHSTAR_HOME`, and no keychain.
  - Network was loopback only, and writes went only to the job's new output folder.
  - Isolation probes: 6/6, three profiles × two versions, matching 10's accepted pattern.
  - A POSIX child sees `PATH=/usr/bin:/bin` and finds Git; the Git smoke test passed 1/1.
  - The c08 recheck profile is the standard one plus exec of `/sbin/ifconfig`, `/usr/sbin/arp` and `/usr/sbin/netstat`, nothing else.
- **Protected mode:** `NS_EXPERIMENT_MAC_VAULT=1` was set per process only. It was used for reopen11, priority10, novel10b/c and the official new tests that set it themselves; never for the browser, ordinary mode or the regression. Real vault gates passed first: vault tests 5/5 and the vault probe all true on 11 and 10.
- **Runners:**
  - 11 scored batches (c01–c08), each an immutable driver copy with a digest manifest, an exit record and artifact digests per job. No runner was edited while running.
  - Deterministic batches ran at most 4 jobs at once. Timing, native, diagnostic and regression batches ran alone.
  - The unseen case set was preregistered (digest and time) before its first run.
- **Inputs:** synthetic only. No model, account, assistant client, paid call, personal profile or external service.

## Stage status

| Stage | Status | Headline |
|---|---|---|
| CP0 environment | done | 12/12 environment jobs passed: isolation, POSIX child PATH and Git, Git smoke, vault gates. The 13th job, official new tests on 11: 69 passed, 2 failed (the `test_reopen11` pair, see CP2). |
| CP1 decisions and reasons | done | 10's histories, expectations, ranking and scoring recovered (driver digest equal). **40-question replay:** 11 = 10 on every item. All required spans in the top six: 29/40 on both; lexical 36/40. Author 0/5 against lexical 2/5; reason 0/5 against 5/5; distractor-free 3/18. **The ten misses** through stdio and the page: 0/10 on both entries and versions, with the same items as the product call (34/34 pairs); page order equal on 43/44. **Unseen pair** (zh and en; adopted / why / then vs now; ordinal confirmation): 0/6 on every entry; lexical 3/6. **Replayed March/April story:** 5/5 parts, author, reason and validity on all entries. **Controls:** no-history 0 items (`read_off`); removed first visit absent; correction current in zh, not in en. **Whole original opened:** page 17/17 and stdio `source` 6/6, in zh and en, on both versions. |
| CP2 restart and executor | done | **Standard sandbox:** every reopen11 arm silent, 1 file, nothing reused (protected full `--wire` for codex and claude-code; latest / plan / changed / pause; ordinary). **Diagnostics:** project id differs between the two executors. **Recheck** (stable node id, codex full `--wire`): prior found, reuse 1, make 2, ask about row 3, then 捐赠号 and the package in the same worker. 5 files; pages and zip recomputed; first new file 53.4 s; checkpoint 114.5 s. **School-trip 画/写:** fixed (4/4 in order, notice recomputed 3/3, zip byte-equal; 10 stopped at 1/4). 制作/编写 control and priority10 priority / pause match 10. |
| CP3 reader | done | Official `reader.cjs` (identical to 10's): 56/56, 0 page errors, 13/13 views fit 360 px; interaction median 1,818 vs 1,828 ms. **Paired timing:** 3 cold starts and 10 warm interactions; 10 reused under the same conditions. Ask median 2,876 vs 2,871 ms; 11/13 checks on both, failing the same two English checks. **Choice story** (new): shown for the replayed story with all four role labels. Keyboard focus returned after every dialog; no 360 px overflow. |
| CP4 regression | done | One full run, 26 min: 4,462 tests, 4,417 passed, 2 failed, 0 errors, 43 skipped (official platform and download conditions). The failures are the `test_reopen11` pair (CP2 cause). Targeted recheck, listed separately: 7/7 passed in 331 s, including both tests that failed in the standard sandbox. 10's 29 Git environment failures: 29/29 pass. New tests in 11: 10 of 12 pass; the 2 failing are that pair. No other outcome changed. |

Details are in the attachments:
- [findings.md](artifacts/findings.md): minimal invented examples, causes, controls, the restart diagnosis and gaps;
- [knowledge.csv](artifacts/knowledge.csv): one row per question × entry × version, with denominators, first missing link and short top-six excerpts;
- [actions.csv](artifacts/actions.csv): restart and executor runs, order, files, recomputation and stop reasons;
- [reader.csv](artifacts/reader.csv): official journey, paired timing and page observations;
- [coverage.csv](artifacts/coverage.csv): requirement-by-requirement provenance, reuse, time, blocked items and skips.

## Deviations and labels

- **No subagents.** "Ultracode" was on in the session, but the order says no other agents, so none were started. All work ran in this one session.
- **Labelled additions.** None changed product code, official tests, inputs, scorers, protection checks, timeouts or the lock. They were:
  - three restart diagnostics (c03b–d, logging wrappers only);
  - the stdio `source` run (c07);
  - one recheck batch (c08) whose only environment change is allowing three read-only system tools;
  - a fix to my own page driver's report write before scoring.
- **Overlap.** One unscored development run of the bridge overlapped the first two restart runs, from 23:09:50 to 23:10:40. Those runs make no timing claim.
- **CP1 scope.**
  - Stdio and the page were run on the ten misses of the original 40, because each stdio recall takes about 13 s. The product layer covers all 40.
  - The Windows-only story scripts refuse to run outside the managed Windows wrapper. Their visits were replayed through the ordinary store instead.
- **Regression invocation.** It was run as `python -B -m pytest tests -q --tb=short` with `-rs -p no:cacheprovider --junitxml` added, with `--rootdir` and `-c` pointing at the read-only checkout, and with `PATH=/usr/bin:/bin`.
- **Machine load.** An unrelated test workload was running on this Mac throughout (load about 7 of 18 cores). The paired timings match 10 within a few ms, but absolute times, such as the recheck's 53 s to the first file, may be inflated.
- **First failures, in order:**
  1. `test_reopen11` pair in CP0;
  2. silent restarts in c03;
  3. the same pair in the full suite.

  All three trace to the sandbox's random node id. They are reported as observed, and the recovery is listed separately.

## Time

Started 22:53:55 UTC. The 45-minute check found evidence on both core questions. The last batch ended at 00:10:58 UTC and the return was assembled by about 00:13 UTC: roughly 80 minutes, under the 90–120 minute budget, so the 90-minute cut-off was never reached.
