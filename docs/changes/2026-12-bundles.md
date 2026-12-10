---
id: 2026-12-bundles
title: "A codebase, manuscript or other set of files is a bundle: accepted together, handed on like any record, written only by its steward, and recoverable when a writer stalls"
status: user-testing
level: major
decisions: ["0207", "0210", "0212", "0204", "0205", "0206", "0196", "0010"]
touches: [principles.md, design/layouts.md, design/recipes.md, design/runtime.md, design/persistence.md, design/director-interface.md, design/platform-and-security.md, design/gates-and-reviews.md]
manual: [admin/recipes-and-vendoring.md, admin/director-commands.md, reference/commands.md, context.yaml, anchors.yaml, user/check-on-your-work.md, recipe-sources/recipe-builder.md, recipes/recipe-builder.md]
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

Written 2026-12-10 against the built workstream mechanics (2026-12-workstreams done; 2026-12-builder-workstreams built, in user-testing). Decided by 0207 and 0210. The questions it raised are Decision [0212](../decisions/0212-bundle-mechanics.md), listed below as B1 to B8; the owner accepted each as suggested on 2026-12-10.

### Shape of the design

A bundle is **one directory of the project repository, accepted as a git tree**. Every mechanic reuses something that already exists:

| Bundle mechanic | Built on |
|---|---|
| A bundle role in a recipe | A `project_outputs` / `project_inputs` role with a workspace source (0196 Q8), now naming a directory |
| A version (snapshot) | The step's commit and the git tree hash of the directory (0210 Q2), kept reachable by a ref |
| The bundle's identity and steward | Derived from the project log, like project documents (§10.4): never a hand-kept index |
| A write grant | The `serialize` role lease (§8.9, 0210 Q3) |
| Writes outside the grant | An implicit gate, like the workspace and protected-file gates (§9.4) |
| Handover, revoke, recover | Recorded owner decisions (`human_decision`), as `release-lease` is |
| Stalled writer | The supervisor's running marker and pid (§8.7), and the attempt's latest activity |
| Recovered edits | A commit under `refs/baton/recovery/<run>/<attempt>` (0210 Q5), written without touching the branch, index or working tree |

### 1. Recipe format (§5.1, §5.3)

- A record is a bundle when its entry says `bundle: true`. A bundle output's `from` is `steps.<id>.workspace` and its `path` is a directory (a template over `paths.*` and `project.*`, never `run.*`). A bundle is always standing (`standing: true` is implied; `standing: false` is `project_outputs.bundle_not_standing`) and always `serialize` (any other `concurrency` is `project_outputs.bundle_concurrency`, 0210 Q3). Like every standing record it is also a `project_inputs` role of the same name, so a run reads the version it continues from.
- A consumed bundle is a `project_inputs` role with `bundle: true`. It may say `file: <relative path>` when the recipe wants one identified file from the bundle rather than the whole tree.
- Optional, `requires`, `for` and `when_unbound` work as for any record (0205). A bundle is established by its producing step's first accepted snapshot.
- Load errors: a bundle output whose source is an artifact (`project_outputs.bundle_from_workspace`); a `file:` on a role that is not a bundle (`project_inputs.file_not_bundle`); a `file:` that is absolute or leaves the bundle (`project_inputs.bad_file`).
- Additive in `baton-recipe/1`: a recipe without `bundle` loads and hashes as before.

### 2. Identity and the bundle register (§4.3, §10.4)

