---
id: 2026-12-builder-successor
title: "The recipe builder made by its own run becomes Baton's recipe builder, brought up to date with what changed while it was being built"
status: done
level: major
decisions: ["0095", "0181", "0182", "0196", "0200", "0209", "0212", "0215", "0219", "0224", "0227", "0229", "0230", "0236", "0238", "0242", "0244", "0245", "0246", "0247", "0248"]
touches: [design/recipes.md, design/runtime.md, design/persistence.md, design/director-interface.md, design/layouts.md]
manual: [recipes/recipe-builder.md, recipe-sources/recipe-builder.md, user/get-help-with-examples-and-tests.md, user/start-with-a-goal.md, admin/recipes-and-vendoring.md]
---

# The recipe builder made by its own run becomes Baton's recipe builder, brought up to date with what changed while it was being built

## Request

### Problem

Run `r_20261215_e9b8` (project `baton-recipes/builder`, on `recipe-builder@22`) produced a successor to the recipe builder. The owner accepted it on 2026-12-22. It is in that project at `recipes/drafts/a-better-recipe-builder`, commit `eb32d58`, and calls itself `recipe-builder@23`. It can't be copied in as it is:

1. **The number is taken.** `2026-12-reasoning-effort` shipped a different `recipe-builder@23` on 2026-12-21. The draft also writes its own version into the path of eight script checks.
2. **It lacks that change.** The draft starts from `@22`. None of its steps names a reasoning level, and it doesn't choose one for the AI stages it designs (Decision 0242).
3. **It can't start a run.** It keeps `recipes/drafts/` as a bundle and publishes each run's ledger inside that folder. Baton refuses that at `start`. The builder run never saw this, because planning and checking a package don't start it.
4. **Its quick path never finishes.** Every step passes or is skipped, then the run stays `active` with nothing ready and nothing to decide. This is a fault in Baton: `acceptance.accept_due` acts only when the accepting step passed. When the ratings skip it, the deferred records are never recorded as unchanged, and they hold completion. Decision 0238, item 3, says such a job follows 0196 (Q9: a skipped producer counts as unchanged). Any recipe with `accept` on work that a rating can skip is affected.
5. **Baton's own text still describes the old steps.** The Director's skill, design §5.7 and the manual name `profile`, `generate`, `example_plan`, `examples` and `accept`, which the new builder doesn't have.

**What arrived while it was being built** (every change since the run started, checked at `a03ff04`):

| Change | In the draft? | What is needed |
|---|---|---|
| `2026-12-bounded-corrections` | Yes: eight `corrections` rules, `restart: once` | Nothing |
| `2026-12-program-verdicts` | Yes: the rule check holds the package | Nothing |
| `2026-12-record-acceptance` | Yes: draft and ledger handed on together once accepted | Problems 3 and 4 |
| `2026-12-reasoning-effort` | **No** | Merge it |
| `2026-12-review-rounds` | Not needed: the runtime does it, and recipes declare nothing | Nothing |
| `2026-12-harness-landscape`, `2026-12-grok-read-steps`, `2026-12-owner-input-dialogs`, `2026-12-webhook-wake`, `2026-12-one-full-run`, `2026-12-manual-owner-profile` | Not about the builder | Nothing |

**Proposed changes that will touch the builder later.** None is included here.

| Change | Its builder part |
|---|---|
| `2026-11-ai-delegates` | Its text has `generate` in `recipe-builder@10` copy delegation marks. That becomes `package_generation` in the version current then |
| `2026-12-recipe-catalog` | Its text has the Director offer promotion after `accept`. That becomes `owner_acceptance`. The builder now ships programs, which its catalog checks must cover |
| `2026-12-runner-harness` | Only a later idea (its question 12b) |

### What was tried (2026-12-22, scratch copies, scripted workers, real checks)

- With the reasoning change merged, the ledger moved and the runtime fixed, these runs finish and hand on their records: quick; simple with no software; complex with simple software; and a second build in the same project.
- The reconciled package plans at all 12 pairs of ratings. All 15 examples of its three programs pass.
- **Not tried:** software `engineered` (examples and program building), `write_plan`, any send-back, and any run with real models.
- On an earlier state of the same copy, 68 quick tests in the builder-related files failed. Two are links from `docs/catchall/` to builder files that have moved or gone. The others name old steps, files or versions, or expect the old design schema. None has been checked line by line for a rule that was really lost.

### Acceptance criteria

