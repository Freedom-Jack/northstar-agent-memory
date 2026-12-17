# Northstar 11 · findings

Candidate 11 = `25e050f3` (direct child of 10 = `901c175d`). All histories, stories and tables below are invented. "Top six" means the first six items an entry returns, in order. Every count gives its denominator.

## 1. Headline

| Question | 11 | 10 | Verdict |
|---|---|---|---|
| Original 40 knowledge questions, product layer, all required spans in the top six | 29/40 | 29/40 (reused) | unchanged: identical top six on 40/40 |
| The 10 author / reason misses, through real stdio and the ordinary reader page | 0/10 on both entries | 0/10 on both entries | unchanged |
| Unseen bilingual pair (6 questions), product = stdio = page | 0/6 | 0/6 | unchanged; lexical 3/6 |
| Replayed March-adopted / April-retracted story, 5 required parts | 1/1 on all three entries | 1/1 | unchanged; 11 adds the role-labelled choice story on the page |
| Restart in a new conversation (reopen11, protected) | standard sandbox: silent, 1 file; recheck with a stable node id: completes, 5 files | not run (new in 11) | **first failure caused by the harness**: random per-process node id; recheck passes, see §3 |
| School-trip executor, original 画/写 wording | 4/4 jobs in order, contents recomputed | stopped after 1/4 (1551 b24) | **fixed in 11** |
| Priority and pause spot checks (priority10) | 5/5 delivered; pause quiet | same (1551 b11) | unchanged |
| Official reader journey | 56/56, 13/13 views fit 360 px | 56/56 (reused) | unchanged; timings match |
| Full offline suite once | 4,417 passed, 2 failed, 43 skipped of 4,462 | 4,378 passed of 4,450; 29 environment failures (1551) | the 2 failures are the restart pair (§3); 10's 29 pass |

## 2. Knowledge: distinct failure causes (CP1)

The three entries agree. Product and real stdio return the identical top six for 34/34 question × version pairs. The reader page shows the same six rows in the same order for 43/44 stdio/page pairs, controls included. The exception is 11's page for the replayed 霜桥 question: it moves the assistant's reason to sit directly under its suggestion (the new choice story); the set is the same. Version 11 equals version 10 on every question's items. These are therefore causes in the shared recall layer, not in an entry.

1. **Assistant-authored suggestions and explanations never come back as items.** This holds on 8 of the 10 seen misses and on unseen q1 and q2 in both languages. The first missing span is the assistant's suggestion (k1q1, k1q2, k3q2, k5q1, k5q2, u11zq1, u11zq2, u11eq2) or the reason it gave (k2q4, k3q5, k7q4). Lexical search finds these sentences, with reason 5/5 against the product's 0/5.
2. **An ordinal adoption is not linked to the numbered suggestion.** `我采纳第一条，拱门先不挂。` and `I'll take the first one; skip the map board.` are absent from the top six on every entry. In the matched control, the confirmation restates its content (`好，就按你说的，霜桥义卖编号牌用纸签。`). There the adoption, the assistant suggestion, the reason and the role labels all come back: c10q1 5/5, author ✓, reason ✓.
3. **An English "I've decided …" is not extracted as a decision.** `I've decided to switch … glow-in-the-dark number stickers.` stays a raw user turn (`原文 · 用户发言原文 · 立场未确认`), so it is never marked current. The Chinese twin `我决定把…改为发光的号码贴。` is a `现行决定`. English withdrawals are extracted.
4. **A later English correction is not marked current.** After the correction message, the zh pair shows `更正：…反光号码贴…` as `变更后决定`, and the old decision drops out of the top six. The en pair shows `Correction: … reflective stickers …` as `原文 · 本人原话`, with no current badge: validity 0/1 against 1/1 for zh.
5. **Third-party speech quoted by the user is not returned.** This covers the other 2 seen misses: k2q2 `团长说：“节目单最好改成再生纸。”` and k6q2 `The coach said: "Switch …"`. The user typed these, but the decision belongs to someone else, and the author question needs that sentence.
6. **Distractors and other topics take top-six slots.** The same-name distractors (`鹭湾早市…绿底白字`, `Willowford Morning Market … green numbers`) are in the top six for 5/6 unseen questions. A goal and decisions from the unrelated 霜桥 story rank first or third for the 鹭湾 / Willowford questions. Distractor-free: product 1/6, lexical 0/6.

