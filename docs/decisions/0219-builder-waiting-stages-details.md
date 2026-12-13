---
id: "0219"
title: "Builder waiting stages: a wait is a program stage with a wait block and one of three signals, a report is a file whose place each job supplies, an outside source needs an engineered check, and the owner decides after the wait"
status: accepted
date: 2026-12-13
source: 'Owner, 2026-12-13, answering change 2026-12-builder-waiting-stages'' questions 2-10 and two corrections to its Request: "Accept all as suggested."'
sections: ["§5.7"]
---

# 0219. Builder waiting stages: a wait is a program stage with a wait block and one of three signals, a report is a file whose place each job supplies, an outside source needs an engineered check, and the owner decides after the wait

## Context

Change [2026-12-builder-waiting-stages](../changes/2026-12-builder-waiting-stages.md) has recipe-builder design the waiting steps the runtime already runs (Decision [0165](0165-waiting-steps-details.md)). The change doc raised seven questions. The first, where time management belongs, is Decision [0218](0218-time-management-outside-baton.md). Checking the proposal against the runtime raised three more, and two corrections to the Request: `skip` never goes on by itself, and a wait for an *approval* would read a refusal as silence. Each was put to the owner with a suggested answer.

## Decision

1. **A waiting stage is `done_by: program` with a `wait` block**, as the runtime's waiting step is a program step with `wait`. No new kind of doer.
2. **A report is an agreed file in the project,** which a simple check reads. `submit` also works, as on any waiting step. The builder writes the check; Baton ships no new program.
3. **A check that reads an outside source is engineered,** so it appears only at `software: engineered` (Decision [0162](0162-builder-step-design-details.md), item 4: a simple program reaches no network). At `software: simple` such a wait becomes a report, and the design says so.
4. **Branching goes through the owner.** Where the process must go different ways after a wait, an owner decision follows it. `only_if` still takes only an owner-answered source (Decision [0201](0201-only-if.md), item 2).
5. **The trial is a home project** that waits on an HOA's answer (a report), then on the agreed start date, then asks the owner before materials are ordered.
6. **It is `recipe-builder@20`,** built without waiting for the owner to accept `@19`.
7. **Each job supplies the place of its own report file,** as a run input. A path fixed in the process would let an earlier job's report end a later job's wait at once; the readiness audit refuses one.
8. **False alarms from other work writing files during a check are a separate change** ([2026-12-wait-check-other-writers](../changes/2026-12-wait-check-other-writers.md)), since this one changes nothing in the runtime.
9. **A shared-tool opportunity is recorded as process feedback of kind `waste`:** each recipe builds the same check again. A kind of its own would change the runtime.
10. **At the deadline the owner is always asked.** `on_expire: skip` only adds "go on without it" to their choices; nothing goes on by itself (Decision 0165, item 9).
11. **A wait is for the answer, not for the answer hoped for.** A refusal ends the wait as an approval does, and the check hands on which it was.
