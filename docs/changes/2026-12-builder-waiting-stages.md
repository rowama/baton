---
id: 2026-12-builder-waiting-stages
title: "Recipe builder designs stages that wait for something outside the process, and how the process learns it happened"
status: proposed
level: major
decisions: ["0063", "0154", "0162", "0165", "0201"]
touches: [design/recipes.md]
manual: [recipe-sources/recipe-builder.md, recipes/recipe-builder.md, user/waiting-for-something.md]
---

# Recipe builder designs stages that wait for something outside the process, and how the process learns it happened

## Request

### Problem

Baton can hold a step open for days with nothing running ([2026-11-waiting-steps](2026-11-waiting-steps.md), done; Decision [0165](../decisions/0165-waiting-steps-details.md)). A program step that declares `wait` runs a check; when the condition is not met, the step is stored as `waiting`, and `baton waits check` runs the check again whenever the Director, the owner or a scheduled task runs it. Something outside may also hand in the result with `submit`. Every wait has a deadline, and the owner decides what happens when it passes.

Recipe builder can't design such a step. The waiting-steps change put that out of its scope ("A later builder change, once this is done"), and it was never written. So a process the builder makes today turns every "wait for X" into a person's stage, which works only if someone notices X and tells the process.

Many real processes are mostly waiting. A move across town or overseas plans quickly, then runs for weeks or months with long gaps: the lease approved, the visa granted, the container cleared, moving day reached. A home project waits on an HOA's approval before materials are ordered. A purchase waits for a signed contract.

The owner's direction for this (2026-12-12, to be confirmed in open question 1): **time management stays outside Baton.** A process may produce a task list or a schedule as a deliverable (Decision [0063](../decisions/0063-backlog-and-notes-are-deliverables.md)), but it does not manage the tasks or give a task-management experience. A person, a to-do app or an agent manages them, and reports back to the process only as agreed and only where the process needs it. The process reacts to the state it is told about.

### Acceptance criteria

