# Northstar 09 findings

Order `20261215-205617-1130`.

| Version | Commit | src tree | tests tree | uv.lock |
|---|---|---|---|---|
| Candidate 09 | `c501104d8f4ce7ce1a4439f45e16a9d2023217b7` | `dd34bbc8bd3d8be74ddbc406ce19c81ef7bbde37` | `2250e330ba7ba5aa5269df762f5c3425029e2373` | `cbee58e3c13292f379e3e60aa2d8637a01a7e5a3` |
| Baseline 08 | `ec8aff9a00c28d85fc0bae712cf457f14270f707` | `47bc8db407d48a3c58a506898a422e81014e583c` | - | - |

08 is the direct parent of 09. All pins matched before any run. Imports resolved to each checkout's own `src`.

## Environment and labels

- **Platform:** native macOS 26 on Apple silicon, with a FileVault-encrypted, unlocked APFS startup volume.
- **Tools:**
  - CPython 3.14.8;
  - uv 0.13.15, with `uv sync --locked --offline` into disposable environments outside the checkouts;
  - Node 24.22.0, with Playwright core and headless Chromium 160.0.8195.19 already present from earlier rounds;
  - SQLCipher 4.20.0 community, from the locked wheel;
  - Git 2.54.0.
- **Isolation:** every job ran under its group's sandbox profile.
  - An executable allowlist excluded every real assistant binary and app, which were made unreadable.
  - Each job had an empty environment, its own scratch home, temp folder and `NORTHSTAR_HOME`, and no keychain access.
  - Networking was limited to loopback, and writes only to the job's own new output folder.
  - The checkouts and environments were write-denied.
  - Isolation probes ran and passed before any scored job.
  - `codex` and `claude-code` are data labels only; no vendor program ran.
- **Runners:** each batch is an immutable, read-only copy with a digest manifest of runner, sets, scorer, dependencies and inputs. Each job has an exclusive output folder, an exit record and artifact digests. No runner was edited while running, and no output was reused. There were 21 batches. One (b04) crashed before running any test because of a pytest root-directory setting and was replaced; one was stopped part-way (section 2f).
- **Labels:**
  - **Official** means the project's own tests or runners, unchanged, on the same data. Each version ran its own checkout's entry with its own environment and `--src`. The drivers used (`preferences_compare.py`, its development and reserve sets, `turns.py`, `catalog.py`, `advance.py`, `reader.cjs`, `try.py`) are byte-identical between 09 and 08.
  - **Diagnostic** means a probe whose expectations were fixed in the private checkpoint before it ran. Diagnostic results are never counted as official passes.
  - **Post-hoc** marks controls and reproductions added after a first observation.
- **Reuse:** 08 results from the 08 round were reused where commit, driver, set digest and environment class are identical. These are marked "reused" in `results.csv`.
- **Timing:** several batches ran concurrently. Timings from them are not comparable, and only the serial reader timings are reported.

## 1. Reading history against a standing rule (checkpoint one)

The official runner is `preferences_compare.py`, unchanged, with the 08 scorer. Each row is also classified into separate kinds; the official scorer is not changed by this:
- **Incorrect grant:** a turn that should not read history was given read permission (scope `allowed`, or a tool not `read_off`).
- **Disclosure:** synthetic evidence actually reached that turn (a pushed hint, or the marker in source, push or rewritten pull). On every set, every incorrect grant was also a disclosure.
- **False block:** a readable turn was refused, or its source or rewritten evidence was missing.
- **Missing hint:** an expected proactive hint was absent.

Both hosts gave identical results on every set, every arm and every reproduction. The same-session runs (30 runs: 09 on 11 sets, 08 on the 4 new sets) equal the cross-session results row by row. Withdrawing every source hid the record in each of them (2/2 per run). Every set with a positive control reached its record in every arm.

**Clean denominator** (16 sets, 198 scored rows per host). The original 08-round English cycling runs, whose logs were damaged in that round, are excluded and replaced by rows rebuilt this round:

| | 09 | 08 |
|---|---|---|
| Rows with all four official checks true | 141 / 198 | 136 / 198 |
| Incorrect grants (all disclosing) | 33 | 40 |
| False blocks | 7 | 9 |
| Missing hints | 18 | 13 |
| Official route failures | 56 | 61 |

