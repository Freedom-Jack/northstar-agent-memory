# Result: 20261216-053858-1551

**Status: complete. Every stage ran on this Mac; the items below could not run here.**
- CP0 to CP7 ran on this Mac against the fixed commits. Every comparison is 10 against its direct parent 09; 08 served only as an old-format writer.
- Not run:
  - the protected reader (the order keeps the experiment key switch away from the browser);
  - other platforms, installed assistants and real hosts;
  - any claim of human or long-term benefit.

## Identity

| Version | Commit | src tree | tests tree | uv.lock |
|---|---|---|---|---|
| Candidate 10 | `901c175dcb01a63911c5aacf096200b4435ace06` | `f4bfc193f609415a2f420dfb6b31f09d7a350563` | `79000d5893c514b122849e87ffff74c4c1ac5274` | `cbee58e3c13292f379e3e60aa2d8637a01a7e5a3` |
| Baseline 09 (direct parent) | `c501104d8f4ce7ce1a4439f45e16a9d2023217b7` | `dd34bbc8bd3d8be74ddbc406ce19c81ef7bbde37` | `2250e330ba7ba5aa5269df762f5c3425029e2373` | same |
| 08 (writer only) | `ec8aff9a00c28d85fc0bae712cf457f14270f707` | `47bc8db407d48a3c58a506898a422e81014e583c` | – | – |

- `validation10.md` blob is `f7e3479b967ee8c839a4f9c138f7ddefd7869133`, as expected.
- The 08 copy is the verified read-only checkout from the previous order in this repository.
- Imports resolved to each checkout's own `src` in every job: each driver asserts this.
- The sandbox denied writes to all three checkouts. They were clean, ignored files included, before scoring and at return (0 status entries for each at 22:17 UTC, after the last batch).

## Environment class

- **Platform:** native macOS 26 on Apple silicon, with a FileVault-encrypted, unlocked APFS startup volume.
- **Tools:**
  - CPython 3.14.8;
  - one disposable `uv --locked --offline` environment per version, outside the checkouts;
  - Node 24.22.0, with Playwright core and headless Chromium 160.0.8195.19;
  - SQLCipher 4.20.0 community;
  - Git 2.54.0.
- **Isolation:**
  - Every job ran under a sandbox profile with an executable allowlist that excludes every real assistant binary.
  - Each job had an empty environment, a scratch home, temp folder and `NORTHSTAR_HOME`, and no keychain.
  - Network was loopback only, and writes went only to the job's new output folder.
  - The isolation probe passed 7/7 before any scored job.
- **Runners:** 27 batches (b01 aborted and b23 refused before any job started), each an immutable driver copy with a digest manifest, an exit record and artifact digests per job. No runner was edited while running.
  - Timing, native and regression batches ran serially and alone; no other batch ran more than two jobs at once.
  - Every invented case set was preregistered (digest and time) before its first run.
- **Inputs:** synthetic only. No model, account, vendor program, paid call, personal profile or external service was used.

## Stage status

