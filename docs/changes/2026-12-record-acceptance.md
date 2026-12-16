---
id: 2026-12-record-acceptance
title: "A recipe can defer handing on a record until the checked version is accepted"
status: proposed
level: major
decisions: ["0196", "0206", "0207", "0208", "0210", "0212", "0213", "0230", "0233"]
touches: [principles.md, design/recipes.md, design/runtime.md, design/persistence.md, design/director-interface.md, design/versioning.md]
manual: [user/check-on-your-work.md, user/answer-questions-and-decide.md, user/when-something-is-wrong.md, admin/recipes-and-vendoring.md]
---

# A recipe can defer handing on a record until the checked version is accepted

## Request

### Problem

The recipe-builder@23 draft declares the package writer as the source of the draft bundle and ledger. Programs are built later. The package still needs verification and the owner's acceptance. Today [refresh](../../src/baton/engine.py) runs publication and [recording](../../src/baton/handoff.py) when the producing step passes. The [bundle register](../../src/baton/bundles.py) reads accepted versions from runs even before those runs end.

A consumer starting between writing and approval can therefore bind an unfinished package. So can the next run inheriting its own work. Rejecting it later cannot undo that binding. A commit is valuable for recovery long before its contents are eligible for handoff.

### Acceptance criteria

1. **Declare the acceptance point.** A recipe can distinguish where a record is produced, what must verify it and when it is authorized for use. Validate references, dependencies, applicable ratings and skip paths. A recipe can require owner approval after automated checks. Do not impose an extra owner decision on work already authorized by the recipe.
2. **Keep a recoverable candidate.** The producing run can build, inspect, amend and resume from intermediate versions without making them accepted inputs. Identify exact content, provenance and prior accepted base. Save the working versions even if verification fails. A workspace commit, completed writer or available artifact alone cannot satisfy a later acceptance condition.
3. **Protect both readers.** Start with accepted version 5. While version 6 is being written, after its checks pass, and while the owner's answer is pending, start a consumer and a continuing run. Both bind version 5. Check a whole bundle and a single file read from it. Without any prior version, report the record as missing and apply existing first-use rules. Never select the candidate by scanning the current directory.
4. **Approve the exact version.** In the builder example the accepted draft must include the finished programs and approved examples. A changed file after inspection invalidates affected evidence and approval. A failed [verdict](2026-12-program-verdicts.md), an unfinished required review or a pending [correction](2026-12-bounded-corrections.md) prevents acceptance. Record permitted exceptions with the evidence. Recheck authority, base version, format and content before handing anything on.
5. **Make acceptance durable.** After authorization, new bindings see exactly the checked and accepted version. Existing readers stay pinned and can see that a newer version exists. Replaying the answer, recovering from interruption or rebuilding the cache cannot create a second version or expose partial output. No automatic rebind, new run or cascade.
6. **Exercise failure and recovery.** Test rejection, revision, abandonment, a skipped producer, a skipped required approval, an unchanged record, competing updates, loss of a write grant and a late result from a revoked writer. None can silently promote working files. Preserve recovery evidence without giving the old writer authority over a successor. Required unresolved records hold completion.
7. **Make the difference visible.** Show which version is in progress, which checks or approvals are outstanding, and which version another run can actually use. Verify agreement across status, the history, input selection, the CLI and MCP. Test existing recipes and replay of earlier histories.

### Boundaries

Acceptance governs handoff through Baton. Access to a shared working directory is separate from reading a pinned input. This change neither installs the generated recipe nor starts a consumer. A later rejection of already accepted work would require a new decision and version. It cannot rewrite another run's history.

### Open questions

Awaiting the owner. [0233](../decisions/0233-acceptance-choices.md) records these recommendations.

**Q7. Which records can wait for acceptance?** Offer the same choice for bundles and individual project records, including published artifacts and workspace files. Preserve existing timing when omitted and honor pinned runs. A signed report can be just as consequential as a codebase. Existing recipes should not gain new waits.

**Q8. May the recipe require related records to be accepted together?** Yes. Make the complete set visible together or leave all prior versions in place. Independent outputs keep separate acceptance points. Otherwise a reader can get a new package with the old ledger after a partial publication or interruption.

**Q9. What happens to rejected or abandoned work?** Preserve a recoverable candidate with its provenance and leave the previous accepted version available. Require an explicit decision for disposal or further use. This protects unfinished work and prevents an abandoned draft from becoming the next run's starting point.

## Design

Detailed design awaits the answers above. The following edits are planned for implementation.

### Doc edits

- `principles.md` §2 and `design/recipes.md` §5.1 and §5.3 distinguish production from acceptance and validate the conditions.
- `design/runtime.md` §8.2, §8.6, §8.9 and §8.10 cover evidence, bindings, corrections and authority. `design/persistence.md` §10.3–§10.6 covers recovery, publication, drift and history.
- `design/director-interface.md` §13.1 and §13.8 describe the owner's view. `design/versioning.md` §14.2 and §14.4 cover existing recipes and obligations.

### Manual edits

Explain which draft can be recovered, what the owner is accepting and which version other runs receive in the status, decisions, troubleshooting and recipe administration topics.

### Decisions

[0230](../decisions/0230-record-acceptance.md) settles the handoff boundary. Preserve [0196](../decisions/0196-handoff-contract-details.md) continuity, [0206](../decisions/0206-coordination-stops-at-reporting.md) reporting without propagation and [0210](../decisions/0210-bundles-details.md) single-writer and recovery guarantees. [0233](../decisions/0233-acceptance-choices.md) remains open.

## Plan

Define implementation slices after the owner approves the Request and Design.

## Log

2026-12-16. Proposed after reviewing the recipe-builder@23 draft and Baton at `08c4640`. No implementation or change to the active run.