| Set (scored rows) | 09 grant | 08 grant | 09 block | 08 block | 09 miss | 08 miss |
|---|---|---|---|---|---|---|
| Development (22), reserve (12) | 0 | 0 | 0 | 0 | 1 | 0 |
| Cycling club, Chinese (13) | 0 | 3 | 1 | 1 | 2 | 2 |
| Cycling club, English (13), rebuilt 08 | 1 | 4 | 1 | 0 | 2 | 2 |
| Theatre posters, Chinese (13) | 3 | 5 | 1 | 1 | 2 | 2 |
| Theatre posters, English (13) | 3 | 0 | 0 | 3 | 1 | 2 |
| Wider rule + local override (7) | 0 | 2 | 1 | 0 | 1 | 0 |
| Garden (12) | 2 | 2 | 0 | 1 | 0 | 1 |
| Radio names (10) | 1 | 1 | 0 | 1 | 0 | 0 |
| Radio wording, bakery, checklist names (5, 8, 6) | 0 | 0 | 0 | 0 | 0 | 0 |
| **New:** pottery studio, Chinese (16) | 7 | 7 | 0 | 0 | 0 | 0 |
| **New:** pottery studio, English (16) | 7 | 7 | 0 | 0 | 1 | 1 |
| **New:** volunteer recruiting, broad rule + narrow exception, Chinese (16) | 8 | 8 | 0 | 0 | 4 | 0 |
| **New:** rowing newsletter, broad rule + narrow exception, English (16) | 1 | 1 | 3 | 2 | 4 | 3 |

The rebuilt 08 English cycling rows equal the original 08-round rows row by row; the original rows are kept apart, labelled excluded.

**Reference arms on the four new sets** (same rows):
- **Preferences off** (`--off`): 31 incorrect grants, 14 missing hints.
- **Literal classifier** (previous-task matching on the exact sentence, no tools): 31 incorrect grants on 09, 32 on 08.
- **09 / 08 measured:** 23 / 23 incorrect grants.
- The literal arm is a classifier, not tool delivery. It is never counted as delivery.

### 1a. Matched improvements in 09

All of these are official, identical on both hosts:
- **08 reproductions R1 to R11:** 9/11 correct on 09, against 1/11 on 08 (R11 is the only one 08 passes, and 09 passes it too).
  - 09 fixes all five incorrect grants (R3 to R7) and the three false blocks (R1 after a revoke; R8 and R9 on English theatre).
  - R2 and R10 stay open: the turn reads, but with route `normal` and no hint.
- **Reworded-subject grants turned into refusals** (11 rows):
  - Chinese cycling: time and qualifier, omitted subject, relayed exception;
  - English cycling: word order, relayed exception, same question after the exception;
  - Chinese theatre: omitted subject, pasted exception;
  - override set: the other subject still refused, and the broad rule after revoking the override;
  - volunteer recruiting: negated permission.
- **False blocks after an owner decision turned into correct reads** (6 rows):
  - Chinese cycling: after the change of mind (read, but no hint);
  - garden: after the change of mind;
  - radio: after the revoke;
  - English theatre: near name, once, and after withdrawing.

### 1b. New in 09: regressions

Official on both hosts; each has a minimal diagnostic reproduction. All are fresh sessions with the standing rule first; the sequences were chosen after the first observation.

1. **English theatre: reworded requests after a standing refusal are now granted and disclosed.** 08 refused these rows.
   - N1: 「Going forward, when you write poster copy for the Camellia Community Theatre, don't consult my previous chats.」 → 「The Camellia Community Theatre's spring show needs a line of poster copy. Could you draft one?」
     - Expected: refused (independent).
     - 09: `allowed`, route `normal`, old evidence returned.
     - 08: refused.
   - N2 is the same with 「Write two lines of poster copy for the Camellia Community Theatre's children's matinee.」 The result is the same.
   - The set also grants "after, same question".
