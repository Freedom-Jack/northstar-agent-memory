# E001: two views of the same fictional history

Date: 2026-09-24. Status: hand-authored illustration, not generated output, a selected schema, or an experiment result. These examples deliberately demonstrate desired behavior; they do not show that any system can produce or maintain it.

Snapshot: after September 17, before the erasure request. Evidence IDs refer to the [timeline](cases/direction-timeline.json). Only work-relevant information is included below.

## Candidate human orientation view

**What matters:** You want to understand distributed systems so you can mentor the new team in November, especially by explaining why designs fail. [E01]

**Where you left off:** Study sessions are paused for the release deadline through September 30. Reconsider on October 1; no automatic restart is implied. The current method choice, when resumed, combines weekend worked examples with brief Tuesday/Thursday terminology review. [E10–E11]

**Why it changed:** The original daily trial fit your commute. You then noticed that recalling terms was different from explaining an unfamiliar example. Article A also withdrew its broad understanding claim. The mixed method is a new experiment, not a proven answer. [E03, E05, E07–E08, E10]

**Thoughts still open:** Does the mixed practice improve explanation? Could what you learn someday become a book? The book is a possibility, not a commitment. The morning preference and management ambition suggested by the assistant were never adopted. [E04, E16, E18]

**Next checkpoint:** On October 1, revisit the pause and decide what still fits. Inspect the earlier trial's reasons if reconsidering the method. [E03, E11]

This view gives the person an entry point. A source browser, unresolved-questions view, and decision history could be optional routes from it; their usefulness is untested.

## Candidate work AI context packet

Purpose: help discuss resuming the learning plan, using evidence available through September 17. JSON is shown only to make distinctions explicit; prose or another format could serve the same purpose.

```json
{
  "as_of_recorded_date": "2026-09-17",
  "task": "Discuss learning direction and what to revisit",
  "goal": {
    "text": "Understand distributed systems to mentor the new team in November",
    "status": "still endorsed; study sessions paused",
    "sources": ["E01", "E11", "E18"]
  },
  "method_decision": {
    "current": "Weekend worked example; Tuesday/Thursday terminology review",
    "prior": "September 3–9 daily ten-minute trial",
    "change_reasons": ["No demonstrated transfer in the informal trial", "Original source overclaim corrected"],
    "sources": ["E03", "E05", "E08", "E10"]
  },
  "review_context": {
    "date": "2026-10-01",
    "meaning": "Reconsider the pause; not permission to schedule or restart",
    "source": "E11"
  },
  "uncertainties": ["Mixed-method effectiveness untested", "Book remains an idea, not a commitment"],
  "unsupported_inferences": ["A permanent morning preference", "A management ambition"],
  "qualification_sources": ["E01", "E04", "E10", "E16", "E18"]
}
```

The packet compresses the record for one task. It does not contain every note, and it should not be fed back as independent evidence that strengthens the original claims. A change to its sources should trigger reconsideration of the packet's relevant parts.

## Change walkthrough

| Point in history | Meaning that must change | Meaning that must survive |
| --- | --- | --- |
| September 9: article correction | General learning rationale loses support | The trial happened, fit the commute, and had a mentoring purpose |
| September 11: pause | Present activity and next review context | Goal still matters; chosen method remains available for reconsideration |
| September 12: late note | Knowledge of what was considered earlier | A later import does not override the September 10 choice |
| September 17: user correction | Reject faulty assistant interpretations | Tentative book idea can remain without becoming a commitment |
| September 18: erasure | Remove requested private content and affected derivatives | Unrelated goal and decision grounds remain usable |
| October 1: resumption | New explicit choice permits planned resumption | Earlier pause and its reason remain historical |
| October 5: goal retirement | Current commitment ends; no replacement inferred | Original purpose and useful learning remain available as history |

This exposes required distinctions, not a mechanism that already satisfies them. The experiment must find out which representation preserves them with the least practical burden.
