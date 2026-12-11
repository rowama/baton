---
id: 2026-12-upgrade-obligations
title: "Before a workstream adopts a new recipe version, Baton shows what changes for the records it keeps, supplies and reads, and for the workstreams that rely on them"
status: user-testing
level: major
decisions: ["0213", "0214", "0204", "0205", "0206", "0207", "0208", "0212"]
touches: [design/versioning.md, design/recipes.md, design/runtime.md, design/persistence.md, design/gates-and-reviews.md, design/director-interface.md]
manual: [admin/recipes-and-vendoring.md, admin/director-commands.md, reference/commands.md, context.yaml, anchors.yaml, user/new-versions-of-a-process.md, recipe-sources/recipe-builder.md, recipes/recipe-builder.md]
---

# Before a workstream adopts a new recipe version, Baton shows what changes for the records it keeps, supplies and reads, and for the workstreams that rely on them

## Request

### Problem

Recipe versions are immutable. Several can coexist, and a run pins its version and hash (§14). Vendoring checks changed or reused step ids, step signatures and programs that need approval (§5.8). None of that shows whether a new version still honors what a project relies on. A new version can pass every check while it:
- moves a standing record to a new path, so the next run treats years of work as a missing first record;
- drops an output another workstream consumes;
- changes a record's format or meaning.

With workstreams ([2026-12-workstreams](2026-12-workstreams.md)), "what the project relies on" has an answer: each workstream's active records, and the consumers and writers of each.

Discussion: the white paper's "What a smooth upgrade would preserve", [response](../catchall/project-continuity-and-recipe-upgrades-response.md) §5, and [version 2](../catchall/project-continuity-and-recipe-upgrades-v2.md), "Recipe reuse and upgrades".

### Acceptance criteria

1. **Compared against obligations.** Before a workstream adopts a new version, Baton compares it with that workstream's active records and the other workstreams that consume or write them.
2. **Identity survives renames.** A recipe can declare that a role was renamed (`renamed_from:`) and give a record a format version. Old pins and bindings resolve through the alias. An ambiguous match is shown, never guessed.
3. **The owner sees consequences in plain terms.**
   - A compatible improvement or a new optional record carries forward with no question.
   - A rename, a move or a bundle layout change names who is affected.
   - A removed output names its consumers and how long the last version stays available.
   - A changed format, meaning, assurance or mandatory duty is surfaced before adoption, with domain review where a field's meaning may have changed.
4. **Old writers.** Runs still active on an older version that write a shared record are identified before the change is adopted. The owner finishes, isolates or transitions them deliberately.
5. **Adoption is a decision.** A version that changes an active obligation is adopted for a workstream only by a recorded owner decision. Runs already started keep their version.
6. **Manual and design are current.**

### Open questions

Decided 2026-12-10, all as suggested: Decision [0213](../decisions/0213-upgrade-obligations-details.md). Q1 and Q2 were in the Request; Q3 to Q7 were raised when the change was taken up, from how recipe versions reach workstreams today. They are kept as asked, for their rationale.

