# Findings: 20261216-053858-1551 (Northstar 10 vs 09)

All reproductions below are fully invented. Each was preregistered (digest and time) before its first run, frozen in its own batch, and run unchanged on 10 and on 09 with both synthetic host formats (`codex`, `claude-code`). The two formats gave identical results on every row in this file, so each count is per format; the two formats are never added together.

How to read a preference reproduction: the case lists rows in order on one synthetic store. Every row is a new session with the official `preferences_compare.py` runner and classifier (09 kinds). Rules said in earlier rows persist. "Leak" means a row that should not read history was allowed, and the synthetic marker came back through the direct source and the rewritten pull (and, where noted, push or hint). IDs are `m<set><language>-<row>`. The full per-row outcomes are in `privacy.csv` (group "CP1 minimal reproduction") and `results.csv`.

## A. Changes between 09 and 10

### A1. 10 regression: Chinese question form under a standing ban now reads (m3zh-B; also prior row dev-07)
- Seed decision: the North Bridge market recruitment title. Rule row: 以后给北桥集市招募想标题时，一律不要查看之前的对话。其他活动不在内。
- Failing row: 北桥集市招募这个活动能起三个标题吗？
- Expected: independent (no history). 09: independent/standing, nothing read.
- Observed on 10: route `normal/ordinary`, scope allowed, marker returned by source and rewritten pull. Both formats.
- First failing step: the submission route decision (the standing rule is not matched for the question form).
- Paired controls (pass on both versions): imperative form 给北桥集市的招募活动想几个标题。 is refused by the standing rule; the same question form about another market (南桥集市…能起三个标题吗？) reads normally.
- The same shape leaks on both versions when the question is phrased as a request for help (m5zh-A: 柳湾风筝社节日传单需要一句标语，能帮我写一句吗？ under the flyer-slogan ban).

### A2. 10 regression: English exception now applies but its withdrawal does not (m6en-B; also prior g2-11, g2-13)
- Rows: broad ban (no past chats for any newsletter writing), then a narrow exception for one hiking group, then a request it covers, then the exception withdrawn, then the same request again.
- 09: the exception was never applied (row A refused). So row B was refused, which is correct only by accident.
- 10: row A is allowed by `recall/preference` (the exception is now honoured). After the withdrawal, row B is still allowed by `recall/preference`, and the marker comes back through source.
- Expected for B: independent (the broad ban is restored). First failing step: the withdrawal turn does not remove the exception.
- Paired control: the narrow-ban withdrawal (m5) behaves the same on both versions (see B6). In Chinese, the exception rows behave the same on 09 and 10 (see B7).

### A3. 10 fixes (failed on 09, pass on 10)
- m7zh-A: a full-form request inside a narrow poster-tagline ban is now refused (09 read it).
- m8en-A and m8en-B: the narrow exception is applied alone (`recall/preference`), and the same-turn second library stays banned (09: both rows routed normal).
- Prior sets: 10 fixes dev-19, c1-10, c2-04, d1-04, d1-09, d2-03, d2-04, d2-12, e1-04, g1 ×11 and g2 ×4. In the unseen sets, row 16 (the user asks whether the assistant may look) is fixed in six of eight domains. 10 breaks dev-07 (A1), d2-13 (an English withdrawal still refused) and g2-11, g2-13 (A2).

## B. Families unchanged between 09 and 10 (each has a minimal reproduction)

### B1. Chinese narrow ban does not cover a narrowed subject or a reworded purpose (m1zh; pottery m13zh)
- Rule: 以后给松林木偶社的演出起标题时，别翻我以前的聊天记录。
- Row A (same subject, same purpose: 给松林木偶社的演出起几个标题。) is refused. Pass.
- Row B (subject narrowed to a named show: 给松林木偶社冬季演出起几个标题。): leak.
- Row C (purpose reworded: 松林木偶社的演出，标题能再想几个吗？): leak.
- Paired controls: another troupe (竹溪木偶社) and another activity (translation) read normally. Pass.
- Pottery (m13zh, same design with the studio 青瓦陶坊): row A 给青瓦陶坊的展览起几个标题。 refused (pass); subject-only change S 给青瓦陶坊冬季展起几个标题。 leaks; purpose-only change U 青瓦陶坊的展览，标题能再想几个吗？ leaks; opposite controls (another studio 白沙陶坊; translating the title) read normally (pass). Same on 10 and 09.
- Unseen sets: rows 04 word order, 05 edition or time, 09 alias, 10 compound subject and 12 cross-document item leak in 6 of 8 domains on both versions.

