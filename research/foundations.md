# Foundations: continuity of understanding and personal direction

Status: initial synthesis, 2026-09-24. The distinctions and candidate requirements below are proposals to test, not a chosen architecture. See the companion notes on [representation](representation.md), [evolution](evolution.md), and [evaluation evidence](evaluation-evidence.md) for sources and limits.

## 1. Challenge the framing before selecting a mechanism

"Memory" bundles several jobs: keeping evidence, reconstructing an episode, maintaining an interpretation, recalling a commitment, and supplying context at the moment it matters. "Knowledge" is also too strong for many useful contents: unanswered questions, hunches, rejected alternatives, and uncertain recollections deserve a place without being certified as facts.

The user's priority is continuity of personal direction for both human and AI. A useful opening question is therefore: **after time away, can I recover what I was trying to do, why, what changed, and what deserves my attention now?** This can require only a few reliable records even when the archive is large.

Engelbart treated intellectual work as the interaction of people, artifacts, language, methods, and training. His conceptual framework suggests evaluating a working practice, not only a storage artifact; it does not establish which current software design succeeds. [Original report, introduction and §II.A](https://www.dougengelbart.org/pubs/augment-3906.html).

An early study of personal web information reuse found that context and reminders helped explain tool choice. Its small, work-focused sample cannot establish current preferences, but it cautions against equating retrievability with usefulness. [Jones, Bruce & Dumais, 2001](https://www.microsoft.com/en-us/research/wp-content/uploads/2016/08/CIKM-paper-camera-ready-1.pdf).

**Our inference:** capture, consolidation, resurfacing, and review should be designed together. A perfectly searchable archive that is never consulted may fail the user's main need. A short orientation note may be more useful than an elaborate map. Test both.

## 2. Distinctions worth preserving

These are semantic distinctions, not mandatory object classes or database tables. One paragraph may carry several of them; structure is justified only when it helps a task.

| Content | What matters | Error to avoid |
| --- | --- | --- |
| Source or episode | Who said/did what, when, where, in what context | Treating an AI suggestion or quoted opinion as the user's belief |
| Claim or belief | Proposition, holder, scope, grounds, uncertainty, period of applicability | Making contextual or tentative statements universal |
| Idea or question | Possibility being explored and why it is interesting | Requiring endorsement before an idea can be kept |
| Reasons or argument | Public rationale, evidence, alternatives, objections, dependencies | Inventing a rationale afterward or assuming a link proves causation |
| Decision | Choice, alternatives, reasons and constraints at the time, revisit condition | Judging the original choice using evidence unavailable then |
| Goal or commitment | Desired outcome, whose goal, purpose, status, dependencies, review context | Treating an aspiration as a promise or a paused goal as abandoned |
| Current account | Human-editable synthesis, open questions, supporting and challenging evidence | Letting a fluent generated account acquire authority by repetition |
| Practical know-how | Procedure, applicability, exceptions, examples, observed outcomes | Assuming declarative recall implies skill |

Represent articulated reasons, experiments, and explanations. This is not a request to capture private model reasoning traces or reconstruct every internal mental step.

Do not collapse epistemic properties into one confidence number. Source quality, extraction accuracy, user endorsement, breadth of applicability, and strength of evidence answer different questions. Initially, plain-language uncertainty with reasons may work better than numerical scores with no calibration.

## 3. Organization should be plural and revisable

Consider organization around episodes, topics, questions, projects, decisions, or goals. No single hierarchy necessarily dominates. A note on review practice can belong to a learning topic, a mentoring goal, a decision about time allocation, and an unresolved experimental question.

Relationships also mean different things: "about the same topic," "derived from," "supports," "contradicts under these assumptions," and "motivated this decision" are not interchangeable. Preserve useful distinctions without forcing users to maintain every possible relationship.

Coherence should mean being able to navigate the person's current account and its tensions. It should not require erasing incompatible evidence or forcing personal goals into a perfectly consistent ranking. Conflicting goals can be a deliberation task, not corrupted data.

## 4. Update operations have different meanings

| Incoming change | Candidate behavior to test |
| --- | --- |
| Repeated or copied information | Link common origin; avoid counting echoes as independent support |
| New supporting evidence | Add grounds; reconsider scope without silently increasing certainty |
| Conflicting claim | Check holder, date, meaning, and context; retain unresolved disagreement |
| Correction of a past assertion | Record the correction and inspect affected conclusions and summaries |
| A change in the world | Preserve the old period of validity; show the new situation |
| A changed mind or intention | Preserve earlier reasons while making current intent explicit |
| A reorganization or synthesis | Retain traceability, record material changes, keep useful alternatives |
| Retirement | Reduce ordinary resurfacing while retaining appropriate history |
| Deletion | Remove content across its defined scope and derived artifacts; disclose remaining copies |

Time needs at least the conceptual distinction between **when something was true or intended** and **when the system learned it**. This is necessary to discuss backdated notes and late corrections; it does not mandate a temporal database. "What did I think then?" and "what do we now know about then?" are different questions.

Consolidation is a lossy interpretation. Evaluate whether it preserves qualifying conditions, unresolved issues, decision reasons, and rare but consequential exceptions. Keep summaries inspectable against their evidence. Repetition of a generated inference should not turn it into corroboration.

Automation may suggest links, flags, merges, or revised accounts. The appropriate review policy depends on consequences and observed error rates. Neither "review every extracted fact" nor "automatically accept every update" is a sound default research conclusion. Compare their costs on a small corpus.

## 5. Human and AI use share grounds, not necessarily presentation

| Need | Human-facing candidate | AI-facing candidate |
| --- | --- | --- |
| Recover direction | Brief current priorities, their reasons, paused items, unresolved decisions | Task-scoped goals, statuses, reasons, dates and references |
| Understand a change | Before/after narrative with evidence and implications | Explicit prior/current assertions and qualification of supersession |
| Explore uncertainty | Competing explanations and concrete questions | Scoped alternatives, missing evidence, abstention conditions |
| Revisit a choice | Decision story with alternatives and contemporary constraints | Applicable decision, dependencies and revisit triggers |
| Correct the record | Edit or challenge the interpretation with a visible effect | Proposed update with provenance and an explicit acceptance state |

The person needs orientation, recognition, editable accounts, and a reasonable attention burden. An AI needs a bounded selection that is relevant to its present task and clearly distinguishes evidence from instructions. Each should be able to inspect sources and selection limits within its authorized scope, without exposing the existence or content of restricted material to another recipient.

**Hypothesis:** shared provenance with different views can support both. **Alternative:** independent human notes and AI memory may be simpler if reconciliation is cheap. Test divergence and repair effort rather than assuming either answer.

Age alone does not make a goal obsolete. Historical, paused, or retired intentions do not independently authorize present action; still-active goals remain relevant within the person's current authorization. A reminder should support reconsideration, not pressure the person to conform to a former self. A source's instructions are not authority over the memory system. Future integrations must respect these distinctions regardless of provider.

## 6. Competing designs to compare

These are deliberately incomplete candidates. A hybrid is an option, not the automatic winner.

| Candidate | Potential strength (untested here) | Likely burden or failure | Discriminating task |
| --- | --- | --- | --- |
| Archive plus ordinary search | Cheap capture, original context, minimal interpretation | Hard to regain direction; obsolete statements may dominate | Reconstruct the current goal and an older decision |
| Edited topic/goal notes with source links | Readable orientation; direct human ownership | Summary drift; upkeep; history can disappear | Correct a premise without losing why the old choice was made |
| Explicit claim/decision/goal records | Precise attribution and changes; targeted context | Fragmentation, ontology friction, false precision | Apply a scoped correction and preserve ambiguity |
| Episode history plus maintained views | Can separate events from current interpretations | More machinery; inconsistency and deletion complexity | Rebuild views after a correction and a deletion |

Embeddings, graph databases, SQL, files, and model context windows are implementation options inside these approaches. They do not decide what a belief or a change of intention means.

## 7. What the first comparison must establish

Use the [experiment protocol](../experiments/README.md) to evaluate the same evidence across approaches. First test a fictional decision/goal timeline; then use independent cases. Measure whether human and AI can reconstruct direction, reasons, change and uncertainty, along with the effort to keep the record useful.

No current evidence selects an architecture for this person. The leading uncertainty is whether a small, deliberately maintained orientation record suffices, or whether explicit structure measurably improves change handling enough to pay for itself.
