# Project continuity and recipe upgrades in Baton

White paper for owner review · Version 2 · 9 December 2026

A device project might use one software recipe to maintain firmware, develop a companion app, and build a disposable diagnostic utility. Firmware and app development each need their own history. The app and the utility may both need the same firmware protocol. Making the utility inherit the firmware's maintenance duties wastes effort. Giving all three the same architecture record risks overwriting decisions that belong to different teams.

**A recipe should define the records its work can maintain, consume or supply, and the checks those records deserve. A project should decide which obligations apply to each use of the recipe.** A run carries out the resulting agreement. For records that span files, such as a codebase or manuscript, the agreement must identify which files were accepted together and who has authority to change them.

This is a design discussion. The descriptions of current behavior below apply to Baton at `02c0b3f` and `recipe-builder@15`. The direction on record selection, writer accountability and domain checks reflects the owner's review. The choice of locking mechanism, repository history policy and order of delivery remains open. [Original white paper](project-continuity-and-recipe-upgrades.md) · [Assessment and owner discussion](project-continuity-and-recipe-upgrades-response.md)

## What changes in the handoff contract

Baton already binds accepted project documents to input roles, records which version a run used, and protects standing records against lost updates. A recipe can require a record to be updated or declared unchanged with a reason. It can specify how to establish a missing record and how concurrent updates should be handled. These mechanisms give the owner evidence about what happened. [Handoff contract](../changes/2026-12-handoff-contract.md) · [Decision 0196](../decisions/0196-handoff-contract-details.md)

The limitation arises when building a recipe. The builder asks the owner to classify the process as terminal, feeder or continuing. Its design allows continuing and feeder together. It writes the answer into the recipe, so every project using that version inherits the same declaration. An optional input can already be bound in one run and omitted in another. A project cannot similarly deactivate a continuing recipe's standing-record obligations. The builder also currently directs generation to make external reads optional, although Baton supports required inputs. Owner testing stopped at the classification question. The builder change is built and on hold at user-testing. [Builder change](../changes/2026-12-builder-continuity.md) · [Generation instructions](../../tests/fixtures/recipes/recipe-builder-v23/prompts/generate.md)

Three questions describe a particular use more precisely.

| Question | Consequence of a yes | Example |
|---|---|---|
| What must the next job inherit from this work? | Maintain a standing record across runs. | The next firmware fix inherits the firmware architecture. |
| What accepted information does this job need from elsewhere? | Bind an incoming record and record its version. | A one-time diagnostic utility reads the device protocol. |
| What must this job supply for other work? | Produce and check an outgoing record. | Firmware publishes the protocol the app team uses. |

The answers vary independently. A one-time final report can consume a study. A market study can supply a business plan with findings and then finish. A maintained personal application can carry decisions forward without supplying another activity. Firmware can do all three. Repetition alone implies no continuity. A report produced every week might use entirely fresh inputs each time.

Use *producer* and *consumer* for handoff direction. Derive *continuing* from active standing records and describe a use as *terminal* when its work ends with the deliverable. A promised output is an obligation even when its first consumer has yet to bind it. The derived description can change as the project evolves. This direction would amend the placement of continuity in Decision 0195 while preserving its division of responsibility for shape and truth. [Decision 0195](../decisions/0195-continuity-and-handoff.md)

## How the project identifies a body of work

A **workstream** is the lasting identity of one body of work within a project. A recipe can serve several workstreams. Each run belongs to one workstream, and several runs can carry its work forward. A framing part can propose the first firmware job or a later job in an existing firmware workstream. Today a framing part belongs to one framing run, which makes it a poor identity for years of firmware work.

The project records the recipe version approved for each workstream, its active roles, the records or sources bound to those roles, and where to find its history. A run pins the applicable choices at start and records each actual input version when bound. Changing tomorrow's firmware configuration must leave yesterday's run reproducible. Project policy already provides a precedent for pinning choices. [Decision 0143](../decisions/0143-project-policy.md)

