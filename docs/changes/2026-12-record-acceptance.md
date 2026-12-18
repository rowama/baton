---
id: 2026-12-record-acceptance
title: "A recipe can defer handing on a record until the checked version is accepted"
status: in-progress
level: major
decisions: ["0196", "0206", "0207", "0208", "0210", "0212", "0213", "0230", "0233", "0238"]
touches: [principles.md, design/recipes.md, design/runtime.md, design/persistence.md, design/director-interface.md, design/versioning.md]
manual: [user/check-on-your-work.md, user/answer-questions-and-decide.md, user/when-something-is-wrong.md, admin/recipes-and-vendoring.md]
---

# A recipe can defer handing on a record until the checked version is accepted

## Request

### Problem

The recipe-builder@23 draft declares the package writer as the source of the draft bundle and ledger. Programs are built later. The package still needs verification and the owner's acceptance. Today [refresh](../../src/baton/engine.py) runs publication and [recording](../../src/baton/handoff.py) when the producing step passes. The [bundle register](../../src/baton/bundles.py) reads accepted versions from runs even before those runs end.

A consumer starting between writing and approval can therefore bind an unfinished package. So can the next run inheriting its own work. Rejecting it later cannot undo that binding. A commit is valuable for recovery long before its contents are eligible for handoff.

**Reproduced on `ab77c0c`.** In a temporary project using the [bundle test helpers](../../tests/test_bundles.py), add a top-level step with a human gate after `write`. Approve five drafts. Submit a sixth with an unfinished outline and leave the later gate open. A new consumer bound both the manuscript and its outline at version 6. A continuing run also bound version 6. After rejection the register still showed 6, and both copies in the consumer's packet contained the unfinished outline. The first draft alone showed the same problem with no prior version. Keep this behavior as a compatibility case for recipes that omit the new declaration.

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

### Owner decisions

The owner accepted the recommendations for Q7–Q9 in [0233](../decisions/0233-acceptance-choices.md).

The owner approved the design on 2026-12-18 and accepted all six recommendations in [0238](../decisions/0238-record-acceptance-details.md): where handoff is authorized, which checks survive an amendment, how unchanged members are carried, what explicit file bindings read, how publication conflicts are resolved and what is restored after rejection.

## Design

**New readers get version 5 until Baton records acceptance of the complete, checked version 6.** The producing run can recover its work throughout. Passing a step still makes its result available inside that run.

| Point in the builder run | What the builder can use | What a new consumer or continuing run receives |
|---|---|---|
| Package writer passes | Initial package and ledger | Prior accepted pair |
| Examples approved, programs still being built | Saved revisions, including the approved examples | Prior accepted pair |
| Final inspection passes, owner has yet to decide | Inspected pair and evidence | Prior accepted pair |
| Owner rejects, or the work changes before handoff | Recoverable draft and reason for stopping | Prior accepted pair |
| Baton records acceptance | Exact package and ledger named in that event | Newly accepted pair |

With no prior acceptance, the first four rows give the reader no version. A later run can establish a missing standing record under §8.6. It still needs the write grant before writing. The owner's answer alone never makes a partially recorded set visible.

### Declaration and validation

The following syntax implements [0238](../decisions/0238-record-acceptance-details.md). The example uses the builder's package and ledger. It leaves the shipped builder and existing runs alone.

```yaml
project_inputs:
  - {role: package, description: The recipe folder, bundle: true, required: false}
  - {role: ledger, description: The requirements ledger, required: false}
project_outputs:
  - role: package
    description: The recipe folder
    from: steps.generate.workspace
    path: "{{ paths.draft }}"
    bundle: true
    amend_by: [examples, implement]
    accept: {at: accept, checks: [{step: inspect, gate: program_verdict}], owner_gate: human, together: draft}
  - role: ledger
    description: The requirements ledger
    from: steps.generate.workspace
    path: "{{ paths.draft }}.ledger.json"
    standing: true
    accept: {at: accept, checks: [{step: inspect, gate: program_verdict}], owner_gate: human, together: draft}
```

