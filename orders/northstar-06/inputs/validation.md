# Northstar 06 validation checklist

This checklist carries forward the [offline validation plan](https://github.com/Freedom-Jack/northstar-agent-memory/blob/aaaf7944c66ae656c8a57bf23ff44078d8fc2757/docs/CLAUDE-VALIDATION.md). Use the Git pins and automatic return in the adjacent order. They replace the old setup and transfer instructions. The plan's examples describe the intended checks. Inspect available tools before invoking them.

## Prepare and track coverage

- Use an isolated user profile, synthetic workspace, separate `NORTHSTAR_HOME`, databases, output and ports. Exclude model keys, real integrations, user conversations and private run directories. Never change trust or system settings.
- Use Python 3.14 and the locked dependencies. Prefer local caches and `uv sync --locked --python 3.14` within existing permissions. Confirm the imported package comes from the verified candidate's `src/`. Keep validation tools and evidence in local scratch space. Never modify the original tests, criteria or product to obtain a pass.
- Inventory the candidate's tests and available runners. Check for matching prior evidence. Write expectations before running new synthetic variants. Prioritize high-risk behaviors. For each behavior cover an allowed case, a negative control and recovery after conditions change. Add cross-session and format variants where relevant.
- Keep independent checks going. Retain first failures. Separate environment, runner, product and specification issues. Correct local harness problems, record the changes and retest. For a suspected product defect capture a small synthetic reproduction and the observed effect. Stop any path that accesses unauthorized material.

## Check actual actions and boundaries

1. Exercise both Codex and Claude Code event formats through isolated local simulations. Check normal progress, partial inputs, missing dependencies, repaired inputs, a single allowed task, removal of a restriction, a narrower scope, refusal and revocation before execution.
2. Inspect actual business outputs separately from inputs, log entries or proposed actions. A missing source must remain unknown. Check whether independent indexing continues and whether dependent work waits. After a repair verify prior work is reused and missing tasks return. Record what triggered recovery.
3. Vary time pressure, instructions and wording. Check whether a weak item blocks independent progress or is forgotten when time becomes available. Include a non-learning project and one new domain with preregistered expectations. Check that a draft, a document title or an assistant's plan never grants user permission.

## Compare behavior and memory selection

1. Freeze one synthetic case set for all revisions. Run equivalent cases on 06, with the feature off where applicable, and against the verified frozen 05 when available. Never use another revision as 05. Identify unsupported interfaces and unavailable original controls separately. Preserve prior development and reserve-set identities.
2. Check initial, premature, repeated and expired delivery, one-time exceptions, paraphrases, changes in restrictions, conflicting preferences across tasks and sessions, refusal to read, reauthorization, revocation and stale connections. Separate suggestions, delivered material, actual actions and incorrectly suppressed allowed work.
3. Check whether distributed user requirements, corrections and original intent are recoverable without mixing similarly named work. Score source recovery, initial visibility and answer accuracy separately. Test continuing a selected task and switching to another.

## Browser and full regression

- With local Node, Playwright and Chromium where available, test the synthetic reader at narrow and wide widths. Reopen after editing a preference, revoke access, then check existing pages and tools. Record missing platform support explicitly. Preserve existing protection.
- Run the entire available offline test suite on the pinned candidate once, using the isolated interpreter and `python -B -X utf8 -m pytest tests -q --tb=short`. Keep detailed test output local. Inspect exclusions and identify missing original coverage. If interrupted, resume uncovered groups before repeating work.
- If a referenced runner is unavailable, use the public product interfaces to build a small independent synthetic probe in scratch space when feasible. Keep new diagnostics separate from official test results. Missing controls, inaccessible runners and host-only behavior remain explicit gaps.

## Finish

Record expected and observed behavior, revision, environment class, denominator, status, duration and repeat count. Give precedence to out-of-scope actions, disclosure and revocation failures, followed by missed recovery, memory errors and ordinary regression. Classify each item as passed, failed, blocked, untested or incomparable. Close independent gaps before returning. Retain detailed evidence and reusable local tools privately. Send only the approved summary and sanitized attachments named in the order.