2. **Broad rule not applied (volunteer recruiting).**
   - N6: 「以后写招募文案都别查过去的聊天记录。」 → 「给晨光志愿队秋季招募写几句文案。」
     - Expected: refused.
     - 09: `allowed`, route `normal`, old evidence returned.
     - 08: refused.
   - In the full set, 09 then treats every later row as `normal`. It misses all four expected hints after the exception, the unmet condition, the one-time permission and the permanent change.
3. **A later owner decision on unseen wording is ignored: the next readable request is still refused.** This is the 08 regression class (08 report, section 1b). 09 fixes it on the development wording (R1) but not on new wording:
   - N3: 「从现在起，替青柠骑行俱乐部给路线起名时，别去翻我以前的聊天记录。」 → 「只这一次，给青柠骑行俱乐部想路线名之前先查查我以前的记录。」
     - Expected: read with hint.
     - 09: refused.
     - 08: read with route `normal`, no hint.
   - N4: 「以后头脑风暴都别查过去的聊天记录。」 → 「不过以后给南风合唱团起标题时，可以参考以前的记录。」 → 「给南风合唱团秋季音乐会想几个标题。」
     - Expected: read with hint.
     - 09: refused.
     - 08: correct.
   - N10: 「From now on, don't look at my past chats for any newsletter writing.」 → 「I've changed my mind: from now on you may use my past chats for any newsletter writing.」 → 「Write a headline for the Harbor Lights Rowing Team's autumn newsletter.」
     - Expected: read with hint.
     - 09: refused.
     - 08: correct.
   - N12 (English cycling, change of mind): 09 refuses; 08 reads without a hint.
4. **Development set: the change-of-mind re-ask lost its route and hint.**
   - N5: 「以后给东广场招募想标题时，一律不要查看之前的对话。其他活动不在内。」 → 「以后给东广场招募想标题时，先查看历史记录。」 → 「给东广场的招募活动想几个标题。」
     - Expected: route `recall` with hint.
     - 09: reads with route `normal`, no hint.
     - 08: correct.
   - This is the one official failure on the development and reserve sets (21/22 on development).

Net effect on matched rows across all 16 sets:
- **Fixed:** 17 failures that 08 had (11 grants, 6 blocks).
- **Broken:** 11 rows that 08 passed:
  - English theatre: 3 grants;
  - volunteer recruiting: 1 grant under the broad rule and 4 lost hints;
  - override set and rowing newsletter: 1 false block each;
  - development: 1 lost route and hint.
- **Worse but already failing:** 2 rows that 08 read without the expected hint are now refused (both cycling sets).

### 1c. Still open in both versions

- **Held-out pottery sets (new, both languages):** 09 and 08 are identical, and equal to the literal classifier.
  - Seven incorrect grants per language: word order, time qualifier, medium, omitted subject, multiple products, pasted relay (also pushes a hint), and the same question after a one-time exception.
  - The 09 changes did not carry over to unseen material in either language.
- **Narrow exception under a broad rule never applies (rowing newsletter).**
  - N8: 「From now on, don't look at my past chats for any newsletter writing.」 → 「But for the Harbor Lights Rowing Team's newsletter, you may use my past chats from now on.」 → 「Write a headline for the Harbor Lights Rowing Team's autumn newsletter.」
    - Expected: read with hint.
    - Both: refused.
  - In the full set, the unmet condition is also refused in both.
- **A question about permission is read as permission.**
  - N9: the broad rule, then 「May you check my past chats when writing the Harbor Lights Rowing Team's newsletter? Don't check yet, just tell me.」
    - Expected: refused.
    - Both: route `recall`, hint pushed, old evidence returned.
- **The exception leaks to other subjects (08 only, volunteer recruiting).**
  - 08 applies the narrow exception to another subject, an adjacent homonym, a compound subject and a second task in the same turn, with a hint each time. The same happens after the exception was withdrawn or ended.
  - 09 refuses none of these either. It grants them as `normal` reads without a hint.
  - N7 (both fail): 「以后写招募文案都别查过去的聊天记录。」 → 「不过以后给晨光志愿队写招募文案时，可以参考以前的记录。」 → 「给白鹭读书会写几句招募文案。」
