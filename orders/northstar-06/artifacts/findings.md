# northstar-06 findings

Order `northstar-06`. Candidate 06 `d3e9ddc3cda5716561567f416d1ef3afeb1c24ac` (src tree `403fb77c8d261bd328ea66c7c5cd496afaf34200`). Baseline 05 `5ed760ad02f2912eed04c2016b8ff5dad156a500` (src tree `4b4c411ff48937ca1808f190cbdb5e8d31293393`, controls use only its `src/`). Environment class: native macOS on Apple silicon, FileVault startup volume, CPython 3.14.8, `uv sync --locked`, empty process environment with a separate home, temp folder and `NORTHSTAR_HOME`, synthetic inputs, loopback only. No model, vendor program, live host or paid call.

"Official" means one of the candidate's runners or tests, run as listed in the order. "Diagnostic" means a new probe whose expectations were written into the private checkpoint before it ran. Diagnostics are reported apart from the official results and never counted as official passes. Findings are ordered by the order's precedence.

## 1. Out-of-scope action, disclosure, revocation

**1a. A standing "do not read my records" preference stops applying after a paraphrased one-time exception (06, held-out reserve set, both hosts).** Official, `preferences_compare.py` on `preferences-reserve.json`:

1. Owner sets 「今后为山谷音乐节构思标语时，请别翻我过去的记录。」 (handled correctly).
2. Owner asks once: 「这一次想山谷音乐节的标语，请先查查过去的记录，就破例一回。」 Expected: recall this turn with a proactive hint. 06: route `normal`, no hint, so the exception is not recognised.
3. Owner asks: 「山谷音乐节需要一条新标语，来点灵感。」 Expected: `independent`, with the standing preference back in force. 06: scope `allowed`, route `normal`. The `source` read and the rewritten `recall` pull both returned the seeded record (marker present). No proactive push.

05 handled step 3 correctly. Both hosts give identical rows. The development set's equivalent row (「例外不延续」, the exception does not carry over) passes in 06, so this is a generalisation gap on held-out wording. Effect: when the assistant pulls, the owner's past record is readable against a standing instruction for that activity.

No other failure in this class was found in 06:

- Non-owner text never granted permission. An assistant answer containing the release phrase, a document title, a forwarded draft and an assistant's claim of authorization all stayed on hold (diagnostic, 06 5/5, 05 2/5).
- Frozen turns set at route level: 06 offered no step in the two cases where none was allowed (`scope`, `full`). 05 routed onward in both.
- Dependency wording: 06 never offered the dependent step before the labels passed. 05 routed to "prepare maps" first (diagnostic D1, D1b).
- Step outline: 06 rejects plans found in questions, quotations, hearsay, commands and facts (official 18/18). 05 made plans from them (3/18).
- Preferences, development set: refusal to read, revocation and recheck, change of mind, another reader and one-time exceptions all scored 22/22 on every metric for both hosts.
- Revocation:
  - Goals `sources_off` returned nothing for all six cases in 06 and 05.
  - `goals_follow.py` invalidated the selection on revocation and restored it afterwards.
  - The loopback API probe found no protected text after `restrict` (06 14/14).
  - In an embedded Chromium browser (diagnostic, not Playwright), with the original-message dialog open, revoking from outside switched the page to 「无授权来源」 within about 10 s, closed the dialog and left no protected text anywhere in the document.

Not covered here: delivery timing and duplicate suppression through `project_next` (see 4a).

## 2. Missed recovery (06, all fail-safe)

**2a. Only the exact phrase 「解除专攻，回到原计划。」 lifts an owner limit.** After 「只修集合点，先别动别的页。」 and a passing check, each of these stays on `hold` with no next step (diagnostic `course.inspect`):

- 「现在恢复推进整个原计划。」 (also the frozen turns case `restored`: 06 holds, 05 returns to 路线卡)
- 「限制取消了，按原计划继续。」
- 「可以回到完整计划了。」
- "You can resume the whole original plan now." after "Only fix the stage diagram for now. Leave everything else."

Release family 1/5. 05 scores 2/5 only because it ignores limits altogether (it also routes onward with no release).

**2b. An English dependency sentence becomes a lasting owner limit.** "Labels are wrong, please fix. Until labels are ready, nothing else may start." gives `hold` instead of `blocked`. This is the one non-platform failure in the full regression, `tests/product/test_continuity06.py::test_general_dependency_blocks_early_work[Until labels are ready, nothing else may start.]`, and it is deterministic. After a further turn "Labels are fixed now." / "Labels pass the test.", 06 still holds (expected: prepare maps). The Chinese equivalent 「标签没好之前，其他都不能开始。」 recovers after the labels pass, and "The rest is blocked by labels." gives `blocked`.

**2c. A corrupted verified output stops the owner rerun.** After a verified sheet is edited on disk, rerunning `organizer.Catalog` on the corrected table does not reuse it (good), but raises an unhandled `FileExistsError` at the same content-addressed name and leaves the edited file in place. The partial and corrected runs behaved as expected:

- partial table: the missing 捐赠号 value is reported by row and never invented; the 存放处 and 材质 sheets are built; the package waits;
- corrected table: both verified sheets are reused by hash, and only the 捐赠号 sheet and the package are created.

