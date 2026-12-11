# LongMemEval test split · offline source retrieval

The frozen December 11 release was tested against all 202 IDs in the existing public test split. This document reports evidence retrieval. The source annotations identify turns that the benchmark authors marked as containing evidence. Final-answer accuracy, refusal correctness and the usefulness of a shortened passage require separate assessment.

## Results

BM25 retrieved more marked turns and completed more evidence sets than the product in both comparisons. Matching the number of returned turns narrowed the difference. The earlier 50-item development run had given Northstar an advantage over the matched-turn control. That advantage did not recur on the test split. [Aggregate receipt](evidence/longmemeval-heldout-retrieval.json) · [Development results](evidence/longmemeval-complete-dev-retrieval.json)

| Arm | Observable marked turns retrieved | Questions with all observable marks | Total selected turns across eligible questions |
| --- | ---: | ---: | ---: |
| Northstar scoped pull, 8k ceiling | 218/321 (67.9%) | 105/175 (60.0%) | 1,241 |
| BM25, same 8k ceiling | 287/321 (89.4%) | 149/175 (85.1%) | 4,503 |
| BM25, same per-question turn count | 229/321 (71.3%) | 110/175 (62.9%) | 1,241 |

The 202 questions comprise 175 non-abstention questions with observable marks, seven non-abstention questions whose marks were all in the future, and 20 abstention questions. Four of the abstention questions had visible marks. Both the product and the two controls returned some context for all 20. Whether an answerer would correctly abstain remains unmeasured. Across the 202 histories, 93,188 turns were visible and 6,356 future turns were removed, including 24 marked turns. The aggregate includes each eligible question category.

Three workers finished in 364.47 seconds on the Windows host. The median product time per item under that concurrent load was 4.695 seconds for ingestion and maintenance and 0.535 seconds for the subsequent recall request. The product returned an estimated 202,640 tokens across all 202 packets and BM25 at the 8k ceiling returned 1,609,292. External maintenance, answerer and judge calls were zero with zero metered cost. A separate local recomputation checked all unique item hashes, matched turn counts in each pair, the primary numerators and denominators, and the protocol and scoring-ledger digests. No changes to the candidate were made on these results.

## Frozen conditions

The preregistration pins the distribution wheel, downloaded corpus, original joint dev/test ID order, metrics and runnable scorer. Each process imports the program from a freshly unpacked copy of the pinned wheel. The driver verifies the extracted package files, asserts that loaded Northstar modules come from that extraction and restricts worker network connections and child programs. The only permitted external executable is local Git for project identity. It creates a fresh temporary synthetic profile for every product history. [Preregistration](evidence/longmemeval-heldout-retrieval-freeze.json) · [Driver](public_holdout_retrieval.py) · [Original split audit](evidence/longmemeval-input.json)

The driver gives each candidate the query and the same history through the question's date. Earlier public records can carry answer-location labels in their raw session IDs or metadata. The loader assigns opaque identifiers, and the candidate receives records stripped of source and message metadata. The source-counting process retains the marks separately. Retrieval sees no reference answer, abstention flag, question category or test-item identifier.

The product runs the release's local maintainer and ordinary scoped `recall` tool in explicit pull mode. The first control ranks complete user/assistant rounds with the release's BM25 and fits them to the same 8,000 estimated tokens. The other control takes turns from that ranking until it matches the number of unique turns in the product's packet for that question. Matching turn count can give a different text budget. The release uses approximately 3.5 characters per estimated token.

The primary denominators are non-abstention questions with at least one visible mark and their visible marked turn occurrences. The scorer records both total marked-turn hits and the number of questions for which every visible marked turn appeared. A marked turn after the historical cutoff contributes to neither denominator. The abstention and future-only groups are counted separately. Longer, shorter and empty packets can all be reasonable for a particular question. Neither arm is assigned a semantic point for returning or omitting evidence.

For a question with both historical and future marks, the all-evidence count refers to the historical subset. The code counts a delivered marked identifier even if its selected excerpt is too short to support the final answer. Repeated histories count once per question; the comparisons are descriptive for these fixed items.

## Reproduction

Use Python 3.14 with the release dependencies installed. Provide the pinned wheel from the delivery bundle and the original cleaned LongMemEval S JSON in a private directory. Use new paths for each protocol and aggregate, and a private directory for resumable scoring rows. Public distribution requires only the aggregate, frozen protocol and code.

```sh
python -I -B experiments/delivery-eval/public_holdout_retrieval.py freeze "$WHEEL" "$CORPUS" "$PROTOCOL"
python -I -B experiments/delivery-eval/public_holdout_retrieval.py measure "$WHEEL" "$CORPUS" "$PROTOCOL" \
  --local-rows "$PRIVATE_DIR/scoring.jsonl" --aggregate "$AGGREGATE" --jobs 3
```

The masked ledger contains packet sizes, overlap counts, times and hashed item IDs. The release report publishes none of the histories, questions, annotated answers, passages or per-question score rows. Durations vary with hardware and concurrency. The aggregate ledger fingerprint includes those measured durations and can identify the original local ledger. Reproduction should compare score totals and pinned input digests.
