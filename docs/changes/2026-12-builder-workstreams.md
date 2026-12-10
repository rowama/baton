---
id: 2026-12-builder-workstreams
title: "Recipe builder designs the records a process can keep, supply or read, and asks about the kind of work instead of classifying the process"
status: accepted
level: major
decisions: ["0204", "0205", "0209", "0195", "0203"]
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

Decided 2026-12-09, all as suggested: Decision [0209](../decisions/0209-builder-workstreams-details.md). The criteria and the Design include the answers. The questions are kept as asked, for their rationale.

1. **Where the records are discovered.** *Suggested:* `profile` notes signs that work may carry forward or be exchanged (as a reason, not a question). `design` designs the records and their defaults. The owner reviews them in `design`'s approval with a short brief per record. *Rationale:* records are design content. A classification at profile time is what failed. Approving them with the design keeps the owner's questions to one place.
2. **The fate of builder-continuity.** *Suggested:* it stays on hold until this change is accepted, then becomes `abandoned` with the note "superseded by 2026-12-builder-workstreams, which keeps its design and generation of records". Its profile question and fixed declaration are removed here. *Rationale:* it was never accepted, and its profile question is exactly what is being replaced. The parts that survive are carried, logged, into this change.
3. **The software recipe in progress (2026-11-software-recipe).** *Suggested:* once this change and 2026-12-workstreams are done, the software recipe is brought onto optional records by a follow-up builder run or a reviewed edit logged there. That recipe's architecture and decisions records become optional with a default of active for maintained work. *Rationale:* follows 0203 Q3. One software recipe for disposable and maintained work is the owner's direction of 2026-11-13 ([project-level process linkage](../catchall/project-process-linkage.md)).

## Design

### Overview

`recipe-builder@16`. The profile's classification goes. The design's `handoff` keeps every record attribute builder-continuity designed (meaning, standing, producer, update, truth, concurrency, establish, skippable reason), and adds three things:
- whether each record is intrinsic or optional;
- for an optional one, its default and the reason in the owner's terms;
- its dependencies on other records.

`generate` writes them as the format's keys from [2026-12-workstreams](2026-12-workstreams.md): `optional`, `default`, `default_reason`, `requires`, and `for` on the producing and checking nodes. Every truth check is its own gate conditioned on its record. Runs already on `@15` keep it. `@15` is frozen as a fixture, as `@14` is.

### Doc edits

- `design/recipes.md` §5.7: the *Continuity* paragraph is replaced by *Records (recipe-builder@16; Decisions 0205, 0209)*.
  - **`profile`.** It no longer returns `continuity` or asks a question. It may note signs that work carries forward or is exchanged among its `reasons`, and a sign that work carries on from job to job is still a reason to recommend the full process over a quick run.
  - **`design`.** It returns `handoff {records [...], reads [...], adoption}` with each record's new fields: `optional`, `default` and `default_reason` (required when optional), `requires`.
    - The schema requires `concurrency` and `establish` on a standing record and `adoption` when any record is standing.
    - It also requires the owner's ledger entry for a concurrency they chose (as today).
    - It drops the continuity-dependent rules.
  - **The owner's review.** The design's approval shows each record with a one-line brief: what it holds, why it might be wanted, and its default.
  - **Truth checks.** A record's truth check is a gate of its own on the producing step, conditioned on the record. It is never a criterion added to a shared review.
  - **`check-handoff` (§5.3).** It drops the continuity match and checks the new fields against the package: `optional`, `default`, `requires`, and `for` on each producing node and record gate.
  - **Readiness checks.** Checks 32 to 36 are reworded. A new check confirms that a record's own gate checks only that record.
  - **`generate`.** It writes the new keys and no `continuity`.
  - **Bundle roles.** These are added by change 2026-12-bundles.
  - **Fixture.** `tests/fixtures/recipes/garden-log` is regenerated with optional records and run in two workstreams: one with the log active (three seasons, as today) and one with it inactive (a one-time garden plan, no log owed).
- `design/recipes.md` §5.3: `--require-handoff` checks the new declaration.

### Manual edits

- `manual/recipe-sources/recipe-builder.md`: profile and design as above, and `@16`.
- `manual/recipes/recipe-builder.md`: rebuilt (`tools/build_manual.py`).
- `manual/admin/recipes-and-vendoring.md`: the builder's `--require-handoff` paragraph.

### Decisions

- [0204](../decisions/0204-workstreams.md), [0205](../decisions/0205-records-selected-per-workstream.md): the direction.
- [0209](../decisions/0209-builder-workstreams-details.md): the open questions; amends [0203](../decisions/0203-builder-continuity-details.md) Q1 (noted there). 0203 Q2 to Q5 stand: Q2 truth checks are gates on the producing step, Q4's role names in the process plan now say producer and consumer, and Q5 is unchanged.

## Plan

Request and Design approved by the owner, 2026-12-09 (recorded in Decision 0209). To be written.

## Log