1. **Report or gate.** *Suggested:* the comparison is a report, and adopting a version that changes an active obligation needs the owner's recorded decision (criterion 5). Purely compatible upgrades proceed as today. When a field's meaning may have changed, the report says so and the Director offers a domain review, never starting one itself. *Rationale:* matching names and schemas can show some compatibility mechanically, never that a field still means the same thing (0206: Baton reports; the owner decides).
2. **Reverting.** When a workstream returns to an older version, how are records the newer version wrote handled? *Suggested:* the report checks each active record's format version against what the older version reads, and names any record that needs a compatible earlier version recovered.
3. **Where adoption happens.** A workstream either pins a version (`recipe: software@3`) or takes the newest vendored (Decision 0208), and so do unnamed runs, so today vendoring a new version adopts it for every unpinned workstream with no decision. *Suggested:* two places. At `vendor`, the report covers every workstream that would take the new version by itself; an obligation change returns `needs_owner`, as a step-signature change does (§5.8), and the owner approves with their words or first pins the workstreams that should stay. At `workstream set --recipe id@N`, a pinned workstream gets the same report, and the owner's words are the adoption decision. *Rationale:* it reuses the two approval points that exist; nothing changes a workstream's configuration without the owner.
4. **What counts as a change, and what a format version is.** *Suggested:* Baton detects mechanical differences in each active record (present or removed, path, media type, schema, bundle layout, standing, intrinsic or optional, truth-check gates). The author declares a change of meaning with `format: N` on the record (absent: 1). A consumer's input role may say which formats it reads (`formats: [1, 2]`). A schema change with no format change is shown as "the author says compatible", never as unchanged. *Rationale:* Baton cannot detect meaning, so the author declares it, and every mechanical difference is shown beside the claim.
5. **Renames.** *Suggested:* `renamed_from: <old role>` on a role. Old pins, bindings and run logs resolve through the alias permanently. The adopting workstream's own entry is updated to the new name within the adoption decision; other workstreams binding `from: ws.oldrole` keep working through the alias, and the Director offers to update each. An undeclared candidate match is shown as ambiguous, never guessed. *Rationale:* changing another workstream's configuration is its own decision (0208, 0212 B6).
6. **Old writers.** *Suggested:* the report names every active run on an older version that writes a shared record (a standing record or a bundle); the owner's decision says whether each finishes or is abandoned first. Isolating or transitioning a run is not available (worktree isolation and mid-run upgrades are deferred, 0010, §14.2). As a safeguard, an old run cannot publish a record whose latest accepted version has a newer format: refused, its output kept, for the owner to decide. *Rationale:* leases already stop two runs writing at once; the real risk is an old run writing an older format over a newer one.
7. **Removed outputs.** *Suggested:* the report names the consumers and says the last version stays available indefinitely: Baton never deletes accepted versions (the CAS, the bundle refs), and consumers keep binding it until the owner switches them. *Rationale:* it is already true; the report says so.

## Design

Written 2026-12-10 against the built workstream and bundle mechanics (2026-12-workstreams, 2026-12-builder-workstreams and 2026-12-bundles all built, in user-testing; the owner chose to design this change before trying them). Decided by 0213. The questions it raised are Decision [0214](../decisions/0214-upgrade-obligations-mechanics.md), listed below as U1 to U6; the owner approved the Design and accepted each as suggested on 2026-12-10.

### Shape of the design

An **obligation** is what a workstream's active records promise: each record it keeps (where, in what format, with which checks), each it hands on (and who reads it), each it reads (and from whom). Upgrading a recipe compares those promises in the version the workstream uses with the version it would adopt. Everything reuses what exists:

| Mechanic | Built on |
|---|---|
| Declaring a format and a rename | Two optional keys on `project_inputs`/`project_outputs` entries, additive in `baton-recipe/1` |
| The comparison | A pure function over two loaded recipes, one workstream's entry and the project's logs, like `signature_flags` (§5.8) |
| Who is affected | Workstreams' standing bindings (`bind {from}`, §8.6), active runs' `project_input_bound` events, active runs' pinned recipe and `records_active` |
| Approval at vendoring | The existing `needs_owner` → `--approved --note` round trip (§14.2) |
| Approval at a workstream's recipe change | `workstream set`'s recorded decision (§13.1), with the same `needs_owner` round trip |
| The older-format safeguard | An implicit gate that escalates, as the `bundle` gate does (§9) |

### 1. Recipe format (§5.1, §5.3)

- **`format: <n>`** (an integer ≥ 1) on a `project_outputs` entry: the version of the record's format and meaning, raised by the author when a reader written for the old format could misread the new one. Absent: 1. A standing record's `project_inputs` entry of the same role may repeat it and must agree (`project_outputs.format_mismatch`).
- **`formats: [<n>, …]`** on a `project_inputs` entry: the formats this role reads. Absent: for a standing record, its own output's `format`; for any other read, `[1]` (U1). Non-empty, each ≥ 1 (`project_inputs.bad_formats`).
- **`renamed_from: <role>`** (or a list) on a `project_inputs` or `project_outputs` entry: the role's earlier names. A standing record says it on both entries alike (`project_outputs.renamed_mismatch`). Refused: naming the role itself, a role the same recipe still declares, or one old name claimed by two roles (`recipe.renamed_from`).
- Additive: a recipe without these keys loads and hashes as before. `recipes()` and `catalog.summaries` carry `format` and `formats` when declared.

### 2. Resolving through renames (§8.6, §10.4, §13.1)

