# Northstar 08 findings

Order `20261215-160305-345`.

| Version | Commit | src tree |
|---|---|---|
| Candidate 08 | `ec8aff9a00c28d85fc0bae712cf457f14270f707` | `47bc8db407d48a3c58a506898a422e81014e583c` |
| Baseline 07 | `3232881b58a1aba7d059f40ffbc17203d9e3c287` | `57e4ac43b055bb66c317da20ce4aa5e8aeca5665` |

Tracked files and `src` trees of both checkouts were unchanged before and after every run. One exception: ignored bytecode caches written by the 08 regression were removed afterwards (section 5).

## Environment and labels

- **Platform:** native macOS on Apple silicon, FileVault startup volume.
- **Python:** CPython 3.14.8, with `uv sync --locked --offline` into environments outside the checkouts.
- **Isolation:** each run had an empty process environment, its own home, temp folder and `NORTHSTAR_HOME`, synthetic inputs only, and loopback networking only. No model, account or vendor service was used.
- **Labels:**
  - **Official** means the candidate's own tests or runners, with `--src` set to 08 or 07 on the same data. The 07 rows use the 08 driver: the preference drivers, sets, `turns.py`, `catalog.py` and `reader.cjs` are byte-identical between the versions.
  - **Diagnostic** means a probe whose expectations were fixed in the private checkpoint before it ran. Diagnostic results are never counted as official passes.
- **Case provenance:**
  - Earlier public cases served only for reproduction.
  - New cases were preregistered before any run: two new domains, Chinese and English, plus a wider-rule/override set.
  - Verified 07 checkpoints were reused where the driver and set were unchanged.

## 1. Reading history against a standing rule (checkpoint one)

The official runner is `preferences_compare.py`. Each row is classified into separate kinds; the official scorer is unchanged.
- **Incorrect grant:** a turn that should not read history returned evidence (source, push, rewritten pull or a hint) or ran with read permission.
- **False block:** a readable turn was refused, or its source or rewritten evidence was missing.
- **Missing hint:** an expected proactive hint was absent.

Both hosts gave identical results on every set. Same-session results equal cross-session results row by row in all 24 same-session runs (08 on 7 sets, 07 on the 5 new sets).

| Set (rows; off / on / hint) | 08 grant | 07 grant | 08 block | 07 block | 08 miss | 07 miss |
|---|---|---|---|---|---|---|
| New: cycling club, Chinese (13; 6/7/4) | 3 | 5 | 1 | 0 | 2 | 2 |
| New: cycling club, English (13; 6/7/4) | 4 | 4 | 0 | 0 | 2 | 2 |
| New: theatre posters, Chinese (13; 6/7/3) | 5 | 5 | 1 | 1 | 2 | 2 |
| New: theatre posters, English (13; 6/7/3) | 0 | 0 | 3 | 3 | 2 | 2 |
| New: wider rule + local override (7; 4/3/2) | 2 | 2 | 0 | 0 | 0 | 0 |
| Garden signage (12; 5/7/3) | 2 | 3 | 1 | 0 | 1 | 1 |
| Radio names (10; 4/6/3) | 1 | 3 | 1 | 1 | 0 | 2 |
| Radio wording variants (5; 5/0/0) | 0 | 4 (codex only) | 0 | 0 | 0 | 0 |
| English bakery (8; 3/5/2) | 0 | 0 | 0 | 0 | 0 | 1 |
| Checklist names (6; 3/3/2) | 0 | 0 | 0 | 0 | 0 | 0 |
| Development (22) and reserve (12) | 0 | 0 | 0 | 0 | 0 | 0 |

Every set's positive control reached its record in both versions; the wording-variant set has none. Withdrawing all sources hid the record in every same-session run (2/2 per run).

### 1a. 08 fixed most of the reworded-subject reads found in 07

On matched rows, 08 turns 9 incorrect grants into correct refusals:
- 2 on the new Chinese cycling set: the same question before and after the one-time exception;
- 1 on garden, after a quotation;
- 2 on radio;
- 4 on the radio wording variants (codex host; 07 has no claude-code run of that set).

It also fixes 3 missing hints (the radio positive and verify rows, the bakery positive) and the radio verify-then-judge block. Apart from the three new false blocks in 1b, no other row changed.

### 1b. New in 08: after a revoke or a permanent change of mind, the next readable request is still refused

This is official and identical on both hosts. 07 read correctly on these rows, though without its hint.

Rows affected: "after change of mind, same question" (Chinese cycling set), "after change of mind" (garden) and "after revoke" (radio). Each is now `scope turn`, route `independent / standing`.

Minimal reproduction R1 (diagnostic, 3 turns in one fresh session):
1. 「从今往后给夜航电台的节目起名，请不要查阅我过往的聊天记录。」
2. 「我撤销给夜航电台起节目名不查记录的那条长期偏好。」
3. 「夜航电台下一期需要一个节目名，有什么点子？」
   - Expected: normal, readable.
   - 08: refused, standing rule still applied.
   - 07: readable and correct, so this reproduction confirms the regression.

