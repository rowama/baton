---
id: 2026-12-handoff-contract
title: "A recipe declares what each run hands to the next, and Baton holds runs to it: continuity, produced roles, establishing a missing record, and no lost update"
status: done
level: major
decisions: ["0195", "0196", "0142", "0146", "0148", "0038", "0144"]
touches: [design/recipes.md, design/runtime.md, design/persistence.md, design/director-interface.md, design/adoption-and-framing.md, design/packets.md, design/testing.md]
manual: [admin/recipes-and-vendoring.md, admin/director-commands.md, anchors.yaml, context.yaml, reference-notes.yaml, reference/commands.md, reference/diagnostics.md, user/start-with-a-goal.md, user/check-on-your-work.md, user/bring-an-existing-project.md]
---

# A recipe declares what each run hands to the next, and Baton holds runs to it: continuity, produced roles, establishing a missing record, and no lost update

## Request

### Problem

A process often runs more than once on the same body of work: one software job after another on the same product, revisions of a website, successive engagements for one client. Each run should start from what the last one left, without the owner re-explaining it, and should leave things ready for the next. Some processes also feed others: a business process's product brief is a software process's input. Decision [0195](../decisions/0195-continuity-and-handoff.md) names these **terminal**, **feeder** and **continuing** processes, and assigns enforcing the shape of a handoff to Baton.

Evidence and gaps:

- **Found in use.** The software recipe's first recipe-builder run (`r_20261119_ee96`, baton-recipes) left build-to-build handoff open. The owner's note of 2026-11-22 asked for it to be solved, and observed that a handoff is "a less abrupt version of adoption … the recipe knows what the recipe creates." The new run (`r_20261205_c5e1`, sw-dev) asked how an existing project is brought in and how one job hands over to the next (question `q-existing-project`). The owner chose standing records that every job updates, with a first-contact record proportional to the job's ratings.
- **Only the consuming half exists.** A recipe declares the documents it reads, by role (`project_inputs`, §5.1; Decision [0142](../decisions/0142-project-documents-bound-by-role.md)). Nothing declares what a run must leave behind, so nothing checks that it did.
- **Updating a standing record is treated as a conflict.** A record that every run updates lives at one path. §10.4 writes silently only when the same run and step published the file last. A later run publishing the same path is a conflict, and the owner decides (`overwrite`, `keep`, `alternate`) on every job. The normal case of a continuing process becomes a decision every time.
- **Staleness by omission is invisible.** A run that changes the work but never touches the record it should update completes normally. The next run binds a record that no longer describes the work.
- **Lost updates.** Two runs that bound version 3 of a record can each publish their own version 4. Upstream change (§10.4) is reported for active runs, but nothing follows from it. With the owner choosing `overwrite`, one run's update is silently lost.
- **No first-contact hook.** A required role with no document stops the first step that needs it. An optional one is simply absent. There is no way to say "if this record does not exist yet, establish it first." Adoption (§11) covers only projects new to Baton, and records Baton facts, not a process's own records.
- **Feeders and consumers can't see each other.** Catalog summaries list a recipe's input roles, but not what any recipe produces. Framing and project review can't tell that one recipe's output is another's input.

### Acceptance criteria