- A recipe id's **alias map** is the union of `renamed_from` over every vendored version, followed in version order (a → b → c resolves a to c). Two vendored versions that take one old name to different roles make that name **ambiguous**: it resolves to nothing, and every place below reports `role.ambiguous_rename`, naming the candidates, instead of guessing.
- Lookups that go through it: a standing record's continuity (when nothing is at its path, a run binds the latest version that a run of the same workstream on another version of the recipe published under its current or an earlier name, recorded as `moved_from`, so a renamed or moved record is never a "missing first record"); a bundle's role (its id is fixed already, 0212 B3); a standing binding `{from: <ws>.<old role>}`; `bind <run> <old role>`, which binds the new role and says so (`was`). A workstream's own `records` and `bind` keys are not resolved through aliases: adopting the version rewrites them (section 4).
- Old run logs are never rewritten. A listing shows the current name and, where it differs, `was`.

### 3. The comparison (a new section of versioning.md, 14.4)

`obligations(recipe, workstream?, source?)` (CLI `obligations <id@version> [--workstream <id>] [--source <package>]`) is read-only. It compares the version a workstream uses now (`from`: its pin, else the newest vendored) with `to` (a vendored version, or the package at `source` not yet vendored). Without `workstream`, it reports every workstream that would take `to` (Q3, section 4). For each workstream, each record that is active in `from` or would be active in `to` (its intrinsic records plus its selected optional ones, through the alias map) gets one entry `{role, was?, change, needs_decision, detail, consumers, writers, review?}`:

| `change` | When | Needs a decision |
|---|---|---|
| `unchanged` | Nothing below differs | no |
| `compatible` | Only the description differs, or the schema differs with the same `format` (shown as "the author says compatible", Q4) | no (U2) |
| `added_optional` | A new optional record, or an existing optional one not selected | no: it stays inactive until selected |
| `added_intrinsic` | A new record every run now owes (a mandatory duty) | yes |
| `renamed` | Declared with `renamed_from` | yes |
| `ambiguous` | An active record is gone and one or more new roles match it by path or schema, with no `renamed_from` | yes: shown as a removal plus the candidates, never guessed |
| `moved` | Its path resolves differently over the workstream's paths | yes |
| `bundle_layout` | It became or stopped being a bundle, or a bundle's `file:` changed | yes |
| `format_changed` | `format` differs | yes; `review: true` |
| `assurance_changed` | Its truth-check gates (a gate on its producing step, or one `for` it) were removed or weakened, `standing` or `concurrency` changed, or it went from intrinsic to optional | yes |
| `removed` | It is gone with no rename | yes |
| `reads_unreadable` | A record it reads: the producer's latest accepted format is not in this version's `formats` | yes |

- **Consumers** of a record the workstream hands on: other workstreams with a standing binding from it, and active runs that bound one of its versions. Each with the formats its role reads, so a `format_changed` names exactly who may misread it.
- **Writers** (Q6): active runs of this workstream on another version whose active records keep the record, with their version, whether they hold its lease or grant, and their state.
- **Removed** (Q7): `detail` names the last accepted version and says it stays available; consumers keep binding it until the owner switches them.
- **Reverting** (Q2): when `to` is older than `from`, each kept record's latest accepted `format` is checked against `to`'s `formats` for that role; one it cannot read is `reads_unreadable` and `detail` names the latest accepted version in a format it reads, if any (the version to recover), else none.
- The result: `{recipe, to, workstreams: [{workstream, name, from, to, pinned, records, needs_decision}], needs_decision}`. In plain text, one line per change in the owner's terms, unchanged records counted, not listed.
- Accepted versions now record their format: `artifact_published` and `bundle_accepted` carry `format` when the record declares one (absent: 1), and `documents()` and `bundles()` list it.

### 4. Adoption is a decision (§13.1, §14.2)