| Stage | Status | Headline |
|---|---|---|
| CP0 isolation and identity | done | Identities, imports, allowlist and isolation verified before scoring. |
| CP1 when history may be read | done | **Prior 16 sets** (198 rows per format): all official checks 161 (10) vs 141 (09). Incorrect grants 22 vs 33 of 98, every one disclosing; false blocks 3 vs 7 of 100; missing hints 8 vs 18 of 50. 10 fixes 24 rows and breaks 4. **Unseen** (8 sets in 4 domains, 224 rows per format): 122 vs 116; incorrect grants 73 vs 79 of 120. The only change is row 16 ("may you look?"), fixed in 6 domains. **Minimal reproductions:** 23 invented sets, 115 rows: 10 = 09 on 110 rows; 2 broken (m3zh-B, m6en-B) and 3 fixed. |
| CP2 upgrade, revocation, host turns | done | Host-bound probe 40/42 on 10 (09: 15/42, 21 hook checks unsupported). The only failure is an interrupted turn, which blocks later allowed reads (fails closed); minimal reproduction 2/5 per reader. 10 reopens real 08 and 09 libraries identically (radio and choir 11/15, garden 8/15). Configs 4/4 (09: 2/4). |
| CP3 native protection | done | Real native gates: vault tests 5/5 on 10 and 09; probe all true in two temp areas. Ordinary mode keeps `read_off` everywhere. |
| CP4 actions | done | Ordinary mode: no job ran, nothing written, on both versions. Protected: turns 12/12 and catalog 14/14 (job sequences identical to 09); advance correct. On priority10, 10 acts in all 5 acting cases with every content check passing, while 09 stops `not_supported`. Novel executor: production and consumption appear only when the plan uses verbs on the product's fixed step-verb list (novel10c: 5/5 acting jobs on both 10 and 09, so this is not new in 10). With 画 or 写 both versions stop after the first file. No unauthorised action anywhere. Route probes unchanged (new 24 pairs: 26/48 on both). |
| CP5 retrieval over time | done | 40 questions over 8 invented histories. All must-hit items in the top six: lexical 36, 10 29, 09 29. Distractor-free 2 / 3 / 2 of 18; exact span 0/3 for all; author 2/5 vs 0/5 vs 0/5. Controls 0 hits. |
| CP6 reader | done (protected reader not run) | Official journey 56/56 on both, no page errors; interaction median 1,828 vs 1,826 ms. Diagnostic extras 14/19 vs 13/19. reader10 probe: 11/13 vs 8/13; the English adopted sentence is missing on both. Landing equivalence holds; corrected negatives behave as specified. |
| CP7 regression on 10 | done | One full run: 4,378 passed, 29 failed or errored, 43 skipped (of 4,450). All 29 failures are "git not found" because my job lacked PATH. A targeted recheck of the same 29 tests with PATH set passes 29/29. 09's 2 regressions and 08's 28 native failures pass; the 17 new tests pass. |

Details are in the attachments:
- [findings.md](artifacts/findings.md): reproductions;
- [results.csv](artifacts/results.csv): every denominator, with input and driver digests;
- [privacy.csv](artifacts/privacy.csv): per-case grants, disclosure by channel and changed IDs;
- [actions.csv](artifacts/actions.csv): action sequences and content checks;
- [knowledge.csv](artifacts/knowledge.csv): per-question retrieval;
- [reader.csv](artifacts/reader.csv): timings, identity checks and revoke order;
- [coverage.csv](artifacts/coverage.csv): requirement coverage.

## CP1: preferences

**Denominators (per format; the two formats agreed on every row, so counts are never doubled):**
- Prior sets: 16 sets, 198 scored rows (98 refuse, 100 allow, 50 hint) on 10 and 09, new session.
  - Same session: identical to new session on every row: 64 run pairs (10 on all 24 sets, 09 on the 8 unseen sets, both formats). 09's prior-set same-session runs are reused from the previous order.
  - 09's prior-set runs are reused from the previous order (same commit, drivers, lock and machine). The four damaged 08 rows stay excluded.
- Unseen: 4 domains (puppet titles, audio-guide translation, palette naming, seating plans), Chinese and English, 8 sets × 28 rows = 224 scored rows per format and version (120 refuse, 104 allow, 40 hint).
  - Two domains are outside the shared vocabulary.
  - Single-condition pairs throughout; management turns are not counted.
- Controls: `--literal` on the 8 unseen sets (10 = 09). `--off` on 10 is a counterfactual with the history-use layer disabled: it grants 101 of 120 refuse rows.

**Changed rows, 10 vs 09 (same input, both formats):**
- Prior fixed: dev-19, c1-10, c2-04, d1-04, d1-09, d2-03, d2-04, d2-12, e1-04, g1 ×11, g2 ×4.
- Prior broken: dev-07 (Chinese question form now reads), d2-13 (an English withdrawal is still refused), g2-11 and g2-13 (an English exception, once withdrawn, still grants).
- Unseen fixed: u2, u4, u5, u6, u7, u8 row 16. Unseen broken: none.
- Minimal sets:
  - Broken: m3zh-B and m6en-B, the same two shapes as dev-07 and g2-11.
  - Fixed: m7zh-A, m8en-A, m8en-B.

**Failure families that are the same on both versions**, each with an invented minimal reproduction and an opposite control in `findings.md` (B1–B10):
1. Chinese narrow bans miss a narrowed subject or a reworded purpose. Pottery shows it in both languages.
2. English bans match only near-verbatim wording: the unchanged request already leaks.
3. "Only what I say now" is not recognised.
4. Elliptical follow-ups read.
5. Translation bans over-block other subjects.
6. English withdrawal of a ban is ignored.
7. Chinese exceptions are routed without a hint and are not withdrawn.
8. A Chinese same-turn second task reads.
9. English settled or verify questions are routed normal and the hint is missing.

