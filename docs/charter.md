# Project charter

Status: provisional framing, 2026-09-24. Derived from the user's opening brief; proposed interpretations are identified below.

## Purpose

Develop and evaluate a practical system that helps a person turn encounters with information into an evolving, usable understanding. The inputs may include AI conversations, research, work, reading, observations, and the person's own thinking. Useful outputs may include better explanations, more informed decisions, continuity across projects, and appropriate context for AI assistance.

The immediate task is to understand what needs to be represented and how it should change. The eventual task is to implement and test a working system. Research is a means to that end.

## Requirements from the brief

1. Investigate knowledge and memory structure, including ideas, beliefs, reasons, decisions, goals, uncertainty, and contradictions.
2. Investigate how new information changes the accumulated understanding without indiscriminate accumulation or loss of useful history.
3. Serve human use and AI use without presuming identical representations.
4. Remain open to future integration with multiple AI systems; defer integration mechanics.
5. Progress through problem understanding, design choice, implementation, and evaluation. Do not presume a product, framework, database, or architecture.

## Proposed framing to test

The system's job may be **maintaining useful interpretations and their grounds**, rather than storing everything a person has encountered. Interpretations are plural: the same source can support different questions, projects, or competing explanations.

This framing does not promise a complete model of a person or a single internally consistent worldview. A person's understanding includes tacit skills, emotions, social context, and things they cannot fully articulate. External records are partial aids. A fluent summary is not evidence that the person learned its contents.

Separate four outcomes in evaluation:

| Outcome | Example of success | Misleading proxy |
| --- | --- | --- |
| Recollection | Recover why an option was rejected, with evidence | Number of stored facts |
| Understanding | Explain a distinction and use it on an unfamiliar case | Smoothness of a generated summary |
| Continuity | Resume a project with its current goals and unresolved questions | Amount of history inserted into a prompt |
| Judgment | Notice that a decision's premise has weakened | Number of automatic updates |

## User priority, clarified 2026-09-24

All three uses matter: developing understanding, continuity across AI conversations, and remembering decisions/commitments/reasons. The strongest initial emphasis is the third. Remembering serves both the person and AI; for the person, the system should help prevent losing track of personal goals and thoughts.

The first experiment therefore centers on recovering personal direction: what mattered, what was decided, why, what changed, and what remains open. It must distinguish a paused goal from an abandoned one and a historical intention from a current instruction. The user did not specify a preferred interface or maintenance budget.

## Initial use situations

These are candidate situations, not confirmed user habits:

- Return to a topic after several weeks and see the current account, uncertainty, and what changed.
- Incorporate a new result that qualifies an earlier generalization; keep the earlier reasoning inspectable.
- Revisit a decision and distinguish poor reasoning from a reasonable choice made under old constraints.
- Give an AI enough relevant context to help with a task while excluding unrelated personal material.
- Explore a tentative idea without having it become a durable assertion about the person's beliefs or identity.
- Reduce clutter, retire stale material, and remove sensitive material with an honest account of retained copies.

Pending personalization: types and volume of material, preferred review routine, tolerance for maintenance, and what should never be retained. None is inferred from this repository's name.

## Constraints and non-goals for this phase

- Use a small synthetic corpus before importing personal histories.
- Select workflow and information requirements before selecting storage or retrieval technology.
- Study both assisted performance and the person's own understanding.
- Do not build automatic ingestion of all accounts, a universal ontology, autonomous personality profiling, or provider-specific integrations in this phase.
- No assumption that more capture, more structure, more automation, or more AI is better. A small set of edited topic notes may win.

## Tensions that must remain visible

**Coherence and openness.** An account should make relationships legible without resolving real disagreement by smoothing it away.

**History and erasure.** Useful history is desirable, but it cannot mean retaining sensitive content forever. Corrections, retirement, and deletion are different operations.

**Automation and authority.** A model can propose an interpretation; it cannot determine what the user believes. Different operations may need different review policies.

**Structure and effort.** Explicit relationships may support reliable updates while making capture and maintenance burdensome. Measure the burden.

**Personal relevance and truth.** A source can be relevant but unreliable; a well-supported claim can be irrelevant to the current goal. Relevance, endorsement, evidence strength, and confidence should not be compressed into one score.

## What would change the project direction?

If simple notes and search satisfy the target tasks, build around that. If maintenance outweighs benefit, narrow capture or favor deliberate manual synthesis. If people benefit from narrative views but agents need precise constraints, test separate views with a shared evidence basis. If a structured model helps temporal correction but harms idea development, apply structure selectively.

We should stop expanding the research survey once a concrete workflow, competing designs, and discriminating experiments are defined. The next uncertainty should then be resolved by observation or a small prototype.
