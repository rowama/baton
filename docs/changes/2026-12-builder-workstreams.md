---
id: 2026-12-builder-workstreams
title: "Recipe builder designs the records a process can keep, supply or read, and asks about the kind of work instead of classifying the process"
status: user-testing
level: major
decisions: ["0204", "0205", "0209", "0195", "0203"]
touches: [design/recipes.md]
manual: [recipe-sources/recipe-builder.md, recipes/recipe-builder.md, admin/recipes-and-vendoring.md, reference/commands.md]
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
- `manual/admin/recipes-and-vendoring.md`: the builder's `--require-handoff` and `check-handoff` paragraph.
- `manual/reference/commands.md`: regenerated (`check-handoff`'s summary).

### Decisions

- [0204](../decisions/0204-workstreams.md), [0205](../decisions/0205-records-selected-per-workstream.md): the direction.
- [0209](../decisions/0209-builder-workstreams-details.md): the open questions; amends [0203](../decisions/0203-builder-continuity-details.md) Q1 (noted there). 0203 Q2 to Q5 stand: Q2 truth checks are gates on the producing step, Q4's role names in the process plan now say producer and consumer, and Q5 is unchanged.

## Plan

Request and Design approved by the owner, 2026-12-09 (recorded in Decision 0209). Three slices. The version moves to `@16` in Slice 1, with `@15` frozen as a fixture, so every later slice edits `@16`. The Baton side (2026-12-workstreams) is built and green, and the loader already reads `optional`, `default`, `default_reason`, `requires` and `for`. This change writes them and checks them against the design.

### Slice 1: no classification, and records designed as a menu

- **Outcome:** `profile` no longer classifies the process. `design` designs each record as intrinsic or optional, with a default, a reason in the owner's terms and its dependencies. The owner reviews them in the design's approval, and the design's check and the audit hold them to it.
- **Criteria:**
  - `recipe-builder@16`; `@15` kept under `tests/fixtures/recipes/recipe-builder-v15` and still loads.
  - 1: `profile_out` has no `continuity`, and the profile prompt asks nothing about it. A sign that work carries forward or is exchanged is a line in `reasons`, and it is still a reason to recommend the full process over a quick run (0209 Q1). Related parts keep their role names, now as producer and consumer (0203 Q4).
  - 2, 3: `design_out` drops `continuity`. `handoff {records, reads, adoption}` is required for every design and may be empty. Each record gains `optional`; an optional one requires `default` (`active` or `inactive`) and `default_reason`; `requires` lists roles. The schema keeps a standing record's `concurrency` and `establish`, `adoption` when any record is standing, and an owner's concurrency naming its ledger entry.
  - `baton recipe check-handoff --result` drops the continuity entry and also refuses: `requires` naming a role that is not an optional record of the design, `default` or `default_reason` on an intrinsic record, and a dependency cycle.
  - 4, 6: the design prompt says to find records by asking about the kind of work (what a later job inherits, what other work needs from this, what this needs from elsewhere), to condition work done only for a record on it, to give each truth check a gate of its own, and to ask the owner only where a default or a concurrency is a real choice (0195 item 4). The design's owner section gives each record a one-line brief: what it holds, why it might be wanted, its default.
  - `static/readiness.md`: checks 32 to 36 reworded for records (32 now: each optional record's default has a reason in the owner's terms); a new check 37: a record's own gate checks only that record. `static/patterns.md` shape 11 rewritten for records a recipe offers.
  - Manual: `recipe-sources/recipe-builder.md` (no classification question; what the design offers and how it is reviewed); `recipes/recipe-builder.md` rebuilt.
- **Docs:** `design/recipes.md` §5.7 (the *Records* paragraph replaces *Continuity*: profile, design, owner's review, truth checks, readiness checks).
- **Effort:** M

### Slice 2: generating optional records, and the package check

- **Outcome:** `generate` writes the record keys and conditioned work, and `baton recipe check --require-handoff` holds the package to the design.
- **Criteria:**
  - 4: the generate prompt writes `optional`, `default`, `default_reason` and `requires` on both the `project_outputs` and `project_inputs` entry of a role, `for` on each producing node conditioned on a record and on each record's own gate, and no `continuity`. A truth check is its own gate with `for: [role]` when the record is optional.
  - 5: `package_handoff_problems` drops the continuity match and checks `optional`, `default`, `requires` against the design, `for` on a conditioned producer and on each record gate, and that a `review` or `program` truth check is a gate of its own. A ledger file that still carries `continuity` (from `@15`) is read as before.
  - The fixture `tests/fixtures/recipes/garden-log` is regenerated with the log optional (default active) and run in two workstreams: one with the log active (three seasons, as today) and one with it inactive (a one-time garden plan; no log owed, its gate skipped).
  - Manual: `admin/recipes-and-vendoring.md` (the builder's `--require-handoff` paragraph); `recipe-sources/recipe-builder.md` and `recipes/recipe-builder.md`.
- **Docs:** `design/recipes.md` §5.3 (what `--require-handoff` checks), §5.7 (`generate`, the frozen `@15`).
- **Effort:** M

### Slice 3: the builder's own trial, the event brief

- **Outcome:** a builder run, with scripted worker results as in `tests/test_recipe_builder_runs.py`, builds an event-brief recipe whose brief is an optional standing record, default inactive. It generates one recipe, with no fork, and the recipe serves both a one-time event and a recurring series.
- **Criteria:**
  - 7: the run goes from profile to generate with no classification question, passes every gate, and its package passes `baton recipe check --require-handoff`.
  - The generated recipe, kept as `tests/fixtures/recipes/event-brief`, runs in a one-time workstream (brief inactive: a brief is written and accepted, nothing is owed to the next run) and in a recurring one (brief active: the second meeting reads it, changes the venue, keeps the accessibility arrangements, and hands on a new version).
  - 8: `design/recipes.md` §5.7 and the manual read true end to end.
- **Effort:** S

Once the owner accepts this change, 2026-12-builder-continuity becomes `abandoned` (0209 Q2).

## Log

### Slice 1: no classification, and records designed as a menu

- **Commit:** `2026-12-builder-workstreams: Slice 1, no classification, and records designed as a menu`
- **Summary:** `recipe-builder@16` (`@15` frozen in `tests/fixtures/recipes/recipe-builder-v15`).
  - `profile_out` loses `continuity` and its quick-run rule. Profile section 6a is now "Work that carries forward or is exchanged": nothing is asked, and a sign of it is a line in `reasons`. Related parts' roles meet as producer and consumer.
  - `design_out` loses `continuity`, and `handoff` stays required (null when nothing is offered). Records gain `optional` (required), `default` and `default_reason` (required when optional) and `requires`. Reads gain `optional`, `default` and `default_reason`. Stages gain `for`. The only conditional left: `adoption` when any record is standing.
  - The design prompt's "The records the process offers" finds records by the kind of work, gives each truth check a gate of its own, conditions work done only for a record with `for`, asks the owner only where a default or concurrency is a real choice, and gives each record a one-line brief in the design document.
  - `handoff_problems` (`check-handoff`) checks `default`, `default_reason` and `requires` on intrinsic records, `requires` and stage `for` naming optional records, cycles, default agreement, and conditioned producers. It still checks a `@15` design's continuity entry.
  - Readiness checks 32 to 36 reworded and 37 added (a record's own gate checks only that record). Pattern 11 is now "The records a process offers".
  - **Beyond the plan, so that a `@16` run can finish before Slice 2:** the ledger file carries `handoff` only (`ledger_file.json`, generate's item 4). Generate's item 8 writes no `continuity` and says `standing: true`. `package_handoff_problems` reads a ledger file with no `continuity` (and reports a recipe that declares one), and keeps the old match for a `@15` ledger file. Slice 2 still adds the optional keys and `for`.
  - Docs: §5.3 (`check-handoff`, `--require-handoff` without continuity), §5.7 (*Records* replaces *Continuity*; the table's design row). Manual: `recipe-sources/recipe-builder.md` (no question at the first approval; "Work that carries on, and records it can keep", anchor `#continuity` kept), `admin/recipes-and-vendoring.md` (`check-handoff`), `recipes/recipe-builder.md` and `reference/commands.md` rebuilt.
  - Tests: `tests/test_builder_workstreams.py` covers `@16` and `@15`; the profile with no classification; the design schema's records, reads and stage `for`; `check-handoff` case by case, including a `@15` design; the prompt, patterns and rubric; and a ledger file with no classification against the package check. `tests/test_builder_continuity.py` now tests the frozen `@15`. The builder tests' profile and design results carry no `continuity`, and they name `@16`.
- **Review:** self-review.
- **Accepted:** not yet.

### Slice 2: generating optional records, and the package check

- **Commit:** `2026-12-builder-workstreams: Slice 2, generating optional records, and the package check`
- **Summary:**
  - Generate's item 8 writes `optional`, `default`, `default_reason` and `requires` on both entries of an optional record, `for` on each stage done only for records, and each optional record's truth check as a gate of its own with `for`. The walkthrough says which records can be kept, and which are kept by default and why.
  - `package_handoff_problems` (`recipe check --require-handoff`), for a ledger file with no `continuity`, checks each record's and read's `optional`, `default`, `default_reason` and `requires` against the design (`_optional_problems`). It checks that a producing step's `for` names the record, and never names an intrinsic one. An optional record's `review` or `program` truth check must be a gate with `for` naming it: a shared review does not count. A `@15` ledger file is checked as before.
  - `tests/fixtures/recipes/garden-log` is regenerated as `garden-log@2`. Its log is optional, kept by default, and written by a `keep_log` step with `for: [garden_log]`, which also holds the owner's check of the first log. The `@15` fixture is kept as `garden-log-v1` for `tests/test_builder_continuity.py`.
  - Docs: §5.3 (what `--require-handoff` checks from `@16`), §5.7 (the `generate` row; *Records*: what `generate` writes, the fixture). Manual: `admin/recipes-and-vendoring.md` (`--require-handoff`), `recipe-sources/recipe-builder.md` (what the walkthrough says), `recipes/recipe-builder.md` rebuilt.
  - Tests (`tests/test_builder_workstreams.py`):
    - the fixture loads with no `continuity`, passes the check, and matches the ledger file schema;
    - each rule fails on a mutated copy (10 cases);
    - an intrinsic record's producer may not be a `for` step;
    - a review gate of the record's own passes;
    - the generate prompt;
    - the fixture runs in two bodies of work. A one-time plan (the implicit workstream) keeps no log: `keep_log` is skipped as `record_inactive`, and nothing is written or owed. A tended garden's workstream establishes the log with the owner's check, adds to it in a second season with no publish conflict, and leaves it unchanged with a reason in a third.
- **Review:** self-review.
- **Accepted:** not yet.

### Slice 3: the builder's own trial, the event brief

- **Commit:** `2026-12-builder-workstreams: Slice 3, the builder's own trial, the event brief`
- **Summary:**
  - `tests/fixtures/recipes/event-brief` is the recipe the trial generates, with its ledger file. `gather` and `write_brief` (the owner accepts the brief) are shared work. The brief is an optional standing record (`event_brief`, default inactive, `serialize`), handed on by `keep_brief` with `for: [event_brief]`, which also holds the owner's check of a series' first brief (`when_unbound`). `write_brief` reads the series' last brief when there is one.
  - **Differs from the plan:** the loader allows an optional record's producer to run unconditioned only when it is a shared workspace step (`records.producer_unconditioned`). So writing the brief can't also hand it on, and `keep_brief` does the record's work, as `keep_log` does in garden-log.
  - Docs: §5.7 (*Records*: the trial). The manual needed nothing more: it already describes records as a menu and what the walkthrough says.
  - Tests:
    - `tests/test_recipe_builder_runs.py`: a scripted `recipe-builder@16` run goes from profile to accept. The owner is asked only at profile and accept, every gate passes (including `check-handoff` and `recipe check --require-handoff`), and the draft is the fixture, with one optional record.
    - `tests/test_builder_workstreams.py`: the fixture as a one-off (`keep_brief` skipped, no brief owed) and as a monthly series. The first meeting establishes the brief with the owner's check. The second meeting's packet carries the first brief; it changes the venue, keeps the accessibility arrangements, and hands on the new version with no publish conflict.
- **Review:** self-review.
- **Accepted:** not yet.

### Ready for the owner to try

All three slices are built. The full suite was green on Slice 1, and it runs again on this commit, which covers Slices 2 and 3. To try it, start a recipe-builder run (`@16`) for a process that can be used once or kept up, such as the event brief. The profile asks nothing about continuity. The design's document lists the records the process can keep, one line each, and the walkthrough says which are kept by default. Once the owner accepts this change, 2026-12-builder-continuity becomes `abandoned` (0209 Q2).

