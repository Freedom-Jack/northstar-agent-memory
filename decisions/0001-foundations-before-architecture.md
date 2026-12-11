# 0001 — Establish the research scope before choosing architecture

Date: 2026-09-24

Status: accepted project process, grounded in the user's brief. This is not approval of a product design.

## Context

The user wants a working personal knowledge and memory system eventually, beginning with foundational research. Retrieval, evolving beliefs, human understanding, and AI context are distinct problems. Choosing a storage mechanism first would hide important questions about what is worth keeping and who controls its interpretation.

## Decision

Use this repository to maintain the problem framing, source-backed research, explicit hypotheses, competing designs, experiment materials, and later implementation. Begin with a synthetic example of evolving understanding. Compare simple approaches before selecting infrastructure.

Markdown is the format for the research workspace. JSON is used for portable experimental input and rubrics. Neither is a decision about the eventual system's representation or storage. Preserve the existing Python scaffold; its presence does not determine the product language.

## Alternatives considered

- Build a retrieval system immediately: would produce a demo but leave update semantics and human value underexamined.
- Design a complete ontology first: would risk imposing complexity before observing use.
- Conduct an exhaustive literature review before experiments: would postpone the practical feedback this project needs.

## Consequences

No database, graph model, retrieval method, provider integration, or automatic consolidation policy is selected. The first research synthesis is provisional. The next design decision must cite experiment results, simplicity and maintenance costs, and remaining risks.

## Revisit

Revisit after the first comparative experiment or if the user changes the scope. Success is a justified next build, not an expanding collection of research notes.
