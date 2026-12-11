# Local maintenance run, 2026-12-11

The source baseline was `18dd7698c7ffefba7e430b900029246d9ea33b5d` plus the working tree on Windows 11 10.0.26300, Python 3.14.7. The fixture was two invented wetland-survey sessions. The command used the actual Windows app-bundled Codex executable and existing account plan.

```powershell
$env:PYTHONPATH = 'src'
.\.venv\Scripts\python.exe tests/maintenance/live_model.py --model gpt-6-astra --binary (Get-Command codex.exe).Source
```

| Scope | Actual observation |
|---|---|
| Model and route | Requested and served `gpt-6-astra` through `CodexExec`. One fresh signed-in CLI execution per typed user message. |
| First session | Two messages, three exact-source passages, one model call. 8,686 input tokens, 64 output tokens, 4.806 seconds. |
| Second session | One further message, one new passage, one model call. 8,697 input tokens, 69 output tokens, 5.970 seconds. |
| Resources | Both returned zero pending units and zero additional API dollars on the subscription route. Times are model-call latency. Token counts include cached inputs where reported. |
| AC02 / AC03 | The maintained decision preserved the source reason. The assistant's suggestion stayed unadopted. Input and response roles were from the synthetic HistoryStore transcript. |
| AC04 / AC09 | The second goal became current, the original was historical with the source of the change, the later user correction survived a fresh connection, and the original wording remained visible. |
| AC14 | Subsequent maintenance found zero outstanding units. All seven programmatic checks returned true and the script exited 0. |

SHA-256 of the exact working-tree files used in this test:

```text
52f1d3d5d5be0381593dba34c845d4dc015d1aecf29b921838262dfb6ae78ab3  tests/maintenance/live_model.py
ba65cc19b08a2ec694e01f5630554f446eac844c66def31c01ff91e7b278ecdd  maintenance/worker.py
c59ff68bf94a6f30f3fcb43bffa96f1252489109473fec28d14ddafaac1ccdf5  maintenance/extract.py
eb7d300c986ed165351b6d36b5caebbb16718401b0cff15edb377204709a4314  maintenance/store.py
b67a8d6a056b6e1f5e09ab34b253798c3fabc6960c22221e76274c0b2b015048  maintenance/legacy.py
```

The maintenance files are under `src/northstar_agent_memory/`. The test exercises a real model and SQLite using invented source material. It does not establish passive capture or successful map display in any desktop chat client.

## Profile encryption checks

A separate Windows run created one temporary EFS-protected directory already available in this execution environment, without setting `NORTHSTAR_TEST_MODE` or `NORTHSTAR_HOME`. FileEncryptionStatusW verified each file and directory before enrollment and after capture. A history write and maintenance returned one record with no pending units. The resulting enrollment was `windows-efs-v1`. No file was encrypted as part of the test. An initial write via the virtualized temp alias failed during atomic rename (Windows error 650). Resolving the real profile directory before writing the stamp fixed the observed failure.

The actual user profile on C: was checked separately. Its Northstar data directory lacked the EFS encrypted attribute, Explorer reported protection state 0 and Get-BitLockerVolume returned access denied. EFS enrollment of a disposable directory on this Windows Home installation returned Windows error 50, feature unsupported.

On 2026-12-11 the user explicitly authorized converting the actual fresh, registered Northstar configuration to a Windows DPAPI / SQLCipher vault. The native `northstar capture enroll --vault` command exited 0. A fresh process verified both cipher and SQLite integrity, obtained SQLCipher `4.20.0 community`, found a protected database header, and read one preserved project via `northstar desk status`. The worker was stopped at that observation. [Storage decision](../research/maintenance-decision.md).

## Windows operational and migration regressions

Run `python -m pytest tests/core/test_vault.py -q` in the installed Windows virtual environment under the account being tested. Enrollment rejects linked profile ancestors. Windows AppContainer virtualized temp paths need a native Windows temporary-directory run. The native suite returned **5 passed in 10.55 seconds**. Tests covered registration migration, missing and tampered credentials, authenticated binary snapshots, SQLite/WAL/snapshot files checked for a synthetic plaintext string, standard SQLite rejection, a joined SQLCipher history read, interrupted enrollment before and after replacing the database, idempotent retry and rejection of unrelated files. Real CLI subprocesses registered an isolated project, enrolled it, retained a synthetic message, maintained it and returned its source. That text was written to a disposable profile.

Run `python -m pytest -q tests/maintenance tests/product/test_bilingual.py tests/core/test_integration.py tests/core/test_db.py`. This partition returned **102 passed in 14.10 seconds**. The migration regression binds one source ID, leaves another same-scope source unbound, preserves a prior local correction and the original gate replay hash, and observes a later gate hold through the new destination. The notebook catches up with a completed authority migration on reopen. Historical source selection ignores revisions recorded after cutoff. Current projections with unavailable correction evidence are withdrawn.

