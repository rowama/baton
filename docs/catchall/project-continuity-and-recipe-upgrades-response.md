# Response: project continuity, workstreams and bundles

Response for discussion · 2026-12-09 · Answers [Project continuity, handoffs and recipe upgrades in Baton](project-continuity-and-recipe-upgrades.md) · Based on Baton at `c5023c0`

This note records an assessment of the white paper and the owner's answers in the discussion that followed (2026-12-08 and 2026-12-09). It is input to a further external assessment. No change doc, decision record or design doc is amended by it. Where it says *agreed*, the owner agreed in conversation; those agreements become decision records when the change proposals are written.

## Summary

The paper's diagnosis holds. Whether work carries forward, consumes something from elsewhere or produces something for other work is a property of **how a project uses a recipe**, not of the recipe. Recipe-builder today asks the owner to settle it while building the recipe, as one of three labels, and the generated recipe fixes it.

Owner testing of [2026-12-builder-continuity](../changes/2026-12-builder-continuity.md) stopped at exactly this point. *Feeder* reads as a producer, so it is ambiguous for a run that consumes. Once that was noticed, it was clear that the three properties combine in more ways than "terminal, feeder, continuing, or both" can express. The change was put on hold on 2026-12-08: built and green, not accepted.

The response proposes:

1. One new concept, the **workstream**: the lasting identity of one body of work in a project, which owns its records and its configuration.
2. Recipes declare the records they **can** keep, supply or read (a menu); the workstream selects which are active.
3. Work done only for a record is labeled with it (`for: <role>`), so switching the record off removes that work mechanically.
4. A second kind of record, the **bundle**: a set of files with one version identity, such as a codebase or a manuscript. It can be passed in, inherited or passed out like a document, and it has one owning workstream at a time.
5. A project is not tied to one repository by design. A bundle starts as a directory in the project repository and can later be broken out into its own repository without losing its ownership or configuration.

## 1. What the paper gets right

- **Three independent questions** replace the labels. What should the next run inherit (continuity)? What does this work need from elsewhere (consumption)? What must it leave for other work (production)? Each has a yes-or-no answer an owner can give in plain terms, and they combine freely.
- **Inactive is not missing.** An inactive record is owed by no one and costs nothing. A missing active record must be established, waited for or explained. That rule lets an optional capability become a firm, enforceable obligation once selected.
- **Coordination stops at reporting.** A newer upstream version is reported, never propagated. No project-wide execution graph, triggers or routing. This is the guardrail that keeps Baton from becoming a workflow engine, and it deserves its own decision record, because later changes will push against it.
- **Upgrades are judged against what the project relies on,** not against step signatures alone. A record can move or change meaning while every signature stays the same.

## 2. The workstream

### The concept

Baton has two identities today, and neither fits.

- **A recipe** is too broad. A device's firmware and its companion app can both use the one software recipe.
- **A run** is too narrow. It lasts one job; the next firmware fix is a different run.

A **workstream** is the identity in between: what the owner means by "the firmware" or "the companion app". It owns:

| It holds | Example (device firmware) |
|---|---|
| The recipe it uses, and the version approved for it | the software recipe |
| What it maintains: the records the next run inherits | firmware architecture and decisions |
| What it supplies: records promised to other work | the device protocol |
| What it reads: where each incoming role comes from | hardware specification → that document |
| Where its records live, so two workstreams never share a history by accident | its own paths, or its own bundle |

Each run belongs to one workstream and pins the workstream's choices when it starts. A run keeps its agreed obligations if the workstream changes later (as project policy is pinned today, Decision [0143](../decisions/0143-project-policy.md)).

A one-time job still has a workstream, but an implicit one that nobody names or configures. An owner with a standalone job configures nothing.

### Naming (agreed)

- **Workstream** is the internal name: in the design, the code and the records. The owner also floated *worktrack*.
- **The Director speaks in the subject's own terms.** For a given project it may say product, application, website, work package, campaign or series, and translate that to the workstream internally. The owner should never have to learn the word.
- **Producer and consumer** name the two sides of a handoff. *Feeder* is retired.

Framing's *part* was considered as the existing noun to promote. Today a part belongs to one framing run (`<framing run>/<part>`) and starts one run, so making it lasting would change what it means. The workstream is kept separate. A framing part may propose a workstream, or a run in an existing one.

