# Representation: what should persist, and in what form?

Status: exploratory research, 2026-09-24. The recommendations below are hypotheses to test, not an adopted architecture or ontology.

The user's current priority is retaining decisions, commitments, and their reasons, while supporting both human and AI recall. Representation should also help the person retain their own goals, thoughts, and direction. This makes decision reconstruction the first test case, without reducing all knowledge to decisions.

## What the literature supports

Engelbart proposed improving the person-plus-tools system, including language, methods, and training. Our inference: measure better understanding or decisions, rather than note counts. The report motivates an experimental program; it does not validate a present-day design. [Engelbart, 1962](https://www.dougengelbart.org/content/view/138)

Kirsh argues that external representations help through annotation, manipulation, persistence, and changing how a problem is expressed. He also discusses the costs of coordinating internal and external representations. Our inference: an automatically maintained archive may aid retrieval while offering little opportunity for the person to develop understanding; useful interaction and maintenance burden both deserve measurement. [Kirsh, 2010](https://link.springer.com/article/10.1007/s00146-010-0272-8)

Tulving distinguishes remembering past experience as a particular neurocognitive capability. This suggests a useful question for design: should a general conclusion remain connected to the situation in which it was learned? It does **not** establish that software should copy a cognitive taxonomy or that a transcript is equivalent to human episodic memory. [Tulving, 2002](https://doi.org/10.1146/annurev.psych.53.100901.135114)

Kunz and Rittel organize deliberation around issues, positions, and arguments, observing that topic descriptors can miss what a debate is about. They also argue that problem formulation and solution development interact. Our inference: decisions and unresolved questions may organize useful knowledge better than subject labels in some workflows. Their setting was group planning; personal usefulness remains untested here. [Kunz and Rittel, 1970](https://escholarship.org/content/qt5cj786v8/qt5cj786v8.pdf)

## Competing representations to compare

This table is a design comparison, not an empirical ranking. These can be views over related material; they need not become separate databases or mandatory object classes.

| View | Useful for | Main loss or cost | Diagnostic question |
|---|---|---|---|
| Narrative or topic note | Explaining a concept, preserving nuance, developing an argument | Claims and revisions can be buried; fluent synthesis can conceal disagreement | Can the person explain the idea and locate its qualifications? |
| Claims and evidence | Checking support, comparing assertions, revising a specific conclusion | Decomposition can remove context; links and qualifiers require maintenance | Can each consequential assertion be traced and challenged? |
| Episode or context record | Resuming work, recalling what happened, reconstructing a decision's circumstances | Chronology alone does not produce synthesis; indiscriminate capture adds noise | Can someone recover why information mattered then? |
| Task, question, or decision view | Choosing an action, comparing options, revisiting assumptions | Knowledge can become trapped in completed projects; goals can be mistaken for facts | Does prior learning improve the next similar decision? |

Start with the smallest combination that helps a real task. A prose document with selective references may suffice; a graph, exhaustive claim extraction, and a fixed hierarchy have not earned their complexity.

## Distinctions worth testing

W3C PROV distinguishes attribution, derivation, and revision. These describe provenance, not truth. Borrowing these distinctions need not entail adopting the standard's implementation. [PROV-DM, 2013](https://www.w3.org/TR/prov-dm/)

Proposed information to preserve when relevant:

- **Source assertion:** what a source says, with a locator and enough surrounding context to check the interpretation.
- **User position:** what the person explicitly endorses, rejects, suspends judgment on, or considers only within a particular scope. Saving or discussing an assertion does not establish endorsement.
- **AI interpretation:** an extraction, inference, suggested connection, or synthesis, with its input references and review status. Repetition by an assistant must not promote it to a user belief.
- **Time and scope:** when something happened or applied, when it was recorded, and which situation or population it concerns. Unknown dates should remain unknown.
- **Uncertainty:** distinguish missing evidence, source disagreement, ambiguous wording, tentative interpretation, and a user's expressed confidence. An unexplained numeric score conceals these differences; unknown is a valid state.
- **Reasoning and intent:** keep stated premises, alternatives, evidence, decision rationale, goals, constraints, and conditions for reconsideration. Goals are desired outcomes; decisions record choices under circumstances and may create commitments. Preserve useful explanations, not purported access to an AI's private chain of thought.

These are semantic distinctions, not required fields on every jotting. For example, a saved article's “method X improves learning,” the user's “perhaps useful for vocabulary,” and an AI's “X should replace your workflow” are three different records of meaning. Collapsing them would manufacture a belief the user never expressed.

For a goal such as learning distributed systems to mentor a team, preserve the purpose separately from the study method. A paused study schedule does not establish abandonment of that purpose. A commitment, an aspiration, and a tentative plan should remain distinguishable; the person should be able to correct an AI's interpretation of each.

## Coherence without forced agreement

Define coherence provisionally as being able to navigate relationships, qualifications, disagreement, and change. A single polished worldview is a poor target if it erases legitimate alternatives.

AGM belief revision distinguishes adding information, withdrawing a proposition, and revising beliefs in response to conflicting information. Its formal treatment works with logical consequence and consistency; those assumptions should not silently become requirements for a person's mixed, incomplete notes. [Alchourrón, Gärdenfors, and Makinson, 1985](https://fitelson.org/piksi/piksi_22/agm.pdf)

Proposed behavior: flag a *possible* contradiction and compare speaker, time, scope, definitions, and evidence before resolving it. “I preferred A last year” and “I now prefer B” describe change. Conflicting estimates may remain unresolved. Revised explanations should link to what changed and why; reorganization should not rewrite what the person previously knew or decided. A historical record need not be presented as current guidance.

## Human and AI use

Hypothesis: both need traceability, explicit limits, and recoverable context, but their useful working views may differ. A person may benefit from an editable explanation, examples, a timeline, and visible open questions. An AI may need a compact task-specific selection carrying identity, scope, dates, attribution, and references back to fuller material. Neither requires an exhaustive copy of the entire collection.

Any generated view should disclose its selection and uncertainty. A concise answer can omit detail without implying that contrary evidence does not exist. Corrections to source material or user positions should be able to invalidate dependent summaries; the detailed update mechanism remains open.

The next representation experiment should replay the same small learning-and-decision history in the four views. Test explanation, resumption, contradiction handling, source checking, and revision effort separately. Include changed study methods, old decision reasons, a paused goal versus changed priorities, disputed evidence, and an AI inference the user never adopted. A successful design should reveal these distinctions with tolerable work.

## Sources and reading record

All accessed 2026-09-24. Source scope below describes what was actually read, not a claim to have reviewed each work completely.

1. **Douglas C. Engelbart (1962), _Augmenting Human Intellect: A Conceptual Framework_.** [Institute's full report](https://www.dougengelbart.org/content/view/138). Read introduction and sections II.A–II.B. Supports studying human practices and tools together. Limitation: conceptual proposal and illustrative scenarios, not a comparison of personal memory systems.
2. **David Kirsh (2010), _Thinking with external representations_.** [Publisher full text](https://link.springer.com/article/10.1007/s00146-010-0272-8). Read abstract, introduction, sections 2–3, and conclusion. Supports interactive external representations and their coordination costs. Limitation: theoretical argument with examples, not a longitudinal evaluation of this system or proof of a preferred note format.
3. **Endel Tulving (2002), _Episodic Memory: From Mind to Brain_.** [Publisher page](https://doi.org/10.1146/annurev.psych.53.100901.135114). Read abstract only. Supports distinguishing remembered experience conceptually; no empirical result beyond the abstract is relied on. Limitation: biological memory theory does not prescribe software organization.
4. **Werner Kunz and Horst W. J. Rittel (1970), _Issues as Elements of Information Systems_, Working Paper 131.** [Institutional scan](https://escholarship.org/content/qt5cj786v8/qt5cj786v8.pdf); read abstract, “Argumentative Processes,” and “The Logic of Issues” through Studylib's OCR mirror, document 14317137. Supports issues, positions, arguments, and context-sensitive organization. Limitation: the scan lacked extractable text here; the OCR can contain errors, and reported experimental deployments provide no controlled effectiveness comparison. The mirror link is omitted because the browser returned a URL ending in a literal ellipsis, with no verified canonical alternative.
5. **Luc Moreau and Paolo Missier, editors (2013), _PROV-DM: The PROV Data Model_.** [W3C Recommendation](https://www.w3.org/TR/prov-dm/). Read overview, section 2.2.2, and definitions in sections 5.2–5.3. Supports distinguishing provenance, derivation, and attribution. Limitation: a provenance standard supplies neither belief semantics nor a truth-checking method.
6. **Carlos E. Alchourrón, Peter Gärdenfors, and David Makinson (1985), _On the Logic of Theory Change: Partial Meet Contraction and Revision Functions_.** [Paper scan](https://fitelson.org/piksi/piksi_22/agm.pdf). Read abstract, background, and opening definitions/postulates, printed pp. 510–513. Supports distinctions among expansion, contraction, and revision. Limitation: formal idealization, not an empirical model of a person's changing understanding; proofs were not reviewed.
