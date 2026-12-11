# Research map and open hypotheses

Initial research pass: 2026-09-24. Read [foundations](foundations.md) first. This is a selective primary-source review, not an exhaustive or systematically sampled literature survey. Reading scopes and limitations are recorded in the individual notes; abstracts, selected sections and full papers are distinguished.

## Reading map

| Question | Note | Evidence covered |
| --- | --- | --- |
| What are we trying to preserve and accomplish? | [Foundation synthesis](foundations.md) | User brief, personal information reuse, human augmentation; proposed task distinctions |
| What forms of representation might help? | [Representation](representation.md) | External representations, episodic memory as a limited analogy, issue/argument structures, provenance, belief revision |
| How should understanding change? | [Evolution](evolution.md) | Revision versus world change, temporal records, dependency maintenance, provenance, erasure and derivatives |
| What would count as useful? | [Evaluation evidence](evaluation-evidence.md) | LongMemEval, LoCoMo, LongMemEval-V2, Generative Agents, delayed retrieval/transfer research |

Annotated source records live beside the claims they support. Avoid maintaining a second competing bibliography. Two sources supporting the foundation framing are also recorded here because the synthesis cites them directly:

- **William Jones, Harry Bruce and Susan Dumais (2001), _Keeping Found Things Found on the Web_.** [Primary paper](https://www.microsoft.com/en-us/research/wp-content/uploads/2016/08/CIKM-paper-camera-ready-1.pdf). Accessed 2026-09-24; read abstract, §3 methods and limitations, §4 functional analysis. Supports studying context and reminding alongside retrieval. Eleven work-oriented participants and short observations/interviews limit generalization; no claim about present-day product preferences.
- **Douglas C. Engelbart (1962), _Augmenting Human Intellect: A Conceptual Framework_.** [Original report](https://www.dougengelbart.org/pubs/augment-3906.html). Accessed 2026-09-24; read introduction and §II.A. See the [representation note](representation.md) for interpretation and limits.

## Hypotheses worth testing

All are untested here. None is a user requirement or an accepted design choice.

| ID | Hypothesis | Evidence that would weaken it | Next check |
| --- | --- | --- | --- |
| H1 | A brief current orientation account improves recovery of goals and reasons | Archive/search is as fast and reliable with less upkeep | E001 priority probes and time log |
| H2 | Selective explicit status, attribution and time reduce damaging updates | Added fields create burden without fewer failures | Compare narrative and explicit records on P03, P07, P08, P14 |
| H3 | Separate human and AI views help both while sharing evidence | Views drift or require expensive reconciliation | Compare the two views before/after corrections |
| H4 | Human review of consequential interpretations is worth its cost | Review backlog or low-value prompts erase the gain | Log repair time and unattended proposals in the pilot |
| H5 | Organized synthesis supports understanding as well as recall | Delayed explanation/transfer is unchanged despite better assisted answers | Later matched-topic human pilot |
| H6 | Traceable dependencies improve repair and erasure | Important derivatives remain undiscovered or curation is excessive | P05/P10/P11 plus heldout multi-support case |

## Open questions in priority order

1. What does "lost track of my goals/thoughts" look like in an actual week: forgotten reasons, stale priorities, too many competing projects, or poor resurfacing?
2. What is the smallest record that helps restore direction: a weekly note, decision log, active-goal view, or a richer structure?
3. When should the system resurface something, and when should it remain quiet? How can the person renegotiate or retire past intentions easily?
4. Which mistakes are expensive enough to justify review? What happens when the review queue is ignored?
5. Can relevant context for an AI be generated without including unrelated personal history, or turning source content into instructions?
6. Which changes require history, which require only a current account, and which require erasure?
7. Does maintaining the system change how the person thinks in useful ways, or only how well information can be retrieved?

These are research questions for upcoming observation and experiments, not a questionnaire the user must complete before work proceeds.

## Evidence gaps

The reviewed work does not establish long-term benefit for this particular person, a workable maintenance budget, robust automatic extraction of intent, or guaranteed propagation through unknown dependencies. Personal goals, identity changes, attention and resurfacing warrant more observation than another memory leaderboard comparison.

We have not conducted user studies, tested commercial memory products, or compared database/retrieval stacks. Product and provider capabilities should be checked when an actual integration question arises. Architectural decisions must cite results, not just conceptual plausibility.