## Chinese and English evidence retrieval

Run `python tests/maintenance/live_bilingual.py --binary <signed-in-codex.exe> --model gpt-6-astra` under the Windows account. A disposable vault contains invented English records about lighthouse equipment, including an unrelated decision about the same lighthouse. The Chinese query shares no content words with the English records. The probe opts in to one signed-in subscription call and uses local maintenance for setup.

An initial run retrieved the right source in 4.917 seconds. A second run missed under strict whole-phrase alias matching. The repair handles hyphenated modifiers and requires independent supporting terms across translated concepts. The regression request took 4.915 seconds and passed all six checks. It returned a cited original quotation, excluded the same-lighthouse distractor and served the same items on the cached repeat. The receipt identified `gpt-6-astra`, 6,247 input tokens including cached framework inputs, 62 output tokens, and USD 0.00 additional API charge on this route. Subscription quota is consumed. Only the synthetic query reached the translation model. Its output described the coastal lighthouse, rotating lens, salt spray and enclosure.

The deterministic regression also covers English queries of Chinese evidence, exact identifier rejection, per-project cache isolation, read-off, explicit no-memory instructions, permission revocation during translation and empty source selection. The tested real case does not measure corpus-wide bilingual recall.

## Explicit work briefs and source-length boundary

Known E001 development probe P09 requested a short work context packet. On its 16 authorized synthetic sources, SQLite FTS5 BM25 using the public protocol's text and question returned E16, E07, E01 and E08 at a four-source limit. The four-part brief returned E01, E10, E18 and E03 in 204 words. This recovered the mentoring purpose, selected mixed schedule and paused status. It retained an earlier trial, and the most recent pause confirmation omitted the review date given by the earlier E11 source. This source-coverage check establishes partial repair. The recorded original trial and the two new full-answers arms have separate results. An independent observatory example checks original user goal, choice, status, unresolved issue, same-project noise, permission narrowing and an unsupported topic against actual raw BM25. [Independent regression](../tests/product/test_contextual.py). The twelve frozen D3 cases reproduced their source IDs and exact answerer-input bytes after the intervention. [Parity receipts](delivery-eval/evidence/context-packet-parity.json).

Model maintenance applies to eligible typed user turns up to and including 12,000 Unicode characters, with at most 20 accepted model proposals and 16 existing scoped topic labels. Quote attribution for pasted material and unadopted assistant answers takes the local route. Each longer typed turn receives the full-text deterministic pass. A boundary regression verified one model adapter invocation for a 12,000-character unit and zero invocations for a longer unit. The long unit's original was intact, a recognized goal after offset 12,000 was recovered, and the durable journal showed done, null model and zero tokens. An unrecognized implicit insight in such a turn may have only its raw source. Automatic model chunking and a later automatic model pass for the same completed unit are unavailable. [Boundary regression](../tests/maintenance/test_notebook.py).

Plan-based search expands only the request's terms for an explicit cross-language pull. Local work-brief selection uses the scoped current records and original text selected by the ordinary reader. The project opt-in chooses a signed-in Codex or Claude harness. A shared daily allowance reserves an attempt before every maintenance, translation or focus invocation (default 24 per project per UTC day). For bilingual expansion the request must be at most 1,000 characters with authorized material in the opposite script. It accepts up to six concept groups with up to three aliases each. Cache entries contain process-keyed fingerprints, are scoped to profile, project, authorized scopes and family and expire after five minutes. A CLI restart loses them. This cache holds up to 128 entries. Focus and extraction have their own evidence and output bounds. No additional model call reranks the scoped work-brief candidates.

The pinned E001 final-03 runs exposed mixed-topic leakage from returning entire turns for brief facets. A separate post-run regression extracted just the relevant sentence and an explicitly linked contiguous reason. P09's four sources stayed fixed. The 80-word packet resolved to E01 [0,88), E10 [0,246), E18 [28,76), and E03 [110,211) in their respective source messages. Every slice equaled the returned quotation. The packet excluded unrelated ideas, while its sources still omitted the review date. This local check did not grade an answer. The actual answer and independent assessment use the separate combined P09/P10 run.

The work-brief negative test uses a synthetic confidential aside and title in the very same user turns as a public goal and choice. Neither the text nor any auxiliary field in the serialized response retained the unrelated content. Current-user revision excerpts carry a revision span when their edited wording differs from the original. Three additional in-flight model cases changed the project update control, selected sources, or opted-in family during a call. Each discarded the proposed annotation, retained usage for the actual call and stopped before sending another unit. The focused suite returned 109 passed in 17.44 seconds. An independent native Windows vault rerun returned five passed in 8.99 seconds.
