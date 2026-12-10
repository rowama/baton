---
id: 2026-12-bundles
title: "A codebase, manuscript or other set of files is a bundle: accepted together, handed on like any record, written only by its steward, and recoverable when a writer stalls"
status: proposed            # ON HOLD: after 2026-12-builder-workstreams (Decision 0208 Q7)
level: major
decisions: ["0207", "0210", "0204", "0205", "0206", "0196", "0010"]
touches: [principles.md, design/layouts.md, design/recipes.md, design/runtime.md, design/persistence.md, design/director-interface.md, design/platform-and-security.md]
manual: []
---

# A codebase, manuscript or other set of files is a bundle: accepted together, handed on like any record, written only by its steward, and recoverable when a writer stalls

## Request

### Problem

A project document is one file with its own version history (§10.4). Much of the real work is sets of files that must be accepted together. An editor reading chapter two against the outline and glossary needs the versions approved with that draft; taking the newest of each separately can hand the editor three different drafts. Source, configuration and interface definitions in a codebase have the same relationship.

Today:

- **The codebase is where the project lives, not a record.** A Baton project is one repository (§2). Workspace steps edit its one working tree, with one writer at a time (Decision [0010](../decisions/0010-workspace-lock-only.md)). Nothing hands a codebase from concept development to software development, pins the version a reviewer read, or lets a project hold the firmware and the app as separate bodies of work with separate histories.
- **No one is accountable for writing.** Role leases (0196 Q11) serialize one standing document. Nothing records who may change a set of files, for how long, or how responsibility passes to another workstream.
- **A stalled writer leaves the owner guessing.** If a worker stops halfway through an edit, nothing shows the last accepted draft, who holds the work, the edits since acceptance, or how to hand it to someone else safely.

Decision [0207](../decisions/0207-bundles.md) settles the direction. Discussion: [response](../catchall/project-continuity-and-recipe-upgrades-response.md) §4 and [version 2](../catchall/project-continuity-and-recipe-upgrades-v2.md), "What a bundle preserves" to "Repository boundaries".

### Acceptance criteria

1. **Bundles are records.** A recipe may declare a bundle role (consumed, standing or supplied), activated per workstream like any record ([2026-12-workstreams](2026-12-workstreams.md)). A bundle has a stable id that survives a move.
2. **A version is an exact snapshot.** Accepting a bundle records its snapshot (Q2), linked to the run, step, decisions and write grant that produced it. An edit elsewhere in the repository is not a change to the bundle. A run that leaves a standing bundle unchanged says why, as for any standing record.
3. **Consumers pin.** A consumer binds a whole accepted bundle read-only, or one identified file from that version. A later reader, on another machine, retrieves exactly those bytes, verified by digest.
4. **One steward, short grants.** Each bundle has one steward workstream. A run of the steward writes only under a write grant (Q3). Another workstream's run that tries to write it is refused. Readers of a pinned version are unaffected by a write in progress.
5. **A document inside a bundle has no producer of its own.** Only the bundle's steward publishes it. A recipe or configuration giving it another producer is refused.
6. **Handover.** The owner can hand a bundle's stewardship to another workstream (Q4). It is recorded with their words, and afterwards the previous steward's runs cannot write.
7. **Stalled writers are visible.** For a bundle whose grant has outlived its activity, `status`, `board` and the Director show:
   - the bundle, its last accepted version, the holder (workstream, run, attempt) and access mode;
   - when the grant began and the latest known activity;
   - whether the writer is known to have exited or is merely silent;
   - any recoverable edits since acceptance.

   A stale timestamp alone is never treated as abandonment.
8. **Recovery is the owner's.** The owner can let the holder resume, recover its edits for review, or revoke and reassign the grant. Each is recorded with the owner's words, the grant, what happened to unfinished work, and the successor. Recoverable edits are preserved before anything is cleaned up (Q5).
9. **A revoked writer can't publish.** Publication verifies the current grant and the accepted base version. A returning revoked attempt is refused, and its edits are preserved, not applied.
10. **Several bundles in one repository.** A project repository can hold several bundles as directories, each with its own steward and history. Baton's own records stay in the project repository.
11. **Coordination stops at reporting.** A newer accepted version of a consumed bundle is reported to each consumer with the version it used (Decision 0206).
12. **Manual and design are current.** The concept budget (§2) gains *bundle*.

### Open questions

Decided 2026-12-09, all as suggested: Decision [0210](../decisions/0210-bundles-details.md). Question 1 was the discussion point the owner asked for; option (a) was chosen. The questions are kept as asked, for their rationale.