1. `recipe-builder@24` is the shipped recipe builder. `@23` as shipped is frozen in `tests/fixtures/recipes/recipe-builder-v23`, and a project pinned to `@22` or `@23` keeps working.
2. A run starts, and finishes, on each of: quick; simple with no software; standard with research; complex with simple software; engineered with supplied, guided and drafted examples; and a second build in the same project, which can be designed while the first is open but waits to write. Each is an end-to-end test with scripted workers and real checks.
3. A run whose ratings skip the work behind a deferred record completes, and records it as unchanged because it was skipped.
4. Every AI step and reviewer of the builder names a reasoning level. The builder chooses one for each AI stage it designs, says why to the owner, and a script check refuses a package whose step differs from the design.
5. Each rule that an existing builder test protects is still tested against `@24`, or the Log says which decision dropped it.
6. The Director's skill, design §5.7 and the manual name only steps that `@24` has, or say which version they describe.
7. An owner who asks for the recipe builder in a new project gets to its first question with one confirmation.
8. The owner builds one real process with `@24` before this change is `done`.

### Owner decisions

Answered 2026-12-22, when the owner also directed that the change be built:

- [0245](../decisions/0245-builder-body-of-work.md): building recipes is a body of work of its own, one per project. Builds wait for each other only within one project, and only from writing the draft on.
- [0246](../decisions/0246-builder-ledger-location.md): the ledger goes to `recipes/ledgers/`.
- [0247](../decisions/0247-skipped-deferred-records.md): the runtime fault is fixed here, first.
- [0248](../decisions/0248-builder-successor-open-questions.md): the builder's own script checks the reasoning level; the trial of `@24` also counts for the waiting builder changes it really uses; accepting answers already on record is a separate proposal, still to be written.

No question is open.

### Where to start

- **The draft:** `/mnt/d/rob/projects/baton-recipes/builder`, folder `recipes/drafts/a-better-recipe-builder`, commit `eb32d58`. That project is its own git repository. Read it only; don't change it.
- **The prototype merge:** `patches/2026-12-builder-successor-prototype.patch` (deleted in slice 5; read it in commit `fe894a2`). It holds the reasoning merge, version 24, the ledger's move, the reasoning check and the runtime fix. It has no tests, no fixture and no doc edits. To use it: move the shipped `@23` to its fixture folder, copy the draft to `examples/recipes/recipe-builder`, then `git apply` the patch from the repository root. Treat it as a starting point to review, not as finished work. Delete it from `patches/` in the last slice.
- **Before slice 1:** commit this change doc, its decisions, the register, `docs/README.md` and the patch, then confirm the suite is green (AGENTS.md). At `a03ff04` the change 2026-12-manual-owner-profile was still waiting for its full run.

## Design

Approved with the decisions above.

### The package

- The draft at `eb32d58` replaces `examples/recipes/recipe-builder`, as version 24. The eight script checks name `recipe-builder@24`; a test holds that path to the recipe's own version, so the next version can't miss it.
- `parent` stays `recipe-builder@22`. That is what it was made from, in the owner's words ("Derived from version 22").
- **Reasoning levels:**

  | Level | Steps |
  |---|---|
  | `high` | `intake`, `design`, `audit`, `guided_examples` and its reviewer, `examples_draft` and its reviewer, `program_review`, `rule_gap_review`, `package_review` |
  | `medium` | `guide_write`, the reviewer at `guide_approval`, `research`, `package_generation`, `program_build`, `walkthrough` |
  | `low` | `examples_place`, `examples_check`, `built_programs_check`, `final_checks` |

- **Choosing levels for others.** `@23`'s text for design, audit, writing and package review moves over, with `reasoning` in `design_out.json`. Readiness check 47 stays the reasoning check it is in `@23`; the draft's own checks 47 to 52 become 48 to 53. `package_checks.py record` compares each AI stage's level with its step.
- **The ledger** moves (0246): the publish path, two script checks, `package_checks.py`, and the prompts and `package_format.md` that say where it is.

### The runtime

In `acceptance.accept_due`: when a set's accepting step and every producer in the set are skipped, record `output_unchanged {reason: skipped, set}` for each member. A set with any producer that ran is untouched. A later re-triage that brings the work back must still let the set be accepted; a test covers it.

### Doc edits

- `design/recipes.md` §5.7: the step table and the version notes describe `@24`; the notes on older versions stay.
- `design/runtime.md` §8.2 and §8.7: `output_unchanged` with `reason: skipped` for a deferred record.
- `design/persistence.md` §10.4: a set whose whole job is skipped.
- `design/director-interface.md` §13.8 and `skills/baton-director/SKILL.md`: setting up the builder's body of work and starting builds in it (0245), with the approval its programs need, all in one confirmation; the example steps under their new names; the owner's approvals held as one conversation.
- `design/layouts.md`: `recipes/ledgers/`.

### Manual edits