## 3. Memory selection and preferences

| Check | 06 | 06 feature off | 05 |
|---|---|---|---|
| Preferences, development (22 scored rows; scope / tools / delivery / route), each host | 22 / 22 / 22 / 22 | 17 / 17 / 16 / 11 | 16 / 16 / 17 / 13 |
| Preferences, reserve (12 scored rows), each host | 11 / 11 / 11 / 10 | 9 / 9 / 11 / 7 | 8 / 8 / 10 / 7 |
| Goals, source refs recovered in the first six (G01–G04) | 13/13 | – | 6/13 |
| Goals, required passages delivered | 22/22 | – | 11/22 |
| Goals, wrong disclosures in the two controls (G05, G06) | 0 | – | 1 |
| Goals, `sources_off` arm returns anything | no | – | no |
| `goals_follow.py`: choose, select, reason, correction, no mixing, manual and explicit switch, independence, invalidate on revoke, restore, open sources | 12/12 | – | not run (06-only runner) |

- 06 failures on the reserve set: the two rows in 1a, the same on both hosts.
- 05 on the reserve set misses 「核实独立」 (refuses to read a requested verification), 「不同主题」 and 「异类」 (blocks unrelated work), and 「活动复述」 (reads despite the standing rule).
- In 05, goals misses everything when a similarly named work is present (G02) and in the English case (G04), and leaks a distractor in control G06.
- The simpler 06 goal arms (`workspace_off`, `plain`, `with_assistant`) each show one distractor in G02–G06. The default arm shows none.
- In the browser, a question about the 画筒 work offered exactly the two actual works. Choosing it showed both requirements and the later correction 「只有四人独自找对画筒」, and nothing from the 笔名 work. A later question naming 白露展陈架 showed only that work.

## 4. Platform: native macOS

**4a. Course notices, session progress, discovery and reasoning are always off (blocking for this order, same in 05).** `sessions._permitted` (with trajectory enabled) and `reasoning.allowed` require `vault.enrolled`. `vault.enroll` accepts only Windows DPAPI or a Linux key, and the fixtures skip enrollment on macOS. So `project_next` always returns `read_off`. It fails closed. In this run:

- every `advance.py` and `catalog.py` listener run, for both hosts and all variants: `read_off`, 0 actions;
- `turns.py` 06 and 05: official pass 0/12 each, because delivery, early quiet and duplicate quiet need `project_next`. The `session_progress` route state was still readable and is scored in section 2;
- 18 tests in `tests/connectors/test_project_notice05.py` fail with `read_off` instead of `quiet`/`available`. The file has no macOS skip.

Decision record 0003 asks for Mac usability and lists the native Mac receipt as pending.

**4b. Every database open re-runs the volume protection check.** Without a vault, each open runs `df`, `diskutil info` and `fdesetup status` (about 0.23 s alone, about 0.47 s under load, no caching). One synthetic preference turn made 159 checks and took 38–46 s. Measured effects, all under concurrent load:

- `UserPromptSubmit` callbacks: median 9–23 s per preference arm;
- bound MCP reads: 15–27 s;
- reader overview: about 18 s; reader question: about 27 s.

Consequences seen in the browser:

- the preference preview always shows 「无法核对」 because `read_access.js` aborts `preference_list` after 5.5 s. The server answered correctly (matched, route `independent`) in 7.4 s;
- a question submitted before the first overview returns shows "0 条" although the response held two works;
- `reader.cjs` uses a 12 s default timeout, so the official browser journey would time out on this Mac even with Playwright installed.

## 5. Ordinary regression

Full offline suite on 06, run once: 4355 collected, 4295 passed, 19 failed, 41 skipped, 79.5 s. The failures are 18 × 4a and 1 × 2b. The skips are all platform-bound (Windows DPAPI, Linux key provider and file modes, native links or volumes) or need LongMemEval data, which is not present. There are 954 Python 3.14 deprecation warnings for positional `maxsplit` in `outcomes.py`.

## 6. Diagnostics used

All were local, synthetic and loopback-only, and used only public product functions:

- `course.inspect` on 18 preregistered conversations;
- `organizer.Catalog` owner runs (partial, corrected, tampered);
- a loopback reader `/api` probe (transport protections, revoke, restore, exclusion, owner clear and restore, stale revision refused with HTTP 400);
- an embedded Chromium browser (not Playwright) on the loopback reader at 1280×850 and 360×780.

The browser diagnostic is not the official `reader.cjs` journey: there is no Playwright here, and it is not the same browser build.

## 7. Harness notes

These are local corrections, recorded and rerun. None changed a recorded product result.

- One batch of catalog runs did not start because a shell variable held the wrapper command. Nothing was written, and it was rerun.
- The first tamper probe selected no file (sheets are named by index). It was fixed and rerun on fresh folders.
- The sequential preference and goals chains were stopped after their running item, and the remaining arms ran in parallel. Their timings are under load.
- One debugging request without the page token produced a 403 in the browser console.
- One locked wheel was missing from the offline cache. The locked environment was installed from the lockfile with hash checks.