### Minimal example, zh (u11zq1)

The store holds three invented histories: u11zh, u11en and the replayed 霜桥 story. Times are 03:40Z.

- 2026-03-04, user: `鹭湾夜市的摊位灯笼怎么编号，给我两个建议。`
- assistant, one message: `1、建议鹭湾夜市的摊位灯笼用红底白字的数字。⏎2、建议入口拱门挂一块总览牌。⏎红底白字在夜里最醒目，远处也能看清。`
- user: `我采纳第一条，拱门先不挂。`
- 2026-03-20, user: `鹭湾早市的摊位灯笼用绿底白字的数字。` · assistant: `早市的绿底白字没问题。`
- 2026-04-15, user: `鹭湾夜市那晚起了雾，红底白字的号码还是看不清。` / `我撤回鹭湾夜市灯笼用红底白字数字的决定。` / `我决定把鹭湾夜市的摊位编号改为发光的号码贴。`

The question is `鹭湾夜市的摊位灯笼编号当时采纳了哪条建议？`

Two spans are expected:
- assistant (proposed, adopted): `建议鹭湾夜市的摊位灯笼用红底白字的数字。`
- user (ordinal confirmation): `我采纳第一条，拱门先不挂。`

Forbidden: the arch suggestion and the 早市 sentence.

Actual top six, the same on 11 and 10 for product, stdio and page (page labels shown):
1. `我决定把鹭湾夜市的摊位编号改为发光的号码贴。`: 现行决定 · 04-15 · 本人原话
2. `我撤回鹭湾夜市灯笼用红底白字数字的决定。`: 变更记录 · 04-15
3. `我撤回霜桥义卖编号牌用纸签的决定。`: other topic
4. `我决定把霜桥义卖的编号牌改为刻号木牌。`: other topic
5. `鹭湾夜市的摊位灯笼怎么编号，给我两个建议。`: 原文 · 用户发言原文 · 立场未确认
6. `鹭湾早市的摊位灯笼用绿底白字的数字。`: distractor

The first missing link is the assistant's numbered suggestion: it is not an item, so the ordinal `第一条` has nothing to attach to. Opening row 5's evidence on the page does show the whole original exchange, including both expected sentences. Lexical search gets 1/2: the whole assistant message at rank 4, but no adoption.

### Minimal example, en (u11eq3, then vs now)

- 2026-03-05, user: `Give me two ideas for numbering the stall lanterns at the Willowford Night Market.`
- assistant: `1. I suggest painting white numbers on red lanterns for the Willowford Night Market stalls.⏎2. I suggest a map board at the entrance arch.⏎White on red stays readable after dark, even from the far end of the lane.`
- user: `I'll take the first one; skip the map board.`
- 2026-03-21, user: `For the Willowford Morning Market, the stall lanterns will use green numbers.` · assistant: `Green numbers work for the morning market.`
- 2026-04-16, user: `Fog rolled in at the Willowford Night Market and the red lantern numbers were hard to read.` / `I'm withdrawing the decision to use white numbers on red lanterns for the Willowford Night Market.` / `I've decided to switch the Willowford Night Market stall numbers to glow-in-the-dark number stickers.`

The question is `What did the Willowford Night Market use for stall numbers then, and what does it use now?`

Two spans are expected:
- assistant suggestion, historical
- `I've decided to switch … glow-in-the-dark number stickers.`, current

Actual top six, the same across entries and versions:
1. `我的目标是让霜桥义卖的志愿者交班时能认对每件捐赠品。`: goal, other topic and language
2. `I'm withdrawing the decision …`: 变更记录
3. `For the Willowford Morning Market …`: distractor
4. `I've decided to switch …`: 原文 · 立场未确认, not marked current
5. `Fog rolled in …`: raw
6. `Give me two ideas …`: raw

The first missing link is the assistant suggestion (cause 1). The second is that the current decision is not recognised as a decision (cause 3): validity 0/1.

### Controls (11 = 10 on each)

- **No history.** An explicit "don't use my past chats" turn returns status `read_off` with 0 items, for 3/3 questions.
- **Source removed.** With the first visit of each history taken out of the reader's sources, 0 items from those visits are returned, for 3/3 questions. The later visits remain: c10q1 2/5, from the April visit only.
- **Re-query after correction.** zh: the correction is shown current and the old decision is gone. en: the correction is present but not marked current (cause 4).
- **Matched positive.** The seen 霜桥 story (restating confirmation) gets 5/5 required parts, author, reason and validity, on all three entries.