- **At `vendor`.** When the version being vendored is newer than every vendored version of its recipe, Baton computes `obligations` for every workstream that takes the newest version: unpinned named workstreams of that recipe, and the recipe's implicit workstreams (shared `~<recipe>` or each unnamed run's own) that have an active run or an established standing record (U3). If any `needs_decision`, vendoring returns `needs_owner` with `obligations` beside any step-signature `flags`, and vendors nothing. `--approved --note` vendors it and records one `human_decision {kind: vendor}` covering both, and `recipe_adopted {recipe, from, to, workstream, decision_id, changes}` in the project log for each workstream whose obligations changed. The other route is to pin those workstreams first (`workstream set <id> --recipe id@<current>`), then vendor.
- **At `workstream set --recipe` and `workstream confirm`.** A change of a workstream's recipe version (or from a pin to unpinned, which means the newest) computes `obligations` for it. If it `needs_decision`, the call returns `needs_owner` with the report and changes nothing; repeating it with `--approved` records the change as today plus `recipe_adopted` under the same decision (U4). A purely compatible change needs no `--approved`.
- **The workstream's entry follows a rename.** Adopting a version that renames an active record rewrites the adopting workstream's own `records` and `bind` entries to the new names within the same `workstream_set` (Q5). An intrinsic record that becomes optional is added to the workstream's `records`, so it never silently becomes inactive (0208 Q3). Other workstreams' entries are left alone; `workstreams()` marks a binding through an alias (`via_alias`), and the Director offers to update it.
- **Runs already started keep their version** (as today, §14.2). Old writers are listed in the report and named in the decision; nothing is abandoned or paused by the adoption.

### 5. An older format cannot overwrite a newer one (§8.9, §10.4)

- At intake, publishing a record (a document, or a bundle version) whose role's `format` in the run's pinned recipe is lower than the latest accepted version's `format` fails the implicit `record_format` gate (§9), as a write into another's bundle fails the `bundle` gate: `record_format_older {role, run_format, latest_format, latest_version}`. The step escalates; its result is kept in the record and a bundle's edits are preserved under its recovery ref (as `bundle.grant_revoked` does, §8.9). Nothing is published.
- The owner decides through the escalation's choices: abandon the run, or `waive <run> <step> record_format --reason "<owner's words>"`, which publishes it as the newest version (U5). It is never retried automatically, since a retry would produce the same format.

### 6. The Director (§13.3)

- Before vendoring a recipe or changing a body of work's recipe, it runs `obligations` and tells the owner in their terms what changes for each body of work: "The new version moves the firmware notes to a new folder, and the app's work reads them, so it needs your say." Compatible changes get one line ("Nothing it keeps or hands on changes").
- For `format_changed` it says what the author changed if the recipe's description says, and offers a domain review before adopting; it never starts one on its own judgment.
- It names old writers and asks, per run, to let it finish on its version or to stop it first, in the owner's words.
- After a rename, it offers to update each other body of work that still reads the record by its old name.
- When the `record_format` gate fails, it explains that this job was started on an older version and would replace newer work with the older format, and asks whether to stop the job or keep its result anyway.

### 7. Recipe builder (§5.7)

- From recipe-builder@18, a design that revises an existing recipe (`parent` names it) compares its records with the parent's and records, per changed record, whether it is a rename (`renamed_from`) and whether its meaning changed (`format` raised), asking the owner when it cannot tell. `recipe check --require-handoff` holds the package to the design's `renamed_from` and `format` (U6).

### Doc edits

- `design/recipes.md` §5.1: `format`, `formats`, `renamed_from`; §5.2: `catalog.summaries` carries `format`/`formats`; §5.3: their load errors; §5.7: recipe-builder@18 designs renames and format changes.
- `design/runtime.md` §8.2: `recipe_adopted`; `format` on `artifact_published` and `bundle_accepted`; §8.6: alias resolution for continuity and standing bindings; §8.9: an older format at intake. *(Added to `touches:`.)*
- `design/gates-and-reviews.md` §9: the implicit `record_format` gate.
- `design/persistence.md` §10.4: a record's format on its versions; history found through renames.
- `design/versioning.md` §14.2: vendoring and a workstream's recipe change compare obligations; a new section 14.4, *Recipe upgrades and obligations*: the comparison, its change kinds, consumers, writers and reverting.
- `design/director-interface.md` §13.1: `obligations`; `vendor` and `workstream set` return `obligations` with `needs_owner`; `via_alias` in `workstreams()`; `format` in `documents()`/`bundles()`; §13.3: the director skill wording above.
- `docs/README.md`: the row for the new section 14.4; Decisions 0213 and 0214.

`touches:` drops `design/layouts.md` and `design/platform-and-security.md` (not edited) and adds `design/runtime.md`, `design/persistence.md` and `design/gates-and-reviews.md`.

