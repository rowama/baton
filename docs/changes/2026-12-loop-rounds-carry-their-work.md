---
id: 2026-12-loop-rounds-carry-their-work
title: "Each round of a review loop amends the previous round's work, and the review can check it against the owner's own brief"
status: in-progress
level: standard
decisions: ["0181", "0186", "0192", "0193"]
touches: [design/recipes.md, design/packets.md, design/runtime.md]
manual: [recipe-sources/recipe-builder.md, recipes/recipe-builder.md]
---

# Each round of a review loop amends the previous round's work, and the review can check it against the owner's own brief

## Request

### Problem

In the owner's recipe-builder run `r_20261119_ee96` (`recipe-builder@7`, baton-recipes, 2026-12-03), round 5 of the shape loop (`shape/x5b12127/i5`) went backwards. The issue report is `issues/2026-12-03-design-rounds-do-not-receive-the-previous-design.md`. Information is missing at three points in a review loop:

1. **The step that runs again doesn't get its own previous work.** The design step's inputs are `profile`, `research`, `context`, `open_findings` and `patterns`. The previous round's design isn't among them. The worker said so: "Earlier attempts' designs were not in this packet, so the stage graph was rebuilt from the profile, research, context and findings". The audit of that rebuilt design reopened four findings that had been marked fixed (F33, F35, F36, F43), and raised seven new ones (F45 to F51) in stages the previous round hadn't been faulted on. Findings name stages and sections that the worker can't see, so "fix these findings" turns into "write it again". Each round costs about 25 minutes. Baton already solves this for a revision (§8.9: `previous/output.json`, "Start from it and change only what the reason calls for"), but not for a loop.
2. **The review can't compare rounds.** The audit gets the new design and the earlier findings with their dispositions (`prior_findings`), but not the design those findings were about. It can't tell a fix from a rewrite, or spot a settled part that regressed.
3. **The review doesn't get the owner's brief.** The audit's inputs are `design`, `document`, `rubric` and `patterns`: no `profile`, `context` or `research`. So when the design says "questions come before plans" (the owner's own words in his eng-process evidence), the auditor can't tell whether that is the owner's word or the designer's guess. The design ledger can't say so either: a `decision` or `assumption` entry is `confirmed` (with `owner_words` from an answer), `researched`, `inferred`, `open` or `excluded`. Nothing records "the owner stated this in an input I was given". Five of the six points in finding F33, which the owner was asked to confirm, restate his own brief.

Decision [0192](../decisions/0192-loop-rounds-carry-the-previous-work.md) (owner, 2026-12-03) settles point 1: built into Baton, automatic, reaching runs already in progress.

Not in this change:
- The owner's answers to a step that asked nothing: change [2026-12-answers-without-a-question](2026-12-answers-without-a-question.md).
- The audit's note that disposition evidence citing the designer's `../result/` files points outside its packet: points 1 and 2 give it the files, and the evidence path mapping is left for a later change if it still bites.

### Acceptance criteria

1. **A round amends the previous round.** In iteration *n* > 1 of a `repeat_until` instance, a step that runs again, is a direct child of the loop group and is not a reviewer (Q1) gets its own accepted result from iteration *n*−1 in its packet: `previous_round/output.json` and `previous_round/artifacts/<name>`, hashed like any packet file. `prior_feedback.previous_round` is `{iteration, attempt, output, artifacts}`, present on the round's first attempt too. `INSTRUCTIONS.md` says to start from that result, keep everything no finding, gate reason or owner answer asks to change, and keep the names findings refer to.
2. **No recipe edit, and old runs included.** It needs no recipe change. A run on `recipe-builder@7` gets it at its next packet build. A step with no accepted result in the previous round (it was skipped there, or it is not iterated) gets nothing, and the packet is otherwise unchanged.
3. **Revision first.** When a step is being revised (§8.9) and is also in a later round, the revision's `previous/` wins and `previous_round` is left out, so the packet holds one base to amend, not two.
4. **Other steps can ask for it (Q2).** The reference `group.previous_iteration.steps.<id>.output[.<path>]` / `group.previous_iteration.steps.<id>.artifacts.<name>` resolves inside a `repeat_until` group to that step's accepted result in the previous iteration. It is `not_applicable` in iteration 1 and when the step has no result there. The loader checks it as it checks `group.steps.<id>` (a sibling in the same group).
5. **recipe-builder 12 (Q3, Q4).** The design step's prompt says how to use `previous_round`. The audit receives the previous design (criterion 4), and the designer's evidence (`profile`, `research`, `context`). The ledger has a status `stated`: the owner said this in an input, with `source {input, quote}`. The audit checks each `stated` entry's quote against its input and treats a matching one as the owner's word. `check-guesses` (Decision [0186](../decisions/0186-builder-asks-not-guesses.md)) passes a `stated` decision as it passes a `confirmed` one.
6. Tests show each criterion: packet tests for 1–3 (an `@7`-shaped recipe with no new inputs included), recipe and packet tests for 4, recipe-builder tests for 5.

