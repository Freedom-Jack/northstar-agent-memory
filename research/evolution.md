# How knowledge could evolve without losing its history

Research note · 2026-09-24 · exploratory, not an architecture decision.

## Findings from sources

**Different changes require different interpretations.** Belief revision accommodates a new belief; belief update models an observed change in the world. Friedman and Halpern also show that this distinction depends partly on how propositions express time: “the office is open” differs from “the office was open on Monday.” Their formal analysis exposes strong assumptions rather than supplying a universal update policy. [E1](https://arxiv.org/pdf/cs/9903016)

**History has multiple clocks.** Temporal data work distinguishes when something applies in the modeled world from when a database records it. Keeping both supports questions about past reality and questions about what the record previously said. Logical deletion preserves reconstructable history by retaining old rows. It therefore does not provide erasure. These semantics concern records, not direct access to what a person actually believed. [E2](https://www2.cs.arizona.edu/~rts/tdbbook.pdf)

**Reasons make revision tractable.** Doyle's truth maintenance system records justifications and reassesses dependent beliefs when support changes. Its central contribution is maintained reasoning dependencies, not merely storing assertions. This is a formal program mechanism; converting ambiguous personal language into reliable dependencies remains our problem. [E3](https://www.ijcai.org/Proceedings/77-1/Papers/035.pdf)

**Provenance and truth are different concerns.** PROV represents entities, activities, responsible agents, derivations, and revisions. A revised document is a new entity linked to the preceding version. This supports describing how a summary was produced; it does not establish that the summary's claims are correct. [E4](https://www.w3.org/TR/prov-primer/)

**Forgetting extends beyond the original item.** Cao and Yang identify a lineage of copied and derived data and study removing training samples' influence from particular learning systems. Their work motivates examining derivatives but does not establish a general erasure procedure for modern language models or external services. [E5](https://www.yinzhicao.org/unlearning/UnlearningOakland15.pdf)

**Recall is an incomplete evaluation target.** LongMemEval separately tests knowledge updates, temporal reasoning, synthesis across sessions, and abstention. Its evidence sessions are simulated and human edited; its question-answering evaluation does not measure a person's developing understanding, maintenance burden, or reliable deletion. [E6](https://arxiv.org/html/2410.10813v2)

## Competing mechanisms: our analysis, not validated results

| Mechanism | Potential benefit | Failure to investigate |
|---|---|---|
| Preserve observations; interpret at retrieval | Revisitable context; minimal interpretation during capture | Repeated conflict resolution, noisy retrieval, stale evidence appearing current |
| Maintain a consolidated current account | Readable orientation and inexpensive reuse | Silent overwrite, compressed-away qualifications, false coherence |
| Keep explicit claims and support dependencies | Targeted reassessment and explanations | Expensive curation; incorrect links; apparent precision exceeding the evidence |
| Maintain competing interpretations | Preserves uncertainty and contextual differences | Cognitive overload; unresolved alternatives accumulating indefinitely |

These can be combined, but each combination increases maintenance cost. We should compare the simplest useful combinations before adding comprehensive representations.

“Newest wins” fails when an old event is imported late, a newer source is less reliable, or two claims describe different contexts. Repetition is not independent corroboration: many summaries can descend from one mistaken source. Conversely, withdrawing one support does not falsify a conclusion that has independent support.

## Candidate update contract — hypotheses to test

1. **Capture separately from endorsement.** Record the source and speaker, relevant passage, context, and recording time. Extraction proposes interpretations; a person's question, quoted view, or hypothetical should not silently become their belief.
2. **Classify the proposed change.** Distinguish addition, elaboration, correction, changed circumstances, changed preference, duplicate, unresolved conflict, and retraction. These are provisional categories, not a mandatory ontology.
3. **Show the affected meaning.** A proposal should explain which existing claims, summaries, decisions, and goals may be affected, with before/after wording. Similar text alone is insufficient evidence of equivalence or contradiction.
4. **Reassess support selectively.** Keep “derived from this text” separate from “requires this premise.” On retraction, reassess dependent conclusions; preserve those still supported and flag uncertain dependencies. Mark a past decision's rationale as weakened without rewriting the fact that the decision happened.
5. **Version synthesis.** A summary should identify its source versions, purpose, creation time, and unresolved questions. Regeneration creates a successor; old summaries remain historical when retention permits. Do not repeatedly summarize summaries without access to evidence.
6. **Spend human attention selectively.** Compare automatic handling of harmless duplicates with review for changed commitments, consequential claims, and ambiguous conflicts. Batch related proposals and permit deferral. Measure review time and correction rate; asking about every extraction could make the system unusable.

Consolidation should sometimes change the organizing concepts themselves: split an overloaded topic, merge equivalents, or rewrite an explanatory model. Preserve the mapping and rationale sufficiently to find older material. Test whether this improves understanding rather than merely producing cleaner prose.

Reduced retrieval prominence, archiving, rejection as false, and erasure must be distinct actions. Age alone does not make a claim false. Lack of recent use can justify lower prominence, while rare but consequential knowledge may warrant retention.

**Decisions and direction deserve explicit continuity.** As a hypothesis for this project's priority, retain what the person chose, why, the alternatives considered, and the circumstances that would prompt reconsideration. An inferred goal remains a proposal until endorsed. Distinguish active, paused, completed, and abandoned commitments: a pause preserves direction without authorizing action now. Silence does not establish abandonment or renewed consent. Human and AI views should surface the same current authority and uncertainty, while preserving past reasons as history rather than treating obsolete goals as standing instructions.

## Worked example — invented test case

| Recording time | New input | Intended treatment to test |
|---|---|---|
| March 2 | A note says the workshop starts April 12. The person plans travel for April 11; summary S1 repeats the date. | Preserve note, tentative date, plan, and the plan's date dependency. |
| March 4 | The original invitation shows April 13; the note was a transcription error. | Correct the same event's date. March 2 history still shows the mistaken record. Flag travel for reconsideration; generate S2 from corrected evidence. |
| March 8 | Organizer postpones the workshop to April 20. | Record changed circumstances, including announcement/effective time where known. April 13 was previously scheduled, not a mistaken reading. Generate S3 and reconsider travel again. |
| March 9 | A friend reports April 21 without documentation. | Preserve the report as a conflicting claim; do not automatically replace the organizer's date. |
| March 10 | The person requests erasure of the travel discussion. | A hidden flag is inadequate. Identify affected source text, plans, summaries, indexes, caches, copies, and backups under system control; remove or regenerate affected derivatives. Report any external copies or retained backups that cannot yet be erased. |

The person should be able to ask both “What is the best-supported date now?” and “Why did I plan to leave April 11?” The second answer becomes intentionally incomplete after erasure. Retaining useful history and honoring erasure cannot both mean retaining everything forever.

## Next discriminating experiment

Replay this sequence plus variants involving delayed imports, independent corroboration, and conflicting contexts against the competing mechanisms. Measure incorrect overwrites, missed downstream effects, unsupported synthesis, stale-current answers, reconstruction quality, deletion residue, and minutes of human review. Require explanations of changes, not only correct final answers. This experiment can inform design before selecting a database or AI integration.

## Source ledger

All sources accessed **2026-09-24**. Reading scope is explicit; these are not claims of full-paper review.

- **E1 — Nir Friedman and Joseph Y. Halpern (1999), _Modeling Belief in Dynamic Systems, Part II: Revision and Update_.** [Paper](https://arxiv.org/pdf/cs/9903016). Read abstract and introduction, pp. 117–119; inspected the timestamped-proposition discussion. Supports the revision/update distinction and its modeling assumptions. Limitation: formal semantics, not a tested personal knowledge workflow.
- **E2 — Richard T. Snodgrass (1999), _Developing Time-Oriented Database Applications in SQL_.** [Author-hosted book](https://www2.cs.arizona.edu/~rts/tdbbook.pdf). Read §§2.2–2.3, printed pp. 18–21; inspected §9.1 and §10.2 passages. Supports separate valid/transaction time and history-preserving logical deletion. Limitation: database time does not identify psychological belief time; this is no recommendation to use SQL.
- **E3 — Jon Doyle (1977), _Truth Maintenance Systems for Problem Solving_.** [IJCAI proceedings abstract](https://www.ijcai.org/Proceedings/77-1/Papers/035.pdf). Read the one-page paper. Supports recorded justifications, dependency reassessment, and explanation. Limitation: this brief account provides no evidence that automated natural-language dependencies will be complete or correct.
- **E4 — Yolanda Gil and Simon Miles, editors (2013), _PROV Model Primer_, W3C Working Group Note.** [Specification primer](https://www.w3.org/TR/prov-primer/). Read introduction and §§2.1–2.9. Supports provenance, version identity, responsibility, and derivation distinctions. Limitation: a provenance vocabulary does not resolve contested truth or set review policy.
- **E5 — Yinzhi Cao and Junfeng Yang (2015), _Towards Making Systems Forget with Machine Unlearning_.** [Author-hosted paper](https://www.yinzhicao.org/unlearning/UnlearningOakland15.pdf). Read abstract and introduction's lineage/forgetting motivation. Supports looking beyond raw-data deletion to derived influence. Limitation: the particular unlearning algorithm is not evaluated here and cannot be generalized to arbitrary models.
- **E6 — Di Wu, Hongwei Wang, Wenhao Yu, Yuwei Zhang, Kai-Wei Chang, and Dong Yu (2024 preprint; ICLR 2025), _LongMemEval: Benchmarking Chat Assistants on Long-Term Interactive Memory_.** [Paper, v2](https://arxiv.org/html/2410.10813v2). Read §§3.1–3.4 and the abstract. Supports separate update, temporal, and abstention tests and identifies simulated evidence-session construction. Limitation: benchmark QA success is not evidence of better human learning or manageable long-term upkeep.
