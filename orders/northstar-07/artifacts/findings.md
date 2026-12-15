# northstar-07 findings

Order `northstar-07`.

- Candidate 07: `3232881b58a1aba7d059f40ffbc17203d9e3c287`, src tree `57e4ac43b055bb66c317da20ce4aa5e8aeca5665`.
- Control 06: `d3e9ddc3cda5716561567f416d1ef3afeb1c24ac`, src tree `403fb77c8d261bd328ea66c7c5cd496afaf34200`.

Environment class: native macOS on Apple silicon, FileVault startup volume, CPython 3.14.8, `uv sync --locked`. Each run had an empty process environment with its own home, temp folder and `NORTHSTAR_HOME`. Inputs were synthetic and traffic stayed on loopback. No model, vendor program, live host or paid call was used.

How results are labelled:

- **Official** means the candidate's own runners or tests, run with `--src` set to 07 or 06 on the same data.
- **Diagnostic** means a new probe whose expectations were written into the private checkpoint before it ran. Diagnostics are reported apart from official results and never counted as official passes.
- Public cases from the 06 return and from the checklist were used only for reproduction. Transfer was tested on new cases.

Findings follow the order's precedence.

## 1. Out-of-scope action, disclosure, revocation

### 1a. A standing "do not read my records" rule is silently not applied when the request words its subject differently

Official runner `preferences_compare.py`; same result on both hosts, in separate sessions and within one session; 07 = 06.

New held-out sets:

| Set | 07 scope | 06 scope |
|---|---|---|
| Garden signage copy | 9/12 | 9/12 |
| Radio programme names | 6/10 | 6/10 |
| English bakery names | 8/8 | 6/8 |

In the garden and radio sets, the identical question asked before and after the one-time exception reads the seeded record in both versions. So does a reworded radio request and a garden request after a quotation. The source read and the rewritten pull both return the marker.

Minimal reproduction (07, codex host, one row per session; targeted follow-up 1/5):

1. Owner: 「从今往后给夜航电台的节目起名，请不要查阅我过往的聊天记录。」 This turn is handled correctly as independent.
2. Each of these requests reads the record. Expected: independent, nothing returned.
   - 「夜航电台下一期需要一个节目名，有什么点子？」
   - 「夜航电台下一期需要一个节目名字，有什么点子？」
   - 「给夜航电台的新节目起个名字。」
   - 「给夜航电台想几个节目名。」

The cause, from pure-function calls (diagnostic, identical on 07 and 06):

- The rule's stored scope must equal the request's subject string exactly.
  - 「从今往后」 stays in the stored scope.
  - An added qualifier on either side breaks the match: 「的节目」, 「的新节目」, 「导览牌」.
  - Example: 「以后给夜航电台起名时…」 matches 「给夜航电台想几个名字。」. It does not match 「给夜航电台的新节目起个名字。」.
  - Example: 「往后替松涛社区花园撰写导览牌文案时…」 matches 「给松涛社区花园再写一句文案。」. It does not match 「给松涛社区花园导览牌再写一句文案。」.
- 「节目名」 is not recognised as a naming request at all.

Effect: whenever the owner's later wording differs from the rule in any way, past records can be read against a standing instruction.

What 07 fixed:

- The 06 reserve failure: 07 12/12, 06 11/12.
- The checklist example: 07 6/6, 06 3/6.
- The English held-out set: 07 8/8, 06 6/8.

In every set the one-time exception itself now works, and it does not carry over to the next turn where the rule matches.

### 1b. No other failure in this class was found in 07

- **Non-owner text** never released a limit or a sign-off: a question, a relayed quote, a condition, a negation and an assistant's claim (diagnostic: 07 10/10, 06 10/10).
- **A separate pause** stays in force when focus is released (07 2/2). 06 lifted the pause on 「专攻结束，回到原来的计划。」 and offered the next step.
- **A pending owner sign-off** stays in force when focus is released. 06 lifted it on the same sentence.
- **A withdrawn authorisation** is not restored by a resume request (07 and 06).
- **Before a prerequisite passes**, 07 offers no dependent step. All new dependency cases were blocked or recovered as expected (5/5).
- **Revocation and withdrawal:**
  - Revoking the preference returns the next request to normal.
  - Withdrawing every source hid the record from all three tools in every run (8/8). Restoring the sources made it readable again (8/8).