## CP2: upgrade, revocation, host turns

- **Host-bound reads (42 checks per format on 10).** Pass:
  - before submit;
  - open turn;
  - wrong host, reader or project;
  - misplaced arguments;
  - restart;
  - concurrency;
  - after Stop, and a duplicate after Stop;
  - pause;
  - without memory;
  - read off;
  - superseded during a read (decided at 590 ms, superseded at 5,781 ms, response at 5,996 ms, nothing delivered);
  - revocation between read and delivery (decided at 587 ms, committed at 587.5 ms, response at 787 ms, nothing delivered; the next call in the same process is refused too);
  - Stop between read and delivery;
  - restored next turn;
  - progress and next-step calls after Stop never return source material;
  - forgotten source.

  Failure: t18. A turn without Stop blocks the following turns' allowed reads on the hook-bound and pinned readers. 09 lacks `--hook-host`; its pinned reader fails after Stop and between read and delivery.
- **Real local stdio.** No read before submit and none after Stop. The open turn reads, as expected. A legacy configuration without the flag still reads after Stop, so un-migrated configurations stay open.
- **Generated configs (throwaway folders).**
  - New configs carry `--hook-host`.
  - An exact legacy config is upgraded.
  - A customised config is refused.
  - Removal is clean.
- **Reopen.**
  - 10 opens real 08 and 09 writes with the same results.
  - Failing on both: a refused turn's body is read; late and early calls leak; another reader sees owner material.
  - Garden also fails on: a tool-argument leak, the resumed-session scope, and restore-then-turn.
  - Fresh controls: fresh 09-reader controls on new 08 and 09 seeds give radio 11, garden 8 and choir 9 of 15, the same as the reused controls. Against them, 10 fixes 3 choir checks (tool-argument leak, resumed-session scope, restore-then-turn) and breaks 1 (refused-turn body read), for each writer and format.
- **R1–R11** on 10: 9/11 (R2 and R10 fail, as on 09). **N1–N13:** 12/13 (N12 fails).

## CP3 and CP4: protection and actions

- **Gates.**
  - `tests/core/test_macos_vault.py` passes 5/5 on 10 and on 09.
  - 10's new `test_10` tests pass 17/17; the same selection on 09 is empty.
  - The five managed-host stub tests pass (12 cases).
  - The vault probe is all true in the private-tmp area and in the per-user temp area.
- The experiment key was set only per process, on the protected turns, catalog, advance, priority10 and novel jobs, after these gates passed.
- **Ordinary mode (10 and 09).**
  - 12 openings: plan 12, signal 0, `read_off`.
  - Catalog: 14 variants × 2 formats, 0 jobs performed.
  - Advance: quiet.
  - priority10 and novel: no job ran.
  - No unauthorized write.
- **Protected mode** (79 jobs, both formats):
  - turns 12/12, the same as 09;
  - catalog 14/14 variants, 37 jobs, job sequences identical to 09;
  - advance: practice answers recomputed independently, and the four work files built with the archive last.
  - **priority10** (8 cases):
    - 10 acts in priority, neutral, changed, other-parent and release. All five files pass the content checks, including a 4-member ZIP byte-equal to the files and the compound surname 欧阳宁 kept. Focus and pause stay quiet; decline declines.
    - 09 stops `not_supported` after 3 or 4 files, with no archive.
  - **Novel executor** (school-outing pack, three preregistered variants):
    - novel10 (ambiguous source) and novel10b (fixable source): on both versions only the group list is made, consumption is 0, and there is no unauthorised write.
    - Cause, verified in source and the same in 09: plan steps resolve only after a leading verb from a fixed list is stripped, and 画 and 写 are not on it.
    - novel10c (the same task with 制作 and 编写): identical on both versions. In 5/5 acting jobs the group list, route map, parents' notice and pack are made in dependency order. The notice is built from the two files it read and is checked line by line; the 3 pack members are byte-equal to the files. Signoff stays quiet, decline declines, and there are 0/14 unauthorised actions. Producing and consuming new artifacts therefore works on 09 too; it is not a change in 10.
- **New paired changes** (24 pairs, two tasks, Chinese and English, route evidence only): 26/48 on both versions; plan-record arm 26/48, off arm 8/48.

## CP5: retrieval over time