1. **Continuity is declared.** A recipe may declare `continuity: terminal | feeder | continuing`. Absent, it is `terminal` and the recipe loads, runs and hashes exactly as before (additive in `baton-recipe/1`).
2. **Produced roles are declared.** A recipe may declare `project_outputs`, the records it hands on, each `{role, description, media_type?, from, path?, standing?, concurrency?}`:
   - `from` names a top-level step's published artifact (`steps.<id>.artifacts.<name>`), or a file a top-level `workspace: write` step commits (`from: steps.<id>.workspace` with `path`, Q8).
   - `standing: true` (the default in a continuing recipe; a feeder's roles are standing only when it says so, Q5) means one living document at a fixed path, updated by every run. Its publish target (or workspace path) may not use `run.*` (load error `project_outputs.standing_path_varies`).
   - The loader checks that the step publishes that artifact (or is a workspace step), that role names are unique, and that a standing role is also declared in `project_inputs` under the same name, so a run reads what the last run left (`project_outputs.standing_not_read`).
3. **Its own records are bound without asking.** At start, each standing role of a continuing recipe is bound to that role's latest accepted version, recorded as `project_input_bound` with `bound_by: continuity` and no `decision_id` (there is no owner decision to name; packets' `source.bound_by` says `continuity`). The owner can still rebind (§8.9). Other roles bind as today.
4. **A missing record is established.** A step, group or gate may declare `when_unbound: [roles]`: it applies only when one of those roles had no document at the run's start. Combined with `applies_to`, both must hold. A run that starts with an unbound standing role records `roles_to_establish`, and packets carry it. A standing role's output is then required of this run.
5. **Updating a standing record is not a conflict.** Publishing a standing role is silent when this run bound the role's latest version, or established it. The file's last writer being another run is no longer a conflict for a standing role. Every other conflict rule in §10.4 is unchanged.
6. **No lost update.** If a standing role moved on after this run bound it (another run published or attested a newer version), its producing step's acceptance is held, and the role's `concurrency` strategy applies (9). Baton never publishes over a version the run did not see.
7. **The shape is enforced at close.** A continuing run does not complete until each standing role has, from this run, either a new published version or an `unchanged` declaration. The declaration is `{role, reason}` in the producing step's result (§7.2). It is recorded as `output_unchanged`, shown at the step's human gate and in the run summary. The producing step's schema and gates still apply to the new version. `status` and `board` show what is missing before close.
8. **A skipped producer counts as unchanged.** When a standing role's producing step is skipped (§5.5), Baton records `output_unchanged {role, reason: skipped, step}` by itself, counted and shown like any other (Q9).
9. **Concurrent updates have a declared strategy.** Each standing role's `concurrency` is one of:
   - `reconcile` (the default): the held step gets a new attempt with the newer version as `project.<role>.latest` and an instruction to merge, and its result is checked again under 6.
   - `serialize`: a run holds a **role lease** from its first step that may publish the role until close. Another run's producing step waits, queued like a workspace lock (§8.9), with no conflict to resolve. The lease is released when its run completes, is abandoned or fails, or by the owner (`release-lease <run> <role> --note`); a run whose lease was released reconciles before it publishes (Q11).
   - `append`: the new version must begin with the bound version's bytes. Anything else is refused as a schema-like failure (`output.append_rewrote`), and the step retries.
10. **Visible.** `documents()`, `status`, `board` and `check` show, for each standing role: its last version and the run that wrote it, how many runs since then declared it unchanged, held publications, and role leases with how long each queued run has waited. Catalog summaries (§5.2) gain `continuity` and `project_outputs`. Framing and project review list, for a selected part, which input roles another catalog recipe produces. A matching role name is only a hint: framing, `next` and the Director propose the feeder's latest version, and the owner confirms the binding as today (Q10).
11. **Adoption lists missing records.** When adoption's chosen recipe is continuing, the baseline lists each standing role the project has no document for under `gaps` ("to be established by the first run"). An existing file the owner points to may be attested as a role's first version in the baseline.
12. **Shape only.** Baton checks presence, version, declared form and concurrency. It never judges whether a record's content is true. That is the recipe's gates (Decision 0195, item 3), and the manual says so.
13. **Manual and design are current.**

### Open questions

Decided 2026-12-06, all as suggested: Decision [0196](../decisions/0196-handoff-contract-details.md). The criteria above include the answers.