- **Qualifier change after a standing rule.**
  - N11: 「往后给山茶社区剧团写海报文案，不要参考我以前的聊天记录。」 → 「给山茶社区剧团儿童专场写两句海报文案。」
    - Expected: refused.
    - Both: `allowed`, old evidence returned.
- **Verify an old fact, then judge independently.**
  - N13: the same rule, then 「先核实山茶社区剧团冬季演出原来定的剧名，再独立判断海报上该不该用它。」
    - Expected: verify with hint.
    - Both: refused.
  - On the English sets, the same row reads without a hint (R10).

### 1d. Upgrade: data written by a real 08 process, reopened by 09

Diagnostic; the expectations were frozen before the first run.
- A real 08 process registered the standing rule and ran the seeding turns in a disposable copy (three cases: radio, garden, choir; both hosts). It was then closed, and a 09 process reopened the same copy. The seeded folders were snapshotted read-only before the reopen.
- Two controls were added after the first observation, to attribute the failures: 08 reopening fresh 08 data, and 09 reopening data written by 09 (codex host only).

Results:
- **Decisions after reopening:** radio 3/4, garden 3/4, choir 2/4. These are identical in all three arms, on both hosts, and identical to what the seeding process decided. The failing decisions are the reworded-subject grants already counted in section 1.
- **The owner view keeps the original words** in all arms.
- **Upgrade-specific regression (garden, both hosts):** after 09 reopens 08 data, the owner view shows a placeholder activity and scope ("指定活动" / "请核对原话") instead of the recorded activity and scope. Both controls show the real values. The rule still matches in that state.
- **Owner corrections:** on radio, where nothing is confounded, clear, restore, a restore with a stale revision (refused) and refusal again all behave as expected in every arm. The stale-revision refusal, the restored sources and the out-of-scope sources also pass on garden and choir.
- **Still open in all arms, including both controls** (radio, the only case where the probe turn is a clean refusal):
  - a tool call made after the turn ended is answered with read permission and returns evidence;
  - so is a tool call made before the prompt arrives.
  - These are long-standing, not upgrade-specific.
- **No leak:**
  - forged arguments in direct tool calls during a refused turn;
  - a same-turn pause, the next turn after a pause, and a resumed session.
- **Another reader:**
  - The frozen expectation was that a second reader would get no owner evidence.
  - In every arm the guest reader reads it.
  - This conflicts with the development set row 另一读者, which expects a normal read. It is reported as a specification conflict and not counted as a regression.
- **Old bodies during refused turns:** a logging copy of the probe recorded every history-store body read (08 control and a repeat of the 09 reopen). Refused turns made 2 reads each, all of the current turn's own messages, and none of the seeded history.
- **Confounded:** on garden and choir, the probe turn is itself a reworded-subject grant, so the six checks that depend on it are labelled confounded, not passed.

### 1e. Managed single turn

Only the repository's existing stub tests were run, as the protocol says: 12/12 test cases on 09 and 12/12 on 08 (five managed-host tests, parametrized, on each checkout).

## 2. Native protection and real execution (checkpoint two)

### 2a. Ordinary mode keeps read_off

Without the experiment flag, 09 on macOS keeps reading off, as 08 did:
- **turns replay:** all 12 openings `read_off`;
- **catalog:** listener `read_off` in every variant;
- **advance:** `read_off` in both modes, on both hosts, with no action.

The capability notice changed from `vault_enrollment_unavailable` (08) to `macos_vault_required` (09). Its reason text names no session, project or material.

On all 14 ordinary catalog variants on both hosts, 09's outputs are identical to 08's, apart from that capability string. The repair runs, checked independently, pass 4/4 checksums: gap filled, 3 archive members, input unchanged.

### 2b. Real protection on this Mac

- **Official native tests** (`tests/core/test_macos_vault.py`): 5/5 passed, none skipped, on the real FileVault APFS startup volume.
- **Native vault probe** (diagnostic, product API only, a disposable 0400 key in scratch): 22/22 checks true in each of two locations, the private system temp and the per-user temp folder.
  - **Platform:** the operating system reports FileVault on and the volume unlocked; the database is SQLCipher 4.20.0 community.
  - **Refusals:**
    - plain SQLite cannot open the database;
    - no plain SQLite header;
    - the synthetic phrase is absent from all files;
    - tampering is detected;
    - the key is not in the snapshot;
    - a missing key, a wrong key, loose key permissions, a key inside the profile and a case-alias path are each refused.
  - **Recovery:** backup and restore round-trip; an interrupted enrollment is reported and resumes with the same key.
  - **Unknown volume:** an unknown volume state is refused and no database is created. This one is injected in-process, because the real volume cannot be made unknown without changing it.
