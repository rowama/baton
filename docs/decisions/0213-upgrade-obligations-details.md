---
id: "0213"
title: "Upgrade obligations: the comparison is a report and changing an active obligation needs the owner's decision; adoption happens at vendoring and at a workstream's recipe change; authors declare formats and renames; old writers are named and cannot publish an older format; removed outputs stay available"
status: accepted
date: 2026-12-10
source: 'Owner, 2026-12-10, answering change 2026-12-upgrade-obligations'' open questions Q1-Q7: "Accept all as suggested."'
sections: ["§5.1", "§5.3", "§8.6", "§10.4", "§13.1", "§14.2"]
---

# 0213. Upgrade obligations: the comparison is a report and changing an active obligation needs the owner's decision; adoption happens at vendoring and at a workstream's recipe change; authors declare formats and renames; old writers are named and cannot publish an older format; removed outputs stay available

## Context

Change [2026-12-upgrade-obligations](../changes/2026-12-upgrade-obligations.md) makes Baton show what a new recipe version changes for the records a workstream keeps, supplies and reads before the workstream adopts it. A workstream either pins a recipe version or takes the newest vendored one (Decision [0208](0208-workstreams-details.md)), so today vendoring a new version adopts it for every unpinned workstream without a decision. The change doc lists seven questions with suggested answers and their rationale.

## Decision

Accepted as suggested:

- **Q1. Report or gate.** The comparison is a report. Adopting a version that changes an active obligation needs the owner's recorded decision; a purely compatible upgrade proceeds as today. When a field's meaning may have changed, the report says so and the Director offers a domain review, never starting one itself.
- **Q2. Reverting.** When a workstream returns to an older version, the report checks each active record's format against what the older version reads, and names any record that needs a compatible earlier version recovered.
- **Q3. Where adoption happens.** At `vendor`, for every workstream that would take the new version by itself (unpinned workstreams and the recipe's unnamed runs): an obligation change returns `needs_owner`, as a step-signature change does, and the owner approves with their words or first pins the workstreams that should stay. At `workstream set --recipe id@N`, for a pinned workstream: the same report, and the owner's words are the adoption decision.
- **Q4. What counts as a change.** Baton detects mechanical differences in each active record (present or removed, path, media type, schema, bundle layout, standing, intrinsic or optional, truth-check gates). A recipe author declares a change of meaning with a record's `format: N` (absent: 1). A consumer's input role may say which formats it reads (`formats`). A schema change with no format change is shown as the author claiming compatibility, never as unchanged.
- **Q5. Renames.** `renamed_from: <old role>` on a role. Old pins, bindings and run logs resolve through the alias permanently. The adopting workstream's own entry is updated to the new name within the adoption decision; other workstreams binding the old name keep working through the alias, and the Director offers to update each one. An undeclared candidate match is shown as ambiguous, never guessed.
- **Q6. Old writers.** The report names every active run on an older version that writes a shared record (a standing record or a bundle); the owner's decision says whether each finishes or is abandoned first. An old run cannot publish a record whose latest accepted version has a newer format: it is refused, its output kept, for the owner to decide.
- **Q7. Removed outputs.** The report names the consumers and says the last version stays available indefinitely: Baton never deletes accepted versions, and consumers keep binding that version until the owner switches them.