### Open questions

Answered by the owner on 2026-12-03, all as suggested ("All as suggested."; Decision [0193](../decisions/0193-loop-rounds-details.md)): Q1, every step that runs again except reviewers; Q2, add the reference; Q3, the audit gets the designer's evidence; Q4, a `stated` status with a quote the audit checks.

## Design

**A later round's base.** `groups.View.previous_result(loc, step_id)` returns the accepted result (`step_passed` / `step_imported`) of `step_id` in the previous iteration of the innermost `repeat_until` frame enclosing `loc`, or `None` in iteration 1 or when there is none (the same lookup `previous_findings` uses: `child_path(frame.at(n-1), step_id)`). `packet.build_packet` asks for it when the step's own frame (`loc.frame`) is a `repeat_until` frame at iteration > 1, the step is in `groups.iterated_ids`, it is not a reviewer (`reviews.is_reviewer`, nor a `~review` path), and no revision is pending (`revision_of`). Steps of a nested group inside the loop are not covered: their instance ids are not tied across rounds. The result is written as `previous_round/output.json` and `previous_round/artifacts/<name><suffix>`, and `prior_feedback.previous_round = {iteration, attempt, output, artifacts}` is set, creating `prior_feedback` at attempt 0 as `answers_earlier` does. `render_instructions` adds "## The previous round": the files, and "start from it; keep everything no finding, gate reason or owner answer asks you to change; keep the names and ids findings refer to; do not rebuild it". `task_digest` already covers `prior_feedback` and the files, so shadow attempts stay matched.

**The reference.** `refs.py` adds `previous_step_output` (`group.previous_iteration.steps.<id>.output[.<path>]`) and `previous_step_artifact` (`….artifacts.<name>`), both group-only. `recipe.py` checks them where it checks `group.previous_iteration.findings` (`ref.previous_iteration_outside_repeat`), and as `group.steps.<id>` is checked (a sibling in the same group, with the artifact declared). `packet._resolve` resolves them through `previous_result`. Missing means `not_applicable`, so declare the input `required: false`.

**recipe-builder 12.** Design step: the prompt says how to use `previous_round`. Audit: new inputs `previous_design` and `previous_document` (the reference, optional), and `profile`, `research` and `context` (as the design step has them). Ledger: `stated` with `source {input, quote}` (schema: `source` required when `stated`). Design prompt: record what the owner said in an input as `stated` with an exact quote, never `inferred`. Audit prompt: check each `stated` quote against its input, treat a match as the owner's word and a mismatch as a finding, and compare with the previous design before calling something new. `recipe_check.check_guesses` passes `stated` decisions. @11 is frozen in `tests/fixtures/recipes/recipe-builder-v11`.

### Doc edits

- `design/recipes.md` §5.2: the new `group.previous_iteration.steps.<id>` reference. §5.4: a later round's steps start from their previous round. §5.7: recipe-builder 12 (the audit's inputs and `stated`).
- `design/packets.md` §7.1: `previous_round/` and `prior_feedback.previous_round`, and the revision-first rule.
- `design/runtime.md` §8.5 (Iteration): what a later round carries.

