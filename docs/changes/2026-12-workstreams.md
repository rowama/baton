---
id: 2026-12-workstreams
title: "A project names its bodies of work as workstreams, and each workstream selects which of its recipe's records it maintains, supplies and reads"
status: proposed
level: major
decisions: ["0204", "0205", "0206", "0195", "0196", "0142", "0143"]
touches: [principles.md, design/recipes.md, design/runtime.md, design/persistence.md, design/director-interface.md, design/adoption-and-framing.md, design/packets.md, design/versioning.md]
manual: []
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
2. **Each run belongs to one workstream** and pins that workstream's configuration when it starts. A later configuration change never alters a started run. A run started without one gets an implicit workstream that the owner never has to name.
3. **Recipes offer records.** A recipe declares each record it can maintain, consume or supply as intrinsic or optional, with a default, and may declare `requires:` between records. A recipe with today's `continuity` and `project_outputs` keys loads unchanged, read under the migration rule (Q3).
4. **Inactive costs nothing.** A step, group or gate conditioned on a record (`for:`) is skipped when the run's workstream leaves that record inactive, by the same machinery as `applies_to` (§5.5). An inactive output is never required at close. An inactive input is never waited on.
5. **Active is enforced.** An active record is held to the handoff contract exactly as a declared one is today: standing roles bound at start, establishing a missing one, update or `unchanged` at close, no lost update, the concurrency strategy.
6. **Self-contained records.** The package check (§5.3) verifies that each optional record brings what it needs (its producer, its conditioned work and gates, the records it `requires:`), and that no unconditioned step depends on an optional record's output. A gate conditioned on a record never also carries checks of shared work.
7. **Separate histories.** Two workstreams never resolve the same standing record path. A configuration that would is refused, naming both.
8. **Producers are found by workstream.** Framing, `next`, `status` and the Director suggest producers by workstream and role, including workstreams on the same recipe as the consumer. A suggestion is still a hint unless a standing binding applies (Q5).
9. **Continuity is shown, not declared.** `status`, `board`, `documents()` and the process plan describe each workstream from its active records (continuing, producer, consumer, terminal) in the owner's terms.
10. **The Director speaks the subject's language.** The Director's skill and labels never put *workstream* in front of the owner. They use the project's own name for each body of work (Decision 0204).
11. **Coordination stops at reporting.** A producer's newer version is shown to each consumer workstream with the version it used. Nothing starts, rebinds or reopens because of it (Decision 0206).
12. **Manual and design are current.** The concept budget (§2) gains *workstream*.

### Open questions

Asked of the owner 2026-12-09, each with a suggested answer.

1. **Where workstream configuration lives.** *Suggested:* a `workstreams:` block in `project.yaml`, changed only through a recorded owner decision, pinned at run start like project policy. *Rationale:* Decision [0143](../decisions/0143-project-policy.md) already does exactly this for policy; configuration that controls must be deterministic and committed.
2. **When an implicit workstream gets a name.** *Suggested:* a run started with no workstream gets an implicit one of its own. The first time the owner wants a later job to inherit from it, or another body of work to consume from it, the Director proposes a name in the subject's terms and records the workstream. *Rationale:* a standalone job configures nothing (Decision 0205 item 7). Naming happens only when it becomes useful.
3. **Migration of today's declarations.** *Suggested:* today's `continuity` and `project_outputs` keys keep loading. A recipe that declares them is read as offering those records with every declared record active by default. An existing project's runs on such a recipe are placed in one workstream with those records active. *Rationale:* an existing standing record must never silently become inactive. No catalog recipe declares these keys today, only test fixtures, so the cost is small now and grows later.
4. **When activation changes take effect.** *Suggested:* the Director recommends activating a record when it first matters, the owner confirms, and the change applies from the next run of that workstream. Within a run, only today's late binding of an input is allowed. *Rationale:* a run keeps the obligations it started with (as policy, Decision 0143 B3). Late activation mid-run would change what earlier steps should have done.
5. **Standing bindings across workstreams.** *Suggested:* a workstream's configuration may bind one of its input roles to another workstream's output role ("the app reads the device protocol from the firmware"). Confirmed once by the owner, it then binds that output's latest accepted version at each run's start, recorded with `bound_by: workstream`, and the owner can still rebind. *Rationale:* asking every app run to confirm the protocol's source is the friction 0196 Q1 removed for a workstream's own records. A newer version mid-run is still only reported (0206). This amends 0196 Q10 for configured bindings only.
6. **How `for:` combines with other conditions.** *Suggested:* `for: [roles]` on a step, group or gate applies when any listed record is active. Combined with `applies_to`, `when_unbound` or `only_if`, all must hold. *Rationale:* matches 0196 Q2 (different kinds of condition combine by AND) and §5.5 (OR within one key).
7. **Delivery order of the five changes.** *Suggested:* this change, then [2026-12-builder-workstreams](2026-12-builder-workstreams.md), then [2026-12-bundles](2026-12-bundles.md), then [2026-12-upgrade-obligations](2026-12-upgrade-obligations.md), then [2026-12-bundle-breakout](2026-12-bundle-breakout.md) when a project needs it. *Rationale:* record selection and the builder can be tried with the small event brief and notice trial before bundles exist. Bundles reuse the selection machinery. Upgrade reports need workstreams. Breakout is widening on evidence (Decision 0101).

## Design

Design input, to be written into Doc edits once the owner has answered the open questions and approved the Request.

- **Concept budget.** *Workstream* is one new concept in §2. Record activation, `for:` and standing bindings are its mechanics. *Producer* and *consumer* replace *feeder* where the design uses it.
- **Where it reaches.**
  - Recipe format (§5.1): records as intrinsic or optional, defaults, `requires:`, `for:`.
  - Package check (§5.3): self-contained records.
  - Condition evaluation (§5.5): `for:` beside `applies_to`.
  - Binding (§8.6): standing bindings across workstreams, path separation.
  - Close checks and publishing (§10.4): active records only.
  - Framing and project review (§11.6): a part proposes a run in an existing workstream or a new one; producer hints by workstream.
  - Director interface (§13): workstream configuration commands, the owner's terms in labels.
  - Versioning (§14): a workstream approves a recipe version. The full upgrade check is 2026-12-upgrade-obligations.
- **Shared reviews.** Version 2's example stands as a test: with the architecture record inactive, a defective implementation still fails the shared behavior review; with it active, an accurate implementation and an inaccurate record fail the record's own gate.
- **Trial.** Version 2's event brief and notice: one brief recipe used once (a producer with no standing record) and for a recurring series (a standing brief, venue changed once), with a terminal notice that still names the brief version it used.

### Doc edits

- To be written after the Request is approved.

### Manual edits

- To be written after the Request is approved. Expected: the commands for workstream configuration, `status` and the process plan wording, recipe authoring of optional records.

### Decisions

- [0204](../decisions/0204-workstreams.md), [0205](../decisions/0205-records-selected-per-workstream.md), [0206](../decisions/0206-coordination-stops-at-reporting.md): the direction, accepted.
- [0195](../decisions/0195-continuity-and-handoff.md) item 1 amended by 0205. [0196](../decisions/0196-handoff-contract-details.md) Q10 would be amended by Q5.
- The open questions above become one record when answered.

## Plan

To be written after the owner approves the Request and Design.

## Log