### Manual edits

- `manual/admin/recipes-and-vendoring.md`: what vendoring now asks, pinning a body of work before vendoring, `obligations`.
- `manual/admin/director-commands.md`: `obligations`; `--approved` on `workstream set`.
- `manual/reference/commands.md`: regenerated.
- A recipe-authoring topic: `format`, `formats`, `renamed_from`, when to raise a format.
- `manual/user/`: a short topic on upgrading the process a body of work follows (what the Director will show and ask).
- `recipe-sources/recipe-builder.md` and `recipes/recipe-builder.md`: renames and format changes in the builder.

### Decisions

- [0213](../decisions/0213-upgrade-obligations-details.md) (accepted 2026-12-10): Q1 to Q7.
- [0214](../decisions/0214-upgrade-obligations-mechanics.md) (accepted 2026-12-10): U1 to U6 below.
- [0204](../decisions/0204-workstreams.md), [0205](../decisions/0205-records-selected-per-workstream.md), [0208](../decisions/0208-workstreams-details.md): the workstream and its records. [0206](../decisions/0206-coordination-stops-at-reporting.md): report, never propagate. [0207](../decisions/0207-bundles.md), [0212](../decisions/0212-bundle-mechanics.md): bundles.

### Questions raised by this design (Decision 0214)

- **U1. What a reader reads when it does not say.** *Suggested:* a standing record's input reads its own output's format; any other read reads `[1]`. *Rationale:* conservative: when a producer raises a format, every consumer that never said it reads the new one is named, rather than assumed fine. A consumer written for format 2 says `formats: [2]`.
- **U2. A schema change with the same format.** *Suggested:* shown ("the author says compatible", with the schema difference), but no decision needed. *Rationale:* the author has declared it compatible, and the format is the declared signal (Q4); asking about every schema tweak would train the owner to approve without reading.
- **U3. Which unnamed runs count at vendoring.** *Suggested:* the recipe's implicit workstreams that have an active run or an established standing record. *Rationale:* those are the ones with obligations; an implicit workstream with neither owes nothing, and asking about it would be noise.
- **U4. Approval on `workstream set`.** *Suggested:* the same `needs_owner` then `--approved` round trip as `vendor`, only when the change needs a decision. *Rationale:* `--note` alone is given before the owner has seen the report; the round trip makes the Director show it first, as it does for vendoring.
- **U5. Resolving a failed `record_format` gate.** *Suggested:* the step escalates; the owner abandons the run or waives with their words, which publishes the older format as the newest version. *Rationale:* both are existing choices with recorded words; a third "publish beside" option would need a second version line for one record.
- **U6. Recipe builder.** *Suggested:* include it in this change (slice 5): a builder revising a recipe designs renames and format changes. *Rationale:* without it, the recipes Baton builds would never declare what this change relies on. It could be split into its own change if you'd rather keep this one smaller.

## Plan

Request and Design approved by the owner on 2026-12-10, with U1 to U6 accepted as suggested (Decision [0214](../decisions/0214-upgrade-obligations-mechanics.md)). Six slices; each edits the design docs and manual files it changes.

### Slice 1: formats and renames in recipes

- **Outcome:** a recipe can declare a record's format, the formats a role reads, and a role's earlier names; renamed records keep their history and bindings.
- **Criteria:** 2. `format`, `formats`, `renamed_from` on `ProjectInput`/`ProjectOutput` with their load errors; the alias map over vendored versions and `role.ambiguous_rename`; history, continuity binding, workstream `records`/`bind` and `bind` resolved through it; `format` recorded on `artifact_published`/`bundle_accepted` and listed by `documents()`/`bundles()`.
- **Docs:** §5.1, §5.2, §5.3, §8.2, §8.6, §10.4. **Manual:** the recipe-authoring topic.

### Slice 2: the comparison

- **Outcome:** `obligations` reports, per workstream, what a version changes for each active record, who reads it and who still writes it.
- **Criteria:** 1, 3, 4, Q2. Every change kind in the table; consumers (standing bindings, bound runs) with the formats they read; writers on other versions; removal availability; reverting. CLI, MCP and plain text.
- **Docs:** the new section 14.4 of versioning.md, §13.1. **Manual:** `admin/director-commands.md`, `reference/commands.md`.