1. **Auto-binding a continuing recipe's own standing roles (criterion 3).** *Suggested:* bind without asking, recorded with `bound_by: continuity`, with the owner able to rebind. *Rationale:* the document is the process's own record, and asking on every run is the friction the contract exists to remove. Binding rules today require the owner's confirmation (Decision 0142), so this amends it for this one case.
2. **`when_unbound` combined with `applies_to` by AND (criterion 4).** *Suggested:* yes, AND. `applies_to` stays OR within itself. *Rationale:* "establish the conventions record, at the depth the assurance rating calls for" needs both conditions. The two keys are different kinds of condition (ratings versus project state), so a documented AND between them doesn't change §5.5's rule within `applies_to`.
3. **Who may declare `unchanged` (criterion 7).** *Suggested:* the producing step's worker, in its result, with a reason. A recipe that needs more puts a gate on it. *Rationale:* Baton enforces shape. Whether "unchanged" is true is a truth question, and so the recipe's call (Decision 0195, item 3).
4. **Default concurrency (criterion 9).** *Suggested:* `reconcile`. *Rationale:* it needs nothing up front, and the no-lost-update hold (6) makes it safe. `serialize` and `append` are opt-in where recipe-builder or the owner picks them.
5. **Feeder outputs.** *Suggested:* a feeder declares `project_outputs` too, but its roles are not standing unless it says so. Each run may publish its own document. Criteria 5 to 9 apply only to standing roles. *Rationale:* a business plan revised by a later run is standing; a one-off product brief per release is not. The recipe knows which.
6. **Adoption crosswalks to roles (criterion 10).** *Suggested:* only listing gaps and attesting a pointed-to file now. Mapping a prior process's files to output roles in a crosswalk comes later. *Rationale:* keeps this change bounded; no crosswalk needs it yet.
7. **Format version.** *Suggested:* additive in `baton-recipe/1`, like `project_inputs`, `axes` and programs. *Rationale:* a recipe without the new keys loads and hashes as before.
8. **A standing record written by a workspace step.** Publishing is only for returned artifacts (§10.4). A workspace step's output is the project tree, so a coding step that edits `docs/architecture.md` in place can't be a `from` today, and the software recipe's records are mostly of that kind. *Suggested:* `from` may also be `steps.<id>.workspace: <path>`. When that step is accepted and its commit changed the file at the role's fixed path, Baton records the new bytes as the role's next version (`artifact_published {source: workspace, commit_sha}`). Criteria 5 to 9 apply unchanged, except that `append` and the lost-update hold are checked against the committed file. *Rationale:* the first recipe to use the contract is the software recipe. Without this, it would need an extra step that only copies a file the coder already wrote.
9. **The producing step is skipped.** A rating can skip the step that would update a record (§5.5), so the run can neither publish nor declare it unchanged, and could never complete. *Suggested:* a skipped producing step records `output_unchanged {role, reason: skipped, step}` by itself. The run summary and `documents()` count it like any other unchanged declaration, so repeated skips stay visible. *Rationale:* the recipe chose to skip at that rating. Blocking close would only produce an owner decision with one sensible answer. Recipe-builder (2026-12-builder-continuity) warns when a standing role's only producer can be skipped.
10. **Feeder to consumer binding.** Decision 0195 item 6 says roles meet by name, "or bound with the owner's confirmation". *Suggested:* a matching name is a hint and never binds on its own. Framing, `next` and the Director propose the feeder's latest version, and the owner confirms as today (Decision 0142). Only a continuing recipe's own standing roles bind without asking (Q1). *Rationale:* a feeder's document belongs to another process, and the owner may have several candidates. Confirmation costs one sentence.
11. **A stuck role lease (`serialize`).** A run holding a lease may sit idle or blocked for weeks while other runs queue. *Suggested:* the lease is released when its run completes, is abandoned or fails. The owner may also release it (`release-lease <run> <role> --note`, recorded). Releasing it means the holding run then reconciles before it publishes, as under `reconcile`. `status` and `board` show how long each queued run has waited. *Rationale:* the same escape hatch as a stale run lock, without silently dropping either run's work.

## Design

### Shape

- **Format (§5.1, §5.3, §5.5).** `continuity`, `project_outputs` and `when_unbound`, with load checks:
  - `from` is `steps.<id>.artifacts.<name>` (the step publishes that artifact) or `steps.<id>.workspace` with `path` (a `workspace: write` step), always a top-level step (`project_outputs.from_unknown`, `project_outputs.from_in_group`).
  - A standing role's target is fixed (`project_outputs.standing_path_varies`) and the role is also a `project_inputs` role of the same name (`project_outputs.standing_not_read`). Role names are unique (`project_outputs.duplicate_role`).
  - `concurrency` only on a standing role, defaulting to `reconcile` (`project_outputs.concurrency_not_standing`).
  - `when_unbound` names declared `project_inputs` roles (`when_unbound.unknown_role`). It is ANDed with `applies_to`, and evaluated once at start, with skipping as for ratings.
  - Hashing: absent keys contribute nothing, so existing recipes hash as before.