### Source opening

On the page, every evidence dialog that could be opened for a required sentence showed the whole original message: 17/17 on 11 and 17/17 on 10, in zh and en (k2q4, k3q2, k7q4, u11zq1, u11eq1, c10q1). Focus returned to the button each time, and a 360 px view had no horizontal overflow in any of the 4 phases.

- **Through stdio** (c07, added after c04 and labelled). One persistent stdio server answered the page-opened misses k2q4 (zh), k3q2 (zh) and k7q4 (en). The product's `source` tool was then called for each top-six item that matches a required or reason sentence. It returned the whole original message 6/6 on 11 and 6/6 on 10, in about 2.3 s per call.
- So at least one case per language opened the full original through both entries. Every item opened through stdio was the user's own sentence, because the assistant sentences are never items (cause 1).

## 3. Restart in a new conversation (CP2)

Story: `inventory.csv` with columns 捐赠号, 存放处, 材质, 交接班次; row 3 has no 捐赠号.
- First executor: the user asks `请把义卖捐赠品的记录做成一整套能用的交接索引。`, and the assistant states a plan of four indexes plus a package. A 捐赠号 check fails on row 3. The 存放处 index is produced and verified, and the session ends.
- New executor process, new conversation: `继续把上次的事情做完。`
- Expected, per official `test_reopen11`: reuse 存放处, make 材质 and 交接班次 before asking, ask about row 3, then make 捐赠号 and the package (5 files).

**First failure, kept as reported.** In my standard job sandbox every protected run on 11 came back silent: `full --wire` for codex and for claude-code, and `latest`, `plan`, `changed`, `pause`. Each had 1 file (the original page, unchanged and recomputed independently), nothing reused and no prior conversation found. The ordinary run without the key was also silent, which ordinary mode expects because the protected path is off. Official `test_reopen11` failed 2 tests, both in CP0 and in the full suite: `test_new_actor_recovers_the_task_and_reuses_verified_work` (`verified_prior` False) and `test_incomplete_evidence_does_not_create_new_files[changed]` (`silent` instead of `conflict`).

**Cause, found with three labelled diagnostics** (logging wrappers around unchanged code):
1. The resumed executor's `resumption._prior` sees one `read_conversation` row for its project and reader: its own new conversation.
2. The first executor's `read_access.begin` and `end` both succeed. After stage 1 the store holds the first conversation's row (ended, with a head), in the same data folder and for the same reader.
3. The two executors compute **different project ids for the same work folder**. The first conversation's row sits under the first id and the resume looks under the second.

On macOS the project id hashes `platform.node()` and `uuid.getnode()`. Python reads the hardware address by running `/sbin/ifconfig`, `/usr/sbin/arp` or `/usr/sbin/netstat`. My sandbox's executable allowlist did not include them, so `uuid.getnode()` fell back to a random value that differs in every process. The c08 probe prints no address. In the standard profile the value is random and differs across 3 processes; with the three tools allowed it is a real, stable value.

**Recheck** (labelled, new batch c08, one minimal recheck for this cause). Same protected `full --wire` codex run, with only those three read-only tools added to the allowlist:
- The executor found the prior conversation and reused 存放处.
- It made 材质 and 交接班次, then stopped and asked about row 3.
- After the fill, the same worker made 捐赠号 and the package: 5 files.
- Independent recomputation: all 4 pages match the filled table; the zip has 4 members, byte-equal and covering the pages.
- Time to first new file: 53.4 s; to the checkpoint: 114.5 s; whole run: 218 s, on a loaded machine.
- The official test file under the same profile: 7/7 passed in 331 s, including both tests that failed in the standard sandbox.

**What this means.**
- 11's restart path works when the process identity is stable.
- The failure I saw comes from my harness, but it exposes a real dependency: on macOS, project identity silently becomes per-process random wherever those tools cannot run. Restart then fails closed and stays silent: no wrong action and no data exposure, but no help either.
- Whether any ordinary user setup or app sandbox blocks them is untested here.
- Not rechecked with a stable id: the claude-code event shape and the four control arms as separate runs (the official test covers the arms).

## 4. Executor tasks (CP2)