Here `generate` writes both records. Where the rating calls for programs, `examples` places the examples and each `implement` in `build_programs` can change the package under its existing grant and file protections. The top-level `inspect` depends on the writer and those stages, takes required inputs `candidate.package` and `candidate.ledger`, and checks the package against the ledger. Its verdict names the package input as subject. The later `accept` step depends on `inspect` and asks “Use this process?” once. Nothing here installs it.

- `from` retains the existing source and path rules. A returned artifact uses `steps.<id>.artifacts.<name>` and its declared `publish.to`. Revise its producer to replace it. Only workspace records take `amend_by`, a list of unique writing step ids (§5.8). Omit `accept` for today's behavior.
- `at` names a later top-level step. `checks` identifies required blocking gates by step and zero-based index or unambiguous gate type, as in §5.4. Each final check must take the record as a required pinned input and use that snapshot. A command that reads only the live workspace cannot establish coverage. A joint check can cover several inputs. A check can be on the authorizing step itself, before any required owner gate. An automatic handoff can end at the successful inspector. All other applicable blocking gates still apply.
- `owner_gate`, when required, names a blocking human gate on `at`. `together` groups outputs within this recipe. Members share the authorization step and owner requirement, and their checks accumulate. Omitting `together` makes a record independent even when several use the same step. A shared question identifies everything it covers.
- Validate dependency order from producer through applicable amendments, final checks and authorization. A nested writer must be inside a group that finishes before inspection. Evaluate all legal ratings and active record selections, including `requires`. Check `for`, `when_unbound`, `only_if`, group skips and waits that can expire with a skip. Whenever work can produce an update, its required checks and approval must run. Reject unprovable coverage, a partially active set, missing or ambiguous references, cycles, a check of the old `project.<role>`, an advisory check or a path shared with an immediate publication. Check rendered paths and overlaps again at start. For example, reject a recipe that writes on both simple and complex jobs but asks for the required approval only on complex jobs.
- An inactive output creates no obligation. A skipped or imported standing producer keeps its existing unchanged reason. A worker declaring no change must still satisfy §8.7 and intake, including the first-use check. Evaluate the final change after amendments. If no member changes, create no version or extra decision. A recipe must guard a required candidate input against a path where every producer skips and no base exists. For a mixed set, pin each unchanged member's accepted base for inspection and carry it forward. Hold if missing. A skipped check or approval can never clear an actual update, even if ordinary dependency handling would advance.

### Capture and verification

Protect each resolved workspace path under the project lock **before** a worker can edit it, including a bundle awaiting its first accepted version. Record the run, role, path, accepted base identity or absence, and the authorized attempt. Capture the starting state so earlier or unrelated edits cannot be attributed to that worker. Respect the workspace lock, role leases and bundle grants (§8.9). Keep this protection in the log across calls and restarts, until acceptance and copying finish or the draft is safely set aside. A first draft reserves its directory without establishing a readable bundle. A path with uncertain ownership waits for resolution.

At intake, save the attempt's content before releasing the workspace or waiting for later gates. Keep a returned artifact in the run CAS without copying it to the publication path. Take a workspace file from the verified commit into CAS. Keep a clean bundle's directory tree and commit reachable under a distinct ref per saved revision. Only rejected or abandoned work needs the owner's recovery choices. Dirty, failed or unauthorized results remain recovery evidence only. A later refresh cannot reconstruct a missing snapshot from whatever is now at `HEAD`.

Append `record_candidate` with role, path, format, base, content identity, producer and contributing step paths, attempts, packet hashes, grant where applicable, and predecessor. Only successful current work advances the draft. For a group, require completion of every live instance and its final review. Keep earlier iterations for history. Verify protected examples against their approved file hashes. An unexpected edit stops the handoff and identifies the work to revisit.

`candidate.<role>` is a run-local input (§5.2). It resolves from the saved version after the declared writers finish. Use the existing file or directory packet representation with the source event and content hash. A worker in another run cannot name this draft. `project.<role>` keeps its original binding even in the producing run.

For every required check, retain the current step path, attempt, gate, packet and subject hashes, comparison inputs, result and clearance events, including review outcomes, resolutions and permitted waivers. Apply §8.10 to a program verdict. Neither a writer's success, a judge's `step_passed` with a failed condition, an advisory report nor confirmation of a stale step proves clearance. An open item or pending correction concerning this work holds acceptance. An exception covers only its authorized occurrence. It cannot replace required owner approval or authority to write.