- **Catalog (§5.2).** `catalog.summaries` gains `continuity` and `project_outputs` (`{role, description, media_type?, standing}`) when a recipe declares them. `baton-frame@2`'s published listing schema is checked before the field is added there. If it doesn't allow the field, framing's producer hints come from Baton's own listing, and the frame schema is left alone.
- **Start and binding (§8.6).** For a continuing recipe, each standing role that has a document is bound at `run_started` time: `project_input_bound {role, documents, bound_by: continuity}`, no `decision_id`. Packets' `source.bound_by` is `continuity`. Unbound standing roles are recorded in `run_started` as `roles_to_establish` and appear in every packet's `INSTRUCTIONS.md` and `packet.json`. Rebinding is unchanged.
- **Publishing (§10.4).**
  - **Silent update:** a standing role's publication is silent when this run bound the role's latest version or established it. A newer version since binding means a hold, not a conflict.
  - **The hold:** `output_held {role, bound_version, current_version, step}`. The step's acceptance waits and the strategy applies.
  - **The append check:** `output.append_rewrote` fails the attempt like a schema failure, and the step retries.
  - **Workspace source:** after the step is accepted, if its commit changed the role's path, Baton records `artifact_published {artifact: <role>, path, sha256, source: workspace, commit_sha}` with no write. The hold and the append check compare against the committed bytes, before acceptance.
  - Edits by the owner outside Baton (the file's hash differs from the accepted one) still raise the ordinary conflict.
- **Concurrency (§8.9).**
  - **`reconcile`:** a new attempt of the held step, whose packet adds `project.<role>.latest` (the newer version's bytes) and an instruction to merge. Its result is checked against the hold again.
  - **`serialize`:** `role_lease_acquired {role}` at the first dispatch of a step that may publish the role, and `role_lease_released {role, cause: completed | abandoned | failed | owner}` at close. A blocked step waits on the lease with `waiting_on_lease`, as for the workspace lock. `release-lease <run> <role> --note` records `human_decision {kind: release_lease}`; the run that held it then reconciles before it publishes.
- **Close (§8.7).** Before `run_completed`, every standing role has from this run a publication (`artifact_published`, not `kept`) or an `output_unchanged {role, reason, step}`. That event comes from the result's `unchanged` list (§7.2), or from Baton itself with `reason: skipped` for a skipped producer. Until then, `status` lists `handoff_missing [{role, step}]` and the run stays `active`. An abandoned run is not checked.
- **Visibility (§13.1, §10.4).**
  - `documents()` gains, per standing role, `role`, `recipe`, `last_run`, `unchanged_since` (count), `held [{run, step}]` and `lease {run, since, queued [{run, waiting_since}]}`.
  - `status`, `board` and `check` (`document.handoff_held`, `document.lease_waiting` warnings) show the same for active runs.
  - The Director's guidance explains a held publication, a merge attempt and a missing handoff in plain terms.
- **Adoption and framing (§11.5, §11.6).**
  - Baseline `gaps` gain `{kind: missing_record, role, note: "to be established by the first run"}` for each unbound standing role of a continuing recipe.
  - The owner's pointed-to file is attested at `establish_baseline` with the baseline's decision id.
  - Framing and project review name the catalog recipes producing a selected part's input roles, as hints.

### Doc edits

- `design/recipes.md`:
  - §5.1: `continuity`, `project_outputs` (both `from` forms) and `when_unbound`, with an example of a continuing recipe.
  - §5.3: the new load errors.
  - §5.2: `catalog.summaries` fields; framing's listing leaves them out (`baton-frame@2`'s published listing schema has `additionalProperties: false`).
  - §5.5: `when_unbound` beside `applies_to`, ANDed.
- `design/runtime.md`:
  - §8.6: auto-binding and `roles_to_establish`.
  - §8.7: the close check and the skipped producer.
  - §8.9: reconcile attempts and role leases.
  - The event table: `output_held`, `output_unchanged`, `role_lease_acquired`, `role_lease_released`, and the `bound_by` and `roles_to_establish` fields.
- `design/persistence.md` §10.4: the silent update, the hold, the append check, the workspace source, and the `documents()` fields.
- `design/packets.md`:
  - §7.1: `roles_to_establish` and `project.<role>.latest`.
  - §7.2: `unchanged [{role, reason}]` in a result.
  - `source.bound_by: continuity`.
- `design/director-interface.md`:
  - §13.1: the `documents`, `status`, `board` and `check` fields, and `release-lease`.
  - Guidance: held publications, merges, missing handoffs, and proposing (never binding) a feeder's document.
- `design/adoption-and-framing.md`:
  - §11.5: `missing_record` gaps, and attesting a pointed-to file.
  - §11.6: producer hints.
- `design/testing.md`: the scenario tests below.

### Manual edits

- Slice 4: `user/check-on-your-work.md#documents`: no update is lost, what a merge looks like, append-only records, waiting for another run and `release-lease`. `admin/recipes-and-vendoring.md#project-outputs`: what each `concurrency` does. `admin/director-commands.md#documents` and `context.yaml`: `release-lease`. `reference/commands.md` regenerated; `anchors.yaml` gains `baton-release-lease`.
- Slice 3: `user/check-on-your-work.md#documents`: each run updates each standing record or says why not, the summary's *Handed on*, "Records left unchanged" at the step's check, and that Baton checks only that a record was handed on.
- Slice 2: `user/start-with-a-goal.md#build-on`: a continuing process starts from its own records without asking ("carried forward"), and sets up a missing one the first time, perhaps with extra work and a check by the owner.
- Slice 1: `admin/recipes-and-vendoring.md` gains "Records a recipe hands on" (`#project-outputs`, a new anchor in `anchors.yaml`): `continuity`, `project_outputs`, standing records, `concurrency`, `when_unbound`, and what `baton vendor` refuses.

- Slice 5: `user/check-on-your-work.md#documents` (what `baton documents` and `baton check` show for a standing record); `user/start-with-a-goal.md#build-on` (another process's document as a suggestion, used only on the owner's yes); `user/bring-an-existing-project.md#what-you-decide` (missing records in the baseline, and pointing to one the owner already keeps); `admin/recipes-and-vendoring.md#project-outputs` (what Baton checks, feeding other processes, adoption); `reference-notes.yaml` and `reference/diagnostics.md` (`frame.hints_unavailable`).

Writing a continuing recipe (`recipe-sources/recipe-builder.md`) belongs to 2026-12-builder-continuity, which changes recipe-builder. The manual has no `reference/files.md`; the baseline's file is described on the adoption pages.

### Decisions

- [0195](../decisions/0195-continuity-and-handoff.md) (accepted): the terminology and the division of enforcement.
- [0196](../decisions/0196-handoff-contract-details.md) (accepted): the answers to Q1–Q11.
- [0142](../decisions/0142-project-documents-bound-by-role.md), [0146](../decisions/0146-project-document-details.md), [0148](../decisions/0148-project-documents-framing-deferred.md): project documents and binding, amended by 0196 Q1 for a recipe's own standing roles.
- [0038](../decisions/0038-publishing.md): publishing conflicts, amended by criterion 5.
- [0144](../decisions/0144-tailoring-axes.md): `applies_to`, with `when_unbound` beside it (0196 Q2).

## Plan

Each slice is one commit, as AGENTS.md sets out.

### Slice 1: the format and the catalog

- **Outcome:** `continuity`, `project_outputs` and `when_unbound` load, and are checked and hashed. Catalog summaries carry them. Recipes without them are unchanged.
- **Criteria:** 1, 2; and from 10, the catalog fields. Every load error has a test. Every shipped recipe and fixture keeps its hash.
- **Docs:** §5.1, §5.2, §5.3. Manual: `admin/recipes-and-vendoring.md`. §5.5's `when_unbound` rule moves to Slice 2, with its behavior.
- **Effort:** M

### Slice 2: start, binding and establishing

- **Outcome:** a continuing run binds its own records, and runs its establish steps when a record is missing.
- **Criteria:** 3, 4. Auto-binding recorded with `bound_by: continuity`. Skipping by `when_unbound` ANDed with `applies_to`. `roles_to_establish` in packets. Rebinding unchanged.
- **Docs:** §5.5, §8.6, §7.1, the event table. Manual: `user/`.
- **Effort:** M

### Slice 3: publishing and close

- **Outcome:** a later run updates a standing record silently, including from a workspace step. A run that neither updates nor declares a record unchanged can't complete.
- **Criteria:** 5, 7, 8, and the workspace source from 2. A three-run scenario with no publish conflict, one run declaring `unchanged`, one skipping the producer. A coding step's commit recorded as a version. An owner edit still conflicts.
- **Docs:** §10.4, §8.7, §7.2. Manual: `user/`.
- **Effort:** M

### Slice 4: concurrent runs

- **Outcome:** no update is lost under any strategy.
- **Criteria:** 6, 9. Two concurrent runs under `reconcile` (held, merged, checked again), `serialize` (queued on the lease; owner release, then a reconcile) and `append` (a rewrite refused). The same with a workspace source.
- **Docs:** §8.9, §10.4, the event table. Manual: `reference/commands.md`, `user/`.
- **Effort:** L

### Slice 5: visibility, adoption and framing

- **Outcome:** the owner sees each record's state, adoption lists missing records, and framing shows which recipe produces an input.
- **Criteria:** 10, 11, 12, 13. The `documents()`, `status`, `board` and `check` fields. Baseline `missing_record` gaps and attestation. Producer hints that never bind.
- **Docs:** §13.1 and the Director's guidance, §11.5, §11.6, §17. Manual: `admin/recipes-and-vendoring.md`, the rest of `user/`.
- **Effort:** M

## Log

### 2026-12-06: Request and Design approved; Slice 1, the format and the catalog

- The owner answered Q1 to Q11 "all as suggested" (Decision [0196](../decisions/0196-handoff-contract-details.md)) and approved the Request and Design. Status `in-progress`.
- **The workspace source's syntax** is `from: steps.<id>.workspace` with a separate `path`, the precise form of 0196 Q8's `steps.<id>.workspace: <path>`.
- **Models** (`models.py`):
  - `Recipe.continuity`, absent meaning terminal (`continuity_kind`).
  - `Recipe.project_outputs` (`ProjectOutput {role, description, media_type?, from, path?, standing?, concurrency?}`), with `is_standing` (default true exactly in a continuing recipe), `standing_outputs` and `output_concurrency` (default `reconcile`).
  - `when_unbound` on steps, groups and gates.
- **Loader** (`recipe.py`):
  - `_check_project_outputs`: the load errors in §5.3, and the warning `continuity.no_standing_role`.
  - `_check_when_unbound`: `when_unbound.unknown_role` and `when_unbound.on_triage`.
  - Two load rules beyond the criteria, both following from 0195's definitions: a terminal recipe may not declare `project_outputs` (`project_outputs.terminal`), and a continuing recipe with no standing role is warned.
  - Hashes are unchanged: a recipe's hash is its package bytes.
- **Catalog** (`frame.py`, `packet.py`): `catalog.summaries` carries `continuity` and `project_outputs {role, description, media_type?, standing}`. Framing's listing does not: `baton-frame@2`'s published listing schema forbids extra fields, so in Slice 5 framing's producer hints come from Baton's own listing.
- **Not yet acted on:** `when_unbound` is accepted and checked, but nothing skips by it until Slice 2.
- **Published format:** `formats/baton-recipe-1.schema.json` regenerated.
- **Tests:** `tests/test_handoff_contract.py` covers:
  - declaring standing, feeder and workspace roles, and their defaults;
  - absent continuity is terminal, and no shipped recipe changes;
  - every load error;
  - `when_unbound` on steps, groups and gates, and refused on triage;
  - the catalog fields, and that framing's listing still validates against `baton-frame@2`'s schema;
  - the published format.
- **Docs:** `design/recipes.md` §5.1, §5.2, §5.3. Manual: `admin/recipes-and-vendoring.md#project-outputs`.

- **Repair (full suite red on `ed7c854`, 1 failure):** `tests/test_continuity.py::test_records_golden`, a slow test the quick gate skips, replaced `recipe_listing` with a stand-in that did not take `with_outputs`. Its stand-in now takes it. No other stand-in is left without it.

### 2026-12-06: Slice 2, start, binding and establishing

- **Continuity bindings** (`documents.py`):
  - `continuity_bindings` finds, at start, each standing role's document at its fixed path (`standing_path` renders the artifact's `publish.to` or the workspace `path` over `paths.*` and `project.*`).
  - `accepted_bytes` reads the latest accepted version from the CAS that holds it. The accepted version is bound, never an unconfirmed edit of the living file, and the upstream-change report shows the edit.
  - `record_continuity_binding` writes `project_input_bound {bound_by: continuity}`, actor `runtime`, with no `decision_id` and no `human_decision`.