### Slice 3: adoption is a decision

- **Outcome:** vendoring and changing a workstream's recipe stop for the owner when an obligation changes, and record the adoption.
- **Criteria:** 5. `vendor` adds `obligations` to `needs_owner` (U3); `workstream set`/`confirm` round trip (U4); `recipe_adopted`; the adopting workstream's entry rewritten for renames and intrinsic→optional; `via_alias` on others' bindings; compatible upgrades unchanged.
- **Docs:** §14.2, §13.1, §8.2. **Manual:** `admin/recipes-and-vendoring.md`.
- **Repair:** the full run of this slice was red: three slow tests from Slices 1 and 2 vendored a version that changes a record without the owner's approval, which this slice makes wait for it, so version 2 was never vendored. They now vendor it with `approved=True`; the quick gate had not run them (`slow`).

### Slice 4: an older format cannot overwrite, and the Director

- **Outcome:** an old run cannot publish an older format over a newer one without the owner; the Director explains upgrades in the owner's terms.
- **Criteria:** 4, 6. The `record_format` gate at intake for documents and bundles; escalation and waive (U5); the director skill (§13.3); the user topic.
- **Docs:** §8.9, §9, §10.4, §13.3. **Manual:** `manual/user/` topic.

### Slice 5: recipe builder designs renames and format changes (U6)

- **Outcome:** recipe-builder@18 records renames and format changes when it revises a recipe, and `recipe check` holds the package to them.
- **Docs:** §5.7. **Manual:** `recipe-sources/recipe-builder.md`, `recipes/recipe-builder.md`.

### Slice 6: the trial

- **Outcome:** over the CLI, a two-workstream project (a producer handing a record to a consumer) vendors a producer version that renames one record and raises another's format: vendoring stops, the report names the consumer and an old writer, the owner approves, the old run's older-format publication fails the `record_format` gate and the owner decides it, and the consumer keeps reading through the alias. Then the producer reverts, and the report names the record to recover.

## Log

### Slice 1: formats and renames in recipes