Bind the approval request to the ordered members, bases, exact snapshots, checks and exceptions. Include that identity in the request id. Require it on every answer route, including direct decisions, so a late answer addressed only to a reused step name cannot approve a replacement. On revision, rebind, correction, re-triage or a changed file, invalidate affected evidence and dependent approvals. Reuse a check only if all its inputs and the relevant occurrences remain current. A changed ledger invalidates the package inspection that compared against it. A change elsewhere in the repository leaves the checked tree intact.

### One point of visibility

1. In [refresh](../../src/baton/engine.py), exclude deferred outputs from both [ordinary publication](../../src/baton/publish.py) and [handoff recording](../../src/baton/handoff.py). Run the same acceptance check after any route to a pass, on resume and before completion. Hold completion for every unresolved active deferred output, including a non-standing one. A revision opens a new obligation even when an earlier version was accepted in this run.
2. Prepare all immutable content and resolve destination conflicts before accepting. A conflicting file holds the set for reconciliation or an authorized overwrite at the declared path. Neither `keep` nor `alternate` can satisfy this handoff. With the run lock held, take the project lock and exclude a competing workspace write. Re-read the log, current bases, steward, grant identity, formats, file protections, paths, working content, checks and decisions. Check `append` against the final bytes. On a newer base use the existing hold and merge process, then recheck the result. Never silently rebase an approval. An older format needs the existing scoped decision. Losing a grant stops the former writer even if the bytes still match.
3. Append one `records_accepted` event to the run log. Its identity combines the run, set or independent role, candidate events and authorizing occurrence. Include the evidence and decision references, and for each member its source, path, format, base, content and resulting version. Include first bundle establishment and steward here. A carried member references its existing version. Derive document and bundle histories from this event alongside legacy events. Never append a second independently visible publication for a member.
4. Select all inputs for one start or binding operation from one consistent view under the same project lock. Share that view across [documents](../../src/baton/documents.py), [bundles](../../src/baton/bundles.py), continuity, workstream paths and aliases, explicit binding, producer hints and reporting. A reader crossing the append sees one complete pair. An explicit pin to a historical version stays explicit. Once pinned, even a single file comes from its recorded version. A later acceptance reports a newer version only.
5. Finish artifact copies, permanent bundle refs, derived records and checkpoint from the event. Handoff through Baton is atomic. Separate filesystem writes can finish at different times. Protect pending paths until copying succeeds. Retry only missing work, verifying the expected old or new bytes and current authority first. A later edit or successor stops a repair from overwriting it. Show any conflict and keep completion pending.

Before the append, interruption leaves the old versions in force. Resume revalidates any recorded answer against the same work. After the append, resume finds the identity and finishes repairs without allocating another version or asking again. Rebuilding SQLite has no publication side effects. A damaged log or missing object is a recovery problem. Never fall back to an older member of the pair or the working copy.

### Rejection, recovery and compatibility

- While a path is protected, explicit binding and a workstream's `documents` binding would use accepted bytes, even where §8.6 normally takes a living file. Block shortcuts through attestation, adoption, ingesting drift, treating a draft as edits made outside a grant, or publishing over it from another run. Report draft activity separately from a newer accepted version. Ordinary unrelated documents retain their existing rules.
- Rejection records the owner's reason and follows the recipe's correction route and limits. Preserve all candidate versions with their provenance. On rejection, abandonment or revocation, save remaining edits before restoring safe paths. Check that the writer has stopped, its changes still match and no successor has intervened. Record uncertain edits for the owner. A late result from a revoked writer is kept separately and cannot restore or publish anything.
- Extend the existing recovery choices to saved files and sets. A confirmed restore supplies work for the current authorized writer to check again. Discard retires the recovery option and releases only unneeded refs. Preserve history, the blobs it references and every pin. Closing the run ends active work. Recovery information remains available. Revising an already accepted result starts another candidate and leaves all earlier acceptances intact.
- Keep the declaration additive in the strict recipe format. Replaying earlier logs requires no invented draft or approval. A runtime unable to interpret deferred handoff must refuse the affected project before selecting inputs, even for an older consumer recipe. Use a lockfile format the earlier runtime refuses before the first deferred run can write. This also protects readers that would otherwise skip an unreadable run log. Test downgrade refusal at project open as well as recipe loading. Compare changes to the acceptance point, writers, membership, checks and owner requirement as `assurance_changed` for active obligations (§14.4). Preserve the pins and format checks of existing writers.

