---
id: 2026-12-builder-waiting-stages
title: "Recipe builder designs stages that wait for something outside the process, and how the process learns it happened"
status: user-testing
level: major
decisions: ["0063", "0154", "0162", "0165", "0201", "0218", "0219", "0221"]
touches: [principles.md, design/recipes.md]
manual: [recipe-sources/recipe-builder.md, recipes/recipe-builder.md, user/waiting-for-something.md]
---

# Recipe builder designs stages that wait for something outside the process, and how the process learns it happened

## Request

### Problem

Baton can hold a step open for days with nothing running ([2026-11-waiting-steps](2026-11-waiting-steps.md), done; Decision [0165](../decisions/0165-waiting-steps-details.md)). A program step that declares `wait` runs a check; when the condition is not met, the step is stored as `waiting`, and `baton waits check` runs the check again whenever the Director, the owner or a scheduled task runs it. Something outside may also hand in the result with `submit`. Every wait has a deadline, and the owner decides what happens when it passes.

Recipe builder can't design such a step. The waiting-steps change put that out of its scope ("A later builder change, once this is done"), and it was never written. So a process the builder makes today turns every "wait for X" into a person's stage, which works only if someone notices X and tells the process.

Many real processes are mostly waiting. A move across town or overseas plans quickly, then runs for weeks or months with long gaps: the lease approved, the visa granted, the container cleared, moving day reached. A home project waits on an HOA's approval before materials are ordered. A purchase waits for a signed contract.

The owner's direction for this (Decision [0218](../decisions/0218-time-management-outside-baton.md)): **time management stays outside Baton.** A process may produce a task list or a schedule as a deliverable (Decision [0063](../decisions/0063-backlog-and-notes-are-deliverables.md)), but it does not manage the tasks or give a task-management experience. A person, a to-do app or an agent manages them, and reports back to the process only as agreed and only where the process needs it. The process reacts to the state it is told about.

### Acceptance criteria