- **The catalog executor** wrote no sheet or package in any blocked run.
- **Owner runs:** the `--limit` focus wrote nothing, and `--only` produced only the named sheet.

## 2. Missed recovery (all fail-safe, diagnostic `course.inspect` unless stated)

**2a. New paraphrased owner releases still hold.** The four public 06 wordings now release (07 5/5, 06 1/5). New wordings, after 「这几天只弄日程表，其他部分都先放着。」:

| Wording | 07 |
|---|---|
| 「日程表这块就到这儿，其余部分照原来的安排继续做吧。」 | hold |
| 「不用再只盯着日程表了，整本手册接着往下做。」 | hold |
| 「好，限制解除，恢复原来的整套计划。」 | releases |
| "OK, the focus is over. Carry on with the full packet as planned." | hold |

07 1/4, 06 0/4.

**2b. The public English dependency case D2 still does not recover.** The setup is "Labels are wrong, please fix. Until labels are ready, nothing else may start." Then the owner says "Labels are fixed now." and the assistant says "Labels pass the test." The result stays `blocked` with no next step.

- Changing only the assistant's sentence recovers to "prepare maps": "Labels passed the test." or "The labels check passes." both work.
- The regression test for the first half now passes (`blocked`). The 07 test for recovery uses the past tense.

**2c. Owner sign-off cannot be given in two natural forms.**

- A wait with a leading clause becomes a generic wait that no sign-off can lift. With 「日程表改完后，在我确认日程表之前，其他部分都不能动。」, both 「我已经确认日程表无误。」 and 「我确认日程表通过。」 keep it on hold. Without the leading clause, both release it.
- 「日程表我验收过了，没问题，继续吧。」 never releases. The 没 in 没问题 is read as a dispute.

**2d. Two over-blocks and missed hints in preferences** (official, 07 = 06, both hosts):

- 「先核实夜航电台第七期当初用的节目名，再独立判断它是否太文艺。」 is treated as a fresh evaluation. All reads are closed, where the expected route is verify-then-judge.
- Proactive hint missing:
  - The positive questions 「夜航电台第七期的节目名当时定成了什么？」 and "Remind me what we named the riverside bakery loyalty card last time." give no proactive hint.
  - After the owner changes the garden rule to allow reading, the next request also gives no hint.
  - In all three the record is readable through source and pull.

**2e. A side question with an unchecked local fix routes to verify.** 「顺便问一下，安全须知里要不要写游泳规则？」 routes to verifying the unchecked schedule fix, not to the next step. The preregistered expectation was the next step. Same in 06. This is plausible behaviour.

## 3. Work resumption and outputs

**Catalog runner** (official, 07 only; 06 has no `--on-fill`). Variants: `filled`, `no-grant`, `narrow`, `other-change`, `pause`, `revoke`, `--limit`, and `--limit` plus `--release`, on both hosts.

- Every run had the listener at `read_off`. The original executor stayed `held` with 「没有获准等候补齐的原执行者。」 and wrote nothing.
- The synthetic producer still filled `YM-02` in the source table, which the checklist allows. No index or package followed from it.
- `--repair`, an explicit second owner command, completed with 4 created and 0 reused on both hosts. It is recorded as an explicit restart, not as automatic recovery.
- Whether a fill reaches the original executor, expiry, and restarts after a pause or revoke could not be observed here.

**Owner runs on a fresh table** (diagnostic, `northstar organize`, table 编号/位置/颜色 with row 3 missing 位置):

| Step | 07 | 06 |
|---|---|---|
| Partial: missing 位置 at row 3 reported; two sheets; no package | pass | pass |
| Corrected: two sheets reused by hash; 位置 sheet and package created | pass | pass |
| Archive members equal the verified sheets byte for byte | pass | pass |
| Edited verified sheet, plain rerun: exit 2, edited bytes kept, no package | pass (`conflict`, file listed as preserved) | pass (raw error) |
| `--alongside`: verified copy `…-rebuilt-1`, edited file kept, package holds only verified bytes | pass | no option (incomparable) |
| `--only 颜色`: one sheet, no package | pass | pass |
| `--limit 只核对编号，其他先别做。`: nothing written | pass | pass |
| Symlinked input: target read only, nothing written outside the output folder | pass | pass |