## 3. Recipes offer records; workstreams select them

### What the builder still designs

Recipe-builder still designs every handoff at design time: each record's meaning, the step that produces it, how its truth is checked, its concurrency strategy, and how it is first established. What changes is that these become **records the recipe can keep, supply or read**, rather than obligations of every run.

Two things stay fixed in the recipe:

- **Intrinsic needs.** An assessment of a supplied study cannot run without the study. That input is always required; it is not a switch.
- **Defaults.** The recipe can say which records most uses will want, so the Director has a recommendation to offer when the choice first matters.

The profile's three-option continuity question goes. In its place the builder asks about the kind of work: what could the next job need to inherit, and what might other work need from this?

### `for: <role>` (agreed as a direction)

A step or gate that exists only because of a record says so, for example `for: architecture_record`. When a workstream leaves that record inactive, its work is skipped by the same rule that skips a step for a low rating (`applies_to`, §5.5). Without the label, Baton cannot tell "update the architecture record" and "check the record matches the code" from the rest of the process, and a disposable job would pay for them.

### Independent switches, not bundles of settings

A recipe that offers three records has eight possible combinations, and one with five has thirty-two. Nobody can test them all. Two ways to keep this manageable were considered:

- **Named presets** ("standalone", "maintained", "maintained and supplying"). Easy to test, but they rebuild the fixed labels that just failed: the first project that needs an unlisted mix hits the same wall.
- **Independent switches** (recommended). Each record is on or off on its own, and brings everything it needs: its producing step, its checks, its `for:` work. Where one record cannot exist without another, the recipe says so (`requires: decisions_log`). The package check verifies that each record is self-contained, instead of testing every combination.

### Continuity becomes derived

The recipe-level `continuity` declaration can go. A workstream carries work forward exactly when it has an active standing record, and supplies other work exactly when it has an active output that others may bind. *Terminal*, *producer*, *consumer* and *continuing* become descriptions Baton shows, not settings anyone declares.

### Switching on late is cheap (agreed)

Adoption already attests an existing file as a role's first version (Decision [0196](../decisions/0196-handoff-contract-details.md), Q6). When a one-time job becomes maintained work, its last accepted deliverable is adopted as the first standing record. Turning continuity on late costs one attestation; turning it on wrongly costs effort on every run. That imbalance justifies defaulting records to inactive.

### Decision 0195 is amended, not kept whole (agreed)

The paper says the accepted decisions stay in force. Most do: Baton enforces a handoff's shape, the recipe enforces its truth, the three concurrency strategies, living documents at fixed paths, adoption (0195 items 2 to 7, and 0196). But item 1, "continuity is a characterization of a process", is what this direction overturns: the characterization moves from the recipe to the workstream. A new decision should amend 0195 explicitly.

## 4. Bundles: codebases, manuscripts and other sets of files

### How Baton uses git today

Today a Baton project is one git repository (principles §2). That repository holds Baton's own records under `.baton/` (runs, decisions, event logs), the deliverables published at the project's paths, and, for software, the codebase itself. Workspace steps edit one working tree, with one writer at a time across the whole repository. A project document is always a single file with its own version history. The codebase is never handed off; it is simply where the project lives.

### The bundle

A **bundle** is a second kind of record: a set of files with one version identity. Examples: a codebase; a book's outline and chapters; a campaign's assets. It is handled like any other handoff role.

- **Passed in.** The app workstream consumes the firmware bundle at a specific version, read-only.
- **Inherited.** The software workstream's standing record is its codebase. Each run starts from the last accepted version.
- **Passed out.** An extended concept-development process starts the bundle and puts its design briefs and other material into it, then hands it to software development, whose runs inherit it from then on.

The handoff mechanics of 0196 map onto git directly:

| Handoff mechanic | Git equivalent |
|---|---|
| A record's version | a commit (or a directory's tree hash) |
| Pinning the version a run used | recording that hash |
| `reconcile` | branch and merge |
| `serialize` | a lease on the branch |
| `unchanged` with a reason | no new commit, with a reason |