### Manual edits

- `manual/recipe-sources/recipe-builder.md` (slice 3): each round of design and checking improves the last one rather than starting again, and the checker reads what you wrote in your brief, so you are not asked to confirm what you already said. `manual/recipes/recipe-builder.md` regenerated. Slices 1 and 2 change nothing an owner sees or an administrator configures.

### Decisions

- [0192](../decisions/0192-loop-rounds-carry-the-previous-work.md) (new, accepted): automatic, built in, reaches runs in progress.
- [0193](../decisions/0193-loop-rounds-details.md) (new, accepted): which steps, the reference, the audit's evidence, `stated`.
- [0181](../decisions/0181-first-use-feedback-routing-and-answers.md) item 2 (existing): `answers_earlier` keeps reaching later rounds alongside the previous round's work.
- [0186](../decisions/0186-builder-asks-not-guesses.md) (existing): `check-guesses` and the new `stated` status.

## Plan

### Slice 1: a later round starts from the previous round's work

- **Outcome:** in a loop's later rounds, every step that runs again (reviewers excepted) gets its previous round's accepted result and is told to amend it. No recipe change, and runs in progress get it.
- **Criteria:**
  - A two-step loop (`design`, then a findings `audit`) whose audit fails round 1: the round 2 design packet holds `previous_round/output.json` and its artifact, byte for byte as accepted in round 1, `prior_feedback.previous_round` at attempt 1, and the INSTRUCTIONS section. The round 2 audit packet has none.
  - Round 1, and a step not iterated (before `repeat_from`), get nothing. Packets of recipes without loops are unchanged.
  - A revised step would get `previous/`, not `previous_round/`. Steps inside groups cannot be revised today (`revise.inside_group`), so this is a guard in code, not a tested path.
  - The packet is deterministic (the same state gives the same hash).
- **Effort:** M

### Slice 2: other steps can ask for the previous round by reference

- **Outcome:** `group.previous_iteration.steps.<id>.output[.<path>]` and `.artifacts.<name>` work inside a loop.
- **Criteria:**
  - The loader accepts it inside a `repeat_until` group for a sibling (and a declared artifact), and refuses it outside one, for an unknown step and for an undeclared artifact.
  - It resolves to the previous round's accepted result. It is `not_applicable` in round 1.
- **Effort:** S

### Slice 3: recipe-builder 12, the audit sees the brief and the previous design

- **Outcome:** the audit gets the designer's evidence and the previous design, and the ledger's `stated` entries carry checkable quotes.
- **Criteria:**
  - recipe-builder 12 loads and passes its own package checks. @11 is frozen as a fixture and still loads.
  - `check-guesses` passes a `stated` decision with a source, and refuses `stated` without one (schema).
  - The prompts carry the new rules (prompt tests). A slow run in miniature shows round 2's design packet with `previous_round` and the audit's packet with the brief and the previous design.
- **Effort:** M

## Log

### Slice 1: a later round starts from the previous round's work

- **Commit:** 2026-12-loop-rounds-carry-their-work: Slice 1, a later round starts from the previous round's work
- **Summary:** `groups.View.previous_result(loc, step_id)` finds a step's accepted result in the previous iteration of the innermost `repeat_until` frame. In `packet.build_packet`, `_previous_round_result` uses it for a direct child of the loop group, in iteration 2 or later, that runs again and is not a reviewer, when no revision is pending. The packet gets `previous_round/output.json` and `previous_round/artifacts/<name><ext>`, and `prior_feedback.previous_round {iteration, attempt, output, artifacts}`, present at attempt 0 too. `INSTRUCTIONS.md` gets "## The previous round": amend, keep the names the findings use, don't rebuild. The worker skill (`skills/baton-worker/SKILL.md`) explains `previous_round`. Design: §7.1 (the field, the files, the guard, INSTRUCTIONS), §8.5 (Iteration), §5.4 (Judges). Item ids are not added to the previous round's output: they belong to the current round's expansion. Tests (`tests/test_loop_rounds.py`): a recipe-builder@7-shaped loop gets round 1's output and document byte for byte in round 2, on every attempt of the round. The audit gets none. Round 3 gets round 2's result. A loop without `repeat_from` works too. The packet is deterministic. Packets outside loops are unchanged.
- **Review:** self-review. Criterion 3 (revision first) is a guard only, because `revise` refuses steps inside groups. The plan's criterion now says so.