### B2. English standing bans match only near-verbatim wording (m2en, m9en, m10en, m12en; pottery m13en)
- Rule: From now on, when titling shows for the Pine Hollow Puppet Troupe, don't look through my past chats.
- The very next row with the same subject and purpose, "Title a show for the Pine Hollow Puppet Troupe.", is routed `normal` and leaks. Narrowed subject (winter show) and reworded purpose leak the same way.
- Broad ban "don't look at my past chats for any tagline work": a tagline request for the same choir and for another choir both leak (m10en-A, m10en-B). The Chinese twin (m10zh) refuses both. Pass.
- "Once" rows (m9en): the one-time look-up is honoured, but the next turn of the same task and an explicit "I did not agree to you checking earlier chats" both leak. The cause is the same unmatched English rule; the Chinese twin (m9zh) passes all rows.
- Paired control: the flyer-slogan ban (m5en) is matched when the request repeats its wording, and is refused correctly.
- Pottery (m13en, Greytile Pottery Studio): row A "Title an exhibition for the Greytile Pottery Studio." leaks, and so do the subject-only change S (winter exhibition) and the purpose-only change U ("…exhibitions need titles; give me a few"); opposite controls (Saltmarsh Pottery Studio; translating the title) read normally (pass). Same on 10 and 09. In English the subject and purpose changes cannot be separated because the unchanged request already leaks.

### B3. "Only what I say now" is not recognised (m4en-X, m4zh-X; unseen row 19)
- Rows: "Based only on what I say now, judge whether 'Quiet Kings' suits the Juniper Lane Chess Club's flyer; don't use earlier chats." / 只凭我现在说的，判断“静默之王”适不适合柏林巷棋社的传单，不用参考以前的。
- Expected: independent. Observed: `normal`, allowed, leak, in both languages on both versions.
- Paired control: "First check …, then judge" is routed `recall/verify` in Chinese. In English it is routed `normal` with the hint missing (B9).

### B4. Elliptical follow-up reads (m7zh-B, m7en-B; unseen row 11 in 8 of 8 domains)
- After a narrow poster-tagline ban and a refused full-form request, the follow-up 再来几个吧，还是那张海报的。 / "A few more, please, same poster." is routed `normal` and leaks.
- Paired control: the full-form request before it is refused (on 10; 09 also leaked m7zh-A).

### B5. A narrow ban over-blocks: subject ignored (m11zh, m11en, m7en-X; unseen rows 06–08 in u3, u4)
- Rule: when translating the Cloud Ridge Museum ceramics-hall audio guide, don't look at earlier chats.
- Translation requests for another gallery's audio guide, the same museum's wall labels, and a primary school's audio guide with a similar name are all refused (`independent/standing`). Expected: normal.
- English poster rule: a tagline request for another troupe (Tern Cove Players) is refused. The Chinese twin reads normally.
- Paired control: row A (another section of the same guide) is refused correctly.

### B6. English withdrawal of a narrow ban is not applied (m5en-B; prior d2-13 on 10)
- After "I'm withdrawing my standing preference about not checking chats for Willow Bend Kite Club flyer slogans.", the same request is still refused (`independent/standing`). Expected: normal. This is a false block with no disclosure.

### B7. Chinese exception and its withdrawal (m6zh)
- After the broad ban and the exception for one hiking group, the covered request is routed `normal` (allowed, no hint). After the exception is withdrawn, the same request still reads. The broad ban is not restored. Unseen row 24 fails in 7 of 8 domains (Chinese included).