| Workstream in the device project | Inherits | Consumes | Supplies |
|---|---|---|---|
| Firmware | Firmware code and architecture decisions | Hardware specification | Device protocol |
| Companion app | App code and app decisions | Device protocol | As agreed for this app |
| Disposable diagnostic utility | Nothing across runs | Device protocol | Final utility for its user |

The Director calls these “the firmware”, “the app” and “the utility”. A standalone job can have an implicit workstream with no naming or setup exercise. The same principle applies to a book, website or campaign. Stable identity matters when one of them changes name, moves repositories or hands responsibility to another team. Today's producer suggestions group by recipe ID and role and exclude the consumer's own recipe ID. With workstreams, the app should be able to discover the firmware's protocol even though both run the same recipe. [Current producer suggestions](../../src/baton/handoff.py)

## What recipe-builder designs and Baton enforces

For each supported role, recipe-builder designs its meaning, who produces or reads it, whether it is standing or per run, how it is first established, and what an update or an unchanged declaration means. It chooses the appropriate truth check and concurrency behavior. The project selects independent capabilities subject to the recipe's intrinsic requirements and declared dependencies. An assessment of a supplied study intrinsically needs the study. An architecture record can be optional for the recipe and mandatory for every run of the workstream that activates it.

**Subject-matter truth belongs in the recipe.** For a manuscript, recipe-builder might specify an editorial review of whether the chapter delivers what its outline promises. For software, it might specify a program that runs behavioral tests against the accepted interface. A record used for reference only may warrant shape checks alone. Baton supplies the right version, runs the prescribed gate, records its result and enforces the outcome. The editorial standard, test cases and interpretation of domain correctness come from the recipe. A Git commit identifies candidate content. Acceptance records that the applicable recipe gates passed and any required owner decision was obtained.

Activation must change the work a run actually does. Consider a single review that asks two questions:

| Review question | When the architecture record is active | When it is inactive |
|---|---|---|
| Does the implementation meet the agreed behavior? | Check the implementation. | Check the implementation. |
| Does the architecture record accurately describe the implementation? | Compare the record with the implementation. | Omit this comparison and its input. |

Labeling the whole review `for: architecture_record` would accidentally switch off the behavioral check. Recipe-builder should attach the condition to the part that depends on the record. It can express that as an optional criterion within a shared review if the machinery can enforce it, or as a separate record-specific gate. A dedicated “update architecture record” step can carry the condition directly. One reviewer can still answer both questions when applicable. The important test is that a broken implementation fails in either configuration and an inaccurate active record also fails. The spelling and granularity of the condition remain design choices.

The builder should offer defaults in the owner's terms and spend no recurring effort on an inactive optional record. It can declare dependencies between capabilities and check that an active role has a producer, required inputs and applicable gates. When a newly maintained project already has a suitable accepted deliverable, the owner can identify it as the first standing version. When an *active required input* is missing, the Director should say what the work needs, which step is waiting and whether an existing document can be supplied. An inactive role imposes no such obligation. This distinction keeps one-off jobs cheap while making selected promises enforceable.

## What a bundle preserves

A **bundle** is a set of files accepted and versioned together as one record. A book's outline, glossary and chapters form one when an editor must read a chapter against the outline and terminology approved with that draft. Choosing the latest accepted version of each file separately could give the editor three different drafts. Source, configuration and interface definitions can have the same relationship in a codebase.

A workstream can maintain several bundles or operate entirely with ordinary documents. A consumer can bind a whole accepted bundle read-only or bind an identified file from that version. A run can inherit the last accepted bundle, develop the next version, or hand responsibility for future versions to another workstream. Content supplied by the project stays with the work. The reusable recipe carries instructions and checks.

A bundle needs an identity that survives a move, a way to identify the exact snapshot, and an acceptance history linking snapshots to runs, decisions and holders of write authority. In one repository the snapshot might be a directory tree at a commit. An unrelated edit elsewhere in the repository need not count as a change to the manuscript. A run that leaves the manuscript unchanged records its reason. A later reader must be able to retrieve the exact accepted files, including after a move or on another machine. A digest verifies retrieved content. Continued access requires retaining the corresponding objects in a retrievable repository or archive.