- A bundle is established when its first snapshot is accepted. The run then records `bundle_established {bundle, path, role, steward}` just before that first `bundle_accepted` (in the run's log, so establishing is atomic with the acceptance). Its id is the role's name, or `<workstream>-<role>` when that is already in use (B3). It never changes, including when the bundle later moves (2026-12-bundle-breakout).
- `bundles()` (CLI `bundles`) derives the register from the project log and every run's log, as `documents()` does. For each bundle it lists: `id`, `path`, `steward {workstream, name}`, `versions` (count), `accepted {version, tree, commit, run, step, at}`, the living directory's `state` (`unchanged`, `edited` (its tree differs from the accepted one), `deleted`), `grant` (below), `readers [{run, workstream?, version, file?}]` (active runs' pins), and `recovery [{ref, run, attempt, files, at}]`.
- Bundles are directories other than the project root (B1). Two bundles never nest or overlap, and no bundle contains `.baton/` (`bundle.overlap`, `bundle.path`, refused at `start` and `workstream set`, naming both).
- The steward must be a named workstream (B2). A run in an implicit workstream whose active records include a bundle output is refused at `start` (`bundle.needs_workstream`), and the Director offers to name the work (`workstream set --from-run` or a new workstream).

### 3. Snapshots and acceptance (§10.4)

- When a step that produces a bundle is accepted, Baton checks the bundle directory. It must have no uncommitted changes (`git status` under the directory). If it does, intake fails with `bundle.uncommitted`, a counted retry, like a schema failure. Baton then reads `tree = git rev-parse <commit>:<dir>`, where `commit` is the step's reported `commit_sha` or else `HEAD`.
- If `tree` equals the latest accepted tree, nothing new is accepted. The producer must declare `unchanged {role, reason}` as for any standing record (0196 Q3), and an edit elsewhere in the repository is not a change. If the tree differs, the run records `bundle_accepted {bundle, role, path, version, tree, commit, base_tree, grant_seq, attempt, passed_seq}`. That event is the bundle's new version, and the decisions that accepted the step (its human gates, waivers) are linked through `passed_seq`.
- Retention: Baton writes `refs/baton/bundles/<bundle>/v<n>` at `commit` (an atomic `git update-ref`), so the tree stays reachable even if the branch is rewritten. `doctor` and `check` warn `bundle.refs_unpushed` when the repository has a remote that lacks a bundle or recovery ref (B7). Baton never pushes by itself.
- A run of the steward *sees* the latest accepted tree at the moment it takes its grant (as the lease records today's `current_version`). Because a bundle is always `serialize`, two runs never write it at once, and nothing is held.

### 4. Consumers pin (§8.6, §5.2)

- Binding a bundle role records `project_input_bound {role, bundle, version, tree, commit, file?, sha256?}`. This works whether the owner binds it with `bind`, a workstream's standing binding (`bind: {manuscript: {from: writing.manuscript}}`), or continuity auto-binding the steward's own bundle (0196 Q1). With `file`, the binding also records the blob's sha256.
- The packet carries the bound version, never the living directory. A whole bundle is exported from git objects (`git archive <tree>`) into the packet as the directory input `project.<role>`. The export is verified against `tree`, and the input's hash in `inputs_sha256` is the tree hash. A single file is read with `git cat-file blob <tree>:<file>` and verified against its sha256. A bound version whose objects are missing (`bundle.objects_missing`) refuses dispatch and names the ref to fetch. Size limits are as for any input (0001).
- A reader is unaffected by a write in progress, because it reads git objects, not the working tree.
- Newer versions are reported, never propagated (0206). `status` lists `bundle_newer [{role, bundle, used, latest}]` for a run, and the workstream `consumes` list (§13.1) carries bundles as it carries documents.

### 5. Stewardship and write grants (§8.9, §9)

- **Steward.** The workstream whose run establishes a bundle is its steward until a handover. A run may *write* a bundle only if its workstream is the steward: `start` refuses a run whose active records include a bundle output for a bundle stewarded by another workstream (`bundle.not_steward`, naming the steward). The Director then offers `handover`, or binding the bundle read-only instead.
- **Grant.** A run of the steward takes the bundle's role lease when it dispatches its first `workspace: write` step, not only the producing one (0210 Q3: "at its first writing step"). This is the existing `role_lease_acquired` with `bundle` and `grant: true`. While another run holds it, the step waits (`waiting_on_lease`). The grant is released when the run completes, is abandoned or fails (`role_lease_released {cause}`), or by the owner (`release-lease`, or the recovery commands below). The grant applies alongside the workspace lock: the workspace lock still makes one writer per working tree (0010, kept by 0210 Q1), and the grant says which run may change which bundle.
- **Writes outside the grant.** At the intake of every `workspace: write` attempt, Baton compares the tree snapshot taken at dispatch with the one at intake (`tree_snapshot`/`tree_changes`, as the workspace gate does). A change under a bundle directory by a run that does not hold that bundle's grant fails the implicit `bundle` gate (`bundle_path_modified {bundle, changed}`). The step escalates, as with `workspace_modified`. The change is preserved under a recovery ref and the directory is restored to its accepted tree, so a stray write never stays in the successor's way (B5).
- **A change made outside any step** (by hand, or by the old writer after revocation) is found when the steward's next write step is dispatched, or when a grant is taken: the directory differs from the accepted tree with no grant covering it. Dispatch is refused (`dispatch.bundle_edited`), and a pending `bundle:<id>` decision offers the owner `accept` (the edits become a version, `bundle_accepted {source: owner}`, as an attestation does), or `set_aside` (preserved under a recovery ref, then the directory is restored to the accepted tree) (B4).
- **A document inside a bundle has no producer of its own** (criterion 5). Any `project_outputs` path or `publish.to` target that resolves inside a bundle directory is refused at `start` (`bundle.document_inside`), whatever the run's workstream. `attest` of a file inside a bundle is refused (`attest.in_bundle`). A consumer that wants one file binds the bundle with `file:`. A file inside a bundle is published only as part of the bundle's snapshot.

### 6. Handover (§13.1)

- `handover(bundle, to, note)` (CLI `handover <bundle> --to <workstream> --note "<owner's words>"`) records `human_decision {kind: handover}` and `bundle_handed_over {bundle, from, to, decision_id}` in the project log, and commits it as a project checkpoint.
- It is refused while a grant is held (`handover.grant_held`, naming the holder; 0210 Q4), and while recovered edits wait for the owner (`handover.recovery_pending`). It is also refused when the target workstream is not named, does not exist, or does not keep that bundle as an active record at the same path (`handover.invalid`; the Director offers `workstream set` first).
- Afterwards the previous steward's runs cannot write: an active run of the old steward that tries to take the grant gets `bundle.not_steward`, and a new one is refused at `start`. The handover does not change the previous workstream's records (B6). The Director tells the owner that the previous workstream still lists the bundle as a record it keeps, and offers to switch it off or to bind it read-only from the new steward.
- The Director offers `handover` when `start` or a grant is refused with `bundle.not_steward`.

### 7. Stalled writers and recovery (§8.7, §8.9, §13.1)

- **What a grant shows.** `bundles()`, `status` (for the holding run), `board` (per run) and `doctor` (when stalled) carry `grant {bundle, version (last accepted), holder {workstream, run, step, attempt}, mode: write, since, last_activity, writer, edits_since_accepted [paths], stalled}`.
  - `writer` is `running` (the attempt's supervisor or worker process is alive on this machine), `exited` (its running marker is here and its process is gone, or the attempt has ended), or `unknown` (another machine, a manual worker, or no marker). The machine-local marker that already exists for workspace queue reconciliation (§8.9) provides the evidence.
  - `last_activity` is the latest of the attempt's events, its worker log's change time and its running marker's heartbeat.
  - `stalled` is true when the writer has `exited` with its attempt still open, or when `last_activity` is older than the step's effort band (B8). A stale timestamp alone only marks it stalled; it never revokes anything.
- **The owner's choices**, each recorded as `human_decision {kind: grant, decision}` with their words:
  - `grant <bundle> resume --note`: the holder keeps the grant. Records the decision only; the Director then resumes the run as usual (`resume`, `wait`).
  - `grant <bundle> recover --note`: preserves the edits since acceptance under `refs/baton/recovery/<run>/<attempt>` (`bundle_recovered {bundle, ref, run, attempt, files, base_tree}`) and changes nothing else. The owner can look at them (the Director shows a diff against the accepted tree) while the holder still holds the grant.
  - `grant <bundle> revoke --note [--stopped]`: requires evidence the writer has stopped (0210 Q1). Either `writer` is `exited`, or the owner confirms it with `--stopped`, recorded verbatim. Otherwise it is refused with `grant.writer_running` or `grant.writer_unknown`, naming what is known. On revoke, Baton: (1) preserves the edits under a recovery ref, as `recover` does; (2) restores the bundle directory to the accepted tree; (3) records `grant_revoked {bundle, run, attempt, decision_id, recovery_ref}`, releases the lease (`role_lease_released {cause: revoked}`) and the workspace lock if that attempt holds it; (4) ends the attempt as lost (`attempt_revoked`), so its step is ready again without counting against its attempts. The run stays active and must take a new grant to write again.
- **Reassigning.** After a revoke, the next grant goes to whichever run of the steward dispatches first. That may be the old run, a new one, or another workstream's run after a `handover`. The first grant after a revoke records `successor_of {run, attempt, decision_id}`, which completes criterion 8's record.
- **Recovered edits.** `status` and `bundles()` list each recovery ref until the owner disposes of it: `recovery <ref> discard --note` (the ref is deleted; the record keeps the tree hash) or `recovery <ref> restore --note`. `restore` is allowed only while the steward's next grant is being taken: the edits are put back into the directory as the grant's starting point, and the grant records `restored_from <ref>`, so the next accepted version shows what it built on.
- **A revoked writer can't publish** (criterion 9, §15.2). Accepting a bundle snapshot verifies that the attempt's `grant_seq` is the grant the run still holds, and that the snapshot's `base_tree` is the latest accepted tree. A result from a revoked attempt is refused at intake (`bundle.grant_revoked`): its result is kept in the record, its edits (the directory's changes and its reported commit) are preserved under its recovery ref, and nothing is accepted. If its commit already landed on the branch and touched the bundle (the worker wrongly believed stopped), the steward's next dispatch finds the bundle changed outside any grant (§5 above), and the owner decides it.

### 8. Concept budget and principles

- §2 gains **Bundle**: a directory of the project accepted and versioned as one record (a git tree), written only by its steward workstream under short write grants. Snapshot, grant, steward, handover and recovery are its mechanics, not new concepts.
- §1.4 gains a key decision: a project is not tied to one repository's root; bundles are directories, one writer per working tree remains (0010, 0210 Q1).

### Doc edits

- `principles.md` §2: the *Bundle* row; §1.4: the key decision above.
- `design/layouts.md` §4.3: bundle directories in the tree diagram; `refs/baton/bundles/` and `refs/baton/recovery/`; the bundle register derived from the logs; overlap and root rules (B1); what is committed.
- `design/recipes.md` §5.1: `bundle: true` and `file:` on roles; §5.3: the load errors in section 1; §5.2: `project.<role>` as a directory input.
- `design/runtime.md` §8.2: events `bundle_established`, `bundle_accepted`, `bundle_handed_over`, `bundle_recovered`, `grant_revoked`, `attempt_revoked`, `bundle_path_modified`; §8.6: bundle bindings and export; §8.7: stalled detection and writer evidence; §8.9: grants on the lease, first write step, revoke and reassignment, a change outside any grant.
- `design/gates-and-reviews.md` §9 (gate types): the implicit `bundle` gate. *(Added to `touches:`.)*
- `design/persistence.md` §10.4: snapshot acceptance, retention refs, a document inside a bundle, attestation refused inside a bundle.
- `design/director-interface.md` §13.1: `bundles`, `handover`, `grant resume|recover|revoke`, `recovery discard|restore`, the `grant` block in `status`/`board`/`doctor`, `bundle_newer`; §13.3: director skill wording (bundles in the owner's terms, handover offers, stalled-writer conversation, never revoking on a stale timestamp alone); §13.5: `check` warnings.
- `design/platform-and-security.md` §15.2: a revoked attempt's publication is refused; an exported bundle is read-only input.
- `design/recipes.md` §5.7: recipe-builder@17 designs bundle records.

### Manual edits

- `manual/guide/`: a new topic on sets of files kept together (bundles in the owner's terms: what is pinned, who may change it, handing it on, what to do when a writer stops).
- `manual/recipes/` authoring topic: `bundle: true`, `file:`, and the load errors.
- `manual/admin/director-commands.md`: `bundles`, `handover`, `grant`, `recovery`; pushing `refs/baton/*` (B7).
- `manual/reference/commands.md`: regenerated.
- `recipe-sources/recipe-builder.md` and `recipes/recipe-builder.md`: bundle records in the builder.

### Decisions

- [0207](../decisions/0207-bundles.md): the direction. [0210](../decisions/0210-bundles-details.md): Q1 to Q5. [0010](../decisions/0010-workspace-lock-only.md): kept.
- [0212](../decisions/0212-bundle-mechanics.md) (accepted 2026-12-10): B1 to B8 below.

### Questions raised by this design (Decision 0212)

- **B1. Can the project root be a bundle?** *Suggested:* no, in this change a bundle is a directory below the root. *Rationale:* the root's tree includes `.baton/` and every published document, so every run would change it, and a document published at `docs/` would be "inside the bundle" (criterion 5). A software project whose code sits at the root keeps working exactly as today, with no bundle. Moving the code into a directory, or a root bundle with exclusions, waits for a real need.
- **B2. Must the steward be a named workstream?** *Suggested:* yes; an unnamed run that would establish or write a bundle is refused at `start`, and the Director offers to name the work. *Rationale:* stewardship and handover need a lasting identity, and an implicit workstream is never shown to the owner (0211). Naming is one confirmed question, at the moment it matters.
- **B3. The bundle's id.** *Suggested:* the role's name, or `<workstream>-<role>` when that is taken; fixed at establishment, never shown to the owner (the Director uses the steward's term: "the firmware's source"). *Rationale:* it needs no new owner question, and it survives handover and breakout.
- **B4. Edits found in a bundle with no grant covering them** (by hand, or by a writer wrongly believed stopped). *Suggested:* dispatch waits on the owner, who either accepts them as a version or sets them aside (preserved under a recovery ref, then the directory restored). *Rationale:* the same shape as a locked-file change made outside any step (§9.4), and nothing is lost either way.
- **B5. A write into another's bundle during a step.** *Suggested:* the implicit `bundle` gate fails and escalates, the change is preserved under a recovery ref, and the directory is restored to its accepted tree. *Rationale:* leaving it would block the steward (B4) for a mistake the owner did not make; preserving it first loses nothing. The workspace gate, by contrast, never reverts, because there nothing else is waiting.
- **B6. What a handover does to the previous steward's records.** *Suggested:* nothing automatic. Its runs are refused to write, and the Director offers to switch the record off or bind the bundle read-only. *Rationale:* each workstream change is its own owner decision (0208), and the previous workstream may still need to read the bundle.
- **B7. Keeping accepted versions retrievable elsewhere.** *Suggested:* Baton writes `refs/baton/bundles/<id>/v<n>` and recovery refs, never pushes, and `doctor`/`check` warn when a remote lacks them; the manual gives the push refspec. *Rationale:* criterion 3 ("on another machine") needs the objects on the remote, and Baton asks before anything leaves the machine. Branch history alone can be rewritten.
- **B8. When a grant counts as stalled.** *Suggested:* when the writer is known to have exited with its attempt open, or when nothing has happened for longer than the step's effort band (§8.7; 45 min / 2 h / 4 h, 0009). Being stalled only shows it; nothing is revoked without the owner. *Rationale:* the effort band is already the attempt's expected length, so no new setting is needed.

## Plan

Request and Design approved by the owner on 2026-12-10, with B1 to B8 accepted as suggested (Decision [0212](../decisions/0212-bundle-mechanics.md)). There are seven slices. Each one edits the design docs and manual files it changes. `manual:` is filled in as slices land.

### Slice 1: bundle roles, snapshots and the register

- **Outcome:** a recipe can declare a bundle record. The steward's step that writes the directory is accepted as a snapshot (a tree hash and a commit, kept by a ref). `bundles` lists each bundle with its versions and state.
- **Criteria:**
  - 1, 10: `bundle: true` and `file:` on `ProjectInput`/`ProjectOutput`. The load errors from Design §1. A bundle is standing and `serialize`.
  - 10, B1: `start` and `workstream set` refuse a bundle path that is the root, contains `.baton/`, or overlaps another bundle (`bundle.path`, `bundle.overlap`).
  - B2: an unnamed run whose active records include a bundle output is refused at `start` (`bundle.needs_workstream`).
  - 2: at acceptance, `bundle.uncommitted` (a counted retry). An unchanged tree must be declared `unchanged`; an edit elsewhere in the repository is not a change. `bundle_established` (in the project log, id per B3), and `bundle_accepted {version, tree, commit, base_tree, passed_seq}`. `refs/baton/bundles/<id>/v<n>`.
  - `bundles()` / CLI `bundles` / MCP: id, path, steward, versions, accepted, state (`unchanged`, `edited`, `deleted`).
  - 12: the `principles.md` §2 *Bundle* row and §1.4.
- **Docs:** `principles.md` §1.4, §2; `layouts.md` §4.3; `recipes.md` §5.1, §5.3; `runtime.md` §8.2; `persistence.md` §10.4; `director-interface.md` §13.1 (`bundles`).
- **Manual:** a recipe-authoring topic on bundle records; `admin/director-commands.md` (`bundles`); a regenerated `reference/commands.md`.
- **Effort:** L

### Slice 2: consumers pin a version

- **Outcome:** a run binds a whole bundle, or one file from it, at an accepted version. Its steps receive exactly those bytes, exported from git and verified. A newer version is reported only.
- **Criteria:**
  - 3: `project_input_bound {bundle, version, tree, commit, file?, sha256?}` through `bind`, a workstream binding `from`, and continuity auto-binding. The `project.<role>` directory input is exported with `git archive` and verified against the tree; a single file is checked by sha256. `bundle.objects_missing` refuses dispatch and names the ref.
  - A reader is unaffected by a later write: a test writes the bundle after binding, and the packet is unchanged.
  - 11: `status.bundle_newer` and workstream `consumes` include bundles (0206).
  - B7: `doctor` and `check` warn `bundle.refs_unpushed` when the remote lacks a ref.
- **Docs:** `runtime.md` §8.6; `recipes.md` §5.2; `director-interface.md` §13.1, §13.4, §13.5; `platform-and-security.md` §15.2 (read-only export).
- **Manual:** the binding section of the guide topic; the push refspec in `admin/`.
- **Effort:** M

### Slice 3: one steward, write grants, and the bundle gate

- **Outcome:** only the steward's runs write a bundle, each under a grant. Stray writes are caught and set aside. Edits found outside any grant wait for the owner. No document inside a bundle has a producer of its own.
- **Criteria:**
  - 4: `start` refuses `bundle.not_steward`. The grant is the role lease, taken at the run's first `workspace: write` dispatch (`role_lease_acquired {bundle, grant: true}`), with `waiting_on_lease` while another run holds it.
  - B5: the implicit `bundle` gate (`bundle_path_modified`) escalates; the change goes under a recovery ref and the directory is restored.
  - B4: `dispatch.bundle_edited` and a pending `bundle:<id>` decision with `accept` (`bundle_accepted {source: owner}`) or `set_aside`.
  - 5: `bundle.document_inside` at `start` for any output or `publish.to` inside a bundle; `attest.in_bundle`.
  - Snapshot acceptance verifies `grant_seq` and `base_tree` (the half of criterion 9 that this slice can test).
- **Docs:** `runtime.md` §8.9; `gates-and-reviews.md` §9.1; `persistence.md` §10.4.
- **Manual:** the guide topic (who may change a bundle; what happens to edits found outside a step).
- **Effort:** L

### Slice 4: handover

- **Outcome:** the owner hands a bundle's stewardship to another workstream, in their own words. Afterwards the previous steward cannot write it.
- **Criteria:**
  - 6: `handover` / CLI / MCP records `human_decision {kind: handover}` and `bundle_handed_over`.
  - Refusals: `handover.grant_held`, `handover.recovery_pending` and `handover.invalid`.
  - The old steward's active run is refused the grant, and its new run is refused at `start`.
  - B6: nothing changes in the old workstream. The Director's offer is in `skills/baton-director`.
- **Docs:** `director-interface.md` §13.1, §13.3.
- **Manual:** `admin/director-commands.md` (`handover`); the guide topic (handing work on).
- **Effort:** M

### Slice 5: stalled writers and recovery

- **Outcome:** a stalled grant is visible with its evidence. The owner can resume it, recover its edits, or revoke and reassign it. A revoked writer can never publish.
- **Criteria:**
  - 7, B8: the `grant` block in `bundles`, `status`, `board` and `doctor`, with `writer` (`running`, `exited` or `unknown`) taken from the running marker and pid, `last_activity`, `edits_since_accepted` and `stalled`. A stale timestamp alone revokes nothing.
  - 8: `grant <bundle> resume|recover|revoke --note [--stopped]`. Revoke is refused without evidence the writer stopped (`grant.writer_running`, `grant.writer_unknown`). The recovery ref is written before the directory is restored. Records `grant_revoked`, `role_lease_released {cause: revoked}`, the workspace lock released, `attempt_revoked` (the step is ready again, not counted) and `successor_of` on the next grant.
  - `recovery <ref> discard|restore --note`. Recovery refs are listed until disposed. The refs are written with a temporary index, so the branch, index and working tree are untouched.
  - 9: a returning revoked attempt is refused at intake (`bundle.grant_revoked`), its edits are preserved and nothing is accepted. Its commit landing in the bundle is found at the next dispatch (B4).
- **Docs:** `runtime.md` §8.7, §8.9; `director-interface.md` §13.1, §13.3; `platform-and-security.md` §15.2.
- **Manual:** the guide topic (when a writer stops); `admin/director-commands.md` (`grant`, `recovery`).
- **Effort:** L

### Slice 6: recipe-builder designs bundle records

- **Outcome:** `recipe-builder@17` can design a bundle record (a directory written by a workspace stage), generate it, and check it against the design.
- **Criteria:**
  - `@16` frozen as a fixture. `handoff.records[].bundle` and `reads[].file`.
  - `check-handoff` and `recipe check --require-handoff` hold bundle records to the design: workspace source, standing, `serialize`.
  - A readiness check for bundles.
- **Docs:** `recipes.md` §5.3, §5.7.
- **Manual:** `recipe-sources/recipe-builder.md`; a rebuilt `recipes/recipe-builder.md`.
- **Effort:** M

### Slice 7: the trials

- **Outcome:** version 2's two trials run end to end over the CLI, as fixtures.
- **Criteria:**
  - Manuscript: concept development establishes an outline and two chapters, then hands them to writing. A reader is pinned to draft one while writing accepts a revision. The reader still receives draft one, and the newer version is reported.
  - Interrupted writer: the writer stops mid-edit; the owner inspects the grant, recovers and revokes with `--stopped`, and reassigns. The old attempt then returns and is refused, and its landed commit is decided by the owner.
  - All criteria hold, and the director skill's wording is complete.
- **Docs:** `recipes.md` §5.7 (the fixtures).
- **Manual:** the guide topic is final.
- **Effort:** M

## Log

### Slice 1: bundle roles, snapshots and the register

- **Summary:** `models.py`: `bundle` on `ProjectInput` (with `file`) and `ProjectOutput`. A bundle output is always standing and `serialize`, and `Recipe.bundle_outputs()` lists them; listings show `bundle` only when set. `recipe.py`: the load errors `project_outputs.bundle_not_standing`, `bundle_concurrency`, `bundle_from_workspace`, `project_inputs.bundle_mismatch`, `file_not_bundle`, `bad_file`, `bundle_many`. New `bundles.py`:
  - `path_problem`, `overlaps` and `inside` (B1);
  - the git plumbing: `tree_at`, `uncommitted`, `ref_name`, `write_ref`;
  - the register derived from the runs' logs (`register`, `by_path`, `overlapping`, `new_id` per B3);
  - `state`, `listing` and `check_paths`.

  `handoff.py`: a bundle's change is its tree at `HEAD` against the latest accepted tree (`_bundle_tree`). Intake rejects uncommitted changes under the directory (`bundle.uncommitted`, counted). On acceptance, `_record_bundle` records `bundle_established` (the first time) and `bundle_accepted {version, tree, commit, base_tree?, grant_seq?}`, and writes `refs/baton/bundles/<id>/v<n>`. The close check and the summary count `bundle_accepted`. `documents.continuity_bindings` binds a continuing run's own bundle at its latest version (`project_input_bound {bound_by: continuity, bundle}`), or establishes it. A step input reading a bundle role is unresolvable until Slice 2 delivers it. `engine.py`: `Api.start` refuses `bundle.needs_workstream` (B2), `bundle.path` and `bundle.overlap` (B1), and `workstream_set` refuses the last two. `Api.bundles()`, CLI `bundles`, MCP `bundles`. The run record shows a bundle binding.

  Tests in `tests/test_bundles.py`: the loader's bundle keys and each load error; where a bundle may live; an unnamed run refused, a root or overlapping path refused at `workstream set`. A full API run covers:
  - uncommitted work rejected, then the commit accepted as version 1, with its tree, commit and ref;
  - `bundles()`, and no project document;
  - an edit elsewhere not counting as a change, and the next run declaring the bundle unchanged;
  - a revision accepted as version 2 with its `base_tree`;
  - `state: edited`.

  Design: `principles.md` §1.4 (item 14) and §2 (*Bundle*); §4.3; §5.1 and §5.3; §8.2; §10.4; §13.1. Manual: `admin/recipes-and-vendoring.md#bundles`, `admin/director-commands.md#bundles`, the generated `reference/commands.md`. One departure from the Design: `bundle_established` is in the run's log, beside the acceptance it belongs to, not in the project log.

### Slice 2: consumers pin a version

- **Summary:** `bundles.py`:
  - `find` (by id or path, `@<version>`) and `pin` (the binding: id, path, version, tree, commit, and for a `file` its blob and sha256);
  - `has_object`, `blob_in`, `read_blob` and `read_tree` (every file of a tree, from git's objects through `cat-file --batch`);
  - `local_refs`, `unpushed` and `unpushed_message` (B7).

  `documents.py`: `check_binding` takes a bundle role through `check_bundle` (`bind.not_a_bundle`, `bind.bundle_no_version`, `bind.bundle_version`, `bind.bundle_file`). `record_binding` and `record_workstream_binding` record `project_input_bound {bundle}`. `upstream_changes` reports a bundle's newer version (`bundle`, `bound_version`, `bound_tree`, `current_version`, `current_tree`, `file?`, `from?`). `handoff.published_by_workstream` counts `bundle_accepted`, so `engine._bound_from` binds a workstream's `from` bundle at its latest version and `_add_consumes` compares bundle versions; `status.project_inputs` shows `bundle`, `file` and the pinned version.

  `packet.py`: `_bundle_input` delivers a whole bundle as a `dir` input under `inputs/<name>/` (`files`, and a `sha256` over its paths and hashes), or one file checked against its sha256, with `source {kind: bundle, …}` and INSTRUCTIONS wording. A missing tree refuses dispatch (`bundle.objects_missing`, naming the ref to fetch). `worker_runner.build_messages` inlines each file of a `dir` input for an API worker. `docs.py` shows a bundle's provenance. `engine.doctor` adds `bundle_refs_unpushed` and a warning.

  Tests in `tests/test_bundles.py`:
  - a reader binds the whole bundle and the outline file at version 1, and gets exactly version 1 while the writer accepts version 2 and is midway through 3, with `upstream_changes` reporting it, `bind` refusals, and `bundle.objects_missing`;
  - a workstream bound `from` the steward's bundle, with `consumes` newer only after version 2;
  - `doctor` with and without a remote, and after the push;
  - an API worker's messages for a `dir` input.

  Design: §8.6 (*Bundles*), §5.2 (`project.<role>`), §13.1 (`bind`), §13.4, §15.2. Manual: `user/check-on-your-work.md#bundles`, `admin/director-commands.md#bundles`. Two departures from the Design:
  - B7's warning is in `doctor` only. §13.5 says `check` needs no network, and asking a remote does.
  - A newer bundle version is reported in the existing `upstream_changes`, with a `bundle` key, rather than in a new `bundle_newer` list.

### Slice 3: one steward, write grants, and the bundle gate

- **Summary:** `handoff.py`:
  - `grant_roles`: every bundle the run keeps, at its first `workspace: write` step at any depth;
  - `acquire` takes them as `role_lease_acquired {grant: true, bundle, version}`, finds another run's grant by directory, and first `_check_grants`: steward (`bundle.not_steward`) and no edits outside a grant (`dispatch.bundle_edited`);
  - intake verifies the grant (`bundle.no_grant`) and the version it began at (`bundle.base_moved`).

  `bundles.py`:
  - `drift`: edits since acceptance, as git blobs;
  - `save_recovery`: a commit on a recovery ref, through a temporary index, touching nothing else;
  - `restore`: put back as accepted, or as recorded;
  - `recovery_refs`, `steward`, `holder` and `edited_message`.

  `engine.py`:
  - `begin_attempt` refuses a write step while a bundle nobody holds was edited (`_bundle_dispatch_problem`), and records `dispatched.bundles` for each bundle the run holds no grant on (`_guarded_bundles`);
  - the implicit `bundle` gate after `locked` (`_bundle_gate`): `bundle_path_modified`, a recovery ref, a restore, `bundle_recovered {cause: no_grant}`, then escalation (`bundle_modified`);
  - a `bundle_edited` pending decision on every active run that writes (`_bundle_pending`);
  - `decide bundle:<id> accept | set_aside` (`_decide_bundle_edited`: commits and records `bundle_accepted {source: owner}`, or a recovery ref and a restore);
  - `start` refuses `bundle.not_steward` and `bundle.document_inside` (records and publish targets, rendered with the run's slug).

  `documents.attest` refuses `attest.in_bundle`. New labels `bundle_edited` (`defaults/labels.yaml`), its interaction title, and the CLI's pending line.

  Tests in `tests/test_bundles.py`:
  - the grant on the first write step, a second steward run waiting, another workstream refused;
  - a stray write by an unnamed run's step escalated, kept under its recovery ref, and the file put back;
  - a hand edit holding dispatch, then set aside, then a second hand edit accepted as version 2, with the next grant on version 2;
  - a publication inside a bundle and an attestation of a file in one, both refused.

  Design: §8.9 (*Bundles: one steward, short write grants*), §8.2, §9.1 (`bundle`), §10.4 (*a document inside a bundle*), §13.1 (`decide bundle:`). Manual: `user/check-on-your-work.md#bundles`, `admin/director-commands.md#bundles`. Departure: the grant check happens at the first write step's dispatch, and `start` checks the steward too (both as designed). `bundle.no_grant` and `bundle.base_moved` have no API test yet; Slice 5's revocation exercises them.

### Slice 4: handover

- **Summary:** `engine.Api.handover(bundle, to, note)`, plus CLI `handover <bundle> --to <id> --note …` and MCP `handover`. It records `human_decision {kind: handover}` and `bundle_handed_over {bundle, path, from, to, role, decision_id}` in the project log (a project-log event type), then a project checkpoint. Refusals: `handover.note_required`, `handover.invalid` (no such bundle, an unknown target, the steward already, or a target with no bundle record at the folder) and `handover.grant_held`. The result's `previous_keeps` is the notice for B6; the previous workstream's configuration is untouched. `bundles.steward` reads the latest handover, and `bundles()` and every steward check follow it. Intake also refuses `bundle.not_steward` when the bundle was established or handed over while the run held its grant. Bundle records are left out of `workstream.path_shared`, so a handover's target can keep the same folder. The director skill (§13.3, mirrored in `skills/baton-director/SKILL.md`) gains *Sets of files kept together*.

  Tests in `tests/test_bundles.py`: refusals for an unknown target, the current steward and a held grant. The handover is then recorded with the owner's words and the steward shown by name, with the previous workstream untouched. The previous steward is refused at `start`, and the new steward writes version 2.

  Design: §8.9, §8.2, §10.4 (*One history per workstream*, the bundle exception), §13.1 (`handover`), §13.3. Manual: `admin/director-commands.md#bundles`, `user/check-on-your-work.md#bundles`, the generated `reference/commands.md`. Deferred to Slice 5: `handover.recovery_pending`, which needs a way to dispose of recovered edits first.

### Slice 5: stalled writers and recovery

- **Summary:** `engine.Api`:
  - `_grant_block`: the grant block (criterion 7). `writer` comes from the running marker (`supervisor.liveness`): `running`, `exited`, or `unknown` for a manual worker or another host's marker. `last_activity` is the latest of the run's last event, the heartbeat and the worker log's mtime. `stalled` is an exited writer with an open attempt, or an age past the effort band (B8).
  - The block appears in `bundles()` (`grant`, `recovery`, `restore_pending`), `status` (`grants`), `board` (`grants`) and `doctor` (`grants_stalled`, `recovery_pending`, warnings).
  - `grant(bundle, resume|recover|revoke, note, stopped)` (criterion 8). The evidence rule refuses `grant.writer_running` and `grant.writer_unknown`. Revoke runs the recovery ref, restore, `grant_revoked`, `role_lease_released {cause: revoked}`, the workspace release, and `attempt_revoked` followed by `step_ready {not_counted, after: revoked}`.
  - `recovery(ref, discard|restore, note)` writes `recovery_disposed` to the project log.
  - `handover` refuses `handover.recovery_pending`.
  - `revoked_return` (criterion 9): `submit` answers `outcome: refused, code: bundle.grant_revoked`, and a supervisor's late completion goes the same way. The edits are kept under `<ref>-returned`, and nothing is accepted.

  `bundles.py`: `successor_of`, `recoveries`, `restore_pending`, `recovered_files` and `delete_ref`. `handoff.acquire` records `successor_of` and `restored_from`, and a pending restore is not treated as edits outside a grant (`_check_grants`, `_bundle_dispatch_problem`, `_bundle_pending`). `state.py`: `attempt_revoked` (from `dispatched`, `running` or `waiting` to `orphaned`). New event types: `attempt_revoked`, `grant_revoked`, and `recovery_disposed` (project log). CLI `grant` and `recovery`; MCP `grant` and `recovery`.

  Tests in `tests/test_bundles.py`:
  - the grant block, with a stall from time alone that changes nothing;
  - recover, then revoke with the owner's `--stopped`: the step is ready again without counting the attempt, the bundle is restored, the returning writer is refused with its edits kept, the late edits are set aside by the owner, and the next grant records `successor_of`;
  - `handover.recovery_pending`, a restore that the next grant starts from (`restored_from`), and a discard that deletes the ref.

  Design: §8.2, §8.7 (*A stalled write grant*), §8.9 (*Revoking and reassigning*), §13.1 (`grant`, `recovery`, `bundles()`), §13.3, §15.2. Manual: `admin/director-commands.md#bundles`, `user/check-on-your-work.md#bundles`, `reference/commands.md`.

  Departure: Slices 4 and 5 are one commit. Slice 4 was built and quick-gated, but it waited on Slice 3's full run, which was re-run after an unrelated flaky failure (`test_harness_tools.py::test_a_denied_tool_reroutes_without_spending_an_attempt`, which also failed on three earlier commits and passes on its own), and Slice 5's edits went into the same files meanwhile. The `writer: exited` path, a supervised worker that died, has no API test here; Slice 7's interrupted-writer trial covers it with real processes.

### Slice 6: recipe-builder designs bundle records

- **Summary:** `recipe-builder@17` (`@16` frozen in `tests/fixtures/recipes/recipe-builder-v16`).
  - `design_out.json` and `ledger_file.json` (still identical in `handoff`): a record may say `bundle: true`, which the schema holds to `standing: true` and `concurrency.strategy: serialize`; a read may say `bundle: true` and `file` (relative, no `..`), and `file` needs `bundle`.
  - The design prompt says when a record is a bundle; generate writes `bundle: true` on both roles, `from: steps.<id>.workspace` of a `workspace: write` step, a folder `path` and `serialize`, with nothing published inside. Pattern 11 gains *A set of files kept together*; readiness check 38 audits it.
  - `recipe_check.package_handoff_problems` (`recipe check --require-handoff`): `_bundle_record_problems` (bundle in the recipe exactly when in the design, its `project_inputs` entry a bundle too, from a workspace, a `workspace: write` producer, a `path`) and `_bundle_read_problems` (`bundle` and `file` as designed). Standing and `serialize` are checked as for any record.

  Tests: `tests/test_bundles.py` (the schema accepts and refuses bundle records and reads, ledger and design schemas agree, prompts and rubric say it; the package check case by case); the builder tests name `@17` and load the frozen `@16`.

  Design: §5.3 (`--require-handoff`), §5.7 (*Bundle records*). Manual: `recipe-sources/recipe-builder.md`, rebuilt `recipes/recipe-builder.md`. Departure: `check-handoff` adds nothing for bundles, since the design schema already holds a bundle record to standing and `serialize`, and the design has no notion of a stage's workspace to check against.

### Slice 7: the trials

- **Summary:** fixtures `tests/fixtures/recipes/manuscript` (the bundle, written by `draft`, with the owner's check of the first outline, `when_unbound`) and `tests/fixtures/recipes/manuscript-review` (the whole manuscript, plus `outline.md` as one `file`). In `tests/test_bundle_trials.py`, over the CLI:
  - *The manuscript*: concept development establishes the outline and two chapters; the owner approves the first outline; `handover` gives it to writing; the concept work is refused at `start`. An editor pinned to version 1 keeps receiving draft one while writing accepts draft two and is half-way through the next, and `status` reports the newer version.
  - *The interrupted writer*: the writer stops mid-edit. `bundles` shows the grant (writer `unknown`, the edited file). `revoke` without `--stopped` is refused; `recover` keeps a copy; `revoke --stopped` restores the folder. The old job then commits and hands in: refused (`bundle.grant_revoked`), its edits under `<ref>-returned`. The next job's dispatch waits for the owner, who accepts the landed commit as version 2. The recovered copies are discarded, and the next job writes version 3 under a grant recording `successor_of`.

  Fixes found by the trials: `baton bind` printed a document binding's line for a bundle (a `KeyError`); it now names the bundle, version, file and tree. `baton submit` had no text for a `refused` outcome; it now says so and exits 1. The refused outcome carries `reasons`, `ready` and `run_completed` like any other.

  The director skill (§13.3) gains reading a bundle (copies, `@n`, `newer_version`, `bundle.objects_missing`). Design: §5.7 (the trials' fixtures), §13.3. Manual: no change beyond Slices 3 to 5.

### Ready for the owner to try

All seven slices are built, and the full suite is green on each slice's commit. To try it, use a project with a folder of files that belong together, such as a book's chapters:

1. Name two bodies of work on one recipe that keeps the folder as a bundle (the `manuscript` fixture is one). Run a job in the first and approve it, then `handover` the folder to the second.
2. Bind a reading job to version 1. Let the writing accept a new version, and see that the reader still gets the old one, with the newer one reported.
3. Stop a writing job mid-edit. Look at `bundles` (the grant), `recover`, then `revoke --stopped`, and hand in the old job's result to see it refused. Then decide its leftover commit with `decide ... bundle:<id>`, and dispose of the recovered copies with `recovery`.

Pushing `refs/baton/*` is the owner's to do; `doctor` says when the remote lacks a version.