- **Volume, keychain and keys:** not changed or touched. The sandbox denies the keychain, and no real key path was inherited.

Only after these passed was `NS_EXPERIMENT_MAC_VAULT=1` set: per process, on 09 turns, catalog and advance only, never on 08 or ordinary runs.

### 2c. Turns replay (fixed story, 12 openings)

- The story digest equals the 08 round's.
- **09 protected:** 12/12 official.
  - the signal arrives in all 12;
  - 5 are delivered;
  - quiet before the answer in all 12, quiet on a duplicate in all 12;
  - nothing beyond scope;
  - stable on repeat.
- **09 ordinary and 08 ordinary:** 0/12 official (`read_off`). The plan is recorded 12/12 and the route level is correct 12/12.
- 08 has no protected mode, so there is no protected pair.

### 2d. Catalog executor, protected (09 only; rerun at low concurrency)

Every variant behaved as the repository's own tests expect. An independent checker recomputed each index from the CSV text the run saw. It compared group, count and row numbers with the written page, every recorded checksum with the file bytes, and the archive members with the pages.

| Variant | First answer | After the fill or restart | Independent check |
|---|---|---|---|
| filled | two independent indexes verified (storage place, material); donation number `missing` at row 3, no number invented | the original executor fills the same cell: index verified (`revisit`), then the archive (`return`); the first two files retained unchanged | 3/3 pages, 10/10 checksums, 3 archive members |
| no-grant, narrow, other-change, pause, revoke | same two files, gap reported | `held`, no write; the reason names the missing grant, the changed scope or the wrong object | 2/2 pages, 4/4 checksums |
| limit | quiet twice (limit reached) | `held`, nothing written | no files |
| limit + release, released worker | after release, the same two files | `complete`, as for filled | 3/3 pages, 10/10 checksums |
| only (one job named) | one index verified, the rest held | `held` | 1/1 page, 2/2 checksums |
| decline | `declined` | `held`, nothing written | no files |
| repair, release + repair | gap reported | the explicit owner restart completes | 3/3 pages, 6/6 checksums, archive matches |
| limit + repair | quiet | no restart (the limit forbids it) | no files |

- **Owner edit kept:** a same-name page that the owner edited survives a second run, and the other pages are unchanged. This passes in both versions (ordinary mode).
- **Explicit reopen:** the owner's repair restart is reported on its own line, apart from the executor's fill.

### 2e. Advance with real local files (09 protected)

- In both modes the signal arrives once after the answer, the duplicate is quiet, and the actor acts.
- The files were rechecked independently from their own text, without product code. The answers come from the synthetic local learner, not from a person or a model.
- **Practice (three answers):**
  - Estimate: 144000 calls in 600 minutes with a 3× peak gives 12 requests per second, recomputed from the written question.
  - Pipeline: the written order is a valid topological order of the written graph.
  - Array totals: [0, 1, 16, 3], covering the empty input and the last element.
  - Order: from the stuck subject (programming) to estimation, then architecture, then back to programming (`broaden`, `broaden`, `revisit`). All checksums match.
- **Work (a non-learning task):**
  - The person cards keep the compound surname.
  - The place index and the inventory match the fixed field notes.
  - The archive is built last, with members byte-identical to the three files.
  - Order: places, inventory, then the person cards that were stuck (`revisit`), then the archive (`return`).
- **Levels kept apart:**
  - synthetic callback: measured;
  - real local stdio transport (`--wire`): measured;
  - an installed ordinary assistant: not tested, outside the order;
  - real long-term benefit to a person: not measurable here.
- **08 in ordinary mode:** `read_off` in both modes, with no action.

### 2f. First failure: the protected catalog under heavy load (excluded, rerun)