1. **The builder recognizes a wait.** In `design`, a stage whose work is waiting for something outside the process (another party's act, an event, a date) is designed as a waiting stage, not as a person's stage that relies on someone noticing.
2. **The signal is designed.** Each waiting stage says how the process learns that the wait is over, as one of:
   - `date`: a date is reached; a simple program compares it with the clock.
   - `source`: a check program reads an outside source the owner names (a status page, a service's data, a shared calendar). It reaches the network, so it is an engineered program within the program budget.
   - `report`: a person, a to-do app or an agent reports it, by writing an agreed file in the project, which a simple check program reads, or by handing in the result with `submit`. Each job supplies the place of its own report file as a run input, so an earlier job's report can't end a later job's wait; a path fixed in the process is a readiness finding.
   The design says where the information lives, in the owner's terms. A wait is for the answer, not for the answer hoped for: a refusal ends it as an approval does.
3. **Milestones, not tasks.** The process waits on the milestones it needs, not on each task of a list made during a run. A task list or schedule the process makes is a deliverable. Where a milestone depends on many tasks ("everything packed"), one waiting stage's check reads the state of the list where it is kept. A readiness check refuses one waiting stage per task.
4. **Dates come from the job.** A date a wait depends on is a run input or an earlier stage's output (the schedule), never written into the process (pattern 6).
5. **Every wait ends.** Each waiting stage gives how long it may wait, how often it is worth checking, and what happens at the deadline. The owner is always asked then. With `escalate` they may keep waiting or stop; `skip` adds going on without it, only where the process can, with a reason. A wait the owner expects to run longer than the project's limit (`waits.max`, 30 days by default) is said in the walkthrough, with how to raise the limit.
6. **What follows a wait is fixed in advance.** A wait's outcome can feed later stages' inputs, but it cannot switch stages on or off: `only_if` takes only an owner-answered source (Decision [0201](../decisions/0201-only-if.md), item 2). Where the process must go different ways depending on the outcome, the design puts an owner decision after the wait.
7. **The owner understands it.** The design document says, for each wait, in plain words: what the process waits for, how it will learn it happened, how long it waits and what happens if it doesn't. The walkthrough says that checks run whenever `baton waits check` runs, and that a scheduled check is optional (`baton waits schedule`).
8. **Generation and checks hold it.** `generate` writes each waiting stage as a program step with `wait {until, every, on_expire}` and its check program; for a `report` signal, the agreed file's path. The package review checks that every designed wait arrived. Readiness checks audit criteria 1 to 6.
9. **The builder's own trial.** A scripted builder run makes a process that waits on someone else's approval and then on a date, and the generated recipe runs through both waits.
10. **At `software: none`** waits are person stages as today, and the builder adds one rating signal on `software` naming them (as for other stages software could do, Decision [0162](../decisions/0162-builder-step-design-details.md), item 6).
11. **Manual and design are current.**
12. **Recipe builder contributes to Baton improvement.** When designing a wait reveals an opportunity for a shared tool, recipe builder records it through Baton's existing [process feedback](../design/experts.md) (§12.4), as kind `waste`. The observation identifies the stage, gives a concrete example, and explains what another recipe could reuse and what each recipe would still decide. A builder trial demonstrates that the observation is available for review even when the generated check works and the run succeeds. Adopting a shared tool is a separate decision.

### Open questions

None. The seven raised here, and three found while checking the Request against the runtime (an earlier job's report ending a later job's wait; a check blamed for files something else changed; which kind of process feedback criterion 12 uses), were answered by the owner on 2026-12-13, with two corrections to criteria 2 and 5: Decisions [0218](../decisions/0218-time-management-outside-baton.md) and [0219](../decisions/0219-builder-waiting-stages-details.md).

### Out of scope

- **Managing tasks:** reminders, due dates, a task view. Outside Baton (Decision 0218).
- **Any runtime change.** Waiting steps are built; this change only lets the builder design them. A check blamed for another writer's files is [2026-12-wait-check-other-writers](2026-12-wait-check-other-writers.md).
- **Receiving webhooks**, and a waiting step that is not a program step (Decision 0165, item 8).
- **Driving equipment.** Device binding is the external-software change (0162, item 2).
- **Program output as an `only_if` source** (Decision 0219, item 4).

## Design

Approved by the owner with the Request, 2026-12-13.

### Shape

- **Design.** A waiting stage is `done_by: program` with:
  ```yaml
  wait:
    for: "The HOA's answer to the plan"                # owner's terms: the answer, not the approval
    signal: report                                     # date | source | report
    lives: "A short file you or your assistant writes when the HOA's letter comes"
    report: { place_input: hoa_answer_file, holds: "the answer (approved or refused) and its date" }   # report only
    # date only:   date_from: start_date               # the run input or earlier output that gives the date
    # source only: source: "The council's permit status page"
    until: 30d
    every: 1d                                          # advice for waits schedule
    on_expire: escalate                                # or skip, with expire_reason
  ```
  Its `program` is the check: for `date`, a simple program that compares the date it is given with today; for `report`, a simple program with `workspace: read` that reads the file at the place the job gave; for `source`, an engineered program with `network: true`. Its traits are `effect: none`, `repeatable: required`, `check: mechanical`. The schema holds the signal, the program's kind and its reach to each other.
- **Examples stay true on any day.** A simple check has at least one example that is met and one that is not. A date check's use dates long past and far ahead. A report check's give the project files it reads (`workspace`, new beside `files`; the runtime's example `workspace/`, §5.9). A source check takes a saved copy of the source as an optional input, so its examples need no network.
- **Patterns.** `static/patterns.md` gains shape 12, *Waiting for the outside world*: recognize a wait; choose the signal; wait on milestones, not tasks; dates from the job; every wait ends; branch through the owner.
- **Readiness.** New checks, 41 to 46: a stage that only waits is a waiting stage, not a person's (1); each wait has a signal whose information source is named, is for the answer either way, and takes a report's place from the job (2); no wait per task of a list made in a run (3); no date fixed in the process (4); each wait has a deadline and an expiry with a reason, `skip` only where the process can go on (5); no branch on a wait's output except through an owner decision (6).
- **Generate.** The program step with `wait {until, every, on_expire}`, `program` naming the check program, `workspace: none` (or `read` for a report file); for a `report` wait, the file's place is a run input the check takes, and the walkthrough says what to write there. The step's output schema leaves out `met`, which Baton takes off. The package review gains a row: a designed wait missing from the recipe.

### Doc edits

- `principles.md` §1.3: time management stays outside Baton (Decision 0218).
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
- [0218](../decisions/0218-time-management-outside-baton.md) (new): time management stays outside Baton.
- [0219](../decisions/0219-builder-waiting-stages-details.md) (new): the wait block, the three signals, the job's own report file, and what follows a wait.
- [0221](../decisions/0221-profile-recommends-programs-for-waiting.md) (new, after Slice 3): `profile` recommends small programs when a process mostly waits.

## Plan

The version moves to `@20` in Slice 1, with `@19` frozen.

### Slice 1: waits designed and audited

- **Outcome:** the design recognizes waits and designs each with its signal, deadline and expiry; the owner reads them in plain words; readiness audits them.
- **Criteria:** the `wait` block in `design_out` and its rules (signal and program kind agree; `report_file` with `report`; `expire_reason` with `skip`); shape 12; the design prompt; the readiness checks; the rating signal at `software: none`; the shared-tool observation (criterion 12); the design document's lines; manual.
- **Effort:** M

### Slice 2: generating waiting steps

- **Outcome:** `generate` writes each designed wait as a waiting program step that loads and passes `recipe check`; the package review catches a missing wait.
- **Criteria:** the generate prompt; the package review row; the walkthrough's lines on checks and the project's wait limit; a generated recipe with a `date` and a `report` wait loads, and its check programs pass `baton programs test` on drafted examples.
- **Effort:** M

### Slice 3: the builder's own trial

- **Outcome:** a scripted builder run makes the HOA project recipe (Decision 0219, item 5), and the recipe runs through both waits.
- **Criteria:** the run goes from profile to accept with every gate passing; the recipe, kept as a fixture, waits on the report file (not met, then met when the file is written), waits on the date (met when the clock passes it), and asks the owner before ordering; an expired wait escalates to the owner; the design's shared-tool observation is in the project's process feedback after the run succeeds.
- **Effort:** S

### Slice 4: small programs recommended for a process that mostly waits

Added after Slice 3, from the owner's answer to the question Slice 1 left (Decision 0221).

- **Outcome:** the first question the owner is asked recommends small programs when the process mostly waits, and says why.
- **Criteria:** the profile prompt recommends `software: simple` for such a process and gives the reason in the owner's terms; waiting alone never recommends `engineered`; manual.
- **Effort:** S

## Log

### Slice 1: waits designed and audited

- **Commit:** `2026-12-builder-waiting-stages: Slice 1, waits designed and audited`
- **Summary:** recipe-builder@20. `design_out` stages gain `wait {for, signal, lives, until, every?, on_expire, expire_reason?}` with `date_from`, `source` or `report {place_input, holds}` for its signal; a wait's rules (signal, the check's kind and reach, traits, one example met and one not) are under `dependentSchemas`, so a stage without a wait is untouched. `program.examples[].workspace` gives the project files a report check finds. `static/patterns.md` gains shape 12 and pattern 10 points to it; readiness checks 41 to 46 are new; the design prompt says how to design each signal, what to do below the software ceiling, what the owner reads, and when to report a check others could share (`process_feedback`, kind `waste`). `@19` is frozen in `tests/fixtures/recipes/recipe-builder-v19`. No loader, format or runtime change.
- **Found on the way:** written as `if`/`then` rules beside the others, the same constraints made the loader warn that the schema has no instance (`schema.no_instance`), because its bounded search tries the `then` branches first. `dependentSchemas` says the same and is judged by the validator alone.
- **Not checked by code:** that `date_from` and `place_input` name a real run input or output, and that no later stage needs what a skipped wait would have handed on. Checks 42, 44 and 45 ask the audit to look.
- **Left as it was:** `profile` recommends `software: simple` for rule-like work (Decision 0162, item 7), and that list does not name waiting. A process that mostly waits may be rated `none` first; the rating signal then lets the owner raise it. Settled in Slice 4.
- **Tests:** `tests/test_builder_waiting_stages.py`. Version assertions name `@20`.
- **Docs:** §5.7. **Manual:** `recipe-sources/recipe-builder.md`, `recipes/recipe-builder.md` (rebuilt).
- **The run before it:** the full run of `2c12e5b` was red (40 failures) because it was started where `uv` was not on the path; that commit changed only docs. It was run again on the same commit.
- **Accepted:** not yet; the owner has not tried it.

### Slice 2: generating waiting steps

- **Commit:** `2026-12-builder-waiting-stages: Slice 2, generating waiting steps`
- **Summary:** the generate prompt writes each designed wait as a program step with `wait`, its check and its examples; says where a date and a report's place come from, what a check does with a file it can't make sense of, and that later steps follow the owner's decision and not the wait's finding; and lists the waits in the walkthrough, with the project's limit. The package review rubric has four rows for waits. `tests/fixtures/recipes/hoa-project` is a recipe in that shape, with a report wait and a date wait.
- **Tests:** `tests/test_builder_waiting_stages.py`: the prompt and rubric wording, the fixture's shape, and its checks run on their examples (`slow`).
- **Docs:** §5.7. **Manual:** `user/waiting-for-something.md` (*Telling it that something happened*), `recipe-sources/recipe-builder.md`, `recipes/recipe-builder.md` (rebuilt).
- **Accepted:** not yet; the owner has not tried it.

### Slice 3: the builder's own trial

- **Commit:** `2026-12-builder-waiting-stages: Slice 3, the builder's own trial`
- **Summary:** a scripted builder run takes the HOA project from its idea to an accepted recipe with every gate passing. The draft is vendored and run twice. One job waits for the HOA's answer (another job's report does not end the wait; its own does), the owner goes ahead, it waits for the start date, and the owner approves before the order list is written. The other gets no answer in time: the owner is asked, keeps waiting, then records a refusal, says not to go ahead, and nothing is ordered. The design's shared-tool observation is in the project's process feedback after the run succeeded (criterion 12).
- **How the date passes in the test:** the check compares with the computer's own date, so the test makes the program environment's Python say a later day. The recipe's files are not touched.
- **Tests:** `tests/test_recipe_builder_runs.py` (`slow`); the scripted worker can now return `process_feedback`.
- **Docs:** §5.7. **Manual:** none; the owner sees nothing new in this slice.
- **Runs before it:** two full runs that overlapped each other and the quick gate were each red with one failure outside this change: `4f3c702` (documents only) on `test_real_use.py::test_remote_director_completes_a_multi_slice_work_item_across_sessions`, and Slice 1 (`cbdcd89`) on `test_harness_tools.py::test_absent_on_every_profile_escalates_at_once`. The full run of Slice 2, which contains both, was run with nothing else and is green. Load is the likely cause, not a proven one; nothing was changed for it.
- **Accepted:** not yet; the owner has not tried it.

### Slice 4: small programs recommended for a process that mostly waits

- **Commit:** `2026-12-builder-waiting-stages: Slice 4, small programs recommended for a process that mostly waits`
- **Summary:** the profile prompt recommends `software: simple` when the process mostly waits for things outside it, as well as for rule-like work, and says in the reason what it waits for (Decision 0221). Still `@20`: nobody has used it yet. The prompt is judged by a model, so the tests hold only its wording.
- **Also in this commit:** Decision 0220 and the design of `2026-12-wait-check-other-writers`, answered by the owner at the same time. That change is not built.
- **Tests:** `tests/test_builder_waiting_stages.py`.
- **Docs:** §5.7. **Manual:** `recipe-sources/recipe-builder.md`, `recipes/recipe-builder.md` (rebuilt).
- **Accepted:** not yet; the owner has not tried it.
