---
id: "0203"
title: "Builder continuity details: continuity is an open question beside the ratings, truth checks are gates on the producing step, feeder roles are named in the process plan, and recipe-builder declares no continuity of its own"
status: accepted
date: 2026-12-07
source: 'Owner, 2026-12-07, answering change 2026-12-builder-continuity''s open questions Q1-Q5: "All as suggested.  Request and design approved." On Q1''s amendment, the same day, choosing option A of three (A: a `steps.<id>.answers` reference; B: profile blocks for the answer; C: design asks it): "A"'
sections: ["§5.2", "§5.7"]
---

# 0203. Builder continuity details: continuity is an open question beside the ratings, truth checks are gates on the producing step, feeder roles are named in the process plan, and recipe-builder declares no continuity of its own

## Context

Decision [0195](0195-continuity-and-handoff.md) gives recipe-builder the job of finding whether a process is terminal, a feeder or continuing, and of designing what each run hands to the next and how its truth is checked. Change [2026-12-builder-continuity](../changes/2026-12-builder-continuity.md) designs that and raised five questions. Its first draft would have put continuity into the ratings approval after `profile`. That approval is built by Baton's runtime (§5.5), so a recipe cannot add to it. Change 2026-11-layered-questions has since given every worker question a `brief` and per-option `means` (Decision [0198](0198-layered-questions.md)).

## Decision

- **Q1. How continuity is asked.** *Superseded by [0209](0209-builder-workstreams-details.md) once change 2026-12-builder-workstreams lands: records are designed and approved in `design`, and no classification is asked at profile.* `profile` always records continuity as an `inferred` `decision` ledger entry and asks it as an open question on its completed result (Decision [0184](0184-answers-outside-a-blocked-step.md)). The question has a `brief` with the builder's recommendation, and each option has `means` with an example in the owner's terms. The Director offers it beside the ratings approval. `design`'s guess check refuses the entry while it is still `inferred`. A quick guided run (`approach: quick`) is not asked. A sign that the work carries on from job to job is a reason to recommend the full process.
- **Q2. Where truth checks run.** As gates on the step that produces the record: a review gate for `review`, a script gate running a program for `program`. A `program` check is a program like any other and is held to the run's `software` rating. At `software: none` the design uses `review` and raises the usual `rating_signal`.
- **Q3. The software recipe in progress (`r_20261205_c5e1`, on `recipe-builder@12`).** It carries on, if it has not finished already. It is brought onto the handoff contract afterwards, by a follow-up builder run or a reviewed edit logged in change `2026-11-software-recipe`.
- **Q4. Feeders and related parts.** When the owner chooses separate processes, a part whose output another part uses is a feeder. Each hand-over in the `process_plan` gets a role name, and a later build of either part uses that name, so feeder and consumer meet by name (0195, item 6).
- **Q5. Recipe-builder's own continuity.** `recipe-builder@15` declares nothing new about itself. Its plans and guides keep their per-run paths.

- **Q1, amended: answers reach later steps.** Building Q1 showed that an answer to an open question reaches only the step that asked it, so `design` would still see the continuity entry as a guess and ask again. A new reference, `steps.<id>.answers`, gives a later step the owner's confirmed answers to the questions of an earlier step or group (blocked, open, or answering what no question asked), as `steps.<id>.approvals` gives the owner's approval decisions (Decision [0200](0200-example-guidance.md)). `design` and `audit` read `steps.profile.answers`, and `design` records the continuity entry `confirmed` with the owner's words. Rejected: `profile` blocking for the answer (a second full attempt, and two prompts in a row), and `design` asking it (later than approved, and a stop just for it).

The owner also approved the change's Request and Design as written.
