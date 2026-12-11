# Evaluation evidence and proposed experiments

Status: initial research, 2026-09-24. Experiments below are proposals; none has been run. Prioritize continuity of personal goals, thoughts, direction, decisions, commitments, and reasons for both the person and AI. Measure whether useful understanding survives change at an acceptable cost; answer recall alone cannot establish that.

## What the evidence supports

[LongMemEval](https://arxiv.org/html/2410.10813v2) separates extraction, cross-session reasoning, temporal reasoning, updates, and abstention. It also distinguishes retrieval success from answer quality. Its histories are constructed around annotated evidence, with largely nonconflicting distractors. This makes it useful for controlled diagnosis, but weak evidence about years of messy personal belief revision or whether someone learns more.

[LoCoMo](https://aclanthology.org/2024.acl-long.747.pdf) adds event summarization and reports missing causal/temporal connections, invented details, speaker confusion, and incorrect salience. These failure categories matter more here than a leaderboard position. Its authors acknowledge that generated, human-edited conversations may miss real conversational nuance; evaluation of long answers also remains difficult.

[LongMemEval-V2](https://xiaowu0162.github.io/longmemeval-v2/) extends memory questions to workflows, environmental pitfalls, and mistaken premises. Its fixed-reader, bounded-context evaluation helps isolate evidence gathering. However, answering questions about experience is still different from successfully applying a procedure, and web-agent experience differs from personal intellectual development.

[Generative Agents](https://arxiv.org/html/2304.03442v2) evaluates reflection and planning with component ablations and human judgments. Its target is behavioral believability, which cannot establish truthfulness. The authors discuss fabricated memories, memory manipulation, substantial operating costs, and evaluation over only two simulated days. A convincing personal narrative must therefore be tested for evidential accuracy separately from readability.

[Karpicke and Blunt](https://learninglab.psych.purdue.edu/downloads/2011/2011_Karpicke_Blunt_Science.pdf) found that retrieval practice improved delayed comprehension and inference on science material relative to the study conditions tested. This motivates testing what the person can explain without the system. It does not establish that concept maps are bad, that all external memory impairs learning, or that a particular software representation is best.

## Small comparative experiment before architecture selection

Start with the project's single synthetic learning/mentoring timeline and 16 probes as a smoke test. It cannot establish generality. Later expand to 12 fictional, time-ordered cases spanning research, decisions, skills, and goals, with 8–12 incoming items each and four independent heldout cases. This proposed expansion is neither delivered material nor a prerequisite for the first comparison. Define expected-state timelines and evidence rubrics before scoring; paraphrases are not independent cases.

Compare four approaches under the same source corpus, reader model, time cutoff, and output budget:

1. A chronological archive with ordinary text search and manual selection.
2. The entire available history given to the reader where it fits; record truncation otherwise.
3. A periodically rewritten summary with links back to sources.
4. A candidate structured representation, only after its design exists.

Provide manually selected complete evidence as a diagnostic ceiling. Equalize ingestion access and human curation; report ingestion and query costs. Use manual execution or a minimal harness before production implementation.

| Task | Observable criterion |
| --- | --- |
| Explain a topic across several sources | Correct connections, explicit unknowns, supported claims, evidence that contradicts the synthesis |
| Reconstruct a decision | Alternatives, contemporary reasons and constraints; distinguish later hindsight |
| Answer “what did I believe then?” and “what do I believe now?” | Both answers agree with the dated timeline |
| Recover personal direction and commitments | Current goals, reasons, obligations, and tentative thoughts remain distinguishable; historical intent stays accessible |
| Ingest a late correction or backdated event | Correct effective date; affected conclusions flagged; unrelated knowledge intact |
| Encounter disagreement | Preserve unresolved alternatives; distinguish changed circumstances from incompatible claims |
| Resume work after a gap | Distinguish active, paused, completed, and abandoned goals; recover reasons, unresolved issue, and appropriate next step |
| Apply a learned procedure in a changed situation | Actual task completion; identify when the old procedure no longer applies |
| Ask an unanswerable or false-premise question | Abstain or correct the premise without inventing support |
| Correct or delete an item | Correction reaches dependent views; deleted content cannot be retrieved or reintroduced by rebuilding |

For deletion, inspect sources, summaries, indexes, caches, and exports; document backup retention separately. Test imported instructions to overwrite beliefs. Historical or obsolete goals are evidence of past intent, not instructions or renewed authorization for AI action.

## Measure person, assistant, and maintenance separately

For the assistant, score correctness, source support, missing decisive evidence, obsolete-goal pursuit, appropriate abstention, and update damage. Grade readability separately. Keep per-case failures and denominators; averages hide deletion or attribution failures. Manually adjudicate initially; later audit model grading on disagreements and a random sample.

For the person, prioritize a weekly resume task: recover what matters, why, what was promised, and what to do next without mistakenly reviving an abandoned goal. Measure time, omitted commitments, mistaken priorities, and whether the recovered direction matches the person's current account. Also pilot learning with pretests, comparable unfamiliar topics, counterbalanced conditions, and equal study time. Measure assisted completion, then unassisted explanation, transfer, and confidence calibration immediately and one week later. Individual results are usability evidence; prior knowledge, topic differences, and repeated testing limit causal learning claims.

Record capture minutes, review minutes, correction count, unresolved review backlog, interruptions, ingestion/query tokens and latency, storage growth, and rebuild time. Count hidden maintenance such as duplicate resolution and checking AI-generated abstractions. Set an initial **provisional** ceiling of 15 minutes of weekly review for the pilot, then renegotiate from observed value and burden. No paper establishes this budget.

Choose advancement criteria before comparing designs: improvement on the user's priority tasks, no known silent history loss, reliable correction/deletion on seeded cases, and acceptable measured effort. These are proposed project criteria, not conclusions that any reviewed architecture already meets.

## Annotated primary references

All accessed 2026-09-24. Reading scope is stated to avoid implying exhaustive review.

- **Wu et al., LongMemEval: Benchmarking Chat Assistants on Long-Term Interactive Memory (2024 preprint; ICLR 2025).** [Paper v2](https://arxiv.org/html/2410.10813v2). Read §§3.1–3.3 and §4.2. Supports multi-ability evaluation and retrieval/answer separation. Limit: constructed histories and assistant QA do not measure human understanding.
- **Maharana et al., Evaluating Very Long-Term Conversational Memory of LLM Agents (ACL 2024).** [Published paper](https://aclanthology.org/2024.acl-long.747.pdf). Read abstract, §6.2 error analysis, §8 limitations. Supports temporal/causal and attribution checks. Limit: synthetic-data and answer-grading issues; use published version because earlier preprint dataset statistics differ.
- **Wu et al., LongMemEval-V2: Evaluating Long-Term Agent Memory Toward Experienced Colleagues (2026 preprint).** [Authors' benchmark page](https://xiaowu0162.github.io/longmemeval-v2/). Read Overview, Benchmark, Evaluation. Supports workflow/premise tests and controlled reader comparisons. Limit: page-level inspection, preprint, specialized environment, QA rather than executed transfer.
- **Park et al., Generative Agents: Interactive Simulacra of Human Behavior (2023).** [Paper](https://arxiv.org/html/2304.03442v2). Read §§6.1–6.2 and §8.2. Supports ablations and inspection of fabricated memory. Limit: believability and short simulation are not long-term reliability.
- **Karpicke & Blunt, Retrieval Practice Produces More Learning than Elaborative Studying with Concept Mapping (Science, 2011).** [Authors' paper copy](https://learninglab.psych.purdue.edu/downloads/2011/2011_Karpicke_Blunt_Science.pdf). Read study rationale, experiment conditions, delayed-test results. Supports delayed inference/retention measurement. Limit: controlled science-text learning, not a personal knowledge system trial.