1. **The builder recognizes a wait.** In `design`, a stage whose work is waiting for something outside the process (another party's act, an event, a date) is designed as a waiting stage, not as a person's stage that relies on someone noticing.
2. **The signal is designed.** Each waiting stage says how the process learns that the wait is over, as one of:
   - `date`: a date is reached; a simple program compares it with the clock.
   - `source`: a check program reads an outside source the owner names (a status page, a service's data, a shared calendar). It reaches the network, so it is an engineered program within the program budget.
   - `report`: a person, a to-do app or an agent reports it, by writing an agreed file in the project, which a simple check program reads, or by handing in the result with `submit`.
   The design says where the information lives, in the owner's terms.
3. **Milestones, not tasks.** The process waits on the milestones it needs, not on each task of a list made during a run. A task list or schedule the process makes is a deliverable. Where a milestone depends on many tasks ("everything packed"), one waiting stage's check reads the state of the list where it is kept. A readiness check refuses one waiting stage per task.
4. **Dates come from the job.** A date a wait depends on is a run input or an earlier stage's output (the schedule), never written into the process (pattern 6).
5. **Every wait ends.** Each waiting stage gives how long it may wait, how often it is worth checking, and what happens at the deadline: the owner decides (`escalate`), or the process goes on without it (`skip`), only where it can, with a reason. A wait the owner expects to run longer than the project's limit (`waits.max`, 30 days by default) is said in the walkthrough, with how to raise the limit.
6. **What follows a wait is fixed in advance.** A wait's outcome can feed later stages' inputs, but it cannot switch stages on or off: `only_if` takes only an owner-answered source (Decision [0201](../decisions/0201-only-if.md), item 2). Where the process must go different ways depending on the outcome, the design puts an owner decision after the wait.
7. **The owner understands it.** The design document says, for each wait, in plain words: what the process waits for, how it will learn it happened, how long it waits and what happens if it doesn't. The walkthrough says that checks run whenever `baton waits check` runs, and that a scheduled check is optional (`baton waits schedule`).
8. **Generation and checks hold it.** `generate` writes each waiting stage as a program step with `wait {until, every, on_expire}` and its check program; for a `report` signal, the agreed file's path. The package review checks that every designed wait arrived. Readiness checks audit criteria 1 to 6.
9. **The builder's own trial.** A scripted builder run makes a process that waits on someone else's approval and then on a date, and the generated recipe runs through both waits.
10. **At `software: none`** waits are person stages as today, and the builder adds one rating signal on `software` naming them (as for other stages software could do, Decision [0162](../decisions/0162-builder-step-design-details.md), item 6).
11. **Manual and design are current.**
12. **Recipe builder contributes to Baton improvement.** When designing a wait reveals an opportunity for a shared tool, recipe builder records it through Baton's existing [process feedback](../design/experts.md) (§12.4). The observation identifies the stage, gives a concrete example, and explains what another recipe could reuse and what each recipe would still decide. A builder trial demonstrates that the observation is available for review even when the generated check works and the run succeeds. Adopting a shared tool is a separate decision.

### Open questions

Each has a suggested answer, assumed until the owner decides. Asked together, before design.

1. **Confirm the direction: time management stays outside Baton.** *Suggested:* yes, as the Problem states it, recorded as a decision: a process may produce a task list or schedule; managing it belongs to a person, a separate program or an agent, which reports back only as the process's design agrees; the process reacts to state. *Rationale:* it follows from "not a general scheduler" and "no backlog or idea management as a feature" (§1.3), and keeps Baton small.
2. **How does a waiting stage appear in the design?** *Suggested:* `done_by: program` with a `wait {for, signal, until, every?, on_expire, expire_reason?}` block, beside the program's contract. *Rationale:* the runtime's waiting step is a program step with `wait`, so the design mirrors it. A new `done_by` value would add a fifth doer for the same thing.
3. **How is a `report` signal delivered?** *Suggested:* an agreed file at a path in the project, written by whoever reports it, with a simple, standard-library check that reads it; `submit` also works, as for any waiting step. The builder writes the check; Baton ships no new program. *Rationale:* a file is the one thing every tool, person and agent can write. It gives push without a listener, which Baton does not ship (2026-11-waiting-steps, out of scope).
4. **May a `source` check be simple?** *Suggested:* no. Reaching a network service makes it engineered, built to the owner's examples like any engineered program, and so only at `software: engineered`. At `software: simple`, a wait whose information lives in an outside service becomes a `report` wait, and the design says so. *Rationale:* follows Decision 0162, item 4 (a simple program reaches no network).
5. **Branching after a wait.** *Suggested:* an owner decision after the wait, as criterion 6 says. Whether a program's output, being deterministic, may become an `only_if` source is a separate question for a later change, not this one. *Rationale:* 0201's rule exists so an AI worker's output never switches a step off; widening it is a Baton change, and should be asked on its own.
6. **The trial.** *Suggested:* a home project that needs an HOA's approval: plan the work, the owner applies (a person's stage), wait for the approval (`report`), wait until the agreed start date (`date`), then the owner approves ordering materials (pattern 4) and an AI worker writes the order list. *Rationale:* small and real, with both kinds of wait, a branch the owner decides, and a point of no return.
7. **Order with 2026-12-builder-person-needs.** *Suggested:* that change first (`@19`), this one after (`@20`). *Rationale:* it is smaller and nearly ready; both edit the design schema and pattern 10.

### Out of scope

- **Managing tasks:** reminders, due dates, a task view. Outside Baton (open question 1).
- **Any runtime change.** Waiting steps are built; this change only lets the builder design them.
- **Receiving webhooks**, and a waiting step that is not a program step (Decision 0165, item 8).
- **Driving equipment.** Device binding is the external-software change (0162, item 2).
- **Program output as an `only_if` source** (open question 5).

## Design

For the owner's approval, with the Request.

### Shape

- **Design.** A waiting stage is `done_by: program` with:
  ```yaml
  wait:
    for: "The HOA's written approval of the plan"     # owner's terms
    signal: report                                     # date | source | report
    report_file: approvals/hoa.json                    # report only: the agreed file
    until: 30d
    every: 1d                                          # advice for waits schedule
    on_expire: escalate                                # or skip, with expire_reason
  ```
  Its `program` is the check: for `date`, a simple program that compares a run input or an earlier output with today; for `report`, a simple program that reads the agreed file; for `source`, an engineered program with `network: true`. Its traits are `effect: none`, `repeatable: required`, `check: mechanical`.
- **Patterns.** `static/patterns.md` gains shape 12, *Waiting for the outside world*: recognize a wait; choose the signal; wait on milestones, not tasks; dates from the job; every wait ends; branch through the owner.
- **Readiness.** New checks: a stage that only waits is a waiting stage, not a person's (1); each wait has a signal whose information source is named (2); no wait per task of a list made in a run (3); no date fixed in the process (4); each wait has a deadline and an expiry with a reason, `skip` only where the process can go on (5); no branch on a wait's output except through an owner decision (6).
- **Generate.** The program step with `wait {until, every, on_expire}`, `program` naming the check program, `workspace: none` (or `read` for a report file); for a `report` wait, the agreed file's path in the walkthrough and in the check program's input. The package review gains a row: a designed wait missing from the recipe.

### Doc edits

- `design/recipes.md` §5.7: a paragraph *Waiting stages (recipe-builder@20)*: the design's `wait` block and its three signals, shape 12, the readiness checks, what `generate` writes, the trial fixture, and `@19` frozen in `tests/fixtures/recipes/recipe-builder-v19`.

### Manual edits

- `manual/recipe-sources/recipe-builder.md`: the design can now include waits, and what the owner reads about each.
- `manual/recipes/recipe-builder.md`: rebuilt.
- `manual/user/waiting-for-something.md`: a process recipe builder makes may wait on its own; how a report file is used.

### Decisions

- [0063](../decisions/0063-backlog-and-notes-are-deliverables.md) (accepted): a backlog or plan is a deliverable.
- [0154](../decisions/0154-tool-steps.md), item 5, and [0165](../decisions/0165-waiting-steps-details.md) (accepted): waiting is held as state, checked by `waits check`.
- [0162](../decisions/0162-builder-step-design-details.md) (accepted): stage traits, the simple program's limits, existing software not yet a doer.
- [0201](../decisions/0201-only-if.md) (accepted): `only_if` from an owner-answered source only.
- The seven open questions become one record when the owner answers them; question 1 may be a record of its own, since it is a direction for Baton, not only for the builder.

## Plan

Slices as proposed; refined once the Request and Design are approved. The version moves to `@20` in Slice 1, with `@19` frozen.

### Slice 1: waits designed and audited

- **Outcome:** the design recognizes waits and designs each with its signal, deadline and expiry; the owner reads them in plain words; readiness audits them.
- **Criteria:** the `wait` block in `design_out` and its rules (signal and program kind agree; `report_file` with `report`; `expire_reason` with `skip`); shape 12; the design prompt; the readiness checks; the rating signal at `software: none`; the design document's lines; manual.
- **Effort:** M

### Slice 2: generating waiting steps

- **Outcome:** `generate` writes each designed wait as a waiting program step that loads and passes `recipe check`; the package review catches a missing wait.
- **Criteria:** the generate prompt; the package review row; the walkthrough's lines on checks and the project's wait limit; a generated recipe with a `date` and a `report` wait loads, and its check programs pass `baton programs test` on drafted examples.
- **Effort:** M

### Slice 3: the builder's own trial

- **Outcome:** a scripted builder run makes the HOA project recipe (open question 6), and the recipe runs through both waits.
- **Criteria:** the run goes from profile to accept with every gate passing; the recipe, kept as a fixture, waits on the report file (not met, then met when the file is written), waits on the date (met when the clock passes it), and asks the owner before ordering; an expired wait escalates to the owner.
- **Effort:** S

## Log