### What the owner sees and how to test it

Show the producer, working revision, accepted version or absence, remaining checks, decision and recovery options in status, history and explain. For example, “The new package passed inspection. Other jobs still use version 5. Approving this draft makes the package and its requirements ledger available together.” After rejection show where the draft was saved and why it stopped. CLI, MCP, the interaction request and the regenerated summary use the same facts.

| Criteria | Test the boundary |
|---|---|
| 1, 2 | Load and reject contrasting declarations across ratings and optional records. Inspect the saved package after two program builds and a revised example. Exercise a returned artifact and a committed file separately. |
| 3, 4 | Start both kinds of reader before writing, mid-write, after inspection and at the approval prompt. Assert actual packet bytes for a folder, one file and the ledger. Repeat with no base, an edit, a stale answer, an unresolved verdict, a scoped exception and a held correction. |
| 5 | Interrupt before and after the append and between individual copies. Race a reader against acceptance. Replay the answer, resume twice and rebuild the cache. Assert one accepted set, complete old or new bindings, stable existing pins and no triggered work. |
| 6 | Exercise skips, unchanged and missing members, rejection, revision, abandonment, conflicting targets, competing updates, an older format, grant loss, restoration and a late result after reassignment. Verify the successor's files and history. |
| 7 | Compare plan, status, explain, records, CLI and MCP with actual selections. Replay immediate recipes and historical logs, including a pinned writer across adoption. |

### Doc edits

- `principles.md` §2 and `design/recipes.md` §5.1–§5.3 and §5.9 distinguish production from acceptance and validate the conditions.
- `design/runtime.md` §8.2, §8.6, §8.7, §8.9 and §8.10 cover evidence, bindings, corrections and authority. `design/persistence.md` §10.3–§10.6 covers recovery, publication, drift and history.
- `design/director-interface.md` §13.1, §13.3 and §13.8 describe the owner's view. `design/versioning.md` §14.2 and §14.4 cover existing recipes and obligations.

### Manual edits

- `manual/user/check-on-your-work.md` shows the draft alongside the usable version, checks still needed and any newer accepted version.
- `manual/user/answer-questions-and-decide.md` explains which records the owner would approve together and why a changed draft needs a fresh answer.
- `manual/user/when-something-is-wrong.md` covers a held update, interrupted publication and how to restore or discard saved work.
- `manual/admin/recipes-and-vendoring.md` shows the declaration, validation, default timing and upgrade comparison.

### Decisions

[0230](../decisions/0230-record-acceptance.md) settles the handoff boundary. Preserve [0196](../decisions/0196-handoff-contract-details.md) continuity, [0206](../decisions/0206-coordination-stops-at-reporting.md) reporting without propagation and [0210](../decisions/0210-bundles-details.md) single-writer and recovery guarantees. [0233](../decisions/0233-acceptance-choices.md) records the owner’s answers on scope, joint visibility and recovery. [0238](../decisions/0238-record-acceptance-details.md) settles the six details of authorization, amendment, carried members, direct bindings, conflicts and restoration.

## Plan

Each slice includes its tests and the design and manual edits for the behavior it delivers.

