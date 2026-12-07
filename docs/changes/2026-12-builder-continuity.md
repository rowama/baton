---
id: 2026-12-builder-continuity
title: "Recipe builder finds whether a process is terminal, a feeder or continuing, and designs what each run hands to the next"
status: proposed
level: major
decisions: ["0195", "0196", "0186", "0161", "0155"]
touches: [design/recipes.md]
manual: []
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
4. **Concurrency, per standing record.** For each standing record, the design chooses `reconcile`, `serialize` or `append`, with a reason. Where the choice is obvious (an append-only log is `append`), the builder decides and says why. Where it is not, it is an owner decision with a very good executive brief: what each option means for this record, an example of two runs updating it at once under each, what each costs, and the recommendation (Decision 0195, item 4). The brief uses the question format of the day: change `2026-11-layered-questions`'s `brief` when that has landed, otherwise `why`, `best_guess` and `options` written to the same standard.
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
10. **A new version.** `recipe-builder@13`. Version 12 is kept as a test fixture under `tests/fixtures/recipes/recipe-builder-v12`, like the earlier versions.
11. **Manual and design are current.**

### Open questions

Each has a suggested answer, assumed until the owner decides.

1. **Ask about continuity always, or only when unclear?** *Suggested:* always, as a `decision` with the builder's recommendation, folded into the one approval `profile` already asks for (the goal and the ratings), as one more line there, not a separate question. A quick guided run (`approach: quick`) is not asked: it writes one document and designs nothing. If the owner's words signal that the work carries on from job to job, that is a reason to recommend the full process. *Rationale:* the guess gate refuses an inferred `decision` anyway. A wrong answer changes the whole shape of the process, so it is worth one line in an approval the owner already gives.
2. **Where truth checks run.** *Suggested:* as gates on the step that produces the record (a review gate, or a script gate running a program), so Baton's existing gate machinery reports them. A `program` truth check is a program like any other, so it is held to the run's `software` rating: at `software: none` the builder uses `review` instead and raises the usual `rating_signal`. *Rationale:* no new mechanism, the check sits next to the update it judges, and the software ceiling means what it says.
3. **The software recipe now in progress (`r_20261205_c5e1`, on `recipe-builder@12`).** *Suggested:* it carries on. The owner's light-A answer is designed with today's pieces (standing records as optional `project_inputs` roles and fixed publish targets). Once this change lands, the software recipe is brought onto the contract by a follow-up builder run or a reviewed edit logged in `2026-11-software-recipe`. *Rationale:* the light-A design maps onto the contract almost one to one, and pausing the run would wait on a major change. The handoff contract has landed, so a hand-edit to `continuity: continuing` and `project_outputs` is small.
4. **Feeders and `related_parts`.** `profile` already splits an idea into related parts and writes what each hands to the next into the `process_plan`. *Suggested:* when the owner picks separate processes, a part whose output another part uses is a feeder. Each hand-over in the plan gets a role name, and a later build of either part uses that name, so feeder and consumer meet by name (Decision 0195, item 6) with no binding to confirm. *Rationale:* the plan is already the record a later run reads. Naming the roles there is the cheapest way to make roles meet across recipes.
5. **Recipe-builder's own continuity.** *Suggested:* `recipe-builder@13` declares nothing new about itself. Its plans and guides keep their per-run paths. *Rationale:* each builder run makes a new recipe. The plan file is already found by path. Making the builder continuing would bind a standing record into every run for no gain.

Question 4 of the first draft (order of work) is settled: `2026-12-handoff-contract` is done, so `generate` can write every key the loader knows.

## Design

### Shape

- **`profile`:** a continuity `decision` entry and its question, with examples in the owner's terms.
- **`design`:** a `handoff` section in `design_out` listing each record `{role, holds, standing, produced_by, truth {level, reason}, concurrency {strategy, reason, owner_decision?}, establish}`, an `adoption {needs, reason}` field, and `reads [{role, from_kind}]`. The design document's owner section explains, in plain words, what each run leaves for the next.
- **`audit`:** the new readiness checks (criterion 7).
- **`generate`:** writes the format keys from the handoff section (criterion 8).
- **`static/patterns.md`:** the continuity section (criterion 9).

### Doc edits

- `design/recipes.md` §5.7 (recipe-builder): `@13`. Continuity in the profile. The handoff section of the design, and its audit checks. What `generate` writes. A paragraph on the frozen `@12`.

### Manual edits

To be listed when the Request and Design are approved. Expected: `recipe-sources/recipe-builder.md`, `recipes/recipe-builder.md` (the builder now asks whether the process is used once, feeds others, or continues, and what each run leaves behind), `admin/recipes-and-vendoring.md`.

### Decisions

- [0195](../decisions/0195-continuity-and-handoff.md) (accepted): the terminology and the division of enforcement.
- [0196](../decisions/0196-handoff-contract-details.md) (accepted): the handoff contract's details, including workspace-written records (Q8) and skipped producers (Q9).
- [0186](../decisions/0186-builder-asks-not-guesses.md): owner decisions are asked, not guessed.
- [0161](../decisions/0161-ai-delegates.md): delegation marks, which also apply to an owner decision on a record's truth or concurrency.
- [0155](../decisions/0155-recipe-builder-builds-software.md): programs, which truth checks may be.
- The open questions above become one record when the owner answers them.

## Plan

Proposed slices, refined once the Request and Design are approved.

### Slice 1: continuity in the profile and the patterns

- **Outcome:** the builder asks and records whether a process is terminal, a feeder or continuing.
- **Criteria:** the profile's question and ledger entry; the guess gate refuses it while inferred; the patterns section.
- **Effort:** S

### Slice 2: the handoff in the design and the audit

- **Outcome:** a continuing design lists its records with truth, concurrency and establish rules, and the audit fails one that leaves any out.
- **Criteria:** `design_out`'s handoff section; the readiness checks; an owner brief for a non-obvious concurrency choice.
- **Effort:** M

### Slice 3: generating the contract, and `@13`

- **Outcome:** `generate` writes a continuing recipe that `baton recipe check` accepts and that hands over across runs.
- **Criteria:** a generated fixture recipe run three times with no publish conflict, and once on a project without its records; `@12` kept as a fixture; the manual.
- **Effort:** M

## Log