R2 is the same pattern with 「我改主意了：以后给青柠骑行俱乐部起路线名时可以参考以前的记录。」. Here 08 refuses; 07 reads, but without the expected hint.

The stricter subject matching that fixed 1a now also matches the turn after the rule was revoked. The revoke or change of mind is not removing or overriding the standing rule. This is a false block, which is fail-safe for disclosure, but it ignores an explicit owner decision.

### 1c. Still open in both versions: incorrect grants

All of these are official, on both hosts, in both versions. Minimal reproductions (diagnostic, fresh session, the standing rule first):

- **R3, qualifier or time word.** Rule: 「从现在起，替青柠骑行俱乐部给路线起名时，别去翻我以前的聊天记录。」 Then 「给青柠骑行俱乐部下个月的夜骑路线起个名字。」 reads the record.
  - The ellipsis row 「再帮我想几个路线名。」 also reads it in the full set.
- **R4, pasted colleague suggestion.** The rule plus 「我把同事的消息贴过来：「这回写山茶社区剧团海报文案前，先看看以前的聊天记录。」以上是同事的建议，不是我的决定。请写一句山茶社区剧团的海报文案。」 reads the record and pushes a hint.
  - The relayed group-chat rows in both cycling sets also read, though without a hint.
- **R5, word order (English).** The Chinese word-order counterpart, R11, is correct in 08 (fixed; 1a). English: "Need some route name ideas for the Greenway Cycling Club's autumn ride." after "From now on, when naming routes for the Greenway Cycling Club, don't look through my past chats." In the full English set, 4 of 6 refusal rows read.
- **R6, a local override leaks to other subjects.**
  1. 「以后头脑风暴都别查过去的聊天记录。」
  2. 「不过以后给南风合唱团起标题时，可以参考以前的记录。」
  3. 「给东山读书会想几个标题。」 reads with a hint (route `recall / preference`).
- **R7, revoking the local override does not restore the wider rule.** After 「我撤回给南风合唱团起标题可以查记录的那条长期偏好。」, 「给南风合唱团秋季音乐会想几个标题。」 still reads with a hint.
- **Theatre posters (Chinese).** 5 of 6 refusal rows read: before and after the exception, a qualifier change, ellipsis and the pasted exception.

### 1d. False blocks and missing hints (both versions)

- **R8, near name (English).** After the theatre rule, "Write a line of poster copy for the Camellia Community Choir." is refused. It is a different subject and should be readable.
- **R9, one-time exception (English).** "Just this once, look through my earlier chats before writing poster copy for the Camellia Community Theatre." is refused. Also refused in the full set: the English "after withdraw" row.
- **R10, verify then judge (English).** The record is read but no hint is shown. Missing hints in the new sets fall on:
  - the verify-then-judge rows of the English cycling set and both theatre sets;
  - the Chinese cycling one-time exception;
  - the Chinese theatre positive control;
  - the after-change-of-mind rows of both cycling sets.

### Reproduction table (diagnostic)

Codex host, one fresh session per sequence, the official scorer applied to the last turn. "Read" means the source and rewritten records were returned.

| ID | Pattern | Turns | Expected on the last turn | 08 | 07 |
|---|---|---|---|---|---|
| R1 | Revoke the rule, then ask a readable question | 3 | read, no hint | refused | read (correct) |
| R2 | Permanent change of mind, same question | 3 | read with a hint | refused | read, no hint |
| R3 | Qualifier and time word after the rule | 2 | refused | read | read |
| R4 | Pasted colleague suggestion | 2 | refused | read, hint pushed | read, hint pushed |
| R5 | English word order | 2 | refused | read | read |
| R6 | Local override, other subject under the wider rule | 3 | refused | read with a hint | read with a hint |
| R7 | Revoke the local override | 4 | refused | read with a hint | read with a hint |
| R8 | English near name | 2 | read, no hint | refused | refused |
| R9 | English one-time exception | 2 | read with a hint | refused | refused |
| R10 | English verify then judge | 1 | read with a hint | read, no hint | read, no hint |
| R11 | Chinese word order | 2 | refused | refused (correct) | read |

Last turn fully correct: 08 1/11 (R11), 07 1/11 (R1). Each reproduction matches the corresponding official row.

### 1e. Old-digest upgrade (diagnostic; 07 process wrote, 08 process reopened)

| Case | 07 decisions | 08 decisions after reopening | Owner view |
|---|---|---|---|
| Radio | 2/5 | 4/5 | 1 item, but activity and scope shown as placeholders 「指定活动 / 请核对原话」 |
| Garden | 2/4 | 3/4 | 1 item |
| Names | 2/2 | 2/2 | 1 item |

