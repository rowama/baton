# Project continuity, handoffs and recipe upgrades in Baton

White paper for discussion · 2026-12-08 · Based on Baton at `b5c5a18` and `recipe-builder@15`

One software recipe should be useful for a throwaway utility, a product maintained for years, and several components of a larger business or physical product. Today the recipe author has to settle too much about those uses before any particular project exists.

**The recipe should describe how to carry work forward and exchange records. The project should determine which of those capabilities apply, to which work, and with whom.** Each run should start with a definite set of obligations that Baton can enforce. An owner with a standalone job should have little or nothing to configure.

This direction builds on [Project-level process linkage](project-process-linkage.md). It leaves the accepted decisions and current implementation in force. The design choices below are open for discussion.

## Three questions about the work

Consider an application built from a business brief. The team maintains the application over time. Does that make software development a feeder? Only if another process relies on something the software work hands on. Receiving the brief makes it a consumer. Maintaining the application gives it continuity. Neither fact establishes an outgoing obligation.

Three questions separate those concerns.

1. **What should the next run of this work inherit?** This is continuity. Repeating the same procedure on unrelated jobs does not by itself create continuity.
2. **What does this work need from elsewhere?** This is consumption. The source might be another run or a document the owner supplied.
3. **What must this work leave for other work to use?** This is production, called *feeding* in Baton today. An ordinary deliverable can be useful to its recipient without being a promised input to another process.

| Example use | Carries work forward | Consumes from elsewhere | Produces for other work |
|---|---|---|---|
| One-time utility made from the owner's instructions | No | No | No |
| Final assessment of a supplied study | No | Yes | No |
| One-time market study for business planning | No | No | Yes |
| One-time parts list drawn from a design for purchasing | No | Yes | Yes |
| Maintained personal application | Yes | No | No |
| Internal application maintained against business requirements | Yes | Yes | No |
| Maintained library publishing an interface for clients | Yes | No | Yes |
| Firmware using a hardware specification and publishing a protocol for an app | Yes | Yes | Yes |

These are examples of arrangements, not inherent properties of the work. A terminal run can consume a study and deliver a final assessment. A continuing run can serve its own future work without feeding anyone else. The word *both* in today's builder means continuing and feeding. It says nothing about incoming information.

The three questions also avoid asking an owner to choose among eight labels. A useful question for the firmware owner would be “Should each firmware release leave an updated protocol description for the app team?” The answer concerns an actual obligation and its cost.

## Where the current design fixes too much

[Decision 0195](../decisions/0195-continuity-and-handoff.md) separates Baton's checks on the form and presence of a handoff from the recipe's checks on its accuracy. [Decision 0196](../decisions/0196-handoff-contract-details.md) gives continuing work automatic access to its own accepted records and protects concurrent updates. Those guarantees are valuable once the project has established which records matter.