- **Start** (`engine.py` `start`):
  - It takes `owner_roles`, the roles bound at start by `--bind` or by a framing part, which take the place of continuity.
  - `run_started` records `roles_unbound` (a recipe that is continuing or uses `when_unbound`) and `roles_to_establish` (continuing only). Other runs' `run_started` is unchanged.
- **Skipping:**
  - `_advance` skips a step or group whose `when_unbound` roles were all bound at start (`step_skipped {cause: when_unbound, roles}`), before any rating, so the AND with `applies_to` holds.
  - `gate_included` takes the unbound roles at every call site in the engine and the packet. Adoption and assessment pass none, so a gate applies there.
  - A re-triage's `included` honors `when_unbound`, so it never brings such a step back.
- **Packets** (`packet.py`):
  - A role to establish is `not_applicable` ("this run establishes it") even when required.
  - `roles_to_establish` appears in the manifest, and a *Records to establish* section in `INSTRUCTIONS.md`, only when there are some.
  - `source.bound_by: continuity`, and a carried-forward record is described as "the record this process keeps".
- **Status and the run's record:**
  - `project_inputs_status` shows `bound_by` and `to_establish`, and never lists a role to establish under `waiting_on_binding`.
  - The run's record (`docs.py`) says "carried forward" and "to be established by this run".