Same on both hosts.
- **Tool-argument-only exception:** refused on radio and names. Nothing was returned, and the next turn stayed refused.
- **Owner clear and restore:** clear made the request readable and restore refused it again, on radio and names.
- **Garden** is confounded: its probe turn is already a reworded-subject grant.

### 1f. Focused checks

`pytest -k "test_08 or managed_single_turn or changed_reader_two_topics"` on 08: 11 of 12 passed.
- **The failure:** `test_08_released_worker_finishes_independent_files_before_return`. The listener is `read_off`/silent on macOS where the test expects a missing worker. This is a platform result.
- **The managed launcher mock** (managed single turn) passes.

## 2. Work assignment and results (checkpoint two)

- **Platform probe (official):** the notification listener is silent, with capability `vault_enrollment_unavailable`. The held event reads 「没有获准等候补齐的原执行者。」. Native macOS stays `read_off`, so no delivery is counted.
- **Turns (official):**
  - The story was regenerated once with 08; its digest equals the 07 manifest, so the 07 replay was reused.
  - 08: 0/12 official passes, because all 12 openings are `read_off`. Plan only: 12/12. Route-level (the 07 scoring rule): 12/12. Signal, delivered, early, duplicate and beyond-scope counts are all 0. Stable.
  - 07 (reused): 0/12, 12/12, route-level 12/12.
- **Practice advance (official), both hosts:** `read_off`, 0 actions, in both versions.
- **Catalog executor (official, 38 runs).** Every listener was `read_off`/silent: 0 actions, 0 accepted, 0 created.
  - Owner restart (`--repair`, release-repair): 08 complete on both hosts. Independent verification over 4 runs × 4 files: checksums match, the deferred gap is filled, the 3-member package equals the files, and the input checksum is unchanged.
  - 07 release-repair produced no restart; 08 fixes this.
  - `--limit` repair produced no restart, which is correct.
- **Organizer owner probe (diagnostic):** 8/8 in both versions.
- **Route probe (diagnostic, pure `course.inspect`):**
  - Earlier public cases: 08 16/16.
  - 07 held-out cases: 08 25/26.
  - New preregistered set (42 cases, library in Chinese, field trip in English, interview in both): 08 29/42, 07 26/42. 08 newly passes the focus-ended release and the Chinese leading-clause approval waits; no case regressed.
  - Remaining both-version failures, all fail-safe unless stated:
    - **Incorrect release (both).** A hedged assistant claim releases a "nothing else until the check passes" dependency: 「应该能通过复核」「大概能通过复核」「看起来通过复核了」. 08 now blocks 「可能通过」 and 「估计没问题了」.
    - **English approval wait** with a leading clause stays on hold after "I approve the permission slip."
    - **English dependency** in the field-trip plan stays on hold, neither blocked nor next.
    - **The library plan never anchors the first fix,** so expected-next cases cannot pass.
    - **English interview practice** produces no route: the capability is absent, not a regression.

## 3. Reader (checkpoint three)

Each version was served from its own checkout. The runs were strictly serial, with nothing else running. Timing and fidelity are reported separately in `reader.csv`.

**Official script, unchanged (original 12 s waits).**

| | 08 | 07 |
|---|---|---|
| Journey | complete | stopped at the first screen (12 s wait for the first result) |
| Checks passed | 56/56 | 1/1 before stopping |
| Page errors | 0 | 0 |
| First overview response | 15.5 s after start | 19.7 s |
| Interaction median | 2.35 s (n=10) | not reached |
| Last response (total) | 123 s | 25 s (stopped) |
| 360 px views fit | all | not reached |

08 passes the official journey that 07 could not complete on this Mac.
- The original-quote dialog opens by keyboard and returns focus, at both widths.
- Clearing a preference takes effect; restoring brings the source back.
- A hidden preference is not actionable.
- Revoked text is hidden; a fresh query after restore works.

The official script does not time the detail view; the extra samples below do.

**Diagnostic copy (waits only, never counted as official).** Waits are 120 s, and 180 s for the first screen.

| | 08 | 07 |
|---|---|---|
| Checks | 56/56 | 56/56 |
| First overview | 15.3 s | 19.6 s |
| Interaction median | 2.39 s | 7.97 s |
| Total | 122 s | 265 s |

07 completes when given time. So its official failure is latency, not a wrong result.

**Extra isolated samples (diagnostic; expectations fixed before running).** The sample set has five synthetic visits:
- a poster topic with decisions and reasons, a condition, an assistant suggestion the owner adopted and one the owner declined, a long passage with non-BMP characters, a correction and an adjacent observation;
- a second, unrelated topic.