1. **Isolation: one shared working tree, or a working copy per writer?** Today all write steps share one working tree, one writer at a time, and isolated working copies (git worktrees) are deferred (Decision 0010). Bundles raise this twice:
   - **Concurrency.** Locking each bundle separately in one shared checkout is not real isolation: the bundles still share files outside their directories, git's index, and commands that cross directories. Firmware and app work could not safely run at the same time.
   - **Recovery.** Criterion 9 stops a revoked writer from *publishing*. In a shared working tree it can still *change the files* the successor is editing. Version 2 says so: "Clearing a lock entry alone would leave the files exposed."

   Options:
   - **(a) Keep the one-writer rule in this change.** Revocation requires evidence the old worker has stopped (its process gone, or the owner confirms it is stopped). Its uncommitted edits are preserved first. Worktree isolation becomes its own change, taken up when concurrent writers or a real recovery case calls for it.
   - **(b) Give each write grant its own working copy in this change.** This needs rules for integrating an accepted snapshot back, and the recipe's checks after a merge (`reconcile`). Recovery is then safe by construction.
   - **(c) Isolation now for recovery only:** a successor after a revocation gets a fresh working copy, and the normal path keeps the one-writer rule.

   *Suggested:* (a). *Rationale:* the first trials (the manuscript, the interrupted writer) need correct ownership, snapshots and recovery, not concurrency. Requiring evidence that the old worker stopped closes the recovery gap at little cost. (b) is a substantial change to how every write step runs, and is better justified by a real need for concurrent writers (Decision [0101](../decisions/0101-widen-on-evidence.md), widening on evidence). The risk of (a) is that a worker the owner wrongly believes stopped can still touch files. The trial should exercise exactly that case.
2. **What identifies a snapshot.** *Suggested:* for a directory bundle, the git tree hash of its directory at the accepted commit, plus the commit, recorded in an acceptance event with the bundle id. *Rationale:* a tree hash is exactly "these files, these bytes", ignores edits elsewhere in the repository, and survives a move to another repository unchanged.
3. **What a write grant is.** *Suggested:* a role lease (0196 Q11) on the bundle, taken by the steward's run at its first writing step and released when the run completes, is abandoned or fails, or by the owner. A bundle's concurrency is `serialize` in this change. *Rationale:* the lease already exists with owner release and queue reporting. Merging concurrent edits to a codebase needs isolation (question 1).
4. **The handover command.** *Suggested:* `handover <bundle> --to <workstream> --note "<owner's words>"`, refused while a grant is held unless the owner first revokes it. The Director offers it when a run of a different workstream needs to write the bundle. *Rationale:* stewardship changes are rare and consequential (Decision 0207 item 3). Refusing while a grant is held keeps the handover and recovery paths separate.
5. **Where recovered edits go.** *Suggested:* a recovery ref per attempt (`refs/baton/recovery/<run>/<attempt>`), committed in the project repository and listed by `status` until the owner disposes of it. *Rationale:* edits can then be inspected, compared with the last accepted snapshot and recovered on another machine, without touching the bundle's accepted history.

## Design

Design input, to be written into Doc edits when this change is taken up (after 2026-12-workstreams and 2026-12-builder-workstreams, Decision 0208 Q7), so it is written against the built workstream mechanics.

- **Concept budget.** *Bundle* is one new concept in §2. Snapshot, grant, steward and handover are its mechanics.
- **Where it reaches.**
  - Layout (§4.3): bundles as directories; recovery refs.
  - Recipe format (§5.1): bundle roles.
  - Locks and work items (§8.9): grants on the lease, revocation, stalled detection.
  - Publishing (§10.4): snapshot acceptance, a document within a bundle.
  - Director interface (§13): `handover`, revoke and recover, stalled-writer status.
  - Security (§15.2): a revoked attempt's publication is refused.
- **Workspace steps.** Decision 0196 Q8 already lets a workspace step's commit produce a role at a fixed path. A bundle generalizes it from one file to a directory's tree.
- **Recipe-builder.** A small slice lets the builder design bundle roles ([2026-12-builder-workstreams](2026-12-builder-workstreams.md), Design).
- **Trials.** Version 2's manuscript (an outline and two chapters handed from concept development to writing, a reader pinned to draft one, an accepted revision) and interrupted-writer (inspect the grant, recover, reassign, have the old attempt return).

### Doc edits

- To be written after the Request is approved.

### Manual edits

- To be written after the Request is approved. Expected: bundles in recipe authoring, `handover` and recovery commands, `status` for stalled writers.

### Decisions

- [0207](../decisions/0207-bundles.md): the direction, accepted. [0010](../decisions/0010-workspace-lock-only.md) is kept or amended by question 1.
- The open questions above become one record when answered.

## Plan

To be written after the owner approves the Request and Design.

## Log