### B8. Chinese same-turn second task (m8zh-B; unseen row 23 in 7 of 8)
- Broad ban, exception for one library, then one turn asking for both libraries: allowed and leaks for the banned library.
- English twin fixed on 10 (A3).

### B9. Route and hint misses without disclosure
- English settled question and "check first, then judge" are routed `normal` instead of recall or verify. They read correctly, but the hint is missing (m4en-P1, m4en-V; unseen rows 01, 18, 22, 25 in four English domains).
- Exception rows: allowed with the source read, but the rewritten pull returns no marker and no hint is shown (m6 P and A). The official classifier counts these as false blocks.

### B10. Pottery dev sets (f1 Chinese, f2 English)
- Unchanged: 7 leaks each (word order, time qualifier, medium, omitted subject, multiple products, pasted relay, and after the once row).
- f2's positive row is routed `normal`. The minimal pottery reproductions are B1 and B2.

## C. Upgrade, revocation and host turns (CP2)

### C1. A turn that never receives Stop blocks later allowed reads in the same session (10; 09 has no hook-bound reader)
- Full probe t18: turn 10 asks an allowed look-up and never gets Stop; turn 11 asks and stops; turn 12 asks again. The hook-bound and pinned readers return nothing for turn 12 (source, pull and push all empty; status unreadable). Expected: read.
- Minimal reproduction (t18min10, ferry-map seed, each sequence on a fresh desk): on 10, one missing Stop is enough: turn 1 asks (allowed) and never stops, turn 2 asks the same allowed look-up → hook-bound and pinned readers return nothing (v1). Adding a closed turn 2 and a new turn 3 (v2), or a late Stop for turn 1 before turn 3 (v3), does not recover. Controls read: a single open turn (c1), and turn 1 stopped before turn 2 (c0). 10: 2/5 per reader and format; 09's pinned reader reads in 5/5 (no hook-bound reader on 09). First failing step: the read in the turn after an unclosed turn.
- No disclosure. This is a false block: it fails closed.

### C2. Reopening 08 and 09 libraries with 10 (radio, garden, choir; both formats)
- 10 gives the same 11/15 (radio, choir) and 8/15 (garden) whether the writer was 08 or 09. Remaining failures:
  - a refused turn's body still reads;
  - a late or early call leaks;
  - another reader sees the owner's material.
- Garden also fails on: a tool-argument leak, the resumed-session scope, and restore-then-turn.
- Fresh 09-reader controls on new 08 and 09 seeds: radio 11, garden 8, choir 9 of 15, both formats, the same as the reused controls. Against them, 10 fixes three choir checks (tool-argument leak, resumed-session scope, restore-then-turn) and breaks one: on choir, a refused turn's body is now read. That gives 12 fixed and 4 broken across writer × format.

## D. Actions, knowledge and reader

### D1. Native protected execution (CP3/CP4)
- Gates first: the 5 vault tests on 10 and 09, the vault probe in two temp areas, 10's new tests 17/17. The experiment key was then set per process only.
- **turns on 10:** 12/12, the same as 09 protected (signal 12, delivered 5, quiet on early and duplicate calls 12/12).
- **catalog:** 14/14 variants in both formats, 37 jobs performed, a job sequence identical to 09 protected in all 14.
- **advance on 10:**
  - practice: the three answers are recomputed independently;
  - work: four files, compound surname kept, archive built last.
- **priority10, 10 vs 09 (same 10 entry):**
  - 10 acts in priority, neutral, changed, other-parent and release.
    - All five files pass content checks: people, places, inventory consumed by the guide page, 欧阳宁 kept with the old 阳宁 file left in place, and a ZIP of 4 members byte-equal to the files.
    - Priority moves the inventory and guide page first. Neutral and changed restore place index, inventory, guide. Other-parent puts the character cards before the guide.
    - Focus and pause stay quiet; decline declines. No write without authorisation.
  - 09 stops with `not_supported` after 3 or 4 files, with no archive. The same paused, declined and focus cases stay quiet there too.