- **Summary:** `format` on `ProjectOutput` (`format_version`, absent 1), `formats` and `ProjectInput.reads()` (U1), and `renamed_from` (one or a list) on both, with the load errors `project_outputs.bad_format`, `project_inputs.bad_formats`, `project_outputs.format_mismatch`, `project_outputs.renamed_mismatch` and `recipe.renamed_from` (`recipe.py`, `_check_record_formats`). `renames.py`: a recipe id's aliases over every vendored version, followed in version order, an ambiguous name resolving to nothing (`role.ambiguous_rename`); `Project.role_aliases`. Resolved through them: continuity binding of a moved or renamed standing record (`documents.previous_standing`, `moved_from` on `project_input_bound`); a standing binding `from` an earlier name (`Engine._output_names`, `handoff.latest_of`, `via_alias` in `workstreams()`'s `consumes`, accepted by `workstream set`); `bind` with an earlier name (`was`, shown by the CLI). Each accepted version records `format` when declared (`artifact_published`, `bundle_accepted`, the owner's bundle acceptance), and `documents()`, `bundles()` and `catalog.summaries` list it. `role_listing` shows `renamed_from` only when set, so listings are unchanged otherwise. The published recipe schema is regenerated.
- **Tests:** `tests/test_upgrade_obligations.py`: the keys and their defaults; each load error; a recipe without them unchanged; aliases followed across versions and an ambiguous one refused; a renamed and moved standing record carried on from its old place with its format listed (slow); a binding from an earlier name resolving through the rename, `via_alias`, `bind` with the old name, and the consumer's configuration still accepted (slow).
- **Departure:** Design section 2 said a workstream's own `records` and `bind` keys resolve through aliases. They don't: adoption rewrites them (section 4, Q5), so only another workstream's `from` and the run-level lookups resolve. The moved-record fallback looks only at runs of the same workstream on another version of the recipe, so a path the owner changes in a workstream's `paths` still starts a new record, as before. Corrected in the Design.
- **Docs:** §5.1 (formats and renames), §5.2 (`catalog.summaries`), §5.3 (load errors), §8.2 (`moved_from`, `format`), §8.6 (continuity of a moved record; bindings through a rename), §10.4 (`format` in the listing; a moved record's history), §13.1 (`bind` `was`; `bundles()` and `documents()` `format`; `via_alias`). **Manual:** `admin/recipes-and-vendoring.md` "Changing a record in a new version"; `anchors.yaml`.

### Slice 2: the comparison

- **Summary:** `obligations.py`: `compare` matches one workstream's active records in `from` and `to` by current name through the renames and gives each changed record its kinds (the table in §14.4), `needs_decision`, `detail`, `review` for a format change, `consumers` (workstreams binding it `from` this one, with `reads` and `misreads`; active runs of other workstreams that bound it) and `writers` (active runs of this workstream on another version that keep it, with `holds`). A removed record names its last accepted version as staying available (Q7). Going back names the record the older version can't read and the newest earlier version it can (Q2). `reached` finds the workstreams a newer version reaches by itself: unpinned named ones and the shared implicit one when it owes something (U3). `report` and `text`. `Api.obligations(recipe?, workstream?, source?)`, CLI `obligations`, MCP `obligations`.
- **Tests:** `tests/test_upgrade_obligations.py`: a rename, move and format change named with its reader that misreads and the job still writing on the old version, a pinned workstream not reached (slow); a description change and a new optional record carrying forward, a removed record with its reader and availability, a removed check (slow); going back naming the version to recover (slow); unnamed work reached (in Slice 1's moved-record test).
- **Departure:** a record has no schema of its own in `baton-recipe/1` (artifacts carry only a media type), so Q4's "schema differs with the same format" is a description change (`compatible`) or a media type change (`format_changed`). `changes` is a list rather than one `change`, since a record can be renamed, moved and reformatted at once. A gate made advisory counts as removed. A removed read is `removed` (a decision) only when the workstream's own `bind` names it, else `compatible`. Written into §14.4.
- **Docs:** §14.4 (new) and its index row; §13.1 (`obligations`). **Manual:** `admin/director-commands.md` (`obligations`), `reference/commands.md` regenerated, `context.yaml`, `anchors.yaml`.

### Slice 3: adoption is a decision

- **Summary:** `project.vendor` computes `obligations.report` for the version it vendors: when a workstream that takes it by itself needs a decision, it returns `needs_owner` with `obligations` beside any `flags` and vendors nothing; afterwards the result carries `obligations` whenever a workstream takes it, and the lockfile's `decision` keeps `adopted_by`. `Api.vendor`'s approval records `adopting` in the `human_decision` and, through `Api._record_adoption`, `recipe_adopted` for each workstream whose obligations changed and one `workstream_set {adopted: true}` that rewrites named workstreams' entries (`obligations.adopted_entry`: chosen records and `bind` keys by their new names; a record made optional chosen). `workstream_set` and `workstream_confirm` take `approved`: a recipe version change is compared (`Api._adoptions`), returns `needs_owner` with the report when it needs a decision (`Api._adoption_needed`), and otherwise records the change, its entry rewritten, and `recipe_adopted` under its decision. A version that would keep an established bundle in another folder is refused (`vendor.bundle_moved`, `workstream.bundle_moved`; `obligations.bundle_moves`). `recipe_adopted` is a project-log event type. CLI `vendor` prints the report; `workstream set` and `workstream confirm` take `--approved` and print the report when they stop; MCP `workstream_set` and `workstream_confirm` take `approved`.
- **Tests:** `tests/test_upgrade_obligations.py`: vendoring a version that changes a record waits, then the approval vendors it with `adopting`, `recipe_adopted` and `adopted_by`, and a later compatible version vendors without a stop (slow); a rename rewrites the adopting workstream's own binding within the vendoring decision and leaves another's alone (slow); pinning first keeps vendoring quiet, `workstream set --recipe` stops and then records the adoption, and a hand edit going back waits the same way (slow); a version that would move a bundle is refused at vendoring and at `workstream set` (slow).
- **Departure:** refusing a version that moves an established bundle is a rule the Design did not state: it said a bundle layout change or move needs a decision. Adopting it would establish a new bundle at the new folder and leave the old one's history behind, so it is refused until moving a bundle is supported (2026-12-bundle-breakout). Raised with the owner at the end of the slice.
- **Docs:** §14.2 (vendoring compares obligations; adoption is a decision), §8.2 (`recipe_adopted`, `adopting`), §13.1 (exit 4 for `vendor` and `workstream set`; `approved`). **Manual:** `admin/recipes-and-vendoring.md` "What a new version changes for your bodies of work"; `admin/director-commands.md` (`workstream confirm`); `reference/commands.md` regenerated; `anchors.yaml`.

### Slice 4: an older format cannot overwrite, and the Director

- **Summary:** the implicit `record_format` gate (`engine._record_format_gate`, run after the `bundle` gate through `_after_record_format`): a top-level step producing a standing record or bundle whose latest accepted version is in a newer format than the run's recipe gives it records `record_format_older` and escalates (`record_format_older`) with nothing published; a record declared `unchanged` is not checked. `record_format` is waivable (`reviews.IMPLICIT_WAIVABLE`); the waiver goes on to the declared gates. `record_format_older` is an event type. The director skill and §13.3 gain "New versions of a process": showing `obligations` before vendoring or moving a body of work, the `needs_owner` round trip and pinning first, format changes and a domain review offered, old writers, readers that misread, updating a binding after a rename, the `record_format` escalation, and a refused bundle move.
- **Tests:** `tests/test_upgrade_obligations.py`: a job still on version 1 fails the gate against the format-2 record and escalates with nothing published, then the owner's waiver lets it go on (slow). The skill's calls are checked by the director surface test.
- **Docs:** §9.1 (the `record_format` gate), §8.2 (`record_format_older`), §8.9 (an older format cannot overwrite a newer one), §10.4, §13.3. **Manual:** `user/new-versions-of-a-process.md` (new), `anchors.yaml`.

### Slice 5: recipe-builder designs renames and format changes

- **Summary:** recipe-builder@18. `design_out` and `ledger_file` (whose `handoff` stays identical): a record's `renamed_from`, `format` and `format_reason` (required when the format is above 1), a read's `formats`. `design` takes `catalog.summaries` as `recipes`, so when it revises a process it sees each record's format and earlier names; its prompt keeps roles and formats unless the design says why and has the design document say what was renamed or changed. `generate` writes them as the format's keys. `static/patterns.md` shape 11 gains "Changing a record in a new version"; readiness check 39 audits it. `recipe_check._format_record_problems` and the read check hold the package to the design under `--require-handoff`. `@17` is frozen in `tests/fixtures/recipes/recipe-builder-v17`; the builder tests name `@18`.
- **Tests:** `tests/test_upgrade_obligations.py`: the schema accepts a rename and a raised format with its reason, refuses one without, and the design step reads `catalog.summaries`; the package check reports a missing or extra rename on either role, a format that differs, a standing record's read that does not take its format, and a read's formats that differ. `tests/test_builder_workstreams.py` loads the frozen `@17`.
- **Docs:** §5.3, §5.7. **Manual:** `recipe-sources/recipe-builder.md`, `recipes/recipe-builder.md` (rebuilt).

### Slice 6: the trial

- **Summary:** `tests/test_upgrade_trials.py`, over the CLI: the firmware keeps notes and a plan and the app reads the notes from it. Version 2 renames the notes to a journal and raises the plan to format 2. `obligations --source` and `vendor` (exit 4) report the rename with the app as its consumer, and the format change with the job still on version 1 as a writer; vendoring with `--approved` adopts it. The next job writes the plan in format 2, and the old job's plan in format 1 fails the `record_format` gate with nothing published; the owner abandons it. The app keeps reading the journal through `notes` (`via_alias`), and its next job binds it. Going back to version 1 (`obligations firmware@1 --workstream firmware`) names plan version 1 as the one to recover, and `workstream set --recipe firmware@1` waits for the owner, then records it.
- **Found and fixed:** going back failed. A binding `from` another body of work resolved to the record's newest name (`journal`), which the producer's version 1 does not declare, so `workstream set` refused it. `renames.Aliases.in_version` now gives the name the producer's version uses, in `workstreams.problems` and `Engine._output_names` (so `via_alias` names the role the producer has now).
- **Noted, not changed:** `abandon` of a run with an open escalation exits 4 and lists the escalation in `pending_decisions`, as it did before this change.
- **Tests:** the trial (slow); `in_version` in the renames test.
- **Docs:** §8.6 (the producer's version names the binding).

### User testing

- Every slice is built and the full suite is green on `35ef3e9` (2816 passed). Waiting for the owner to try it (Decision 0199).
