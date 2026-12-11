# Personal desktop edition · 2026-12-11

The seven original user turns, the later decisions in docs/GOAL.md and the current execution brief agree on an evolving personal understanding, task-specific AI context, and post-answer focus. The user authorized research through installation in this run. A relationship proposed by the system still needs the person's confirmation before it appears as a formal connection.

| Dossier proposal | Decision and reason |
|---|---|
| Replace or extend the existing event store | Extend. Existing history captures exact passages and roles, with migration and replay checks. An annotation journal refers back to that history. No separate cloud truth or external graph database. |
| Borrow a provenance ontology | Use source ID, speaker, origin, offsets, observation time, revision time and explicit adoption. The primary W3C model distinguishes entities, agents and derivation. It does not supply a natural-language classifier. No RDF dependency. |
| Always consolidate or continuously rewrite a reflection | Reject. Generate bounded, scoped operations. Store the earlier wording and user's correction. A model cannot turn its own annotations into endorsement. |
| Gate by semantic similarity | Reject. A local authority binds project, reader and source selection first. Lexical ranking and a compact goal state remain measurable alternatives. |
| Adopt vector or graph retrieval immediately | Defer a new service. SQLite documents unicode61 and trigram tokenization. Test simple substring and character-bigram retrieval, preserve old index files and compare against raw passages. Translation without a shared term remains a distinct retrieval problem. |
| Use a single overview or a free-form graph | Separate project-bound MCP responses and an on-demand local interactive map from the shared revisions. Current ideas, open questions and the originals are separate views. Human work relationships stay opt-in. |
| Infer drift from turn count | Reject. Compare the delivered reply with grounded current constraints, changed decisions and unanswered assumptions. An optional existing-plan assessor must cite a source and quote the actual answer. Only the user can choose a recovery action. |
| Treat host tool discovery as complete integration | Reject. Report installation, native calls, actual model use, source jumps, automatic collection and hook trust separately for each client. |
| Treat separate SQLite file copies as a snapshot | Use the SQLite backup API per DB, a common writer reservation during the snapshot, file checksums and restore into a fresh destination. Keep archival directories separate from active data. |

Primary materials read on 2026-12-11:
- [W3C PROV-DM](https://www.w3.org/TR/prov-dm/), Recommendation 2013-04-30. Abstract and core model sections. Adopted concepts only.
- [SQLite FTS5](https://sqlite.org/fts5.html), tokenizer and substring sections, rolling reference. Existing unicode61 behavior checked against local SQLite. No external engine installed.
- [SQLite Online Backup API](https://sqlite.org/backup.html), mechanism and concurrent locking sections, rolling reference. Multi-file consistency remains Northstar's obligation.
- [Laban et al.](https://arxiv.org/abs/2505.06120), v1 2025-05-09. Abstract and selected HTML sections, [author repository](https://github.com/microsoft/lost_in_conversation) landing page. Simulated incremental specification can induce commitment to an early assumption. Their tasks do not validate spontaneous goal-change detection or Northstar prompts. No code or data copied.
- [LongMemEval](https://arxiv.org/abs/2410.10813), v2 2025-03-04. Abstract and authors' task breakdown. Its time, update and abstention tasks inform test design. Relevance to an independent question and people's understanding require separate evidence.

Current project research, source reading, counterexamples and live results are maintained in research/ and experiments/delivery-eval/. The private dossier remains a research input; it is never loaded by the product or bundled in the wheel.

## Windows storage decision and measured limits

On the actual Windows host FileEncryptionStatusW did not find EFS and the standard user's BitLocker query could not verify the volume. A temporary sandbox directory that supported different protection did not establish protection on the real profile. The current user's explicit approval allowed conversion of the existing registration-only profile. A fresh process subsequently opened the encrypted profile and verified integrity. The enrollment journal has crash points before and after the file swap and will resume or refuse a conflicting key. Existing populated plaintext profiles require a protected migration environment.

The Windows wheel uses sqlcipher3 0.6.5 (observed SQLCipher 4.20.0). A random per-profile database key is wrapped with current-user DPAPI. Each SQLite store, including attached source evidence, uses that key. Work blobs use authenticated DPAPI envelopes. Backups export each database to a separately salted encrypted file, protect auxiliary files and the manifest, and restore into a new folder. Losing the current Windows identity can prevent recovery. The volume-backed path remains available for macOS and existing protected installations. The API and package file listing were reviewed on 2026-12-11, and functional and interruption tests used the installed binary. [SQLCipher API](https://www.zetetic.net/sqlcipher/sqlcipher-api/) · [Windows CryptProtectData](https://learn.microsoft.com/en-us/windows/win32/api/dpapi/nf-dpapi-cryptprotectdata) · [Python package files](https://pypi.org/project/sqlcipher3/0.6.5/)

## Where simpler alternatives won

On the three frozen short-answer sets, raw search recovered answers even when the product missed complete evidence, but supplied unnecessary material in 9/12 negative-control cases. On the 50-case public development sample, BM25 with the full 8k allowance recovered 55/72 observable annotated turns. Northstar returned 42/72 with many fewer turns; BM25 at the same turn count returned 39/72. On the initial 21-event qualitative E001 case, the archive and narrative outscored the product. The stronger baselines and all initial failures remain in the evidence ledger. Subsequent changes addressed privacy, user-owned versus quoted opinions, explicit goal retirement and historical reconstruction. Repairs on these cases are regression results, not independent confirmation.

### 2026-12-11 · 历史关系和有争议的草稿

候选、确认、撤销和再次确认发生在不同时间。只保存最后状态无法回答“那一天我确认过什么”。0.2.2 在维护事务中追加关系状态，读取同一日期的两个端点，并另外执行当前来源权限检查。从只有最后状态的旧库升级时，只登记已有时间依据的那条状态。用户在历史视图里看到的材料同样受当前选择约束。Edge 复现及双版本加密快照恢复验证了这一裁决。[历史浏览验收](../experiments/desktop-delivery/historical-relations-protocol.md) · [Windows 迁移](../experiments/desktop-delivery/windows-relation-upgrade.json) · [Ubuntu 迁移](../experiments/desktop-delivery/linux-022-relation-upgrade.json)

纠正有多个主张的草稿时，近期纠正和最初依据可以分属不同消息。逐项从已授权的早期原文找依据，保留作者、日期和可回查的来源。E001 的既有 P10 问题由 3/5 条提升为 5/5 条依据，严格保持原有字数上限和工作读者权限。已知题的材料覆盖只用于诊断，原问题的回答质量仍使用原评分。[双版本来源检查](../experiments/delivery-eval/evidence/e001-p10-source-inspection-022.json)