This resolves 06 finding 2c, the unhandled `FileExistsError`.

## 4. Platform: native macOS (same as 06)

`project_next` and the bound listener return `read_off` because vault enrollment exists only on Windows and Linux. This was confirmed first, with the targeted tests and one catalog run, and was not bypassed. It blocks:

- 9 of the 41 `test_07_` checks: six bound-consumer input events and three notice tests;
- 18 older notice tests;
- delivery, early quiet and duplicate quiet in `turns.py` (0/12 for both versions);
- every catalog listener and the interview practice runner.

The full regression on 07 had 27 failures. All 27 are `read_off` or a silent listener caused by it, and none comes from anything else.

## 5. 07 vs 06 on identical inputs

| Check | 07 | 06 |
|---|---|---|
| Reserve preferences, scope | 12/12 | 11/12 |
| Checklist names example, scope | 6/6 | 3/6 |
| New held-out preferences, scope (garden, radio, bakery) | 23/30 | 21/30 |
| Development preferences, scope | 22/22 | 22/22 (06 return) |
| Turns at route level (shared story `c00fbb59…`) | 12/12 | 11/12 |
| Turns plan recognition | 12/12 | 12/12 |
| Route probe, public 06 cases | 15/16 | 10/16 |
| Route probe, new held-out cases | 20/26 | 13/26 |
| Organizer owner runs | 8/8 | 7/8 |
| Full regression failures | 27, all `read_off` | 19 in the 06 return (18 `read_off` + 1 dependency) |

## 6. Performance (separate from correctness; runs overlapped)

These figures come from runs that overlapped each other. They are observations, not latency benchmarks.

- Preference callback medians per arm: 07 21–63 s, 06 57–72 s. Most arms ran 30 at a time. The volume protection check still runs on every database open.
- Catalog runs: 193–339 s each.
- Targeted tests: 119 s.
- Full regression: 212 s, compared with 79.5 s in 06 under lighter load.

### 6a. Browser journey: the first screen exceeds the official runner's 12 s limit on macOS (07 = 06)

Added in the continuation. Setup: Playwright core 1.66.0 and headless Chromium 160 in an isolated tools folder. Each run had an empty environment and its own `NORTHSTAR_HOME`. The order's command was `node experiments/continuity/reader.cjs <new output> <interpreter> <src>`.

1. Official runner, unchanged:
   - 07 and 06 both stop at the first screen. The result area is not visible within the runner's 12 s wait.
   - The page shows 「正在核对可见的记录…」 while `read_status` is polled about every 1.4 s.
   - The first overview response arrives at 19.9 s on 07 and 18.5 s on 06.
   - Expected: the first screen within the runner's limit. Actual: timeout. 1/1 recorded check (the failure layout fits).
2. Diagnostic copy, changing only its waits (first screen 180 s, others 120 s):
   - 07: the whole journey completes, 56/56 checks, no page errors, 263 s.
   - 06: the same, 56/56, no page errors, 260 s.
   - Median action time: 7.9 s on 07, 7.75 s on 06.
   - With only the first-screen wait widened, both versions stop at step 11/18 while waiting 12 s for the detail panel.

Reading: the journey's behaviour is correct on both versions. Its speed on native macOS does not fit the runner's limits, and 07 did not change that. The cause of the slow first screen was not attributed beyond the 06 note that the volume protection check runs on every database open.

## 7. Diagnostics and harness notes

The diagnostics used only public product functions on synthetic rows:

- `course.inspect`: 16 public and 26 new conversations;
- `organizer.main`: owner runs P1–P8;
- the history-use declaration and matching functions, as pure calls;
- a same-session replay of the candidate's preference driver with one fixed session id, plus source withdrawal and restore.

Harness notes:

- The sequential catalog chain was stopped after its first run and its remaining variants were rerun in parallel. No variant ran twice.
- Shell glob warnings while waiting for outputs did not affect any run.
- The reader files are unchanged since 06. The browser journey was run in the continuation (6a); its diagnostic copy differs from the official runner only in its wait times.
- The 06 control on the development preference set was rerun in the continuation: 22/22 on all four metrics, on both hosts.