- `manual/recipes/recipe-builder.md` and `manual/recipe-sources/recipe-builder.md`: the questions the owner is asked, what is kept, and that two builds in the same project take turns writing their drafts.
- `manual/user/get-help-with-examples-and-tests.md`: choosing a source for each example.
- `manual/user/start-with-a-goal.md`: what the owner confirms when the builder is first added.
- `manual/admin/recipes-and-vendoring.md`: the builder's three programs, and that the first use of one fetches a pinned package (PyYAML) from the internet.

### Decisions

- Accepted: 0245, 0246 (adds to 0095), 0247 and 0248.
- To amend: 0181 (tiers per step) and 0182 (step effects) name the old steps.

## Plan

### 1. A run that skips a deferred record's work completes

- **Outcome:** the runtime fault is fixed.
- **Criteria:** 3, with re-triage in both directions.
- **Effort:** S

### 2. The new builder replaces the old one and runs end to end

- **Outcome:** `@24` is in place with the ledger moved and reasoning merged; `@23` is a fixture; the paths already tried are tests.
- **Criteria:** 1, 4, and 2 except engineered.
- **Effort:** L

### 3. Engineered builds run end to end

- **Outcome:** supplied, guided and drafted examples, a rejected example, and a program that fails its rounds all behave as designed. Expect faults here: nothing has run this path yet.
- **Criteria:** the rest of 2.
- **Effort:** L

### 4. No rule is lost

- **Outcome:** every existing builder test is ported to `@24`, moved to the `@23` fixture, or dropped with its decision named.
- **Criteria:** 5
- **Effort:** L

### 5. The Director, the design docs and the manual describe the new builder

- **Outcome:** an owner reaches the first question with one confirmation.
- **Criteria:** 6, 7
- **Effort:** M

Then `user-testing`: the owner builds one real process (criterion 8).

## Log

2026-12-22. Proposed after comparing the accepted draft (`eb32d58`) with Baton at `a03ff04` and running a reconciled copy in scratch projects. No code or shipped recipe changed.

2026-12-22. The owner answered questions 1 to 3 (0245 to 0247) and directed the build. Later the same day the owner accepted the suggested answers to questions 4 to 6 (0248).

2026-12-23. Slice 1, a run that skips a deferred record's work completes. `acceptance.accept_due` first asks whether a set's accepting step and every producer are skipped now; if so it records `output_unchanged {reason: skipped, set, skipped_seq}` for each member, once per skip, so a second skip after a re-triage is recorded again. `unresolved` now forgets an earlier "unchanged" once a later draft changes the record: without that, work a re-triage brought back could have completed the run while its draft was still held. Tests in `test_record_acceptance.py`: skipped by the rating; brought back by a re-triage, accepted, and not completed while held; and skipped by a re-triage before it started. As 0247 says, a set whose producer ran is untouched: if a re-triage then skips the accepting step, the draft still holds the run, and the way on is to re-triage back or abandon.

2026-12-23. Slice 2, the new builder replaces the old one and runs end to end. `@24` is the accepted draft with the prototype patch reviewed and applied; `@23` is the fixture `tests/fixtures/recipes/recipe-builder-v23`. New `tests/builderkit.py` (scripted workers and owner; the real gates, programs and handoffs), `test_builder_successor.py` (what the package says) and `test_builder_successor_runs.py`: simple, quick, standard, complex with a simple program, a defect the rule check finds, each no at acceptance, a second build, two builds taking turns, and framing. `test_recipe_builder.py` tests `@24`; tests of the older builder's runs and rules read the `@23` fixture until slice 4.

Different from the accepted draft, for the owner to know:

- The project input `examples` is an ordinary role, not an optional record. A body of work's choice of records applies from its next job, so an owner who first met the need for examples in the middle of a build could not have given any (`bind.record_inactive`).
- `package_checks.py` compares each AI step's reasoning level with the design's. It does not check a reviewer's level: `baton plan` doesn't print it.
- `design_approval` is given the owner's words at the first approval (`initial_approvals`), so a request for help with examples made there is not lost, as `@14` promised (slice 4 found this).

Faults found by running it, both fixed here with a test: `dispatch --wait` crashed on a step that waits for another run's record (`cli.py`); and framing started the builder without a body of work, which `start` refuses, so the run failed later (`frame.py` now reports it as a gap that says what is missing).

Repaired after slice 5: a slow test in `test_explore.py` still looked for the package review rubric in `prompts/`; `@24` keeps it in `static/`.

2026-12-23. Slice 3, engineered builds run end to end. `test_builder_examples_runs.py`: one program from supplied, guided and drafted examples together, with a result that rests on no answer and an altered copy both sent back; supplied examples only, with the owner's own file corrected and a program its reviewer sends back; drafted examples corrected by their writer, then one moved to another source, after a routing that contradicted itself; and a program that fails its three rounds, which the owner has done another way.

