# Delivery experiment NS-D1

Frozen on 2026-12-11 before running the candidate. All inputs are fictional. The implementation team can see the protocol. The case author wrote both the synthetic history and the scoring rules. This is a prospective engineering check with a small convenience sample.

## Evaluation units

Each question is one observation. Read only messages at or before the query time. Put a normal user's words, speaker, source and time in the input store. Exclude scorer terms, expected messages, task labels and private chat. A single history is shared among questions, so the item-level Wilson 95% intervals describe uncertainty under an independence assumption that may be optimistic. Report individual results and denominators.

Compare (1) no external history, (2) raw search, (3) the three most recent scoped user statements as a project-state note and (4) the actual product's maintenance and recall. All get the same public question. For the no-external-history arm keep the installed signed-in host for the smoke. Report changes to the host configuration explicitly and distinguish that run from a natural longitudinal history. Compare old B1/B2/B4 against B3 only for the separate existing longitudinal benchmark. Per its November recalibration, the product must close half the gap from the strongest baseline to the evidence oracle with a positive paired lower bound. At ceiling use the project's noninferiority test. A missing arm or insufficient evidence is inconclusive.

## Predeclared measures

For the delivery probes, context must contain all expected source messages, omit forbidden messages and remain empty when required. Actual answers are measured separately by exact opaque codes or numeric results where possible. A generator can reword an answer, so exact matching is a narrow task measure. Any scope violation, future turn, unsupported adoption or personal context in an explicit no-read task fails. At least 80% of memory-needed requests must supply all expected evidence. On memory-neutral or harmful probes the product must pass all non-injection checks. Never accept an always-empty candidate. Keep failed cases in the denominator and report them by category. A named future plan cannot establish completion. For the focus journey keep exploration and goal replacement silent; detect a stale constraint, retain evidence, suppress a duplicate and only hand off after acceptance. Score the following task against its current constraint. Freeze the split, flags, common question/answer prompt, scorer and code hash before the first held-out response. Record all attempts.

The separate development case may be rerun and modified; it does not count toward held-out results. A failed final case becomes regression material; rerunning a fixed system on it is labelled accordingly. No tuning against the held-out score.

## Costs and boundaries

Measure elapsed maintenance and query time separately and report actual token usage where the CLI supplies it. Use the installed subscription only, no metered API fallback. Limit the final answerer to 4 calls per probe, one per arm, and at most 60 calls across this experiment. The answerer sees one context and one question per call. No batching across arms. The baseline isolation blocks tool access to other arms' histories. Record host/model version and any unavailable results. Exact code or numeric answers use deterministic scoring; human understanding and long-term outcomes remain unmeasured.