## Who can read, write and recover the work

**Write authority can be brief. It must always be possible to establish who holds it, what they may change and when it ended.** A concept-development workstream may prepare a manuscript and hand it to a writing workstream moments later. The project owner is the person who can authorize an override. The workstream, run or worker holding write authority is the party accountable for current activity. A reviewer reading a pinned draft can continue to use that draft while a writer prepares a later one.

Two arrangements fit the discussion. The project can declare one owning workstream and record short write grants to its runs, including explicit transfer between workstreams. Alternatively, recorded read and write locks can identify current holders directly. In either arrangement the latest accepted version, its publication history and the current authority must be recoverable after the Director restarts. Multiple readers may hold the same version. A reader's pin supplies the historical evidence even if its access lock has since expired. One workstream may publish a document from inside its bundle for others to consume. Any write grant covering that path must respect the bundle's exclusive writer, including when the same file is addressed through a document role.

**What the owner should see during a stalled handover.** Suppose editing stopped halfway through chapter two and a new editor is waiting. The Director should identify the bundle, last accepted draft, current holder and access mode, workstream, run and attempt, when the grant began, the latest known activity, and any recoverable edits since acceptance. It should distinguish evidence that the writer exited from uncertainty about a disconnected worker. A stale-looking timestamp alone cannot establish abandonment.

The owner can let the holder resume, recover its edits for review, or revoke and reassign authority. Record the owner's decision and reason, the affected grant, the disposition of unfinished work and the successor. Preserve recoverable drafts for inspection before cleanup. A returning worker whose authority was revoked must be unable to publish over its successor. Verify current authority and the accepted base version at publication. If the old worker might still write the physical files, stop it or isolate its checkout before letting the successor edit. Clearing a lock entry alone would leave the files exposed. This also covers a lost or aborted workstream whose last accepted snapshot is still in use. Existing role leases and owner release decisions provide a starting point. [Decision 0196](../decisions/0196-handoff-contract-details.md)

## Repository boundaries and concurrent writers