A bundle can contain documents. The firmware architecture record is a file inside the firmware codebase. Decision 0196 Q8 already lets a step's commit produce a role at a fixed path. So the bundle is the container and documents are addressable parts of it: a consumer binds either the whole bundle at a version or one document from it.

The one-writer workspace lock becomes one per bundle, so firmware and app work can proceed at the same time.

Briefs and other project content belong in a bundle or the project repository, never in the recipe, which is the reusable process.

### Ownership handover (agreed)

A bundle has **at most one owning workstream** at a time. Only the owner writes. Others read at pinned versions. Handing a bundle from concept development to software development transfers ownership, not just content. It is an explicit event, confirmed by the owner and recorded; after it, concept development no longer writes to the bundle. The same event answers one of the paper's hard questions, how one-time work becomes maintained work.

### Workstreams and bundles are related but separate (agreed)

They often line up: the firmware workstream owns the firmware repository, and that repository is a natural name for the Director to use. They are not always one-to-one. Two workstreams can work in one repository, and an event series needs no bundle at all.

### Repositories (agreed)

A project is **not tied to one repository by design**.

- **Start simple.** A project repository can hold several bundles as directories, each versioned by its tree hash and owned by its workstream. This is where an owner can start. It gives all the semantics (pin, inherit, hand over, owner) with no multi-repository plumbing.
- **Break out later.** It should be straightforward to move a bundle into a repository of its own while keeping its workstream ownership, its configuration and its version history in Baton's records. Breaking out is a change of where the bundle lives, not a new bundle. Runs that pinned the old location still resolve.
- **Baton's records stay in one place.** The project repository keeps `.baton/`: runs, decisions, workstream configuration. Bundle repositories hold the work and are referenced by role and pinned by commit. Otherwise resuming on another machine would need every repository checked out just to read a run's history.

Separate repositories carry real costs that the breakout design must answer:

- credentials on each machine;
- push and merge authority (project policy already governs release authority);
- where each one is checked out (machine-local configuration);
- each repository's own CI;
- whether Baton may create a repository on a hosting service: only with the owner's authorization, as for pushing.

## 5. Upgrades

The upgrade half of the paper depends on the workstream, because "what this project relies on" is the active records of each workstream. One precedent from this repository applies: a published manual anchor is never removed, only renamed with an alias. Roles could do the same (`renamed_from:`), and carry a format version, so renames and format changes are detected mechanically. Changes in meaning still need judgment, as the paper says. Bundles add one case: a new recipe version that moves a bundle's location or layout is a rename of the bundle and is handled the same way.

## 6. Proposed sequence

When the change proposals are written, this split is suggested:

1. **Decision records.** The coordination boundary (report, never propagate). The amendment to 0195 (the characterization moves from recipe to workstream). The naming (workstream internally, the subject's own terms with the owner, producer and consumer).
2. **Workstreams and record selection.** The workstream, per-workstream record selection, `for:`, `requires:`, path separation, producer suggestions grouped by workstream, and the derived description replacing the `continuity` declaration.
3. **Bundles in the project repository.** The bundle record, tree-hash versions, documents within bundles, per-bundle write locks, and ownership handover.
4. **Builder rework.** The profile asks what each record is for, not which of three shapes the process has. This replaces the profile question of the on-hold change.
5. **Breaking a bundle out to its own repository.** Credentials, checkout location and push authority.
6. **The upgrade compatibility report.** Role aliases and format versions.

Transitions the paper raises (renaming a workstream, ending maintenance while others still consume) are left for later; none blocks steps 1 to 4.

## 7. Questions still open

For the external assessment, and for the change proposals:

- Does a project repository with several bundles hold up for concurrent work, or does real concurrency need git worktree isolation (deferred today, design §18 #10) before step 3?
- When a bundle breaks out, does Baton move its history into the new repository (keeping commit identities), or start the new repository from the last accepted version and keep the old history readable in place?
- Can a consumer pin a bundle from outside the project entirely (a third-party library's repository), or only bundles some workstream in the project owns?
- What does the Director show the owner when an active record has no producer in any workstream? (The paper's "missing starting point", now at workstream scale.)
- How small can the trials be? The event brief and notice from the paper test records; they do not test bundles. A small manuscript (an outline and two chapters) could test a non-software bundle cheaply.