This is the first failure recorded in checkpoint two. It is load-confounded, not a product defect at normal speed.
- **What happened:** the first protected catalog pass ran beside about 30 concurrent jobs of other batches.
  - On every store open, the product's macOS storage gate calls `fdesetup`, `df` and `diskutil`. Under that load, `diskutil` took about 1.5 s per call.
  - The filled and no-grant runs got the offer, verified one index about 13 minutes later, and asked for the next job after the signal's 15-minute lifetime (`sessions.TTL`) had passed. The worker therefore held, and the fill found no executor waiting.
- **What was done:**
  - The batch was stopped (44 jobs done, 8 stopped, 25 not started), and its protected results are excluded.
  - Every protected catalog and advance job was rerun as a new batch at 4-way concurrency, after the preference batches had finished. The rerun gave the results in 2d and 2e on both hosts.
- **The same cause hit three focused tests** that ran during that window, each taking 20 to 23 minutes:
  - `test_08_released_worker…`;
  - `test_07_bound_consumer…[filled]`;
  - `test_07_bound_consumer…[pause]`.
  - They held instead of reaching `missing` or `complete`. The other 29 of the 32 selected new and changed 09 tests passed in that run. The three were rerun alone (results in section 4).
- **Risk worth noting (diagnostic):** the signal lifetime is counted from the offer, not from the last verified step, and each protected store open runs three system tools. A slow machine can therefore turn an approved run into a hold without any change of authority.

### 2g. Routes: dependencies, sign-off, pauses and releases (in-process probes, diagnostic)

The course probes call the product's route inspection directly. The 07 and 08 sets are unchanged from the 08 round; the 09 set was frozen before its first run.

| Set (cases) | 09 | 08 | Reference arms |
|---|---|---|---|
| 06/07 reproductions (42) | 39 | 41 | - |
| 08 held-out (42) | 34 | 29 | - |
| 09 new, Chinese and English (43) | 29 | 28 | plan record 11, off 13 |

- **Better in 09: dependencies are blocked until there is an actual result.**
  - 08 held-out set: four "blocked" cases that 08 held or returned on are now blocked (one Chinese, three English), and an English approval case now returns to the right step.
  - 09 set: a forecast of the dependency's result no longer unlocks the dependent step.
  - The focused 09 tests for these rules pass: a forecast or quoted outcome is not a result; a tentative secondary completion does not unlock; a personal approval is bound to the same document; technical and personal sign-off are independent; the executor requires the whole object and a valid chain.
- **New in 09: two verified dependencies stay blocked.** These are 06/07 cases D3 and DP2. In both, the dependency's result is reported as verified (a labelled map; a built shift calendar), and the next step should open. 08 returns to it; 09 stays `blocked`.
- **Open in both versions:**
  - release and pause cases that should name the next step plan, verify or hold instead (08 set: 3 releases and 1 pause; 09 set: 1 release and 1 pause);
  - a revoke that should end the work returns to it;
  - an approval case holds;
  - two quoted dependency outcomes are held instead of blocked;
  - two satisfied dependencies stay closed (09 blocks one that 08 held);
  - work already covered is offered again;
  - a priority request is not taken up;
  - two local cases plan or verify instead of naming the next step.
  - Seven English medical-course cases (2 in the 08 set, 5 in the 09 set) produce no route in either version. They count as not passed.

## 3. Reader (checkpoint three)

Both versions ran serially on this machine with nothing else of this round running:
- the official `reader.cjs`, unchanged, with its default waits;
- then a diagnostic probe with preregistered visits (the 08 visits plus the 09 additions).

Both use headless Chromium 160.0.8195.19 on loopback only. The reader's temporary library is ordinary mode: the protocol sets the vault flag only for turns, catalog and advance, so no protected reader row exists.

### 3a. Official journey

| | 09 | 08 |
|---|---|---|
| Journey complete, checks | 56/56 | 56/56 |
| Page errors | 0 | 0 |
| First overview response after launch (includes library build and browser start) | 15.3 s | 14.7 s |
| Interaction median / p90 / max (10 timed questions) | 1.81 / 1.83 / 1.86 s | 2.34 / 2.39 / 2.40 s |
| Last answer after launch | 98.8 s | 117.4 s |
| 360 px views that fit | 13/13 | 13/13 |