Start with directories in the project repository and **retain Baton's current one-writer-per-working-tree rule for the first bundle trial**. Two directories can have separate owners and histories while their jobs take turns writing. Per-bundle locks in a shared checkout still share mutable files, Git's index and operations that can span directory boundaries. To allow concurrent writers later, use isolated working copies or demonstrate equivalent isolation, with defined rules for integrating accepted changes. A reconcile strategy still needs the applicable recipe checks after a merge. Serialization controls who writes next. An append rule requires a recipe to identify what may only grow. [Workspace locking decision](../decisions/0010-workspace-lock-only.md) · [Git worktrees](https://git-scm.com/docs/git-worktree)

A project may ultimately span repositories. Keep Baton's run history, decisions, grants and workstream configuration in the project repository. A bundle may move from a directory to its own repository while its identity and responsibility carry forward. Record the last accepted snapshot at the old location and the corresponding snapshot at the new one. One option is to start the new repository at that point and retain retrievable history at the original location. Importing earlier history is another option. The acceptance test for either is whether a fresh checkout can reproduce a review pinned before the move. Git retention and access on the other machine both matter. [Git object retention](https://git-scm.com/docs/git-gc)

External repositories introduce credentials, machine-local checkout locations, repository-specific CI and authority to create, push or merge. Read-only consumption of an external bundle is a plausible extension. Its availability and retention guarantees need to be explicit before an outside repository can serve as a durable source for accepted work.

## Coordination between workstreams

If the app was tested against protocol version 3 and firmware accepts version 4, Baton should show both facts. The owner can keep version 3 for deployed devices, bind version 4 and review the affected work, or choose a separate compatibility assessment. Publishing the new protocol is sufficient reason to report it. Starting a run, changing a binding or reopening accepted work requires a separate choice. This keeps project configuration about information and responsibility. Triggers, cross-process routing, transformations and automatic cascades would turn the configuration into a workflow engine.

## Recipe reuse and upgrades

Use ordinary run inputs for differences between jobs. Configure a workstream for different relationships or maintenance duties. Widen an existing recipe when experience reveals a reusable capability. Specialize it when the process itself differs in authority, sequence or method, and build from scratch when there is no suitable base. A quick modification is cheap to produce, but each independent copy incurs future review when its parent fixes a defect. Baton records a derived recipe's parent and version. Automatic rebasing remains deferred. [Widening on evidence](../decisions/0101-widen-on-evidence.md) · [Recipe provenance](../decisions/0103-recipe-provenance.md) · [Recipe tree discussion](../changes/2026-11-recipe-tree.md)

Today immutable recipe versions can coexist, running work pins a version and hash, and vendoring checks certain step signature changes and program approvals. Mid-run replacement is deferred. An upgrade can pass those checks while moving a promised record, dropping a consumer's input or changing its meaning. Any eventual upgrade check should compare the candidate with each workstream's active obligations and the consumers and writers that rely on them. [Versioning design](../design/versioning.md)

| Upgrade or transition | What the owner needs to know |
|---|---|
| Compatible internal improvement or new optional output | Existing choices carry forward. A new optional output has no production cost until selected. |
| Renamed role, workstream or display name | A stable identity or declared alias can preserve existing references. Show ambiguous matches. |
| Bundle relocated or internal layout changed | A storage move changes where accepted bytes are retrieved. A layout change may break consumers that read a particular file. Check them separately. |
| Removed output or workstream ending maintenance | Identify who still consumes its last accepted version, how long that version remains accessible and who, if anyone, will supply later versions. |
| Changed format, meaning, assurance or mandatory work | A format version can identify a mechanical conversion. A change from “all supported devices” to “latest device” requires domain review even if the fields still match. Surface additional duties before adoption. |
| Older writer still active | Identify incompatible writers before changing shared records. Finish, isolate or transition them deliberately. Reverting a recipe may also require recovery of a compatible record version. |

For existing projects, a compatibility path worth testing is to interpret each current recipe's declared obligations as its initial workstream configuration. This would protect an existing standing record from silently becoming inactive when a newer builder begins offering optional capabilities. New projects could start with optional records inactive and activate them when a real need arises. The transition rule and the authority to reuse a previously approved source for future bindings still need owner decisions.

## Small trials that distinguish the cases

| Trial | Action | Evidence to inspect |
|---|---|---|
| Event brief and notice | Produce a one-time event brief and use it in a terminal notice. Use the same brief recipe for a recurring series and change the venue once. | The one-time producer incurs only its selected obligations. The recurring producer inherits the brief. The original notice still identifies its original input. |
| Manuscript | Hand an outline and two short chapters from concept development to writing. Pin a reader to draft one. Accept a revision of the outline and one chapter. | The reader can reopen the complete first draft. The authority history identifies the writer for each version. Publication reports the revision and waits for the owner to choose any follow-up work. |
| Interrupted writer | Interrupt the manuscript edit before acceptance, inspect the outstanding grant, then exercise an owner-authorized recovery and reassignment. Have the old attempt return. | The owner can locate the unfinished work and the last accepted draft. Recovery preserves their distinction. Only the authorized successor can advance the accepted version. |
| Shared review | With the architecture role inactive, supply a defective implementation. With it active, supply working software and an inaccurate record. | The common review catches the first defect. The recipe's record-specific check catches the second. |
| Upgrade or move | Rename one role or move the manuscript after a review has pinned it. Try a fresh checkout and a consumer of a named file. | Old pins resolve. A compatible mapping is visible. A broken file reference is identified before the affected workstream adopts the change. |

The existing software recipe build can exercise domain design and continuity. The event and manuscript examples keep the other trials small enough to inspect by hand. At design time it is useful to work through record selection and builder behavior together, then try a local bundle with sequential writers. Stable identities and recovery rules matter from the first trial. Concurrent checkouts, repository breakout, external sources and upgrade reporting can be evaluated against those same examples as their mechanics are settled.