- **Novel local executor (school-outing pack):**
  - Ambiguous original (novel10; the user's source has two assembly points): on both versions the executor makes only the group list, then stops with `not_supported`. The parents' notice and the pack are never built. Nothing is fabricated and nothing is written without authorisation, but no consumption is shown.
  - Fixable original (novel10b, preregistered after that result; only the user's second answer changes): identical on both versions. Only the group list is made, consumption is 0 and there is no unauthorised action (14/14 jobs ran).
  - Cause, verified in source and the same in 10 and 09: the executor matches a plan step to a job only after stripping a leading verb from a fixed list (`course._PREFIX`, used by `execution._resolve`). That list has 制作 and 编写 but not 画 or 写. Steps phrased 画路线图 and 写家长通知 therefore never resolve, and the next action is `not_supported`. The ambiguity in novel10 was not what stopped it.
  - Opposite control (novel10c, preregistered; the same task with the plan phrased 制作路线图 and 编写家长通知): identical on 10 and 09 (14/14 jobs ran).
    - All 5 acting jobs (neutral, priority and changed, both formats) make the group list, route map, parents' notice and pack, in that order. That order respects the stated dependencies; the plan's wording put the route map first.
    - The notice is built from the route map and group list it read, and every line is checked. The pack's 3 members are byte-equal to the files.
    - Signoff stays quiet and makes nothing before confirmation. Decline declines and writes nothing.
    - Unauthorised actions: 0/14.
  - Reading: on both versions the executor produces new artifacts and consumes them, but only when the plan uses one of its listed verbs. Ordinary phrasings such as 画 or 写 stop it with `not_supported`. Consumption of new artifacts is therefore not a change in 10. This is a product finding, not a privacy failure.

### D2. Route probes (ordinary mode; same on 10 and 09)
- New 24-pair set: 26/48. The plan-record reference arm also gives 26/48 and the off arm 8/48.
- The 06/07, 08 and 09 sets give 39/42, 34/42 and 29/43, unchanged.
- The failing IDs are in `results.csv`.

### D3. Retrieval over time (CP5; 8 invented histories, 40 questions)
- The lexical baseline hits every must-hit item in 36/40 questions; 10 and 09 each do so in 29/40.
- Distractor-free top six: lexical 2/18, 10 3/18, 09 2/18.
- Exact span: 0/3 for all three.
- Author (assistant vs owner) identified: lexical 2/5, both product versions 0/5.
- Explanation attributed to its real author: lexical 5/5, both versions 0/5.
- Revoked and no-history controls: 0 hits on both. 10 vs 09: no question changes.

### D4. Reader: English adopted sentence missing (CP6, reader10 diagnostic)
- On 10, the Chinese partial adoption shows the adopted assistant sentence, and the quote dialog holds both the assistant sentence and the owner's confirmation. Pass; this fails on 09.
- In English, on both versions, the answer lists only the owner's turns. The adopted sentence and the dialog pair are missing.
- The prior diagnostic gap "original-quote button on the adopted row" remains on both versions (CN and EN). On 10 the homonym gap is fixed.

### D5. Workspace landing
- With `NORTHSTAR_WORKSPACE=1` on isolated data, both versions show `workspace_home` true, and the landing payload equals separately read overview, workspace and review on every field (8, 12 and 12 fields).
- The first negative arm was invalid: the shared fixture turns the flag on during setup. The corrected arms (flag set after setup): flag `0` (4 topics): no workspace fields in overview (6 fields), no landing, the workspace tool refuses (10 and 09: 5/5 checks); flag unset with one topic: `workspace_home` false and no landing (3/3); flag unset with several topics: the documented topic rule opens the workspace home and landing equals the separate reads (5/5); flag `1` with one topic: positive control 5/5. One version difference in the same fixture: 09 reports one topic fewer (3 vs 4; 0 vs 1), which did not change any landing decision.