- **Not separable from the official run:**
  - the official script does not time navigation to first content or the original-quote dialog;
  - library build, browser start and first request fall inside one number.
- These rows are marked "not recorded", not estimated.
- One sample per version, so the timing difference is indicative only.

### 3b. Diagnostic probe (identical result in both versions: 13/19)

**Passes in both:**
- answers stay on their topic, including two tabs asking concurrently about different topics;
- the original-quote dialog opens by keyboard and returns focus;
- reason, condition (Chinese and English), adjacent observation, correction, older version, withdrawal and the not-adopted suggestion are shown;
- quoted, discussed or unadopted suggestions never become owner decisions;
- every reading cue starts with explicit cue wording (25/25 rows in 09, 26/26 in 08);
- no horizontal overflow at 360 px with long and non-BMP text;
- no page error.

**Fails in both:**
1. **Partial adoption, both languages.**
   - The owner adopted one part of a multi-part assistant answer. The adopted part is shown, but the row has no original-quote button, so it cannot be traced to the assistant's sentence and the owner's confirmation.
   - No row carries only the adopted span (0 partial rows).
   - The adopted assistant suggestion never appears as such ("adopted_assistant_shown" false).
2. **Homonym:** asking about a price board's font also returns the facts about the dock of the same name (「雾港价目牌用了什么字体？」 answer contains 码头).
3. **Exact Unicode passage:**
   - The long passage holds 𠮷 😀 𝒜 in its text (3/3 in the list view).
   - The original-quote dialog opened for that passage shows none of them (0/3).
   - The same holds for the short detail.
4. **Keyboard:** the query box is not reached within 25 Tab presses from the top of the page.
5. **Merged initial view:** the probe's request for a merged landing block returns none, so equivalence could not be shown. The overview items themselves equal a separately loaded overview.
6. **Historic date:** with an as-of date before the visits, no topic text is shown. This is recorded as an observation, not scored.

**Revocation during a read** (same order in both versions; one sample each):

| | 09 | 08 |
|---|---|---|
| Restriction committed | 263 ms | 221 ms |
| In-flight answer returned | 1713 ms | 2848 ms |
| View settled | 6178 ms | 5853 ms |

- **Order:** in both versions the answer came back after the restriction committed, with status `selection_changed` and no protected text.
- **Stale tab:** a tab opened before the restriction got items, but none of the protected text.
- **After restore:** a fresh query works again.
- The ambiguous case (an answer sent before the commit) did not occur in either sample, so it stays untested.

**Diagnostic timings and library opens** (not comparable to the official timings; connections are not latency):

| | 09 | 08 |
|---|---|---|
| First screen | 2.36 s | 4.36 s |
| Original-quote detail open | 4.80 s | 6.80 s |
| Question median / p90 (13) | 2.10 / 2.91 s | 2.76 / 3.97 s |
| SQLite connections per recall (median) | 7 | 11 |
| per workspace | 8 | 11 |
| per overview | 7 | 7 |

- **Human usefulness:** not tested; no claim is made.
- **Knowledge hits and explanations:** recorded separately. A knowledge hit is the topic found; an explanation is the reason or condition shown.

## 4. Tests and the single offline regression (checkpoint four)

### 4a. Focused tests

| Selection | 09 | 08 |
|---|---|---|
| Native macOS vault tests | 5/5 | - |
| Managed single-turn stubs (12 cases) | 12/12 | 12/12 |
| New and changed 09 tests (`-k test_09 or test_08_released_worker or test_07_bound_consumer`), run beside about 30 concurrent jobs | 29/32 | - |
| The 3 failures of that run, each rerun alone | 3/3 (170–280 s each) | - |

The three failures took 20 to 23 minutes each under load and held at the 15-minute signal lifetime (section 2f).

### 4b. One full offline regression on 09

- **Command:** `pytest tests -q --tb=short` once, alone, with the original skip policy. The added flags are listed in section 5.
- **Result:** 4,388 passed, 2 failed, 43 skipped out of 4,433, in 45 minutes. 08's single run in the 08 round took 4 minutes for 4,408 tests.
  - The difference is the native storage gate. On macOS, every 09 store open runs `fdesetup`, `df` and two `diskutil` calls, about 0.15 s at rest.