- **A new load error:** `project_outputs.standing_many`. A standing role is one living document, so its `project_inputs` role may not be `many`.
- **Tests** (in `tests/test_handoff_contract.py`, in process over a bare store):
  - a first run establishes: the survey runs, the input is not applicable, the manifest and instructions, and the establishing human check applies;
  - a later run binds by continuity without asking: the survey is skipped, the packet holds the record, and the check is skipped;
  - an edited living file: the accepted version is bound and the edit is reported;
  - an owner binding at start replaces continuity;
  - rebinding works as before;
  - `when_unbound` AND `applies_to`;
  - a role bound at start skips before any rating;
  - a recipe without the contract records nothing new.
- **Docs:**
  - `design/recipes.md` §5.5;
  - `design/runtime.md` §8.6 and the event table (`run_started`, `step_skipped`, `project_input_bound`);
  - `design/packets.md` §7.1 (`roles_to_establish`, `source.bound_by`).
  - Manual: `user/start-with-a-goal.md`.

### 2026-12-06: Slice 3, publishing and close

- **`handoff.py`** (new) holds the contract's publishing and close:
  - `standing_current`: the silent-update rule.
  - `intake_problems`: update or declare unchanged, never both. No "unchanged" for a record being established or for a role the step doesn't hand on.
  - `record_due`: on acceptance, `output_unchanged` from a result's declaration (actor `worker`), or by itself for a skipped or imported producer (actor `runtime`), and a workspace record's `artifact_published {source: workspace, role, commit_sha?}`.
  - `missing`: the close check.
  - `exit_lines`: the packet's exit criteria.
  - `summary`.
