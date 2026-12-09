---
id: 2026-12-builder-continuity
title: "Recipe builder finds whether a process is terminal, a feeder or continuing, and designs what each run hands to the next"
status: user-testing        # ON HOLD (owner, 2026-12-08): its profile question is to be replaced; see docs/catchall/project-continuity-and-recipe-upgrades.md
level: major
decisions: ["0195", "0196", "0203", "0198", "0184", "0186", "0161", "0155"]
touches: [design/recipes.md]
manual: [recipe-sources/recipe-builder.md, recipes/recipe-builder.md, admin/recipes-and-vendoring.md, reference/commands.md]
---

# Recipe builder finds whether a process is terminal, a feeder or continuing, and designs what each run hands to the next

## Request

### Problem

Decision [0195](../decisions/0195-continuity-and-handoff.md) splits the work of a handoff between runs. Baton enforces its shape (change [2026-12-handoff-contract](2026-12-handoff-contract.md)). The recipe decides what the handoff holds and whether its truth is enforced. Today recipe-builder does neither:

- **Continuity is never characterized.** `profile` rates size (`approach`) and software (`software`), and finds generality (the rung). It never asks whether the process is used once, feeds other processes, or carries a body of work forward from run to run. In run `r_20261119_ee96` this surfaced only as a scope question late in design. The owner deferred it ("Leave build-to-build handoffs out of this design for now."), then noted it had to be solved. In run `r_20261205_c5e1` it reached the owner from research, framed as software-specific.
- **No designed handoff.** `design` has no place for the records a run leaves behind: what each holds, which work updates it, how its truth is checked, what happens when two runs update it at once, and how it is first established on a project that predates it.
- **No adoption judgment.** Baton's adoption is generic (§11). Whether a recipe needs its own first-contact activity, a crosswalk, or nothing beyond Baton's adoption is never decided.
- **No audit check.** The readiness rubric has nothing to catch a continuing process whose records have no producer, no update rule or no establish path.

### Acceptance criteria

