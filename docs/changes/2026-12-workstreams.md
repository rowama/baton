---
id: 2026-12-workstreams
title: "A project names its bodies of work as workstreams, and each workstream selects which of its recipe's records it maintains, supplies and reads"
status: user-testing
level: major
decisions: ["0204", "0205", "0206", "0208", "0211", "0195", "0196", "0142", "0143"]
touches: [principles.md, design/layouts.md, design/recipes.md, design/runtime.md, design/persistence.md, design/director-interface.md, design/adoption-and-framing.md, design/packets.md, design/versioning.md]
manual: [admin/recipes-and-vendoring.md, admin/project-settings.md, admin/director-commands.md, reference/commands.md, reference/project-settings.md, reference-notes.yaml, context.yaml, anchors.yaml, user/start-with-a-goal.md, user/check-on-your-work.md, recipe-sources/baton-frame.md, recipes/baton-frame.md]
---

# A project names its bodies of work as workstreams, and each workstream selects which of its recipe's records it maintains, supplies and reads

## Request

### Problem

The handoff contract ([2026-12-handoff-contract](2026-12-handoff-contract.md), done) lets a recipe declare `continuity: terminal | feeder | continuing` and the records each run hands on (`project_outputs`). The declaration is fixed in the recipe, so every project that uses that version owes the same records. Owner testing of [2026-12-builder-continuity](2026-12-builder-continuity.md) stopped there (on hold since 2026-12-08). The discussion that followed is in [the white paper](../catchall/project-continuity-and-recipe-upgrades.md), [the response](../catchall/project-continuity-and-recipe-upgrades-response.md) and [version 2](../catchall/project-continuity-and-recipe-upgrades-v2.md). It found:

- **The labels can't express real uses.** Carrying work forward, consuming and producing vary independently: a one-time report consumes a study; a maintained personal app carries decisions forward and supplies nothing; firmware does all three. *Feeder* reads as a producer, so a consuming run has no clear label.
- **A one-time job pays for maintenance it doesn't need.** An optional input can be left unbound, but nothing lets a project switch off a continuing recipe's standing records. A disposable utility built with the software recipe would still update an architecture record every run.
- **One recipe, several bodies of work.** A device project may use the one software recipe for firmware, a companion app and a diagnostic utility. Continuity binding finds a standing record by its resolved path, so two bodies of work on the same recipe would share one history ([documents.py](../../src/baton/documents.py)). Producer suggestions group by recipe id and leave out the consumer's own recipe, so the app can't discover the firmware's protocol ([handoff.py](../../src/baton/handoff.py)).
- **Nothing names the body of work.** A recipe is too broad, a run lasts one job, and a framing part belongs to one framing run.

Decisions [0204](../decisions/0204-workstreams.md), [0205](../decisions/0205-records-selected-per-workstream.md) and [0206](../decisions/0206-coordination-stops-at-reporting.md) settle the direction. This change builds the Baton side. Recipe-builder's side is [2026-12-builder-workstreams](2026-12-builder-workstreams.md). Bundles (codebases, manuscripts) are [2026-12-bundles](2026-12-bundles.md).

### Acceptance criteria