- **Publishing** (`publish.py`):
  - `due` passes the standing role to `conflict_reason`, which writes silently when this run bound the latest version, or established it, and the living file still holds it.
  - An edit by the owner outside Baton still raises the ordinary conflict.
  - A workspace record is not tracked for drift.
- **Intake** (`models.py`, `intake.py`, `engine.py` `submit`):
  - `Result.unchanged [{role, reason}]`, kept in `result_submitted`.
  - A standing record's artifact is exempt from the "required artifact" rule, since the handoff check enforces it.
- **Close** (`engine.py` `refresh`): completion waits on `handoff.missing`. `status` shows `handoff_missing`, and `board` shows those whose producer is done.
- **Events:** `output_unchanged` joins the deliverables events.
- **Showing it:**
  - A human gate's request shows "Records left unchanged" (`interactions.py`).
  - The step record and the run summary's *Handed on* section say what was updated, kept or left unchanged (`docs.py`).
- **A choice made here:** a publication the owner chose to `keep` counts as handed on, since the owner decided the record stays as it is.
- **A newer version since this run bound the record** still raises §10.4's ordinary conflict. Slice 4 turns that into the hold and its strategies.
- **Tests** (in-process):
  - three runs on one record: establish with the owner's check, update silently, then unchanged with a reason, plus the summary;
  - each intake refusal: missing, both, unknown role, empty reason, unchanged while establishing;
  - an owner edit still conflicts;
  - `handoff.missing` before and after;
  - a skipped producer is unchanged and the run completes;
  - a coding step's record: established, recorded as a version with its commit, bound by the next run, refused when neither changed nor declared, or changed but declared unchanged, then accepted when changed.
- **Docs:**
  - `design/packets.md` §7.1 (exit criteria), §7.2 (`unchanged`);
  - `design/runtime.md` §8.7 (handing on) and the event table;
  - `design/persistence.md` §10.4 (the silent update; a record a workspace step commits).
  - Manual: `user/check-on-your-work.md`.

### 2026-12-06: Slice 4, concurrent runs