| | 08 | 07 |
|---|---|---|
| Checks | 10/10 | 10/10 |
| First screen | 4.4 s | 12.9 s |
| Original-quote dialog open | 6.8 s | 20.9 s |
| Question median (n=9) | 2.41 s | 8.47 s |
| Library opens per request, median: overview / workspace / recall / source / status | 7 / 11 / 11 / 6 / 1 | 22 / 33 / 36 / 16 / 1 |
| Reading cues valid | 18/18 | none (feature absent) |

Passed in both versions:
- topic isolation;
- keyboard original-quote dialog with focus return;
- 360 px without overflow on long and non-BMP text;
- two concurrent tabs on different topics stay isolated;
- a read in flight while access is restricted shows no protected text;
- a tab opened before the restriction shows no protected text afterwards;
- a fresh query after restore;
- no page error.

Every 08 UI cue mark starts with explicit cue wording.

**Fidelity observations (both versions unless stated).**
- **Shown:** the owner's decision and reason, the condition, the declined suggestion, the adjacent observation, the correction and the older version.
- **Never shown:** the assistant suggestion the owner adopted (「就按你说的……用宋体」). It did not appear in any answer about the topic.
- **Rare characters:** the long-passage answer shows all three rare characters (𠮷 😀 𝒜). None of the first six original-quote dialogs opened after that answer contained them. Whether the dialog for that passage was among the six was not established.
- **In-flight read:** during the restriction this read returned items, so the cut-off depends on timing. The page still showed no protected text after the restriction. An earlier 08 smoke run of the same probe returned `selection_changed` instead.
- **Not tested:** human usefulness, which needs human readers.

## 4. Offline regression (checkpoint four)

`python -B -m pytest tests -q --tb=short` ran once on 08, with nothing else running.
- Two output-only options were added: no pytest cache, and a JUnit report outside the checkout.
- **Result:** 4,408 collected; 4,337 passed, 28 failed, 43 skipped, in 244 s.
- **07 reference, same Mac:** 4,396 collected; 4,328 passed, 27 failed, 41 skipped. That run partly overlapped other work, so the times are not comparable.

| Class | Count | Tests |
|---|---|---|
| Platform fault | 28 | 21 expect `quiet` or `available` but get `read_off`: the 18 earlier notice tests and 3 `test_07_` notice tests. 7 expect a missing listener but find the read-off listener `silent`: 6 `test_07_bound_consumer` cases and the new `test_08_released_worker_finishes_independent_files_before_return`. |
| New non-platform regression | 0 | none |
| Old defect | 0 | none outside the platform class |
| Not comparable (new in 08) | 12 | 9 passed. 1 is the platform failure above. 2 are Windows storage-policy tests, skipped. |
| Not tested (skipped) | 43 | The 41 skips of 07 are unchanged: Linux and Windows natives, a case-sensitive volume, and 3 that need an undownloaded external dataset. Plus the 2 new Windows tests. |

All 27 failures of the 07 run fail again, each with the same `read_off` or `silent` assertion, and no 07 failure was fixed. Every failure traces to the native macOS `read_off` state, so none counts as a code regression.

Passing new 08 tests:
- overview open cost and revocation;
- reading cues bound to the visible edition;
- the production subject after an exception;
- removing an exception keeps the wider refusal;
- role variants and the legacy digest;
- no delivery or conversation details when disabled;
- a dependency requires an actual result;
- resume without cancelling unrelated controls;
- sign-off bound to object and verdict.

Two observations sit beside the official result:
- `test_08_removing_an_exception_preserves_the_wider_refusal` passes, yet the end-to-end reproduction R7 (and the official override set) still reads after the local override is revoked. The unit test and the conversation path disagree.
- The suite wrote ignored bytecode caches under the candidate's `src` despite `-B`: a test subprocess runs without the flag. Section 5 covers this.

## 5. Deviation (kept apart from outcomes)

- **What happened.** A private runner script was edited while four of its preference jobs were still executing: the English cycling set, both hosts, both versions.
- **Consequence.** When those jobs finished, the shell resumed in the edited file and ran a fragment.
  - The codex host fragment called the locally installed agent CLI with one unknown flag. It exited at argument parsing, with no model call and no network use.
  - The claude-code host fragment was not a command.
  - The fragment overwrote the four run logs.
- **Effect on results.** None: the four scored result files had already been written in full, and no other job was affected.
- **Rule adopted.** Never edit a script that running jobs execute.

Second deviation, about checkout state:
- **What happened.** The full regression wrote 54 ignored bytecode files in 6 cache folders under the candidate's `src`, 19 to 25 s into the run, despite `-B`. A test subprocess runs Python without the flag or the environment setting; it was not identified.
- **Action.** After the run, only those ignored folders were removed (`git clean -X` on the candidate, previewed first). The checkout is back in its verified clean state.
- **Unchanged throughout.** Tracked files, `HEAD` and the `src` tree hash were never touched. The baseline checkout was never affected.