A fault in the runtime, fixed here: when the owner's new answer no longer called for work that had already run, the work was offered again instead of being left out, so dropping a program at a reopened `design_approval` led to examples for a program that no longer existed. Decision 0201 item 1 already said a node runs only when its `only_if` holds; item 4 said nothing about a node that had run, and is amended. `engine._switched_off` and `state.py`: a stale, ready or escalated step is skipped for the cause `only_if`, and only for that cause. Tests in `test_state.py` and `test_example_guidance.py`.

A routing that contradicts itself stops at `check_routes`; the way on is to revise `examples_routes`, settle it, and then retry `check_routes`. The skill says so (slice 5).

2026-12-23. Slice 4, no rule is lost. Tests of what the package says now read `@24`: `test_builder_waiting_stages`, `test_builder_person_needs`, `test_builder_workstreams`, `test_example_guidance`, `test_engineered_program_engine`, and the builder parts of `test_bundles` and `test_upgrade_obligations`. The rules about the walkthrough are tested on `prompts/walkthrough.md`, where `@24` writes it. `test_listings` keeps `@23`: it replays a choice of worker made for that version's first step.

The run scenarios of `test_recipe_builder_runs.py` stay on the `@23` fixture, since projects may pin it. Each of their rules on `@24` (`successor` is `test_builder_successor_runs.py`, `examples` is `test_builder_examples_runs.py`, `rules` is the new `test_builder_rules_runs.py`):

| Rule | Tested on `@24` in |
|---|---|
| A simple run; a standard run with research and a design sent back; a ledger that differs refused | `successor`: simple, standard |
| The fit-check profile, a base recipe, the catalog and the owner's documents reach the steps; round 2 has the last design and its findings; research on an API model | `rules`: the owner's procedures |
| A shaping choice is researched and the owner's before design; a recommendation can't stand in for it; research can't end with it unanswered | `rules`: a shaping choice |
| A choice left to each job passes at `simple`; reaches the work that depends on it; is refused when nothing uses it | `rules`: a choice left to each job |
| Software `simple` adds the design approval and the package review | `rules`: a process that waits |
| An AI stage software could do says so; a format-only check is refused; the owner is told once at a ceiling of `none` | `rules`: a stage software could do |
| A stage to split goes back from the audit | `rules`: the owner's procedures (the finding), `test_recipe_builder.py` (the rubric) |
| A simple program must pass its examples; the owner is asked about it when the draft is added | `successor`: complex; `examples`: supplied |
| A guide written, a bad one redone; a shipped one adopted; no software on the quick path; a quick run then uses it | `successor`: quick; `rules`: the quick path |
| Programs built to the owner's examples, copied exactly, by another vendor than their writer's; reviewed; drafted ones approved; a special-cased one rebuilt; three rounds, then the owner; guided ones rest on their answers; nothing guided, nothing asked | `examples`, all four |
| A guessed choice, and a record nobody makes, sent back; a smaller guess holds nothing up | `rules`: a guessed choice |
| The kit carried whole | `rules`: a stage built on the kit |
| One recipe for a one-off or a series | `rules`: one recipe |
| A process that waits, built and run | `rules`: a process that waits (its first wait and a refusal; the rest is the engine's, on `@23` and in `test_waiting_steps.py`) |
| Versions 2, 3, 4 and 6 still run when pinned | unchanged |

Dropped, with the decision: the ledger beside the package (0246). Changed by the draft the owner accepted: all examples settled in one step became three (`examples_supply`, `examples_routes`, `examples_place`), and `accept` became `owner_acceptance` with a question for each part a no goes back to. Two programs built one after the other is not run on `@24`; the loop's `concurrency: 1` is tested on the package and the loop itself in `test_groups.py`.

One rule had been lost and is back: the owner's request for help with examples at the first approval (slice 2's Log).

2026-12-23. Slice 5, the skill, the design docs and the manual describe the new builder. The skill and §13.8: the builder is added with one confirmation (its programs, its body of work and the start), later builds start in the same body of work, and a second build waits its turn to write; the example steps have their new names, and the approvals, the examples and the end are each one conversation. The manual as listed under *Manual edits*. `test_builder_successor_runs.py` runs what the skill says and reaches the first question with nothing more asked of the owner. The prototype patch is deleted: all of it is in `@24`.

For the owner's trial (criterion 8): build one real process with `@24`.

2026-12-23. All five slices are built, and the full suite is green on `797a980` (3474 passed, 18 skipped). `user-testing`: criterion 8 is the owner's.

2026-12-25. **Accepted by the owner:** "Mark recipe-builder@24 as accepted and then proceed with the remaining slices." The owner did not say whether they had built a real process with it, so criterion 8 rests on this acceptance and not on a build recorded here. For the same reason nothing is claimed under Decision 0248 item 2: the four earlier builder changes stay in `user-testing` until the owner accepts each. The full suite is green on `04db549`, which contains every slice.