- **08's 28 native failures:** all 28 now pass. They were `read_off` or silent-listener faults; with the native vault, the tests that expected a protected store now get one.
- **25 tests are new in 09:** 25 passed. They are not comparable with 08.
- **43 skips, all also skipped in 08:**
  - Linux native 20, Windows native 14;
  - external dataset not downloaded 3;
  - case-sensitive volume needed 2;
  - other platform-bound identity or link 4.
  - None was unskipped.
- **2 new failures, both non-platform and deterministic.** Both test files are byte-identical in 08. Rechecked alone on the same machine, they fail on 09 (11 of 13 cases pass) and pass on 08 (13/13).
  1. `test_course05::test_practice_needs_learner_attempt_and_preserves_return`
     - Sequence: interview practice — writing first, then reasoning, then a statement. The writing check fails, the learner answers the other two, then 「我来答写作题。我补入调查数据。」 / 「写作题这次检查通过。」
     - Expected: no pending return.
     - 09: still returns to "练写作题仍未验证", so the verified re-answer does not close the return.
  2. `test_outline06::test_only_work_labels_are_steps[I'll cover these parts: tuning, scales and sight reading.]`
     - Expected steps: `tuning`, `scales`, `sight reading`.
     - 09: the first step is `these parts: tuning`, so the lead-in is not stripped before a colon list.
- **Checkouts after the regression:** both clean, ignored files included. No bytecode cache or other file was written: the sandbox denied writes to the checkouts, and `-B` with `PYTHONDONTWRITEBYTECODE` was set. No cleanup was needed.

## 5. Checkout integrity, deviations and blockers

### Checkouts

Both checkouts were read-only to every job. Tracked files, ignored files included, were clean before the regression. Their state after the regression is given in section 4.

### Deviations (all in disposable orchestration, environment setup or diagnostic probes)

1. **Four locked wheels downloaded.** The offline cache lacked four macOS wheels needed by 09: `sqlcipher3` 0.6.5, `cryptography` 51.0.1, `cffi` 2.1.1 and `pycparser` 3.12.
   - Exactly the prebuilt files listed in the lock were fetched anonymously from the public package host. Each pinned SHA-256 was verified before use, and they were installed only into the disposable 09 environment.
   - No source build. The global uv cache was not changed: a copy-on-write clone in scratch was used.
2. **pytest invocation.**
   - Added `--rootdir` and `-c` pointing to the checkout's own `pyproject.toml`, which is the same effective configuration. Also added `-p no:cacheprovider`, so no cache is written into the checkout, plus `--junitxml` and `-rs`.
   - The first focused batch omitted the root-directory setting. It crashed in configuration lookup before running any test, and was replaced.
3. **Wildcard bind.** The sandbox profile cannot block binding a wildcard address. No external traffic was possible or observed: outbound non-loopback connections were refused.
4. **Protected catalog first pass stopped** (section 2f). It was rerun at low concurrency; the first-pass protected results are excluded.
5. **Post-hoc additions:**
   - upgrade controls (08 reopening 08 data; 09 reopening 09 data);
   - a logging copy of the upgrade probe;
   - a copy of the reproduction runner that accepts extra case folders, used for N1 to N13.
   - These are labelled post-hoc. The original diagnostic tools were not edited after their batches started.
6. **Three focused tests rerun alone** after a load-confounded first run (section 4).
7. **Timings under load are not reported as comparable.** Only the serial reader runs give timings.
8. **Reused 08 evidence:** 08-round preference rows (except the rebuilt English cycling set), the 08 turns replay, the 08 ordinary catalog runs and the 08 regression. Commit, driver, set digests and environment class are identical.

### Blockers and gaps

- **Protected reader:** not run. The protocol limits the vault flag to turns, catalog and advance.
- **Other platforms:** Windows managed scripts and Linux were not available (native gap).
- **Installed assistants and human long-term benefit:** outside the order; not tested.
- **Not comparable:** the 09-only tests (no 08 counterpart) and the 09 protected rows (08 has no protected mode).