The rigidity enters earlier. [Recipe-builder's profile](../../tests/fixtures/recipes/recipe-builder-v23/prompts/profile.md) asks the owner to characterize the process while building the recipe. It allows continuing and feeder together, yet asks for three options. The [generator](../../tests/fixtures/recipes/recipe-builder-v23/prompts/generate.md) turns the answer into a fixed recipe declaration. A combined design becomes `continuing` with declared outputs. The [package check](../../src/baton/recipe_check.py) enforces that choice.

| Current mechanism | What can vary today | What stays fixed |
|---|---|---|
| Incoming documents | A run can bind a different accepted document or omit an optional one. | The recipe declares the available roles. Baton supports required roles, but the builder directs generation to make every external read optional. |
| Outgoing records | Other work can choose whether to use a published document. | The recipe declares the roles and their producers. A terminal recipe cannot declare handoff outputs. |
| Continuity | Each project has its own documents and can supply path settings. | The recipe determines continuity and which records are standing. Project policy has no switch for those obligations. |

Consequently a terminal recipe with an optional brief can already serve a standalone job and a job that consumes a brief. A continuing recipe used only once still incurs its standing-record obligations. The absence of a downstream reader does not switch off the work of preparing a promised output.

## A project can use the same recipe several ways

A recipe is a reusable definition. A process in execution is a run, one work item. The project also needs a way to say which runs belong to the same body of work. A recipe ID alone cannot answer that question, and a run ID lasts only one job.

Take a single repository for a device and its companion app. Both teams use the same software recipe. The project could describe their work in ordinary terms.

| Work | Maintains across runs | Reads from elsewhere | Supplies to other work |
|---|---|---|---|
| Device firmware | Firmware architecture and decisions | Hardware specification | Device protocol |
| Companion app | App architecture and decisions | Device protocol | Nothing promised |
| Disposable diagnostic utility | Nothing | Device protocol | Nothing promised |

The next firmware fix should inherit the firmware decisions. The next app fix should inherit the app decisions. The utility should be able to read the protocol without acquiring either set of maintenance duties. All three can use the same recipe version.

Two details in Baton make this a useful test. [Continuity binding](../../src/baton/documents.py) looks up a standing record at its resolved project path. Two components resolving to the same path would share a history. [Producer suggestions](../../src/baton/handoff.py) exclude the consumer's own recipe ID and group publications by recipe ID and role. They cannot distinguish two independent producers using the same recipe. Explicit document binding remains possible.

The project therefore needs a durable way to identify the work that owns a record. An existing project name or path may suffice in simple cases. Where several components share a recipe, the Director should distinguish them in the owner's terms. For a single application there is little reason to ask the owner to name it twice.

## How the responsibilities could be divided

| Layer | Responsibility |
|---|---|
| Baton | Resolve the active obligations, supply accepted versions, enforce required inputs and completion, preserve provenance and prevent lost updates. |
| Recipe-builder | Discover which records make sense for this kind of work, what can vary safely and what an owner would need to decide. |
| Recipe | Describe each supported record, its meaning, producer or reader, initial creation, update rules, checks and concurrency strategy where applicable. Give defaults and explain genuine constraints. |
| Project | Identify each use of a recipe, select the applicable records, and associate incoming roles with the right project documents or sources. |
| Run | Pin the applicable choices at start, record the versions actually used and satisfy the obligations for this work item. |

The distinction between **inactive** and **missing** matters. If no protocol is promised, a diagnostic job should spend no effort producing one. If the app requires a protocol and none has been supplied, the first step that needs it should wait. If firmware undertakes to maintain the protocol and it does not yet exist, the first applicable run should establish it. Later runs should update it or explain why it is unchanged.

An optional capability can become a firm obligation once selected. A recipe might also have an intrinsic requirement. An assessment of a supplied study cannot proceed without the study. Project flexibility should extend only to combinations the recipe can perform correctly. A check that protects a selected record should travel with that record. Disabling a record should remove work done solely for it, including any review or program cost.

The [project policy model](../decisions/0143-project-policy.md) offers a precedent. The Director can recommend a choice when it first matters, confirm it with the owner and remember it for future runs. A run should retain its agreed obligations if the project changes tomorrow. A specific document can still be supplied later, before a step needs it. Whether a standing project choice can also authorize later cross-process bindings deserves separate consideration. Today a matching role is only a suggestion.

## Where coordination should stop

Suppose an app run used protocol version 3. Firmware publishes version 4 while the app is in review. Baton has enough information to tell the owner which version the app used, what changed upstream and which work might need attention. Version 3 may still be exactly right for the devices being shipped.

The owner can keep version 3, accept version 4 and revisit affected work, or start a separate compatibility assessment. A project review can recommend an order. Publishing version 4 alone should never start a run, replace the app's input or cascade revisions through the project.

That boundary keeps Baton out of the territory of IFTTT and n8n. A project records who maintains information and who relies on it. It needs no project-wide execution graph, trigger rules, conditional routing or general data transformation language. If converting a protocol into a client library takes real work, a recipe can own that work and its checks. Existing steps, groups and gates still govern execution within a run.

This also permits information to flow in both directions. Firmware can supply a protocol to the app, and app testing can return a compatibility report to firmware. Each side can use a particular accepted version. If both need something that has never existed, the Director should surface the missing starting point for the owner. Inventing a schedule would not supply the missing information.

## Reuse and the cost of a quick modification

Copying a recipe to change one handoff may be cheap today. When the original later fixes a review defect, every independent copy needs someone to recognize the fix, decide whether it applies and verify the result. The cost grows with the number of copies and the frequency of upstream improvements.

The useful distinction is what actually differs.

| Difference | Least costly response to consider |
|---|---|
| Only the job, document version or level of effort differs | Use run inputs, bindings or existing tailoring. |
| The project maintains different records or exchanges them with different teams | Configure that use of the recipe. |
| A real job reveals a broadly useful capability the recipe lacks | Widen the existing recipe in a new version, preserving earlier uses. |
| A different authority, sequence or verification method changes the work beyond existing tailoring | Specialize from a known version and review the differences. |
| No existing process provides a sound starting point | Build a new recipe. |

This follows [widening on evidence](../decisions/0101-widen-on-evidence.md). The builder can start from a base recipe and record its [parent and version](../decisions/0103-recipe-provenance.md). The resulting package runs independently. Parentage records origin. It provides no automatic receipt of fixes or replay of local edits. The [recipe tree exploration](../changes/2026-11-recipe-tree.md) remains on hold.

There is a cost in the other direction too. A recipe with switches for every imaginable variation becomes difficult to explain, exercise and upgrade. A useful limit is whether each supported combination still has a coherent process and an affordable way to verify it. Actual repeated variations provide better evidence for widening than speculative future uses.

## What a smooth upgrade would preserve

Today's [versioning rules](../design/versioning.md) protect work already under way. Vendored versions are immutable, several versions can coexist, and a run retains its recipe version and hash. Mid-run recipe replacement is deferred. A runtime upgrade and installation of a new recipe version are separate operations.

[Vendoring](../../src/baton/project.py) checks for changed or reused step IDs and programs needing approval. The [step signatures](../../src/baton/versions.py) cover details such as the enclosing group, output schema and required capabilities. They do not establish whether a new recipe still honors a project's active handoffs. A protocol could move to a new path while every step signature stays the same. The next run might then treat years of existing work as a missing first record.

Before using a new version, the useful comparison is between what **this project relies on** and what the new version can still do. The same upgrade could be harmless for a personal utility and disruptive for the device project.

| Difference in the new version | Desirable outcome for the project |
|---|---|
| Internal improvement with compatible records | Keep the existing choices and history. |
| New optional output | Leave it inactive until needed. |
| Role renamed or standing document moved | Show the old and new identities and confirm any uncertain mapping. Preserve history. |
| Output removed while another component relies on it | Identify the affected consumer before switching. Keep the old version available. |
| Record format or meaning changed | Check existing records and consumers. Explain any conversion or review needed. |
| New mandatory obligation or weaker assurance | Surface the consequence and obtain an informed decision before adoption. |

Matching names and schemas can establish some compatibility mechanically. They cannot prove that a field still means the same thing. A change from “supported on every device” to “supported on the latest device” deserves review even when both answers are lists of features.

Pinning old runs is necessary but insufficient when old and new runs can write the same living document. Preventing a lost update protects the latest bytes. It does not teach an old writer a new format. An incompatible transition may need to wait for existing writers to finish or preserve separate versions until the transition is complete. Reverting a recipe alone may leave records the old recipe cannot read.

## Questions worth settling through small trials

The existing software build can expose whether the builder discovers useful records and explains their cost. A continuing build alone cannot show whether the same recipe can shed those obligations on a disposable job. Two small, related examples could explore the rest without paying for several unrelated domains.

- **Event brief.** Turn a few owner-supplied facts into a short accepted brief. Another activity uses it. No event history carries forward. This isolates the outgoing handoff.
- **Event notice.** Use the brief to write a one-time notice. The notice is the final deliverable. This isolates a terminal consumer. With the facts supplied directly, the same work can illustrate a standalone terminal case.

For a continuing producer, reuse the event brief as a recurring event's living brief. Change the venue for the second meeting, retain the accessibility arrangements and issue a new notice. The first notice should still show which brief it used. That variation tests the central claim directly. Can the same recipe serve a single event and a recurring series without a fork?

Keep the evidence small. One short document per role and a second run only where inheritance matters are enough to expose many of the distinctions. Reusing a recipe unchanged across those configurations is a question for the future design. Today's fixed declaration limits what a live trial can demonstrate.

The hardest questions concern transitions. What identifies a component after it is renamed? When does an approved source justify binding a newer version without asking again? If a one-time job becomes maintained work, which existing deliverable should establish its history? If maintenance ends, what happens to consumers that still rely on the last accepted record? Which changes can Baton verify cheaply, and which require judgment about meaning?

The measure of success is whether an owner can explain what the next job will inherit, what it owes others and what an upgrade would change, without first learning to configure a workflow engine.
