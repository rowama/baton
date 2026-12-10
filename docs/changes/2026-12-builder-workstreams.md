---
id: 2026-12-builder-workstreams
title: "Recipe builder designs the records a process can keep, supply or read, and asks about the kind of work instead of classifying the process"
status: proposed
level: major
decisions: ["0204", "0205", "0195", "0203"]
touches: [design/recipes.md]
manual: []
---

# Recipe builder designs the records a process can keep, supply or read, and asks about the kind of work instead of classifying the process

## Request

### Problem

[2026-12-builder-continuity](2026-12-builder-continuity.md) (built, on hold) has `profile` ask the owner to classify the process as terminal, feeder or continuing, and `generate` write that into the recipe as a fixed declaration. Owner testing stopped at that question (2026-12-08): *feeder* is ambiguous for a consumer, and the three properties combine in more ways than the options allow. Under Decision [0205](../decisions/0205-records-selected-per-workstream.md) the choice moves to the workstream ([2026-12-workstreams](2026-12-workstreams.md)). The builder still designs every handoff, but as a menu of records the recipe offers, not obligations of every run.

Much of builder-continuity carries over unchanged: designing each record's meaning, producer, truth check (Decision [0203](../decisions/0203-builder-continuity-details.md) Q2) and concurrency; warning when a standing record's producer can be skipped; generating the contract and checking it (`--require-handoff`). What changes is the question, what the generated recipe declares, and the checks that follow.

### Acceptance criteria

1. **No classification question.** `profile` no longer asks the owner to choose terminal, feeder or continuing.
2. **The builder discovers records.** It asks about the kind of work, in the owner's terms: what could a later job need to inherit, what might other work need from this, and what does this work need from elsewhere. For each record it designs the meaning, producer or reader, standing or per run, how it is first established, what an update or `unchanged` means, its truth check and concurrency.
3. **Intrinsic or optional, with defaults.** Each record is marked intrinsic (always required) or optional, with a default and a reason in the owner's terms. Dependencies between records are declared (`requires:`).
4. **Conditioned work.** Work done only for a record is conditioned on it (`for:`). A record's truth check is a separate gate conditioned on the record, never folded into a shared review.
5. **The audit and package check enforce it.** Each optional record is self-contained (2026-12-workstreams criterion 6). The handoff check (`--require-handoff`) checks the new declaration against the design.
6. **Owner decisions only where they matter.** The owner is asked about a record only where the default or a concurrency strategy is a real choice (0195 item 4), with a brief.
7. **The builder's own trial.** A builder run for a process that can be used once or maintained (the event brief) generates one recipe that serves both, with no fork.
8. **Manual and design are current.**

### Open questions

Asked of the owner 2026-12-09, each with a suggested answer.

1. **Where the records are discovered.** *Suggested:* `profile` notes signs that work may carry forward or be exchanged (as a reason, not a question). `design` designs the records and their defaults. The owner reviews them in `design`'s approval with a short brief per record. *Rationale:* records are design content. A classification at profile time is what failed. Approving them with the design keeps the owner's questions to one place.
2. **The fate of builder-continuity.** *Suggested:* it stays on hold until this change is accepted, then becomes `abandoned` with the note "superseded by 2026-12-builder-workstreams, which keeps its design and generation of records". Its profile question and fixed declaration are removed here. *Rationale:* it was never accepted, and its profile question is exactly what is being replaced. The parts that survive are carried, logged, into this change.
3. **The software recipe in progress (2026-11-software-recipe).** *Suggested:* once this change and 2026-12-workstreams are done, the software recipe is brought onto optional records by a follow-up builder run or a reviewed edit logged there. That recipe's architecture and decisions records become optional with a default of active for maintained work. *Rationale:* follows 0203 Q3. One software recipe for disposable and maintained work is the owner's direction of 2026-11-13 ([project-level process linkage](../catchall/project-process-linkage.md)).

## Design

Design input, to be written into Doc edits once the owner has answered the open questions and approved the Request.

- **Prompts.** `profile` (the continuity section is removed), `design` (records, defaults, `requires:`, `for:`), `generate` (the new declaration), `audit` (self-contained records).
- **Carry-over.** Builder-continuity's record design, truth-check gates, skippable-producer warning, generation and handoff check are kept and reworded for producer and consumer.
- **Bundles.** A bundle record (a codebase, a manuscript) is added to the builder when [2026-12-bundles](2026-12-bundles.md) lands, as a small follow-up slice of that change.
- **Recipe-builder version.** A new `recipe-builder` version. Runs already on `@15` keep it.

### Doc edits

- To be written after the Request is approved. Expected: `design/recipes.md` §5.7 (recipe-builder's steps and the new version).

### Manual edits

- To be written after the Request is approved. Expected: `recipe-sources/recipe-builder.md`, `recipes/recipe-builder.md`.

### Decisions

- [0204](../decisions/0204-workstreams.md), [0205](../decisions/0205-records-selected-per-workstream.md): the direction, accepted.
- [0203](../decisions/0203-builder-continuity-details.md) Q1 (continuity asked at profile) is superseded. Its Q2 (truth checks as gates on the producing step) stands.
- The open questions above become one record when answered.

## Plan

To be written after the owner approves the Request and Design.

## Log