| Slice | Outcome and acceptance evidence | Effort |
|---|---|---|
| 1. Declare and validate the acceptance point | `accept` and `amend_by` load in the strict format; the loader refuses missing, ambiguous or advisory checks, an `at` that is not a later top-level step, an owner gate that is not a blocking human gate there, a mixed `together` set, cycles, a check of the old `project.<role>`, and coverage that fails under some rating, record selection or skip path. `plan` shows the acceptance point. A project that has a deferred run is refused by an older runtime (criteria 1 and 7). | M |
| 2. Hold handoff and save the draft | A deferred output is left out of publication and handoff recording. Each successful producing or amending attempt saves its content (`record_candidate`: CAS for files, a ref for a bundle tree) with its provenance and base. `candidate.<role>` resolves for later steps of the run. A consumer and a continuing run started at every point before acceptance bind the prior version, or report it missing; completion holds (criteria 2 and 3). | L |
| 3. Accept the exact checked version | At the authorization step Baton verifies that every required check covered the current candidate snapshot, binds the owner's approval to the set's identity, rechecks base, grant, format and content, and appends one `records_accepted`. Documents, bundles, continuity and producer hints derive versions from it. Exercise a stale answer, a changed file, a failed verdict, a pending correction, an unchanged member carried forward and a never-accepted member (criteria 4 and 5). | L |
| 4. Protect draft paths and one consistent view | While a draft is in progress, explicit and workstream bindings of its path take the accepted copy, attestation, adoption and ingesting are refused, and all of a start's inputs come from one view under the project lock. A reader racing acceptance sees the old pair or the new pair (criteria 3 and 5). | M |
| 5. Finish publication after interruption | Copies, refs and checkpoint follow from the event; resume after an interruption before or after the append, or between copies, finishes without a second version or question; a conflicting file holds the set; rebuilding the cache publishes nothing (criterion 5). | M |
| 6. Rejection, recovery and competing updates | Rejection, revision, abandonment, a skipped producer or approval, an unchanged record, a competing update, grant loss and a late result from a revoked writer never promote working files. Saved drafts can be restored or discarded by the owner; safe paths are restored (criterion 6). | L |
| 7. Visibility, upgrades and entry points | Status, history, explain, the interaction request and the summary show the draft, outstanding checks and usable version alike through CLI and MCP; `assurance_changed` compares acceptance declarations; immediate recipes and historical logs replay unchanged (criterion 7). | M |

## Log

2026-12-16. Proposed after reviewing the recipe-builder@23 draft and Baton at `08c4640`. The owner accepted Q7–Q9. Request and Design remain proposed. No implementation or change to the active run.

2026-12-17. Reproduced early binding in two temporary projects and expanded the proposed design with the builder example, validation, evidence, publication and recovery rules, and test cases to implement for criteria 1–7. Recorded six open choices in 0238. Request and Design await owner review. No implementation or changes to active runs.

2026-12-18. The owner approved the design and accepted all six recommendations in Decision 0238. Recorded the implementation slices and marked the change accepted.

2026-12-18. Slice 1, declare and validate the acceptance point. `project_outputs` entries take `accept {at, checks [{step, gate}], owner_gate?, together?}` and `amend_by` (`models.Accept`, `AcceptCheck`; the published recipe schema regenerated), and `candidate.<role>` is a new input reference (`refs.py`). The new `acceptance.py` checks the declaration after the steps are indexed, reusing the corrections index and gate resolution: unknown or ambiguous references, advisory checks, an owner gate that is not a blocking human gate on `at`, no check and no approval, order from the producer through the amending writers and the checks to `at`, a check that is not a top-level step reading `candidate.<role>` as a required input (one reading `project.<role>` is named), a draft read before its writers finish, coverage at every rating combination, every selection of optional records (closed under `requires`), every owner's answer and missing record a check depends on, a check whose wait can expire with a skip, a `together` set that disagrees on `at` or `owner_gate` or can be partly active, and a draft path shared with an immediate publication. Checks are restricted to top-level steps, which the design implies (a check reads the finished draft) but does not state. `plan` (CLI text and JSON, MCP) lists each deferred record under *Handed on once accepted*. The lockfile moved to `baton-lock/2` (the upcast from 1 changes no data), so an older runtime refuses the project when it reads the lockfile; as with the event-log bump in 2026-12-bounded-corrections, the whole family moves, the mechanism §14.2 provides. Until slice 2 holds handoff, `start` refuses a run whose active records include a deferred one (`start.acceptance_unsupported`), so no run can publish such a record at once. Modules: `acceptance.py` (new), `models.py`, `refs.py`, `recipe.py`, `versions.py`, `engine.py`. Design: §5.1, §5.2, §5.3 (`recipes.md`), §14.2 (`versioning.md`). Manual: `admin/recipes-and-vendoring.md` (new section *Records handed on only once checked*). Tests: `tests/test_record_acceptance.py` (the builder declaration in the plan, an automatic handoff at the inspector, a recipe without `accept`, 34 refused or accepted declarations, an artifact record with writers or a shared path, a writer for one record selection, a partly kept set, a check behind an owner's answer, unknown fields, and the lockfile an older runtime refuses with version 1 still read).

