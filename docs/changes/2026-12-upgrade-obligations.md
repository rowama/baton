---
id: 2026-12-upgrade-obligations
title: "Before a workstream adopts a new recipe version, Baton shows what changes for the records it keeps, supplies and reads, and for the workstreams that rely on them"
status: proposed            # ON HOLD: after 2026-12-workstreams
level: major
decisions: ["0204", "0205", "0206", "0207"]
touches: [design/versioning.md, design/recipes.md, design/director-interface.md]
manual: []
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

To be asked of the owner when this change is taken up.

1. **Report or gate.** *Suggested:* the comparison is a report, and adopting a version that changes an active obligation needs the owner's recorded decision (criterion 5). Purely compatible upgrades proceed as today. *Rationale:* matching names and schemas can show some compatibility mechanically, never that a field still means the same thing (0206: Baton reports; the owner decides).
2. **Reverting.** When a workstream returns to an older version, how are records the newer version wrote handled? *Suggested:* the report checks each active record's format version against what the older version reads, and names any record that needs a compatible earlier version recovered.

## Design

To be written when this change is taken up.

### Doc edits

- To be written.

### Manual edits

- To be written.

### Decisions

- [0204](../decisions/0204-workstreams.md), [0205](../decisions/0205-records-selected-per-workstream.md): the workstream and its records, accepted.

## Plan

To be written.

## Log