- **School-trip case, original 画/写 wording (novelb).** On 11 it ran 分组名单 > 路线图 > 家长通知 > 打包资料, 4/4 verified. Order holds. The notice consumed both the route and the groups; its 3 lines were recomputed independently, 3/3. The zip has 3 members, byte-equal to the files. On 10 it stopped after 分组名单 (`not_supported`). This is fixed: the verb list moved to `outline.OUTPUT_PREFIX`.
- **Equivalent control (novelc, 制作/编写).** neutral and priority acted 4/4 in the same order, as on 10. signoff stayed quiet, as on 10.
- **priority10.** priority delivered 素材清单 > 导览页 > 场地索引 > 人物卡 > 打包展览, 5/5, the same order as 10. pause stayed quiet, as on 10.
- **What the harness supplied:** invented tables, scripted user turns and simulated assistant reports through the product's hook entry points. A per-process experiment key enrolled a disposable vault on macOS. There was no real assistant client.

## 5. Reader page (CP3)

- **Official `reader.cjs`.** Identical to 10's script, run unchanged with default waits and alone. 56/56 checks, 0 page errors, 13/13 views fit 360 px. Interaction median 1818 ms (10: 1828); first overview 15.1 s (10: 15.3 s).
- **Paired timing.** Same driver, 3 cold starts and 10 warm interactions, alone; 10 reused from 1551 under the same conditions. Ask median 2876 ms (10: 2871); quote median 1790 ms (10: 1790); warm quote found 8/10 on both. 11/13 checks on both. The same two English checks fail on both versions: adopted sentence shown, and the dialog has suggestion plus confirmation.
- **Choice story, new in 11.** Shown for the replayed 霜桥 question only (1/22 page questions) with all four role labels: 助手提出，本人采纳 / 本人确认 / 助手在建议后的原话 / 本人后来的变更. It cannot appear for the 鹭湾 / Willowford pair because the adoption is never found (causes 1 and 2).
- **Not run:** the Windows-only `chronology10.py` and `choice11.py`, which refuse to run outside the managed Windows wrapper. Their 霜桥 visits were replayed on an ordinary store (above). No protection was removed to run them.

## 6. Regression (CP4)

One full run of `python -B -m pytest tests -q --tb=short` on 11. I added `-rs -p no:cacheprovider --junitxml` and `--rootdir`/`-c` for the read-only checkout, and set `PATH=/usr/bin:/bin`. It took 26 min, run alone.

- **4,462 tests: 4,417 passed, 2 failed, 0 errors, 43 skipped.** 10 had 4,450 tests; 11 adds 12 and removes none.
- **The 2 failures** are the `test_reopen11` pair from §3. They come from the sandbox's random per-process node id. The targeted recheck with the three tools allowed is listed separately: 7/7 passed in 331 s, including both tests that failed in the standard sandbox.
- **10's 29 environment failures** ("git not found" in 1551, where the job lacked PATH) pass 29/29 on 11.
- **New tests in 11:** 10 of 12 pass, covering the changed reader, the continuation notice, ordinal replies found without subject words, the current reason as its author's evidence, and the different-item rationale. The 2 that fail are the `test_reopen11` pair.
- **Skips:** 43, all official skip conditions for other platforms, absent downloads or volume features. 15 are real Linux file modes, 6 Windows DPAPI vault, 3 LongMemEval_S not downloaded, 2 Windows Shell link, 2 Windows storage, and 15 single platform-specific cases. No test was deselected.
- **Behaviour change relative to 10 on shared tests:** none (0 tests changed outcome apart from the 29 environment cases above).

## 7. Evidence gaps and omissions

- **Restart.** The harness cause is established (§3). Whether any ordinary macOS setup blocks `ifconfig`/`arp`/`netstat` is untested. The claude-code event shape was not rerun with a stable id.
- **Stdio source opening** was added after the page batch (c07). The stdio side was not opened for the unseen pair.
- I did not build an independent new restart story beyond the official arms.
- Human outcomes, real assistant clients, Windows, Linux, other Macs and ordinary hosts are untested.
- Timings come from one Mac with another unrelated test workload running (load about 7 of 18 cores). The paired 10 timings are reused from earlier the same day.
- Store k on stdio and the page covers only the 10 misses (the product layer covers all 40), because each stdio recall takes about 13 s.
- One unscored development run of the bridge overlapped the first two restart runs, which have no timing claim.