2026-12-18. Slice 2, hold handoff and save the draft. A deferred output is left out of ordinary publication (`publish.due`) and of handoff recording (`handoff.record_due`), so no `artifact_published`, `bundle_established`, `bundle_accepted` or `output_unchanged` is written for it, and documents, bundles, continuity and producer hints keep the last accepted version. `acceptance.record_candidates`, called in `refresh` beside `record_due`, saves the draft each writer (the producer or an `amend_by` step, matched by the last segment of its step path) left when it passed, once per pass, as `record_candidate` with its base and predecessor: a returned artifact stays in the run's CAS, a workspace file's bytes go into it, and a bundle's tree is read at the step's reported commit (else `HEAD`) and kept by `refs/baton/candidates/<run>/<role>/<n>`. A pass that changes nothing keeps the previous draft (or the base) with `changed: false`. `candidate.<role>` resolves in the packet to the latest draft as a file or a folder, or to the version the run started from when nothing was saved, with its own lines in `INSTRUCTIONS.md`. A run whose active deferred record is neither accepted since its latest draft nor handed on unchanged does not complete (`acceptance.unresolved`); until slice 3 records acceptance, such a run stays active. The start refusal from slice 1 is gone. Not yet: explicit binding of a draft's file path still takes the living file (slice 4), and a pass whose workspace has uncommitted bundle changes is captured from the commit only. Modules: `acceptance.py`, `engine.py`, `publish.py`, `handoff.py`, `packet.py`, `models.py` (`record_candidate`, `records_accepted`). Design: §8.2 (`runtime.md`), §10.4 (`persistence.md`). Manual: `admin/recipes-and-vendoring.md`. Tests: `tests/test_record_acceptance.py` (a consumer, whole and one file, and a continuing run bind version 1 after writing, after the check and while the owner's answer is pending, while the check reads the draft; the run stays active after approval; with no accepted version the record stays missing; a returned artifact is held in the run and not written to its path).

2026-12-18. Slice 3, accept the exact checked version. `acceptance.accept_due`, called in `refresh` after the drafts are saved, acts once per set and pass of its `accept.at` step (skipped while that step is stale or revised): with no member changed it records `output_unchanged` for each and no version (Decision 0238 Q3); otherwise it checks that each required check passed no later than `at` on a packet whose drafts (`packet_built.candidates`, new) are the members' current ones, that the owner's gate was opened on exactly those drafts (`human_gate_opened.accepts`, new, which `interactions.request_id` includes, so an earlier request is `interaction.stale`), that no correction is pending, that each changed member's accepted version is still its base, a bundle's grant and steward still this run's, the saved content present, and a file's path holding the draft or its base. Then it appends one `records_accepted` (members changed or carried, with the resulting version, bundle id and first establishment, the evidence and the owner's decision); otherwise `acceptance_held` with the reasons, once per pass. `finish` writes a file at its path where it is absent or holds the base, and a bundle version's ref, only where missing. `documents.collect`, `bundles.register`, `handoff.missing`, `summary`, `records`, `published_roles`, `published_by_workstream` and `previous_standing` derive versions from `records_accepted`. The pending decision of an owner gate that accepts records lists them (`accepts`). Not yet: a base that moved holds the set with no merge route (slice 6), a conflicting file holds it without the owner's overwrite choice (slice 5), the protected examples' hashes and permitted exceptions are not part of the evidence, and status and explain do not show a held set (slice 7). Modules: `acceptance.py`, `engine.py`, `interactions.py`, `documents.py`, `bundles.py`, `handoff.py`, `models.py` (`acceptance_held`). Design: §8.2 (`runtime.md`), §10.4 (`persistence.md`). Manual: `user/answer-questions-and-decide.md` (new section *Approving work that is handed on*). Tests: `tests/test_record_acceptance.py` (the approved pair handed on together, new readers and continuing runs binding version 2 while an early reader keeps version 1 and sees the newer one, the run completing; a changed draft making the earlier request stale and the answered draft accepted; an unchanged member carried at version 1, and a set with nothing changed making no version). The slice 2 test now stops before the owner's answer, since approval completes the run.