1. **Workstreams exist.** A project records its workstreams. Each has a stable id, a display name in the owner's terms, the recipe (and approved version) it uses, its active records, its standing bindings and its path settings. Its configuration changes only through a recorded owner decision.
2. **Each run belongs to one workstream** and pins that workstream's configuration when it starts. A later configuration change never alters a started run. A run started without one gets an implicit workstream that the owner never has to name, until the owner wants a later job to inherit from it or other work to consume from it (Q2).
3. **Recipes offer records.** A recipe declares each record it can maintain, consume or supply as intrinsic or optional, with a default, and may declare `requires:` between records. A recipe with today's `continuity` and `project_outputs` keys loads unchanged, read under the migration rule (Q3).
4. **Inactive costs nothing.** A step, group or gate conditioned on a record (`for:`) is skipped when the run's workstream leaves that record inactive, by the same machinery as `applies_to` (§5.5). An inactive output is never required at close. An inactive input is never waited on.
5. **Active is enforced.** An active record is held to the handoff contract exactly as a declared one is today: standing roles bound at start, establishing a missing one, update or `unchanged` at close, no lost update, the concurrency strategy.
6. **Self-contained records.** The package check (§5.3) verifies that each optional record brings what it needs (its producer, its conditioned work and gates, the records it `requires:`), and that no unconditioned step depends on an optional record's output. Recipe-builder's audit checks that a gate conditioned on a record never also carries checks of shared work (a matter of the rubric's content, which the loader cannot read).
7. **Separate histories.** Two workstreams never resolve the same standing record path. A configuration that would is refused, naming both.
8. **Producers are found by workstream.** Framing, `next`, `status` and the Director suggest producers by workstream and role, including workstreams on the same recipe as the consumer. A suggestion is still a hint unless a standing binding applies: a workstream's input bound to another workstream's output binds that output's latest accepted version at each run's start (Q5).
9. **Continuity is shown, not declared.** `status`, `board`, `documents()` and the process plan describe each workstream from its active records (continuing, producer, consumer, terminal) in the owner's terms.
10. **The Director speaks the subject's language.** The Director's skill and labels never put *workstream* in front of the owner. They use the project's own name for each body of work (Decision 0204).
11. **Coordination stops at reporting.** A producer's newer version is shown to each consumer workstream with the version it used. Nothing starts, rebinds or reopens because of it (Decision 0206).
12. **Manual and design are current.** The concept budget (§2) gains *workstream*.

### Open questions

Decided 2026-12-09, all as suggested: Decision [0208](../decisions/0208-workstreams-details.md). The criteria and the Design include the answers. The questions are kept as asked, for their rationale.

1. **Where workstream configuration lives.** *Suggested:* a `workstreams:` block in `project.yaml`, changed only through a recorded owner decision, pinned at run start like project policy. *Rationale:* Decision [0143](../decisions/0143-project-policy.md) already does exactly this for policy; configuration that controls must be deterministic and committed.
2. **When an implicit workstream gets a name.** *Suggested:* a run started with no workstream gets an implicit one of its own. The first time the owner wants a later job to inherit from it, or another body of work to consume from it, the Director proposes a name in the subject's terms and records the workstream. *Rationale:* a standalone job configures nothing (Decision 0205 item 7). Naming happens only when it becomes useful.
3. **Migration of today's declarations.** *Suggested:* today's `continuity` and `project_outputs` keys keep loading. A recipe that declares them is read as offering those records with every declared record active by default. An existing project's runs on such a recipe are placed in one workstream with those records active. *Rationale:* an existing standing record must never silently become inactive. No catalog recipe declares these keys today, only test fixtures, so the cost is small now and grows later.
4. **When activation changes take effect.** *Suggested:* the Director recommends activating a record when it first matters, the owner confirms, and the change applies from the next run of that workstream. Within a run, only today's late binding of an input is allowed. *Rationale:* a run keeps the obligations it started with (as policy, Decision 0143 B3). Late activation mid-run would change what earlier steps should have done.
5. **Standing bindings across workstreams.** *Suggested:* a workstream's configuration may bind one of its input roles to another workstream's output role ("the app reads the device protocol from the firmware"). Confirmed once by the owner, it then binds that output's latest accepted version at each run's start, recorded with `bound_by: workstream`, and the owner can still rebind. *Rationale:* asking every app run to confirm the protocol's source is the friction 0196 Q1 removed for a workstream's own records. A newer version mid-run is still only reported (0206). This amends 0196 Q10 for configured bindings only.
6. **How `for:` combines with other conditions.** *Suggested:* `for: [roles]` on a step, group or gate applies when any listed record is active. Combined with `applies_to`, `when_unbound` or `only_if`, all must hold. *Rationale:* matches 0196 Q2 (different kinds of condition combine by AND) and §5.5 (OR within one key).
7. **Delivery order of the five changes.** *Suggested:* this change, then [2026-12-builder-workstreams](2026-12-builder-workstreams.md), then [2026-12-bundles](2026-12-bundles.md), then [2026-12-upgrade-obligations](2026-12-upgrade-obligations.md), then [2026-12-bundle-breakout](2026-12-bundle-breakout.md) when a project needs it. *Rationale:* record selection and the builder can be tried with the small event brief and notice trial before bundles exist. Bundles reuse the selection machinery. Upgrade reports need workstreams. Breakout is widening on evidence (Decision 0101).

## Design

### Overview

A workstream is configuration in `project.yaml` plus one field on each run. A recipe's records gain one flag (`optional`), a recommendation (`default`), dependencies (`requires`), and a condition on steps, groups and gates (`for`). Everything the handoff contract does today applies to the run's **active records**:
- its intrinsic records (every record not marked optional), plus
- the optional records its workstream activated.

Existing recipes mark nothing optional, so every record they declare stays active: the migration rule (Q3) needs no special case.

```yaml
# recipe.yaml
project_inputs:
  - { role: hardware_spec, description: "The board's specification", optional: true }
  - { role: architecture, description: "The architecture as built", optional: true, default: active,
      default_reason: "Maintained software needs the next job to know how it is built" }
project_outputs:
  - role: architecture
    from: steps.code.workspace
    path: "{{ paths.docs }}/architecture.md"
    standing: true
    optional: true                       # must agree with the project_inputs entry of the same role
  - role: protocol
    from: steps.record.artifacts.protocol
    standing: true
    optional: true
    requires: [architecture]             # active only together with architecture
steps:
  - id: record
    for: [architecture, protocol]        # applies when any listed record is active (§5.5)
  - id: code
    gates:
      - { type: review, rubric: prompts/behavior.md }                         # shared: always runs
      - { type: review, for: [architecture], rubric: prompts/architecture.md } # the record's own check
```

```yaml
# .baton/project.yaml
workstreams:
  firmware:
    name: "the firmware"                 # the owner's own term, used by the Director
    recipe: software                     # optional version: software@3; absent means the newest vendored
    records: [architecture, protocol]    # active optional records
    bind: { hardware_spec: { documents: [specs/board.md] } }
    paths: { docs: firmware/docs }       # overlays paths.* for this workstream's runs
  app:
    name: "the app"
    recipe: software
    records: [architecture]
    bind: { device_protocol: { from: firmware.protocol } }   # a standing binding (Q5)
    paths: { docs: app/docs }
```

### Doc edits

- `principles.md` §2: a new concept row, **Workstream** (Decision 0204), with the Director speaking of it in the subject's terms. The *Project document* row names producer and consumer.
- `design/layouts.md` §4.3: `project.yaml` gains `workstreams`.
- `design/recipes.md` §5.1:
  - The handoff paragraphs are rewritten around records the recipe offers: `optional`, `default` and `default_reason`, `requires`, `for`.
  - `continuity` stays as a loadable key, described as derived (*continuing* when a standing record is active, *producer*, *consumer*, *terminal*). *Feeder* is kept only as a legacy value of the old key.
  - `standing` defaults to true only under `continuity: continuing`, as today; new recipes say `standing: true`.
- `design/recipes.md` §5.3: new load errors.
  - `records.optional_mismatch`: the input and output of one role disagree on `optional`.
  - `records.requires_unknown`: `requires` names a role that is not an optional record.
  - `for.unknown_role` / `for.not_optional`: `for` names a role that isn't declared, or isn't optional.
  - `records.unconditioned_reader`: an unconditioned node reads an optional input that is `required`.
  - `records.producer_unconditioned`: an optional output's producing step is neither conditioned on it nor shared work that runs anyway. A shared workspace step may produce it.

  Whether a record's own gate checks only that record is recipe-builder's audit, not the loader (criterion 6 is met in two places).
- `design/recipes.md` §5.5: `for` is evaluated with `applies_to`, `when_unbound` and `only_if`, by AND across keys (Q6). A node it skips records `step_skipped {reason: record_inactive, roles}`.
- `design/runtime.md` §8.6:
  - `start` resolves the run's workstream (named with `--workstream <id>`, or from a framing part; otherwise implicit) and records `run_started.workstream {id, implicit, config_sha256, records_active}`.
  - Continuity binding renders a standing role's path over the workstream's `paths`.
  - Standing bindings bind `from: <workstream>.<role>` to that output's latest accepted version: `project_input_bound {bound_by: workstream, from}`.
  - An inactive input is never bound or waited on.
- `design/runtime.md` §8.9: close checks, held publications, role leases and `unchanged` apply to active records only.
- `design/persistence.md` §10.4:
  - A publication records its run's workstream, so a document's versions are attributed to the workstream that produced them.
  - Two workstreams resolving the same standing path is refused when the configuration is set (`workstream.path_shared`) and again at `start`.
- `design/packets.md` §7.1: a packet carries `workstream {id, name}` and `records_active`. `source.bound_by` gains `workstream`.
- `design/adoption-and-framing.md` §11.6:
  - Framing and proposing steps get the project's workstreams (id, name, recipe, active records), and a part may propose a run in an existing workstream (`workstream: <id>`).
  - Producer hints group by workstream and role, include workstreams on the consumer's own recipe, and exclude only the consumer's own workstream.
  - The process plan names each part's workstream by its `name`.
- `design/director-interface.md`:
  - §13.1: `workstreams()` lists each workstream, its configuration, the decision that set it, and its derived description. `workstream_set(id, note, name?, recipe?, records_on?, records_off?, bind?, paths?, from_run?)` records `human_decision {kind: workstream}` and `workstream_set` in the project events, as `policy_set` does. `from_run` names an implicit workstream (Q2).
  - `status`, `board` and `documents()` show each run's workstream by name, and a consumer's bound version beside a newer accepted one (Decision 0206).
  - §13.3: a new skill section, *Bodies of work*. It covers speaking in the project's own names and never saying "workstream"; recommending a record when it first matters, with the recipe's `default_reason`; proposing a name only when a later job would inherit or other work would consume; and confirming every change back before `workstream set`.
- `design/versioning.md` §14.1: a workstream may name an approved recipe version; `start` then uses it instead of the newest vendored one. Comparing a new version against a workstream's records is change 2026-12-upgrade-obligations.

### Manual edits

- `manual/admin/project-settings.md`: the `workstreams` block.
- `manual/admin/recipes-and-vendoring.md`: *Records a recipe hands on* gains optional records, defaults, `requires` and `for`. A new heading covers records a project chooses.
- `manual/admin/director-commands.md` and `manual/reference/commands.md`: `workstreams`, `workstream set`, `start --workstream`.
- `manual/user/check-on-your-work.md`: how status names each body of work and what it keeps, supplies and reads.
- `manual/user/start-with-a-goal.md`: starting work in an existing body of work.
- `manual/admin/recipes-and-vendoring.md` lists the new load errors (the diagnostics page lists only the diagnostics channel's codes); `workstream.path_shared` is described with `workstream set`.
- `manual/anchors.yaml`: new anchors.

### Decisions

- [0204](../decisions/0204-workstreams.md), [0205](../decisions/0205-records-selected-per-workstream.md), [0206](../decisions/0206-coordination-stops-at-reporting.md): the direction.
- [0208](../decisions/0208-workstreams-details.md): the open questions.
- [0211](../decisions/0211-implicit-workstream-scope.md) (accepted 2026-12-10): which runs share an implicit workstream.
- [0195](../decisions/0195-continuity-and-handoff.md) item 1 is amended by 0205, and [0196](../decisions/0196-handoff-contract-details.md) Q10 by 0208 Q5. Both are noted in those records.

## Plan

Request and Design approved by the owner, 2026-12-09 (recorded in Decision 0208). Planning raised one more question: which runs share an implicit workstream (Decision [0211](../decisions/0211-implicit-workstream-scope.md)); the owner accepted it as suggested on 2026-12-10.

### Slice 1: records a recipe offers, and inactive records cost nothing

- **Outcome:** a recipe can mark records `optional` (with `default`, `default_reason`, `requires`) and condition steps, groups and gates on them with `for:`. The loader and package check enforce self-containment. Until workstreams exist, every run's active records are its intrinsic ones: `run_started.records_active` is recorded, `for:` skips with `step_skipped {reason: record_inactive}`, and close checks, continuity binding, leases and `unchanged` see active records only.
- **Criteria:**
  - 3: today's `continuity` and `project_outputs` load unchanged; a record not marked optional is intrinsic.
  - 4: a `for:` node or gate is skipped when none of its records is active; an inactive output is never required at close; an inactive input is never bound or waited on.
  - 5: an active record is held to the handoff contract as today (the existing handoff tests pass unchanged).
  - 6: the new load errors (`records.optional_mismatch`, `records.requires_unknown`, `for.unknown_role`, `for.not_optional`, `records.unconditioned_reader`, `records.producer_unconditioned`).
  - Q6: `for:` combines with `applies_to`, `when_unbound` and `only_if` by AND.
- **Docs:** `design/recipes.md` §5.1, §5.3, §5.5; `design/runtime.md` §8.6, §8.9 (active records only). **Manual:** `admin/recipes-and-vendoring.md`.
- **Effort:** L

### Slice 2: workstreams in project.yaml, set by owner decision

- **Outcome:** `project.yaml` holds a `workstreams:` block (id, `name`, `recipe` with optional version, `records`, `bind`, `paths`). `baton workstreams` (MCP `workstreams()`) lists each with the decision that set it; `baton workstream set` records `human_decision {kind: workstream}` and `workstream_set` in the project log and rewrites the block, as policy does. A hand edit is reported until confirmed. `set` refuses unknown records, records whose `requires:` is not met, unknown bind roles, and two workstreams resolving one standing path (`workstream.path_shared`, naming both).
- **Criteria:** 1, 7 (at configuration).
- **Docs:** `design/layouts.md` §4.3, `design/director-interface.md` §13.1, `design/persistence.md` §10.4 (the refusal). **Manual:** `admin/project-settings.md`, `admin/director-commands.md`, `reference/commands.md`.
- **Effort:** M

### Slice 3: each run belongs to one workstream

- **Outcome:** `start --workstream <id>` (and a framing part's `workstream:`) pins the workstream: `run_started.workstream {id, implicit, config_sha256, records_active}`, the workstream's recipe version (§14.1), its `paths` overlaid for standing paths, its own `bind` entries bound at start. A run started without one gets an implicit workstream (Decision 0211). `workstream set --from-run` names an implicit one. A later configuration change never alters a started run. Publications record their run's workstream; the packet carries `workstream {id, name}` and `records_active`. `start` refuses a shared standing path again.
- **Criteria:** 2, 7 (at start), and 4 and 5 now driven by the workstream's selection; Q3 (existing runs on a continuing recipe share one workstream); Q4 (a change applies from the next run).
- **Docs:** `design/runtime.md` §8.6, `design/persistence.md` §10.4, `design/packets.md` §7.1, `design/versioning.md` §14.1. **Manual:** `admin/director-commands.md`, `reference/commands.md`, `user/start-with-a-goal.md`.
- **Effort:** L

### Slice 4: standing bindings and producers found by workstream

- **Outcome:** a `bind: {role: {from: <workstream>.<role>}}` entry binds that output's latest accepted version at each run's start (`project_input_bound {bound_by: workstream, from}`); the owner can still rebind. Producer hints in framing, `next`, `status` and the Director's view group by workstream and role, include workstreams on the consumer's own recipe and exclude only the consumer's own workstream. A producer's newer version is shown beside the version each consumer bound; nothing starts, rebinds or reopens. (Framing and proposing steps receiving the workstreams moved to slice 6.)
- **Criteria:** 8, 11, Q5.
- **Docs:** `design/runtime.md` §8.6, `design/adoption-and-framing.md` §11.6, `design/packets.md` §7.1 (`bound_by: workstream`), `design/director-interface.md` §13.1. **Manual:** `user/start-with-a-goal.md`, `user/check-on-your-work.md`.
- **Effort:** L

### Slice 5: continuity shown, the Director's words, and the concept budget

- **Outcome:** `status`, `board`, `documents()` and the process plan describe each workstream by its `name` and from its active records (continuing, producer, consumer, terminal), in the owner's terms. The Director's skill gains *Bodies of work* (§13.3); labels never say "workstream". §2 gains the **Workstream** concept and the *Project document* row names producer and consumer.
- **Criteria:** 9, 10, 12.
- **Docs:** `principles.md` §2, `design/director-interface.md` §13.1, §13.3, `design/adoption-and-framing.md` §11.6 (process plan). **Manual:** `user/check-on-your-work.md`, `manual/anchors.yaml`.
- **Effort:** M

### Slice 6: framing and proposing know the bodies of work

- **Outcome:** framing and proposing steps receive the project's workstreams (id, name, recipe, active records), and a part may name one (`workstream:` in `baton-proposals/1`). Framing gets a new built-in `baton-frame@3`, because runs pin a recipe by hash and runs on `@2` keep it. A part naming a workstream starts in it, as `start --workstream` does, and its producer hints leave that workstream out. The process plan names each part's workstream by its `name` (moved here from slice 5: a part names none before this slice).
- **Criteria:** 8 (framing), 2 (a framing part's workstream).
- **Docs:** `design/adoption-and-framing.md` §11.6, `design/layouts.md` (the built-in recipes). **Manual:** `recipe-sources/baton-frame.md` and the generated `recipes/baton-frame.md`.
- **Effort:** M
- **Why a sixth slice:** planned as part of slices 3 and 4, it needs a new built-in recipe version, a format addition and framing's golden tests. Split out while building slice 4 (2026-12-10).

## Log

### Slice 1: records a recipe offers, and inactive records cost nothing

- **Commit:** `2026-12-workstreams: Slice 1, records a recipe offers, and inactive records cost nothing`
- **Summary:** `models.py`: `optional`, `default`, `default_reason` and `requires` on `ProjectInput` and `ProjectOutput`; `for` (field `for_`) on steps, groups and gates; `Recipe.optional_roles()`, `intrinsic_roles()`, `record_requires()`, `continuing` (derived: a standing record is declared, or in a run's view active) and `with_records(active)` (the recipe as a run sees it: only its active records' outputs). `recipe.py`: `_check_records` (`records.optional_mismatch`, `records.requires_unknown`, `records.default_not_optional`, `for.unknown_role`, `for.not_optional`, `for.on_triage`, `records.unconditioned_reader` for project roles and for step outputs, `records.producer_unconditioned`); `project_outputs.terminal` only for a declared `continuity: terminal`. `engine.start` records `run_started.records_active` (the intrinsic records, until workstreams select) for a recipe offering an optional record; `RunContext` then sees `with_records(active)`, so continuity binding, establishing, leases, holds, `unchanged` and the close check owe active records only, with no change to `handoff.py`'s rules. `packet.py`: `RunRecord.records_active()`, `for_applies`, and `gate_included`/`exit_criteria` take the active records; `_advance` skips a `for` node (`step_skipped {cause: record_inactive, roles}`), and re-triage, gate runs, waivers and the scratch-copy script gates honor it. `bind` refuses an inactive record (`bind.record_inactive`); `status` marks it `active: false` and never waits on it. The continuity checks in `adopt.py`, `docs.py`, `documents.py` and `handoff.py` use the derived `continuing`. `formats/baton-recipe-1.schema.json` regenerated. Tests: `tests/test_workstreams.py` (loading and the derived properties; today's declarations stay intrinsic; each new load error; a reader covered through `requires`; `for` on triage; AND with `when_unbound` and `applies_to`; a run with its optional records inactive skips their work and check, binds and waits on none though documents exist, refuses binding one, and completes owing nothing). Design: §5.1 (records a recipe offers), §5.3 (load errors), §5.5 (`for`), §8.6 (active records, `records_active`), §8.9 (active records only). Manual: `admin/recipes-and-vendoring.md#optional-records`. One addition to the Design: `for.on_triage` and `records.default_not_optional`, by analogy with `when_unbound.on_triage`. The step-skip event says `cause`, as every other skip does, where the Design said `reason`.
- **Review:** clean. The full suite was red on the two docs-only commits before this one (`2ba7da3`, `71a4d6f`), both in `test_real_use.py::test_remote_director_completes_a_multi_slice_work_item_across_sessions` ("the work item did not finish"). The two ran at the same time; the test passes on its own with this slice's code (162 s), so it timed out under load and nothing needed fixing.
- **Accepted:** pending

### Slice 2: workstreams in project.yaml, set by owner decision

- **Commit:** `2026-12-workstreams: Slice 2, workstreams in project.yaml, set by owner decision`
- **Summary:** `models.py`: `WorkstreamConfig` (`name`, `recipe` as `id` or `id@N`, `records`, `bind`, `paths`), `WorkstreamBind` (`documents` or `from: <ws>.<role>`, exactly one), `ProjectConfig.workstreams` keyed by `WORKSTREAM_ID` (`~` reserved for implicit ones); `workstream_set` is a project-log event type. New `workstreams.py`, modeled on `policy.py`: the block's value and hash, `current` (`recorded`, `edited`, `none`; nothing in the file is in force before the first record, so a hand edit changes nothing until confirmed), `listing` with the decision that last changed each workstream, `apply`, `problems` (unvendored recipe, records not offered as optional, `requires` not kept, unknown or inactive bind roles, `from` an unknown workstream or a record it doesn't hand on, documents that can't be bound), `shared_paths` (`workstream.path_shared`, naming both), `active_records`, `paths_for`, `write`. `policy.replace_blocks` factored out of `policy.write`. `Api.workstreams()`, `workstream_set(...)`, `workstream_confirm(note)` record `human_decision {kind: workstream}` and `workstream_set` and commit `project.yaml` as a project checkpoint. CLI `workstreams`, `workstream set`, `workstream confirm`; MCP `workstreams`, `workstream_set`, `workstream_confirm`. `status`/`board` carry `workstreams` (the notice), `doctor` warns, and `check` warns `workstreams.unconfirmed`. Tests in `tests/test_workstreams.py`: `apply` creating, switching, binding, removing and its refusals (`~` ids too); a hand edit not in force until recorded; `workstream set` recording, writing and committing, a second workstream on the same recipe bound from the first's protocol; every refusal, including `workstream.path_shared` naming both and the cure by `paths`; a hand edit noticed by `workstreams`, `board` and `check`, `set` refused until `confirm`. Design: §4.3 (the block), §13.1 (the API row), §10.4 (one history per workstream). Manual: `admin/project-settings.md#workstreams`, `admin/director-commands.md#workstreams`, the generated reference pages, `reference-notes.yaml`, `context.yaml`. One addition to the Design: `workstream confirm`, as `policy confirm`, since a hand edit must be confirmable (criterion 1).
- **Review:** clean
- **Accepted:** pending

### Slice 3: each run belongs to one workstream

- **Commit:** `2026-12-workstreams: Slice 3, each run belongs to one workstream`
- **Summary:** Decision [0211](../decisions/0211-implicit-workstream-scope.md) accepted by the owner, 2026-12-10, as suggested. `workstreams.py`: `implicit_id` (`~<recipe id>` when the recipe's intrinsic records include a standing one, else `~<run id>`), `pin` (`run_started.workstream {id, implicit, name?, config_sha256?, paths?}`), `legacy_id` (a run from before workstreams: its recipe's shared implicit workstream when it recorded `roles_to_establish`, else its own; Q3), `named_runs` and `of_run` (a run's workstream now, after any naming). `engine.start` takes `workstream=(id, entry)` and `standing` bindings: it pins the workstream (always; an implicit one without), keeps the intrinsic plus the selected optional records in `records_active`, and binds the workstream's own `documents` bindings (`project_input_bound {bound_by: workstream, workstream}`, `documents.record_workstream_binding`). `Api.start(workstream=)` (CLI `start --workstream`, MCP `start(workstream=)`) uses the workstream in force: its recipe and version (`workstream.unknown`, `workstream.recipe_mismatch`), its paths over the project's (publish check included), its bindings (an owner's `--bind` wins), and refuses an active standing path another workstream resolves (`workstream.path_shared`; an unnamed run is told which workstream to start it in). `RunContext` overlays the pinned paths when a run is reopened (`EventLog.first_data` reads `run_started` from the first line), so a later change never alters a started run (Q4). `workstream_set(from_run=)` (CLI `--from-run`) names a run's implicit workstream: recipe and kept optional records default from the run, `workstream_set.named_from {implicit, run, runs}` (`workstream.already_named`, `workstream.exists`). `documents.collect` adds `source.workstream` for a deliverable of a named workstream, after naming too; implicit ids are never shown. Packets carry `workstream {id, name}` (named only) and `records_active` (only for a recipe offering an optional record), so other packets are unchanged. The run record names a workstream binding. Tests in `tests/test_workstreams.py`: which runs share an implicit workstream, the pin, legacy runs and naming (unit); a run of a named workstream keeping its optional records, binding its standing record from its own paths and its own `bind`, its packet, and reopened under other paths keeping its own; an unnamed run's implicit workstream and unchanged packet; over the CLI, an unnamed run's document, naming it with `--from-run` (its runs and document attributed), a later unnamed run refused with the workstream to use, `start --workstream` pinning the configuration, and a later `--path` change not moving the started run's publication. Design: §8.6 (a run's workstream), the run events table, §10.4 (refused at start; versions attributed), §7.1 (`workstream`, `records_active`, `bound_by: workstream`), §13.1 (`start(workstream)`, `from_run`), §14.1 (a workstream pins a recipe version). Manual: `admin/director-commands.md#workstreams`, `user/start-with-a-goal.md#build-on`, the generated `reference/commands.md`. Two departures from the Plan: `records_active` stays the top-level `run_started` field slice 1 added, not repeated inside `workstream`; and a framing part's `workstream:` moves to slice 4, where framing and proposing steps first receive the project's workstreams (a part cannot name one it is not shown). The start-time check compares the run against the named workstreams in force, not against other implicit ones, which is today's behavior between recipes.
- **Review:** clean
- **Accepted:** pending

### Slice 4: standing bindings and producers found by workstream

- **Commit:** `2026-12-workstreams: Slice 4, standing bindings and producers found by workstream`
- **Summary:** `handoff.py`: `published_by_workstream` (the latest document each named workstream's runs published per role, attribution after naming included); `producer_hints(workstream=, active=)` lists the named workstreams that keep an output of the role first (`{workstream, name, recipe, latest?}`), those on the consumer's own recipe included and only its own workstream left out, then the other catalog recipes, without repeating a recipe already offered through a workstream; an inactive input is never matched; `hint_text` names a workstream by its `name`. `engine.py`: `Api.start` binds a named workstream's `from: <ws>.<role>` bindings to that workstream's latest accepted version (`_bound_from`; `project_input_bound {bound_by: workstream, workstream, from}`), unless the owner's `--bind` takes the role, and leaves the role unbound when nothing was handed on yet; `status` passes the run's own workstream and kept records to the hints and lists `from` on a role; `workstreams()` adds `consumes [{role, from, used?, latest?, newer}]` for each binding from another workstream. `documents.py`: `record_workstream_binding(from_)`; `upstream_changes` carries `from`. Tests in `tests/test_workstreams.py`: one recipe used by two workstreams, the consumer's waiting role naming the producer workstream (and not itself or the recipe again), then its latest document; a standing binding `from` the producer bound at the next start; a newer version reported in `upstream_changes` and `consumes` while the started run keeps its version; the next run binding the newest. Design: §8.6 (standing bindings from another workstream), the run events table (`from`), §10.4 (`upstream_changes.from`), §11.6 (producers by workstream), §13.1 (`producers`, `consumes`). Manual: `user/start-with-a-goal.md#build-on`, `user/check-on-your-work.md`. `skills/baton-director/SKILL.md` follows the guide's changed line on `producers`; `tests/test_handoff_contract.py`'s stand-in project gains `workstream_state` (no workstreams). Plan change: framing and proposing steps receiving the workstreams, and a part naming one, are now slice 6. They need a new built-in `baton-frame@3`, because runs pin a recipe by hash.
- **Review:** clean
- **Accepted:** pending

### Slice 5: continuity shown, the Director's words, and the concept budget

- **Commit:** `2026-12-workstreams: Slice 5, continuity shown, the Director's words, and the concept budget`
- **Summary:** `workstreams.describe` derives each workstream's description from its active records (criterion 9): `keeps` (its standing records), `hands_on [{role, to?}]` (non-standing outputs, and any output another workstream binds `from`, with who), `reads [{role, from?}]` (inputs it does not keep itself, inactive optional ones left out), `kinds` (`continuing`, `producer`, `consumer`, else `terminal`) and a one-line `summary` by its `name`, in the role descriptions' words. `workstreams()` lists it as `description`; `documents()` adds `workstreams [{id, name, summary}]` when the project has any; `status` and `board` carry `workstream {id, name}` for a run of a named workstream (implicit ones stay hidden, so other output is unchanged), and the CLI text shows the name, the summary and consumed versions. The Director's skill gains *Bodies of work* (§13.3): the owner's names and never "workstream", asking which body of work new work belongs to, naming one only when useful (`--from-run`), recommending a record with its `default_reason`, confirming every change back, and what `path_shared`, `consumes`/`upstream_changes.from` and an unconfirmed edit mean. `principles.md` §2 gains **Workstream**, and the *Project document* row names producer and consumer. Tests: the description of three workstreams on one recipe (continuing, producer and consumer; a consumer reading another's record; one keeping nothing); in the slow binding test, `status`, `board`, `workstreams()` and `documents()` naming and describing them. Design: `principles.md` §2, `director-interface.md` §13.1 (`status`, `documents()`, `workstreams()`), §13.3 (the skill), and `skills/baton-director/SKILL.md`. Manual: `user/check-on-your-work.md#bodies-of-work`, `anchors.yaml`. The process plan's workstream names move to slice 6, where a part first names a workstream.
- **Review:** the full suite on `b6365e3` was red: `test_workstream_set_records_the_decision_writes_the_file_and_commits` (slice 2, slow, so not in the quick gate) compared a workstream's listing exactly, and the listing now carries `description`. Fixed in `2026-12-workstreams: repair Slice 5, the listing test expects the description`.
- **Accepted:** pending

### Slice 6: framing and proposing know the bodies of work

- **Commit:** `2026-12-workstreams: Slice 6, framing and proposing know the bodies of work`
- **Summary:** New built-in `baton-frame@3` (`builtin/baton-frame-3/`), now `frame`'s default: its run inputs gain `workstreams [{id, name, recipe, records, summary?}]` (`frame.workstream_listing`, only when the project has any), its prompt a *Bodies of work* section, and its parts `workstream`. Runs on `@1` and `@2` keep them, since a run pins its recipe's hash. `baton-proposals/1` gains the part's optional `workstream` (`versions.py`, `formats/baton-proposals-1.schema.json`), so any proposing step may name one. `frame._plan_part` resolves a part's workstream: its recipe and version (a part proposing another recipe or a fit check is a gap), its paths for the publish check, its active records for the bindings, its own `documents` and `from` bindings, and the start-time `workstream.path_shared` check (`Api._check_start_paths`) for every part, named or not, as a gap naming the workstream to start it in. `start_part` starts it pinned to that workstream, with its paths and bindings, so selection and `start --from-plan` both do. Producer hints for a part leave out its own workstream and what it already binds. The process plan names a part's workstream (`Body of work:`). Tests: framing shown the workstreams; a part in a workstream started in it; a part naming an unknown one, and an unnamed part that would share the named one's record path, both gaps; the plan line (`tests/test_workstreams.py`); `@3` added to framing's "records and renders as before" golden test and to the built-in recipe checks (`tests/test_proposing_steps.py`, `tests/test_project_documents.py`). Design: §11.6 (items 1, 2 and the new *Workstreams* bullet), `layouts.md`. Manual: `recipe-sources/baton-frame.md` and the generated `recipes/baton-frame.md`.
- **Review:** clean
- **Accepted:** pending

### Ready for the owner to try

All six slices are built and the full suite is green on `a1348e0`. Status `user-testing` (Decision 0199) until the owner has tried it. Things to try: `workstream set` for two bodies of work on one recipe (with `--path` for each); `start --workstream`; an unnamed job, then `workstream set --from-run`; `--bind-from` between them, and a newer version shown in `workstreams`; `frame` with workstreams named.