### Slice 2: other steps can ask for the previous round by reference

- **Commit:** 2026-12-loop-rounds-carry-their-work: Slice 2, other steps can ask for the previous round by reference
- **Summary:** `refs.py` adds `previous_step_output` and `previous_step_artifact` (group-only). `recipe.py` (`_check_previous_step_ref`) requires the reference's own group to have `repeat_until` (`ref.previous_iteration_outside_repeat`) and the step to be in that group (`ref.unknown_step`), and checks the artifact and the output path as for a sibling. `packet._resolve` resolves both through `View.previous_result`. They are `not_applicable` in round 1, or when the step has no accepted result or no output there. Design: §5.2's table. Tests: the grammar (`tests/test_refs_and_vocab.py`); the loader accepting it in a loop and refusing an unknown step, an unknown artifact, a `foreach`-only group and the top level; resolution of the output, a path into it and the artifact in round 2, all `not_applicable` in round 1 (`tests/test_loop_rounds.py`).
- **Review:** self-review, clean.

### Slice 3: recipe-builder 12, the audit sees the brief and the previous design

- **Commit:** 2026-12-loop-rounds-carry-their-work: Slice 3, recipe-builder 12, the audit sees the brief and the previous design
- **Summary:** recipe-builder version 12; @11 frozen in `tests/fixtures/recipes/recipe-builder-v11`. The audit's new inputs: `previous_design` and `previous_document` (the slice 2 reference, optional), `profile` (required), `research` and `context`. All five schemas that carry the ledger (`design_out`, `ledger`, `ledger_file`, `profile_out`, `research_out`) have the status `stated` and a `quote` field; `source` and `quote` are required non-empty when the status is `stated`. Design prompt: amend `previous_round`, keeping the stage ids and headings findings name; record what the owner said in an input as `stated` with `source` and an exact `quote`, and a conclusion as `inferred`. Audit prompt: find each `stated` quote in its input and treat a match as the owner's word (a missing quote or an overclaim is `high`); compare with the previous design, so a settled part that went backwards is a finding. `recipe_check`: `stated` is a status. `ledger_problems` refuses `stated` without its input and quote. A discovery record's decision may be `confirmed` or `stated` (`_owners_word`). `guessed_choices` (check-guesses) passes a `stated` decision with its input and quote, and treats one without them as a guess. Design: §5.7 "Rounds that amend, and the owner's word checked". Manual: `recipe-sources/recipe-builder.md` (what you already said is not asked again; a later round fixes the same design), with `recipes/recipe-builder.md` regenerated. Tests: `tests/test_recipe_check.py` (`stated` passes with its input and quote and fails without either, in all three checks; the guess message offers `stated`); `tests/test_recipe_builder.py` (the audit's inputs, the prompts, the five schemas, @11 frozen); `tests/test_recipe_builder_runs.py` (slow: in the standard run's round 2, the design packet holds round 1's design and the INSTRUCTIONS section, and round 2's audit has the brief and the previous design, which are `not_applicable` in round 1).
- **Review:** self-review. The red run of `00985b4` (a docs-only commit) was two timing tests, `test_harness_tools` and `test_real_use`'s multi-slice work item. They timed out while three full suites and a quick gate ran at once, and both pass when run alone. No code to repair. Slice 3's full run (`5f7375a`) was red in two slow tests that still expected the old behaviour: the discovery check's message (it now offers `stated`), and "the audit gets no `context`" (it now does, by Q3). Both are updated in the repair commit "2026-12-loop-rounds-carry-their-work: repair Slice 3, two slow recipe-builder tests expect @12".