1. **Continuity in the profile.** `profile` records the process's continuity (`terminal`, `feeder` or `continuing`) as a `decision` ledger entry. It is put to the owner in their terms, with an example of each ("a one-time report", "a plan other work builds on", "a product you keep improving"), and the builder's recommendation. A process can be a feeder and continuing at once. The recipe then declares `continuing` and marks its feeder outputs. Because it is a `decision`, the design's guess check (Decision [0186](../decisions/0186-builder-asks-not-guesses.md)) refuses it while it is still only `inferred`.
2. **The handoff records in the design.** For a feeder or continuing process, `design` lists each record handed on: its role name, what it holds in the owner's terms, which work produces or updates it, whether it is standing (one living document updated by every run) or per run, and which records the process reads from other processes (by role).
3. **Truth, per record.** For each record, the design states how its truth is checked: `shape` (Baton's checks only), `review` (an independent reviewer compares it with the work), or `program` (a program checks it against the work, for example every reference resolves), each with a reason. Rule of thumb, written into `patterns.md`: a record that later work acts on without re-checking needs more than shape. Where the choice is consequential and not obvious, it is an owner decision with a brief.
4. **Concurrency, per standing record.** For each standing record, the design chooses `reconcile`, `serialize` or `append`, with a reason. Where the choice is obvious (an append-only log is `append`), the builder decides and says why. Where it is not, it is an owner decision with a very good executive brief: what each option means for this record, an example of two runs updating it at once under each, what each costs, and the recommendation (Decision 0195, item 4). The question uses the packet's question rules (Decision [0198](../decisions/0198-layered-questions.md)): the `brief` explains the choice for this record and gives the recommendation. Each option's `means` holds what that strategy does to this record, with its example of two runs updating it at once, so the brief stays within its length.
5. **Establishing and adoption.** For a continuing process, the design includes how each standing record is first established on a project that has none, proportional to the run's ratings where the recipe has axes (a few lines for the smallest job, fuller at the top). It also states whether the recipe needs anything beyond Baton's generic adoption (a crosswalk for a known prior process, or nothing), with a reason. A specific adoption activity is the builder's call, confirmed by the owner when it changes the process.
6. **Updating the records is part of finishing the work.** For a continuing process, every run's design either updates each standing record or declares it unchanged with a reason. Where a record's truth level is `review` or `program`, that check comes before the run's last owner acceptance, so a stale or wrong record is caught while the work is fresh.
7. **Audited.** The readiness rubric gains checks, each `high`:
   - continuity is confirmed by the owner;
   - every standing record has a producer, an update or unchanged rule, a truth level with a reason, a concurrency strategy, and an establish path;
   - every record the process reads from another process names its role;
   - a process that says it is continuing hands on at least one standing record;
   - no standing record's only producer can be skipped by a rating, unless the design says why that is acceptable (Decision [0196](../decisions/0196-handoff-contract-details.md), Q9: Baton then records it unchanged).
8. **Generated.** `generate` writes `continuity`, `project_outputs` (with `standing` and `concurrency`), the matching `project_inputs`, the establish activities with `when_unbound`, the fixed publish targets (or `from: steps.<id>.workspace: <path>` for a record a coding step writes in place, 0196 Q8), and the truth checks as gates. `baton recipe check` passes on the result.
9. **Patterns.** `static/patterns.md` gains a section on continuity: the three kinds, handoff records, truth levels, concurrency strategies, and establishing a record.
10. **A new version.** `recipe-builder@15`. Version 14 is kept as a test fixture under `tests/fixtures/recipes/recipe-builder-v14`, like the earlier versions (Decision 0198, item 9, gives this change the next version).
11. **Manual and design are current.**

### Open questions

Decided 2026-12-07, all as suggested: Decision [0203](../decisions/0203-builder-continuity-details.md). The owner approved the Request and the Design the same day.

1. **How continuity is asked.** The ratings approval after `profile` is built by Baton's runtime (§5.5), so a recipe can't add a line to it. *Suggested:* `profile` always records continuity as an `inferred` `decision` and asks it as an open question on its completed result (Decision [0184](../decisions/0184-answers-outside-a-blocked-step.md)). The question has a `brief` with the builder's recommendation, and the three options each have `means` with the owner-terms example ("a one-time report", "a plan other work builds on", "a product you keep improving"). The Director offers open questions the next time it talks with the owner, which is the ratings approval, so the owner meets both together. `design`'s guess gate refuses the entry while it is still `inferred`, so the question is always answered before design. A quick guided run (`approach: quick`) is not asked, because it designs nothing. If the owner's words signal that the work carries on from job to job, that is a reason to recommend the full process. *Rationale:* a wrong answer changes the whole shape of the process. Asked at the same moment as the ratings, it costs one quick answer, it needs no change to Baton's core, and it doesn't stop `profile` from finishing.
2. **Where truth checks run.** *Suggested:* as gates on the step that produces the record (a review gate, or a script gate running a program), so Baton's existing gate machinery reports them. A `program` truth check is a program like any other, so it is held to the run's `software` rating: at `software: none` the builder uses `review` instead and raises the usual `rating_signal`. *Rationale:* no new mechanism, the check sits next to the update it judges, and the software ceiling means what it says.
3. **The software recipe now in progress (`r_20261205_c5e1`, on `recipe-builder@12`).** *Suggested:* it carries on, if it has not finished already. The owner's light-A answer is designed with today's pieces (standing records as optional `project_inputs` roles and fixed publish targets). Once this change lands, the software recipe is brought onto the contract by a follow-up builder run or a reviewed edit logged in `2026-11-software-recipe`. *Rationale:* the light-A design maps onto the contract almost one to one, and pausing the run would wait on a major change. The handoff contract has landed, so a hand-edit to `continuity: continuing` and `project_outputs` is small.
4. **Feeders and `related_parts`.** `profile` already splits an idea into related parts and writes what each hands to the next into the `process_plan`. *Suggested:* when the owner picks separate processes, a part whose output another part uses is a feeder. Each hand-over in the plan gets a role name, and a later build of either part uses that name, so feeder and consumer meet by name (Decision 0195, item 6) with no binding to confirm. *Rationale:* the plan is already the record a later run reads. Naming the roles there is the cheapest way to make roles meet across recipes.
5. **Recipe-builder's own continuity.** *Suggested:* `recipe-builder@15` declares nothing new about itself. Its plans and guides keep their per-run paths. *Rationale:* each builder run makes a new recipe. The plan file is already found by path. Making the builder continuing would bind a standing record into every run for no gain.

Question 4 of the first draft (order of work) is settled: `2026-12-handoff-contract` is done, so `generate` can write every key the loader knows.

## Design

### Shape

- **`profile`:** a continuity `decision` entry and its open question (`brief`, and `means` per option with examples in the owner's terms).
- **`steps.<id>.answers` (§5.2):** a reference giving a later step the owner's confirmed answers to an earlier step's questions, so `design` and `audit` hear the continuity answer given beside the ratings (0203, Q1 amended).
- **`design`:** a `handoff` section in `design_out` listing each record `{role, holds, standing, produced_by, truth {level, reason}, concurrency {strategy, reason, owner_decision?}, establish}`, an `adoption {needs, reason}` field, and `reads [{role, from_kind}]`. The design document's owner section explains, in plain words, what each run leaves for the next.
- **`audit`:** the new readiness checks (criterion 7).
- **`generate`:** writes the format keys from the handoff section (criterion 8).
- **`static/patterns.md`:** the continuity section (criterion 9).

### Doc edits

- `design/recipes.md` §5.2: the `steps.<id>.answers` reference.
- `design/recipes.md` §5.7 (recipe-builder): `@15`. Continuity in the profile. The handoff section of the design, and its audit checks. What `generate` writes. A paragraph on the frozen `@14`.

### Manual edits

To be listed when the Request and Design are approved. Expected: `recipe-sources/recipe-builder.md`, `recipes/recipe-builder.md` (the builder now asks whether the process is used once, feeds others, or continues, and what each run leaves behind), `admin/recipes-and-vendoring.md`.

### Decisions

- [0195](../decisions/0195-continuity-and-handoff.md) (accepted): the terminology and the division of enforcement.
- [0196](../decisions/0196-handoff-contract-details.md) (accepted): the handoff contract's details, including workspace-written records (Q8) and skipped producers (Q9).
- [0186](../decisions/0186-builder-asks-not-guesses.md): owner decisions are asked, not guessed.
- [0161](../decisions/0161-ai-delegates.md): delegation marks, which also apply to an owner decision on a record's truth or concurrency.
- [0155](../decisions/0155-recipe-builder-builds-software.md): programs, which truth checks may be.
- [0198](../decisions/0198-layered-questions.md): the packet's question rules (`brief`, `means`), which the continuity question and every owner decision on a record use.
- [0184](../decisions/0184-answers-outside-a-blocked-step.md): open questions on a completed result, which carry the continuity question.
- [0203](../decisions/0203-builder-continuity-details.md) (accepted): the answers to Q1–Q5.

## Plan

Three slices. The version moves to `@15` in Slice 1, with `@14` frozen as a fixture, so every later slice edits `@15`.

### Slice 1: continuity in the profile, the plan's role names, and the patterns

- **Outcome:** the builder records whether a process is terminal, a feeder or continuing, and asks the owner beside the ratings. It names the roles a split idea's parts hand to each other.
- **Criteria:**
  - `recipe-builder@15`; `@14` kept under `tests/fixtures/recipes/recipe-builder-v14` and still loads.
  - `profile_out` carries `continuity {kinds, recommended, reason}` (`kinds` a non-empty subset of `terminal`, `feeder`, `continuing`; `terminal` alone) for a full process, and none for a quick run; the profile prompt says to record it as an `inferred` `decision` and ask it as an open question with `brief` and `means` (criterion 1, 0203 Q1).
  - `steps.<id>.answers` (§5.2; 0203, Q1 amended): parsed, held to an ancestor via `depends_on`, and resolved to the owner's answers at or under the step (`not_applicable` with none). `design` and `audit` read `steps.profile.answers`, and the design prompt records an answered entry `confirmed`.
  - `baton recipe check-guesses` refuses a design result whose continuity entry is still `inferred` (the existing gate, shown on a continuity entry).
  - The profile prompt names each hand-over in the `process_plan` by role (0203 Q4).
  - `static/patterns.md` gains the continuity section (criterion 9): the three kinds, handoff records, truth levels, concurrency strategies, establishing a record.
  - Manual: `recipes/recipe-builder.md` (the new question) and `recipe-sources/recipe-builder.md` (rebuilt).
- **Effort:** M

### Slice 2: the handoff in the design, and the audit

- **Outcome:** a feeder or continuing design lists its records with producer, truth, concurrency and establish rules, and both the design's check and the audit fail one that leaves any out.
- **Criteria:**
  - `design_out` gains `handoff {records [{role, holds, standing, produced_by, update, truth {level, reason}, concurrency? {strategy, reason, owner_decision?}, establish?}], reads [{role, from}], adoption {needs, reason}}`, required for a feeder or continuing process; a standing record must have `concurrency` and `establish` (criteria 2–5).
  - The schema refuses a feeder or continuing design with no records, a continuing one with no standing record or no `adoption`, and a standing record without `concurrency` or `establish`. `baton recipe check-handoff --result`, a gate after `check-guesses`, refuses what the schema can't see: a producer that is not a stage, a role named twice, a `program` truth check at `software: none`, and an owner's choice naming no `decision` entry (criterion 7, 0203 Q2). Design stages carry no ratings, so a producer that can be skipped is judged by the audit here (`skippable_reason`, check 36) and checked mechanically on the generated recipe in Slice 3 (0196 Q9).
  - The design prompt: truth levels with the rule of thumb, concurrency chosen or asked with a `brief` and per-option `means`, establishing in proportion to the ratings, updating each record or declaring it unchanged as part of finishing, the truth check before the last owner acceptance (criteria 3–6).
  - `static/readiness.md` gains the five checks of criterion 7, each `high`.
  - Manual: `recipe-sources/recipe-builder.md` (what the design now says each run leaves for the next; `recipes/recipe-builder.md` rebuilt); `admin/recipes-and-vendoring.md` and `reference/commands.md` (`check-handoff`).
- **Effort:** M

### Slice 3: generating the contract

- **Outcome:** `generate` writes a continuing recipe that `baton recipe check` accepts and that hands over across runs.
- **Criteria:**
  - The generate prompt writes `continuity`, `project_outputs` (`standing`, `concurrency`, both `from` forms), the matching `project_inputs`, establish steps with `when_unbound`, and truth checks as gates on the producing step (criterion 8). It copies the design's `continuity` and `handoff` into the ledger file, and `baton recipe check --require-handoff` holds the package to them. That includes a standing record's producer that can be skipped with no `skippable_reason` (0196, Q9).
  - A generated fixture recipe passes `baton recipe check`, runs three times with no publish conflict, and once on a project without its records.
  - `design/recipes.md` §5.7 brought up to date (`@15`, and a paragraph on the frozen `@14`).
  - Manual: `admin/recipes-and-vendoring.md` (writing a continuing recipe with the builder), `recipe-sources/recipe-builder.md` (rebuilt).
- **Effort:** M

## Log

### Slice 1: continuity in the profile, the plan's role names, and the patterns

- **Commit:** `2026-12-builder-continuity: Slice 1, continuity in the profile, the plan's role names, and the patterns`
- **Summary:** `recipe-builder@15` (`@14` frozen in `tests/fixtures/recipes/recipe-builder-v14`).
  - `profile_out` gains `continuity {kinds, ledger_id, reason}`. It is required for a full process, an object unless an existing recipe covers the job, and null for a quick run; `terminal` stands alone. Related parts gain `roles [{role, holds}]`.
  - The profile prompt's new section 6a records continuity as an `inferred` `decision` and always asks it as an open question with `brief` and `means`. Section 6 names each hand-over in the plan by role.
  - Building Q1 showed that an open question's answer reaches only the step that asked it, so the design would have asked again. The owner chose a new reference (0203, Q1 amended): `steps.<id>.answers` (`refs.py`, `recipe.py`, `packet.py`; §5.2), the owner's confirmed answers at or under a step, as `{step, attempt, id, ask, answer, owner_words, request, at}`. `design` and `audit` read `steps.profile.answers`. The design prompt records an answered entry `confirmed`, and the audit checks its words against them.
  - `static/patterns.md` gains shape 11, what a run hands to the next.
  - §5.7 has the `@15` paragraph. The manual's `recipe-sources/recipe-builder.md` gains the question and "Work that carries on" (`#continuity`); `recipes/recipe-builder.md` is rebuilt.
  - Tests: `tests/test_builder_continuity.py` covers the reference (parse, ancestor check, resolution in a run, `not_applicable` with none), `@15` and `@14`, the design and audit inputs, the profile schema's continuity and roles, the guess check on a continuity entry, and the prompts and patterns. The builder tests' profile outputs carry `continuity` and name `@15`.
- **Review:** self-review; no independent review for a slice of prompts, a schema and one reference kind.
- **Accepted:** not yet; the owner tries the change at `user-testing`.

### Slice 2: the handoff in the design, and the audit

- **Commit:** `2026-12-builder-continuity: Slice 2, the handoff in the design, and the audit`
- **Summary:**
  - `design_out` gains `continuity` (as the owner confirmed it) and `handoff {records, reads, adoption}`, both required. The schema holds a terminal process to no records, a feeder or continuing one to at least one record, a continuing one to a standing record and an `adoption`, a standing record to `concurrency` and `establish`, and an owner's concurrency to its ledger entry.
  - `baton recipe check-handoff --result` (`recipe_check.handoff_problems`, `check_handoff_result`; `cli.py`) is a design gate after `check-guesses`. It reads the run's `software` rating from its record. `check_guesses_result` now shares the result reader with it.
  - The design prompt gains "What each run hands to the next". Readiness checks 32 to 36 are each `high`.
  - Docs: §5.3 (`check-handoff`), the §5.7 table and paragraph, §13 (the CLI-only helpers). Manual: `recipe-sources/recipe-builder.md` (what each job leaves for the next, kept true, two jobs at once, setting up), `admin/recipes-and-vendoring.md` (`check-handoff`); `recipes/recipe-builder.md`, `reference/commands.md` and `anchors.yaml` regenerated.
  - Tests: `tests/test_builder_continuity.py` covers the schema's terminal, feeder and continuing cases and each required rule of a standing record; `handoff_problems` case by case; the gate's place; and the prompt and rubric. `tests/test_recipe_builder_runs.py` has a continuing design whose record names a missing stage: the gate sends it back, and the next attempt passes. The builder tests' design outputs carry a terminal `continuity`, its confirmed entry and `handoff: null`, all left out for pinned versions. Two tests that counted the design's gates now count `check-handoff` too.
- **Review:** self-review.
- **Accepted:** not yet.

### Slice 3: generating the contract

- **Commit:** `2026-12-builder-continuity: Slice 3, generating the contract`
- **Summary:**
  - The generate prompt's new item 8 writes the format's keys from the design's handoff, and the ledger file now carries `continuity` and `handoff` (`ledger_file.json`).
  - `recipe_check.package_handoff_problems` (`baton recipe check --require-handoff`, in `cli.py`) holds the package to the design. It checks:
    - continuity, and each record's `project_outputs` role, producing step, standing and concurrency;
    - standing roles read as `project_inputs`;
    - an establishing `when_unbound` node;
    - `review` and `script` gates for the truth levels;
    - skippable producers without a reason;
    - roles the design lacks, and `reads`.

    `generate`'s gate passes the new flag.
  - The fixture `tests/fixtures/recipes/garden-log` is a continuing recipe as `generate` would write it, with its ledger file.
  - Docs: §5.3 (what `--require-handoff` checks) and §5.7 (the `generate` row and the `@15` paragraph). Manual: `admin/recipes-and-vendoring.md`, `recipe-sources/recipe-builder.md`; `recipes/recipe-builder.md` and `reference/commands.md` rebuilt.
  - Tests (`tests/test_builder_continuity.py`):
    - the fixture loads, passes the check and matches the ledger file schema;
    - each rule fails on a mutated copy (13 cases);
    - a skippable producer passes with the design's reason, and an older ledger file needs no handoff;
    - the generate gate and prompt;
    - the fixture runs on a project without its log (survey, first log, the owner's check), then three times in all with no publish conflict: a second season reads it without asking and adds to it, and a third leaves it unchanged with a reason.

    The builder runs tests' ledger files carry a terminal continuity, and the test of the generate gate names the new flag.
- **Review:** self-review.
- **Accepted:** not yet.

### On hold (owner, 2026-12-08)

The owner stopped user testing at the profile's continuity question. "Feeder" reads as a producer, so it is ambiguous for a run that consumes, and a process can combine carrying work forward, consuming and producing in more ways than "both" covers. The direction under discussion (`docs/catchall/project-continuity-and-recipe-upgrades.md`) moves the choice of which records apply from the recipe to the project's use of it (a workstream), with producer and consumer naming the two sides of a handoff. The Baton-side contract (2026-12-handoff-contract) carries forward. This change stays built but is not accepted; its profile question and the recipe-level `continuity` declaration are expected to be replaced.