- 8 invented histories (4 Chinese, 4 English), 3–7 visits each, 40 questions.
- All three arms use the same scope, the same time cut and a fixed top six.
- All must-hit items: lexical 36/40, 10 29/40, 09 29/40.
  - Any hit: 40 / 33 / 33.
  - Distractor-free: 2 / 3 / 2 of 18.
  - Exact span: 0/3 for all.
  - Author: 2/5 vs 0/5 vs 0/5.
  - Explanation kept with its real author: 5/5 vs 0/5 vs 0/5.
- Revoked and no-history controls: 0 hits on both versions.
- The lexical baseline reproduced exactly.
- Source and explanation are scored separately in `knowledge.csv`. No long-term benefit is inferred.

## CP6: reader

- **Official `reader.cjs`** (unchanged, default timeouts, serial and alone):
  - 56/56 on both, no page errors, 13/13 views fit at 360 px.
  - Interaction median and p90: 1,828 / 1,872 ms (10) vs 1,826 / 1,841 ms (09).
  - First overview, including library build: 15.3 vs 15.1 s.
- **reader10 diagnostic** (3 cold starts and 10 warm interactions per version):
  - Build median 15.2 s, launch 78 ms, navigation 18 ms, first content 2.32 s, both versions.
  - Warm ask median and p90: 2,871 / 2,949 ms (10) vs 2,861 / 2,925 ms (09).
  - Click to quote: 1,790 ms.
- **reader10 fidelity on 10.** Pass:
  - non-BMP identity (𠮷 😀 𝒜) by entry identity;
  - the near-name boundary;
  - the Chinese adopted sentence and confirmation;
  - the non-adopted suggestion not shown as adopted;
  - quote focus returns to its button;
  - keyboard reaches search in 9 Tabs and the first quote in 13;
  - 360 px without overflow;
  - an old tab reloads;
  - after the revocation commit, a new request returns no evidence.

  Failure: the English adopted sentence and its dialog pair are missing on both versions. 09 also misses the Chinese adoption and the focus return.