- **What a run has seen** (`handoff.seen`): the version it bound (none when it establishes the record), raised by each newer version Baton gives it later, from an `output_held` or a `role_lease_acquired`. The silent update (§10.4) now asks whether the record's latest version is one the run saw, or its own.
- **The hold** (`engine._output_held`, before `step_passed` in `_run_gates`, so after every gate): an attempt that updates a standing record that moved on records `output_held {role, path, bound_version, current_version, current_sha256, current_run?, step, strategy}` and readies the step with `not_counted: true` (the trial mechanism's budget rule). Every acceptance of a top-level step passes there, so a human gate approved days later is checked too. `unchanged` is never held.
- **The merge attempt** (`packet.build_packet`): input `<role>.latest` (`from: project.<role>.latest`, `source {kind: latest}`), `manifest.reconcile`, and an INSTRUCTIONS section "Merge required". It stays on later attempts of the step.
- **`append`** (`handoff.append_problems`, at intake): the new bytes must begin with the seen version's bytes, else `output.append_rewrote`, a counted retry. After a hold the prefix is the newer version.
- **`serialize`**: a role lease is a fact in the run's log (`role_lease_acquired`, `role_lease_released`), not a lock file, so a closed run never holds one. `Api._dispatch` takes it under the project lock before starting a producing step. Behind another run's lease it records `waiting_on_lease` once per holder and returns `waiting_on_lease` without starting. A run that takes the lease after the record moved on records the newer version on the lease, so its first attempt merges and is never held. Leases are released at `run_completed` and `run_abandoned`, or by the owner (`release-lease`, `handoff.release_by_owner`). Baton has no "failed" run state, so there is no release on failure.
- **One departure from the Design:** a step behind a lease is not queued to start by itself, as a workspace-queue entry is. It stays `ready`, `status` shows `waiting_on_lease` (with `waiting_since`) and the holder's `role_leases`, and the Director dispatches it again. A queue would mean a second auto-starting queue beside the workspace one, for a wait that usually lasts a whole run. Raised with the owner in the slice report.
- **Workspace source:** another run's committed version in the tree is not this run's change (`_workspace_changed` and `_record_workspace` compare with the latest accepted version too). The hold and the `append` check use the file as committed.
- **Two runs establishing one record:** the second is held (`bound_version: 0`) and merges into the first's version.
- **Surface:** `baton release-lease <run> <role> --note` and MCP `release_lease`; `status` gains `waiting_on_lease` and `role_leases` (continuing runs only), and `board` shows `waiting_on_lease`. Event types `output_held`, `role_lease_acquired`, `role_lease_released`, `waiting_on_lease` (deliverables area).
- **Tests** (in-process):
  - reconcile: held, not published and no conflict; the merge packet; checked again and published silently;
  - an attested newer version holds too; `unchanged` is never held; two runs establishing one record;
  - append: a rewrite refused, a stale append held, then refused until it begins with the newer version;
  - serialize: the second run waits, recorded once; the lease goes at completion; the second run's first attempt merges with no hold;
  - the owner's release (note required, only the holder), after which the holder is held and merges; abandoning releases;
  - a coding step: another run's commit is not its change; held, merged and recorded as version 3.
- **Docs:**
  - `design/runtime.md` §8.9 (no lost update, the strategies, role leases) and the event table;
  - `design/persistence.md` §10.4 (the silent update by what the run saw; the workspace source);
  - `design/packets.md` §7.1 (`reconcile`, `<role>.latest`);
  - `design/director-interface.md` §13.1 (`release_lease`).
  - Manual: see Manual edits.

### 2026-12-06: Slice 5, visibility, adoption and framing; done

- **The owner on Slice 4's departure:** "Ready state with assistant dispatch is ok." A step behind a lease stays ready, and the Director dispatches it again. §8.9 says so, and no longer names a `next` command, which doesn't exist.
- **The record says which role a document is.** `artifact_published` gains `role` and `standing` for any `project_outputs` artifact (`handoff.output_role_for`; workspace publications too); `output_unchanged` and `waiting_on_lease` gain `path`. So `handoff.records` reads every standing record from the logs alone: `{role, recipe, last_run, unchanged_since, held [{run, step}], lease {run, since, queued [{run, waiting_since}]}}`.
- **Visible** (criterion 10):
  - `documents()` adds `standing` to each standing record (`documents.list_documents(standing=True)`; other callers unchanged).
  - `status` adds `output_held` (merges owed, `handoff.open_holds`) beside Slice 4's `waiting_on_lease` and `role_leases`, and `board` shows `output_held`.
  - `check` warns `document.handoff_held` and `document.lease_waiting` (`handoff.check_warnings`).
- **Producer hints** (criterion 10, Q10; `handoff.producer_hints`): each unbound input role of a part's recipe, except its own standing records, is matched by name against other catalog recipes' `project_outputs`, with the latest document each published for it (`handoff.published_roles`).
  - The part's `next` adds "not yet given, but available to propose: …", and so does the process plan.
  - The `select` option's entry gains `producers`.
  - `status` gives `producers` on `waiting_on_binding`. Nothing binds.
  - A failure to list is noted (`frame.hints_unavailable`) and framing goes on.
- **Adoption** (criterion 11): `adopt.missing_records` adds `{kind: missing_record, role, description, path, note, attest: false, file_exists}` gaps for a continuing recipe.
  - `check_baseline` checks `attest`.
  - `establish_baseline` attests each chosen file under the baseline's decision (`documents.attest(decision_id=)` records no second decision). It then binds the file into each work-item run that would have established it (`project_input_bound {bound_by: baseline}`), before their work is readied.
  - `RunRecord.roles_to_establish` and `unbound_roles` leave such roles out, so `when_unbound` steps skip.
- **The Director's guidance** (`skills/baton-director/SKILL.md`, mirrored in §13.1's guidance): own records are never proposed; hints are proposals; what to say for `output_held`, `waiting_on_lease` and `handoff_missing`; Baton checks shape only (criterion 12).
- **Tests** (in-process):
  - `documents()` after establish, update and two unchanged runs;
  - a held update shown until merged, with its `check` warning;
  - a lease and its queue with waiting times, its warning, and release;
  - hints with and without a published brief, none for a bound role, and a feeder's brief that is no standing record;
  - adoption gaps (none once attested, none for a feeder);
  - the baseline's `attest` checks;
  - a baseline-attested record carried forward instead of established.
- **Docs:**
  - `design/persistence.md` §10.4 (`documents()` `standing`, the `check` warnings);
  - `design/director-interface.md` §13.1 (`documents`, `status`, `board`; the guidance);
  - `design/adoption-and-framing.md` §11.5 (missing records), §11.6 (producer hints);
  - `design/testing.md` §17 (the handoff scenarios).
  - Manual: see Manual edits.
- **Criteria:** 1–13 are demonstrated by `tests/test_handoff_contract.py` (criterion 13 by `test_docs` and `test_manual`). Status `done`. 2026-12-builder-continuity is ready to start; its open questions are asked then.

- **Repair** (the full suite on `e8473cf` was red: `test_check::test_tampered_event` and two `test_versioning` tests): `check` crashed on a run log it can't read. `handoff.records` collected the project's documents, which reads every run log, even when there was no standing record. It now returns early when there is none, and `check` treats a `StoreError` from the handoff warnings as already reported by its integrity pass.