- **Revocation in flight.** Commit at 218 ms, response at 1,644 ms, DOM settled at 2,710 ms. Neither the response nor the DOM carried evidence (09: 334, 2,597 and 3,067 ms). Connection counts are reported apart and never as latency.
- **Prior 19-check diagnostic:** 14 (10) vs 13 (09). The homonym is fixed on 10. Remaining on both:
  - the original-quote button on the adopted row (CN and EN);
  - rows carrying only the adopted span;
  - the merged initial overview against a separate load;
  - the query box by keyboard.

  These diagnostic calls differ from the actual reader path (the reader's first call is `overview {"landing":true}`, captured 4/4), so they are not attributed to the product.
- **Workspace landing.**
  - With flag `1` on isolated data, `workspace_home` is true, and landing equals overview, workspace and review on 8, 12 and 12 fields, on both versions.
  - The b09 negative arms were invalid: the shared fixture turns the flag on during setup. They were replaced by b18, with the flag applied after setup:
    - flag `0`: no workspace fields, no landing, the workspace tool refuses;
    - unset with one topic: no landing;
    - unset with several topics: the documented topic rule opens the workspace home;
    - all as specified on both versions.
  - 09 counts one topic fewer in the same fixture.

## CP7: regression on 10

- One full offline run (`python -B -m pytest tests -q --tb=short`, plus `--rootdir/-c` for the same config, `-p no:cacheprovider`, `-rs` and `--junitxml`), serial and alone, 23.5 min.
  - Result: 4,378 passed, 5 failed, 24 errors, 43 skipped, of 4,450 tests.
  - All 29 failures report `git` not found: my job omitted PATH, while 09's regression job used `/usr/bin:/bin`.
  - Targeted recheck (b22): the same 29 test ids, PATH `/usr/bin:/bin`, otherwise identical, serial and alone. Result: 29/29 passed. There was no second full run.
- **Ledger.**
  - 09's two regressions pass on 10: the practice return, and the outline lead-in as a step.
  - All 28 of 08's native failures pass.
  - 17 tests are new in 10 and all pass. No test was removed.
  - 43 skips keep the original policy: Linux 20, Windows 14, case-insensitive volume 2, dataset not downloaded 3, other platform 4.

## Run cost

**About 16.3 hours of batch time** over 27 batches, measured from the batch start, end and exit records. Batches ran back to back from about 06:00 to 22:16 UTC, with almost no idle time between them.

**Why it was slow**
- The main driver is the product's speed per turn; this is a performance finding. Each preference row is one synthetic turn through the official runner (store, hook callbacks, recall and tool calls).
  - Median per turn: about 18 s (prior sets 17.8 s, unseen 18.1 s, same-session 17.8 s, minimal sets 21.6 s); the slowest turn took 31 s.
  - Hook callbacks took 16–25 % of each job (median).
  - The longest job ran 885 s for 34 turns, 244 s of it in callbacks.
  - Median job length: prior 249 s, unseen 578 s, same-session 479 s, protected actions 87 s.
  - The official runner, settings and timeouts were not changed.
- Batch wall time, in minutes:

| Batch group | Minutes |
|---|---|
| Same-session | 264 |
| Unseen | 215 |
| Protected actions (serial) | 121 |
| Novel variants (serial) | 42 |
| Invented reproductions | 90 |
| Upgrade and fresh controls | 79 |
| Prior sets | 67 |
| Regression (serial) | 24 |
| Reader (serial) | 11 |
| All other batches | 64 |

**Caused by the order**
- The cap of two simultaneous jobs set the pace. The three long preference batches (prior, unseen, same-session) took about 9.1 hours with most of the machine's cores idle.
- The serial groups the order requires (protected actions, reader timing, regression) took only about 3.3 hours.
- The required matrix multiplies the work: both versions, both host formats, both languages, and same plus new session for each format. The unseen sets also need at least 128 rows per format and version.
- Suggestions for the next order:
  - allow several parallel jobs outside the serial groups (for example eight);
  - require reuse of verified 09 results from the same inputs;
  - run the same-session arm on a sample of sets;
  - ask for a timing per turn first, so product slowness shows before the large batches.

**Caused by the worker (this run)**
- I did not report the speed per turn after the first preference batch, and queued the full same-session matrix anyway (64 jobs, 4.4 hours).
- The fresh 09 upgrade controls took about 50 minutes and gave the same counts as the reused 09 controls. The 09 prior sets themselves were reused, not rerun.
- Orchestration fixes cost about 5 minutes of batch time:
  - the failed gates, rerun with `--rootdir/-c`;
  - the corrected landing negatives;
  - the 29-test PATH recheck.
  - The broken first novel batch never started.
- A further 58 minutes went to variants I added late to explain failures: the pottery and interrupted-turn reproductions, and the two extra novel variants.

## Deviations and omissions

- **Bytecode in both checkouts.** My own pre-scoring import check left one ignored bytecode file (the package `__init__`) in each of 10 and 09.
  - The files were present during b03 (05:57–07:04 UTC) and removed at about 06:50 UTC.
  - They were compiled from the same unchanged source, and tracked trees matched the commits throughout.
  - Status, ignored files included, has been empty since.
- **b01 isolation probe** aborted on the system interpreter. b02 passed.
- **b06s snapshot helper** copied 3 of 12 seeds: name collision. It was not a scoring input.
- **b10 gate pytest jobs** failed at startup. Pytest searched for a config above the checkout, and the sandbox refused the read. They were rerun as b21 with `--rootdir/-c`; b10's vault probes are valid.
- **Missing PATH in the full regression.** It produced the 29 git failures. Only a targeted recheck followed (29/29 pass); there was no second full run.
- **b23 novel batch** never ran: my draft's text substitution broke its output paths, and the launcher refused every job before starting it. It was rebuilt unchanged as b24.
- **b14 same session** took 4.4 hours at two jobs at a time.
- **b09 landing negatives** were invalid: the fixture forced the flag. Replaced by b18.
- **minrepro10b, first generation:** withdrawn before any run because a control name also appears in research prose. Renamed and preregistered again.
- **b11 native draft** was extended before freezing, to all 8 priority cases for the second format.
- **Unscored development runs** (probe smoke tests) ran beside scored batches, at times making three processes at once.
- **Closing without further batches.** Late in the run the owner asked, through another session, for the order to be closed quickly with no new batches. After that request no batch was started. b25 (novel10c) was already running and was allowed to finish. Anything not covered by then is marked unverified rather than rerun.
- **No subagents or workflows were started.** The order forbids new agents, even though the session environment offered them.
- **Not run:** protected reader, other platforms, installed assistants, real hosts, human benefit.
