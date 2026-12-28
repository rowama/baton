# Baton: Principles

> **Always read this file.** It holds the ground rules (§0), the principles, guarantees and key design decisions (§1) and the concept budget (§2) that every change is judged against. The design itself is in `design/` (one file per topic; [README.md](README.md) maps every § to its file), decisions are in `decisions/`, and work in progress is described by change docs in `changes/`.
>
> **Baton** is a vendor-neutral, Director-led multi-step process framework.

## 0. Ground Rules for the Building Agent

1. **Do not invent APIs.** Before using any library (`mcp`, `litellm`, `jsonschema`, `typer`, etc.) or CLI (`claude`, `codex`, `hermes`, `uv`), check its installed version's docs or `--help`. Anything marked **[VERIFY]** must be confirmed against current docs before you rely on it.
2. **Determinism over prompting.** Anything that must be 100% reliable is enforced in code, never left to an LLM following instructions.
3. **Thin layer.** Baton needs no web UI, message broker, database server or long-running daemon to work. Filesystem, git, SQLite (as a cache only) and plain Python. Optional clients (a local web app, §13.9) may be built over the CLI and MCP; the runtime never depends on them. Every dependency must justify itself.
4. **Vendor neutrality.** No model vendor is privileged in the core or in recipes. Vendors exist only in worker profiles and adapters.
5. **Small, tested increments.** Tests alongside each module; the quick gate green at every slice commit; the full suite green at every finish commit (§17.1).
6. **Ask the human** when a requirement is ambiguous. Never silently decide an open decision (§18: a decision record in `docs/decisions/` with `status: proposed`).
7. **The name is a label, not a spec.** "Baton" evokes work passed between workers under a Director. Use the metaphor only to explain; never derive a design decision or a term from it. Code and docs use plain names (step, packet, result, worker, gate).
8. **Respect the concept budget (§2).** Do not introduce a new user-visible concept, file or command without updating §2 and justifying it against the principles in §1.
9. **Keep the manual current.** A change that alters what an owner sees or an administrator configures edits the manual (`manual/`, §13.10) in the same slice. The change doc names the files (`manual:`), and tests enforce the format, the anchors, the links, the examples and the coverage (Decision: [0132](decisions/0132-change-docs-name-their-manual-edits.md)).

## 1. What We Are Building, and the Principles That Bound It

**Baton** is a small runtime that lets *any* agentic harness act as the **Director** of a multi-step process, while each step is done by a **Worker**: a model API call, a headless coding agent, or a human. Processes are **recipes**: shareable, model-neutral packages. Baton supplies the machinery that makes multi-agent work reliable and leaves the domain knowledge to recipes.

### 1.1 Principles (every feature is judged against these)

1. **Invisible when healthy.** After install, the owner should not notice Baton unless something truly needs them. Checks are silent when fine; owner attention is spent only on real decisions: gates the recipe defines, escalations, the one-time adoption baseline, and choosing work items when a goal is framed.
2. **Friction must pay for itself.** Every setup step, prompt or file the owner touches must save more effort than it costs. Prefer generalizing an existing mechanism over adding a parallel one.
3. **Arbitrarily complex processes, simple runtime.** Recipes can express multi-agent processes of any size (iteration, fan-out, reviews, many concurrent work items). The runtime stays small and conventional, and needs no daemon or server: one event log format, one packet protocol, one state machine. **Everything that does work is a dispatch of a packet to a worker** (steps, reviews, research, triage, expert consultation); everything else is bookkeeping over the event log.
4. **Evolve by trial.** Runtime, recipes and formats are versioned and pinned per project and per run, so a real project can try a new Baton version on a branch and merge or discard it (§14).
5. **Deterministic machinery, human conversation** (Decision: [0025](decisions/0025-deterministic-machinery-human-conversation.md)). Two layers, kept separate. The runtime, and everything that crosses into it (packets, results, events, decisions), stays structured and deterministic; explicitly deterministic and explicitly inferential work stay separated, as everywhere else in this guide. The owner's side is a conversation run by the Director, who talks like a good project manager with a stakeholder: plain language in the owner's terms, structure (choices, checklists) where it helps, open talk where that helps, and no Baton vocabulary. The seam between the layers is the **confirm-back** (§13.8): nothing the Director understood from conversation is recorded until the owner confirms it. The owner may be a layperson; nothing in the owner's path assumes otherwise.
6. **Comfortable for non-experts** (Decision: [0197](decisions/0197-comfortable-for-non-experts.md)). Baton, recipe-builder and every recipe run, including recipes the builder makes for an owner, are as comfortable and intuitive as possible for an owner who is not an expert in Baton, in the process, or in the methods the work uses. Where the owner must decide or supply something whose purpose they may not see, the process says what it is for at that moment, in their terms, and offers guided help that leaves the decision theirs. A request the owner cannot answer with confidence is a defect of the process to find and fix, not a gap in the owner. Guided help is offered, never imposed: an expert owner can go straight to the answer (Principle 2). **The owner is never asked to decide in the dark** (Decision: [0254](decisions/0254-informed-decisions.md)). Before a question, the owner is told what has been worked out that it rests on. With it come the choices, each with its pros and cons. The owner can see the current shape of the project at any time, starting from a short summary and going as deep as they wish. What a worker works out is a proposal until the owner decides.

### 1.2 Guarantees

| Guarantee | Mechanism |
|---|---|
| **Reliable context handoff** | The runtime (not the Director) assembles each step's packet from the recipe's declared inputs, including the project documents a run bound from earlier work (§8.6); a missing required input stops the step. Packets are content-hashed. |
| **Standard communication** | One file-based protocol (packet in, result out) for every kind of worker. |
| **Model-neutral, shareable recipes** | Recipes declare required *capabilities*, never models or vendors; a lint enforces it. |
| **Dynamic, enforced routing** | The Director picks a worker from the runtime-computed eligible set; the runtime enforces eligibility and records the choice. |
| **Per-step isolation** | Each worker runs as a child process with its own constructed environment and auth (API key or CLI subscription login). |
| **Tailored formality** | A triage step rates complexity on the recipe's own scale, or gives a rating on each of the recipe's own axes; the runtime includes or skips steps and gates accordingly (Decision: [0144](decisions/0144-tailoring-axes.md)). |
| **Cross-worker iteration** | Sub-processes repeat a group of steps per item (e.g. per slice) or until a review is clean, bounded and enforced. |
| **Concurrent work items** | A project holds many runs (features, fixes) at different positions; the project never "steps back". |
| **Long-running work** | Dispatch is asynchronous; the runtime supervises, times out, classifies failures and wakes the Director. |
| **Expert routing** | Questions go to experts by subject (project, platform, process, spec). The Director routes and never answers from its own inference. |
| **Observability and continuity** | Append-only, hash-chained event logs and content-addressed artifacts live in the repo; any capable Director on any machine can resume. |
| **Deliverables in the project** | Documents, drawings, photos, etc. that workers return are published to real project paths; the run holds their provenance. Code that workspace steps write in place is recorded by its commit instead. |
| **Low-friction adoption** | Existing projects are adopted in place; existing work is imported as attested results behind one owner decision. |

### 1.3 Non-goals

- Not an agent framework. Baton runs no LLM loop of its own. Iteration *inside* a worker (a coding agent looping until its tests pass) is the worker's business; Baton supplies the exit criteria and a time budget.
- Not a general scheduler. Steps run when the Director dispatches them; the runtime only supervises dispatched work, and Baton starts nothing on a clock. A dispatched step may finish later: a waiting step is held as state, with no process, and its check runs again whenever `baton waits check` is run, by the Director, the owner or a scheduler the owner installed (§8.7; Decision: [0165](decisions/0165-waiting-steps-details.md)). A project review the owner chose to run (§5.7) may suggest an order for the work it recommends, with reasons; that is advice the owner reads, never a schedule: nothing starts until the owner chooses it (Decision: [0150](decisions/0150-project-review-opt-in.md)).
- No required GUI. Baton is complete through its CLI and MCP; a UI is an optional client (§13.9). A broader owner-interaction UI is a direction the owner has named, not yet authorized (Decision: [0121](decisions/0121-optional-ui-is-a-client.md)). A command that needs a secret only the owner can give may open a native system dialog for it when the Director asks (`--gui`); it is optional, falls back to the terminal, and needs no GUI toolkit (Decision: [0226](decisions/0226-owner-input-dialogs.md)). No idea management: Baton may keep a project's list of ideas and requirements (§10.4) and write framing's process plan (§11.6), and show where each item went, but it never ranks them, suggests an order, sets dates or starts work from them (Decisions: [0063](decisions/0063-backlog-and-notes-are-deliverables.md), amended by [0249](decisions/0249-backlog-belongs-to-a-body-of-work.md)). The same holds for time: a process may produce a task list or a schedule, but managing it (reminders, due dates, a task view) belongs to a person, an app or an agent, which reports back only where the process's design agreed it (Decision: [0218](decisions/0218-time-management-outside-baton.md)).

### 1.4 Key design decisions

1. **The runtime owns handoff.** The Director says "begin step X with worker P"; Baton decides what goes in the packet. This removes the main failure mode: a Director that summarizes, forgets or paraphrases context.
2. **Files are the protocol.** Every harness can read and write files; packets and results are inspectable, diffable directories.
3. **Content addressing and provenance.** Every artifact is stored by SHA-256; a result must echo its packet's hash; only artifacts registered through intake count. A Director that bypasses Baton cannot satisfy a gate.
4. **Recipes hold the process; the runtime and project hold the machinery.** Hooks, timeouts, PATH handling, permissions and platform facts never appear in a recipe, so recipes stay portable.
5. **Routing is chosen by the Director, constrained by the runtime.**
6. **Isolation by construction.** Workers never inherit the Director's environment by default, so one step's API key cannot change another step's billing.
7. **The repo is the system of record.** Event logs and artifacts are committed at checkpoints; SQLite is a rebuildable cache.
8. **Async by default.** Any dispatch may outlive the Director's session; the runtime owns completion.
9. **Structured over parsed.** Workers and reviewers return schema-validated JSON; nothing important is scraped from free text.
10. **The Director never modifies a process.** No adding, removing or reordering steps or roles. Variation comes only from complexity levels, sub-process expansion, expert consultation, and an owner's answer that a step names in `only_if` (§5.5; Decision: [0201](decisions/0201-only-if.md)).
11. **Work items move; projects don't.** Correcting an earlier step is local to one run (`revise`).
12. **CLI and MCP are equal Director interfaces** over one core.
13. **A UI is a client, never a dependency.** It changes state only through the same core functions as the CLI and MCP, holds no state of its own, and nothing in the runtime, a recipe or a Director's flow requires it to exist or run (Decision: [0121](decisions/0121-optional-ui-is-a-client.md)).
14. **A project is not its repository's root.** A set of files accepted together (a codebase, a manuscript) is a *bundle*: a directory below the project root, versioned as its git tree, so a project can hold several and a bundle can later move to a repository of its own. Workspace steps still share one working tree, one writer at a time (Decisions: [0010](decisions/0010-workspace-lock-only.md), [0207](decisions/0207-bundles.md), [0210](decisions/0210-bundles-details.md), [0212](decisions/0212-bundle-mechanics.md)).

## 2. Concepts (the Concept Budget)

These are all the concepts a recipe author, Director or owner may encounter. Adding one requires updating this section (§0 rule 8).

| Concept | Meaning |
|---|---|
| **Project** | One repository using Baton. Holds runs, project configuration, platform facts. |
| **Recipe** | A versioned, model-neutral process package: steps, inputs, gates, schemas, prompts, templates. |
| **Run** | One **work item** (feature, increment, fix) following one recipe. Has its own event log and position. |
| **Step** | One unit of work in a recipe, done by one worker or one program per attempt. How hard its model thinks (`requires.reasoning`, §5.6) is one more thing it may ask for, not a concept of its own (Decision: [0242](decisions/0242-reasoning-level-choices.md)). |
| **Group** | A step containing steps (a sub-process). Expands into **instances** (`foreach`) and/or repeats in **iterations** (`repeat_until`). |
| **Attempt** | One try at a step. A failed gate may trigger another attempt. |
| **Packet / Result** | The files a worker receives / returns. |
| **Gate** | A check a step must pass: schema, script, review findings, human approval, a program's declared verdict on the work it checks (plus implicit provenance, workspace and protected-file checks). |
| **Program** | A script a recipe ships (`programs/<id>/`) that does a step with no model: the step names it instead of requirements, so it is the step's one executor, with its dependencies pinned by a lock file and what it may touch declared (§5.9). It is part of the recipe, vendored and hashed with it. It earns its place because work that plain code does better (a calculation, a conversion, a backtest) otherwise costs a model call and varies between runs (Decisions: [0154](decisions/0154-tool-steps.md), [0156](decisions/0156-tool-steps-details.md)). It was called a *tool* until Decision [0166](decisions/0166-tools-renamed-programs.md): in Baton, a tool is only something a model or a harness calls (tool calling, harness tools, MCP tools). |
| **Worker profile** | Machine-local definition of one worker: adapter, model or CLI, capabilities, auth, environment. |
| **Capability** | A named ability from a versioned vocabulary; recipes require them, profiles claim them. A claim is `likely` until the work shows it `verified` or `absent` on this machine: a capability that should be there is usable, and the work checks it (Decision: [0084](decisions/0084-capability-states.md)). |
| **Director** | The coordinating agent. Process expert; never does step work. Helps the owner draw out ideas, and never supplies them (Decision: [0251](decisions/0251-director-draws-out-ideas.md)). |
| **SME** | An expert worker consulted by subject: `project`, `platform`, `process` or `spec` (turning what the owner means into examples and tests). |
| **Event log** | Append-only, hash-chained JSONL per run and per project; the source of truth. |
| **CAS** | Content-addressed artifact store inside each run. |
| **Lease** | Which Director may change a run right now. |
| **Project document** | A file in the repo that the project accepted: a deliverable an accepted step published, or a file the owner attested. A recipe declares the documents it would like by **role** (a *document role*); a run binds a role to a document, with the owner's confirmation, and its steps receive the bound version like any other input (Decision: [0142](decisions/0142-project-documents-bound-by-role.md)). "Role" itself is generic, qualified by what fills it (document role, person role); no kind reserves the word (Decision: [0202](decisions/0202-role-is-generic.md)). A run that hands a document on to later runs is its *producer*; a run that binds it is its *consumer* (Decision: [0204](decisions/0204-workstreams.md)). |
| **Workstream** | A body of work the project names, such as the firmware or the app: the recipe it uses (and approved version), which of that recipe's optional records it keeps, the documents bound to it standing, and its own paths. It is configuration in `project.yaml`, changed only by recorded owner decision, and each run belongs to one, pinned at its start; a run started without one gets an implicit one the owner never has to name (§4.3, §8.6). It earns its place because a recipe is too broad (one recipe, several bodies of work, each with its own history), a run lasts one job, and nothing else names what carries forward (Decisions: [0204](decisions/0204-workstreams.md), [0205](decisions/0205-records-selected-per-workstream.md), [0208](decisions/0208-workstreams-details.md), [0211](decisions/0211-implicit-workstream-scope.md)). The owner never hears the word: the Director uses the project's own name for each (§13.3). Whether one continues, produces, consumes or is terminal is derived from its active records, never declared. |
| **Bundle** | A set of files accepted and versioned together as one record, such as a book's outline and chapters or an app's source: a directory of the project, whose version is its git tree at an accepted commit. A recipe keeps one as a record (`bundle: true`); one named workstream is its *steward*, the only one whose runs may write it, and others read a pinned version. It earns its place because a project document is one file, and taking the newest of several files separately can mix drafts that were never accepted together (Decisions: [0207](decisions/0207-bundles.md), [0210](decisions/0210-bundles-details.md), [0212](decisions/0212-bundle-mechanics.md)). Snapshot, write grant, steward and handover are its mechanics, not concepts of their own. |
| **Project policy** | A few rules in `project.yaml` that every run of the project follows: the lowest rating a recipe's axis may get (*floors*), what may be pushed, tagged, merged or deployed without asking (the action permissions, the release authority), and the recipe that governs a kind of work (advice to the Director). It changes only through a recorded owner decision and is pinned at run start (§13.7; Decision: [0143](decisions/0143-project-policy.md)). |
| **Interaction request** | Everything Baton asks the owner, as data in the format `baton-interaction/1`: what is asked, what to show, the choices and their effects, and the shape of any answer as a schema. It says nothing about how it is drawn and carries no script; any client renders it in its own way, the Director in conversation always can, and every answer comes back through one call, `answer`. It earns its place because, without it, each way of asking (questions, decisions, a person's step) was tied to one way of answering, and no other client could show what Baton asks (Decisions: [0169](decisions/0169-interaction-requests.md), [0170](decisions/0170-interaction-requests-details.md)). A renderer is a client and adds no concept (Decision: [0125](decisions/0125-ui-adds-no-concept.md)). |
| **Owner** | The human who makes the decisions. |

Correction rules (§5.4) add none: a recipe's `corrections:` attaches a limit to existing steps, groups and gates, the run's event log supplies the count, and the owner grants additional work through an interaction request. Decision: [0227](decisions/0227-bounded-corrections.md).

**Record acceptance** (§10.4) adds no separate kind of deliverable. A candidate is a recoverable working version of a project document or bundle. The producing run can use it while other runs keep using the last accepted version. A recipe can require several records to become available together. Decisions: [0230](decisions/0230-record-acceptance.md), [0233](decisions/0233-acceptance-choices.md).

Telling the owner what has been worked out adds none (Decision: [0254](decisions/0254-informed-decisions.md)): a *determination* is part of a result, and a *briefing* is part of an interaction request, built from the record.

Experts (§12) add none either: a *consultation* is a series of SME dispatches (turns); an *incident* is a platform record; a person is reached through a proxy SME, never directly.

Adoption (§11) adds no concept: an *adoption run* is a run of a built-in recipe whose one step is research, a *crosswalk* is a recipe (or project) file, and the *baseline* is one owner decision over a proposal file.

A project review (§5.7) adds none either: it is a run of a catalog recipe whose step proposes runs, its choice is framing's selection, generalized (§11.6), and `project.summary` is an input (§5.2) (Decision: [0152](decisions/0152-project-review-details.md)).

The project's list of ideas and requirements (§10.4) adds none either: it is a project document the runtime writes, as the process plan is (Decision: [0249](decisions/0249-backlog-belongs-to-a-body-of-work.md)).

Quick runs (§5.7) add none either: a *guide* is a recipe input, used as a project document, and `guides` and `guides copy` list and copy them (Decisions: [0145](decisions/0145-quick-runs-through-recipe-builder.md), [0163](decisions/0163-quick-runs-details.md)).

Framing (§11.6) adds none either: a *framing run* is a run of a built-in recipe whose one step proposes work items, and choosing among them is one owner decision; its *process plan* is a rendering of that run's record (Decision: [0068](decisions/0068-breakdown-rendered-by-runtime.md)); the *catalog* is simply the recipes shipped with the runtime, and the *starter recipes* the ones `init` vendors.

Wake endpoints (§8.7) add none either: a webhook a Director registers is one more kind of completion hook, called by Baton itself, and its key is a machine secret (Decision: [0225](decisions/0225-director-webhook-wake.md)). The dialog in which the owner may give such a key adds none: it is a `--gui` option on a command (Decision: [0226](decisions/0226-owner-input-dialogs.md)).

The local setup page (§13.9) adds none: it is an interface, like the CLI and MCP (Decision: [0125](decisions/0125-ui-adds-no-concept.md)). The manual and `baton help` (§13.10) add none either: they are documentation and an interface onto it (Decisions: [0126](decisions/0126-manual-one-corpus.md), [0129](decisions/0129-ui-serves-the-whole-manual.md)).

Worker setup (§6.4) adds none either: a *resource declaration* is the owner's input for generating worker profiles (the machine's *search service* for API models is one more declaration, Decision [0168](decisions/0168-step-tool-harness-details.md)), the *known-workers data* is shipped profile knowledge, and a *generated profile* is a worker profile written by `baton workers setup` (Decision: [0077](decisions/0077-workers-command.md)). Model assessment adds none either: the *capability checks* are shipped profile knowledge, like the known-workers data, the *track record* is evidence behind capability states and tiers, and shadow attempts and trials are dispatches; the owner meets none of these terms (Decision: [0176](decisions/0176-model-assessment-details.md), item 9).

These concepts are **internal vocabulary**: recipe authors, Directors and the runtime use them; owners never need them. The Director speaks in the owner's terms (§13.8) unless the owner chooses the terse operator style (§13.6).

Machinery that exists but owners and recipe authors never configure per run: supervisor processes, running markers, file locks (per run, project, workspace), the workspace queue (§8.9), the SQLite cache, diagnostics (§8.3; Decision: [0094](decisions/0094-diagnostics-channel.md)), and `baton recipe check`, a helper that script gates run (§5.3; Decision: [0108](decisions/0108-recipe-check-command.md)).

### 2.1 Core and layers

The runtime is built as a small **core** plus **layers**. A recipe or project that does not use a layer pays nothing for it.

| Part | Contents | Needed for |
|---|---|---|
| **Core** | Recipes (steps, inputs, schema/script/human gates), packets, intake, event log, CAS, state machine, CLI, manual and one harness adapter, checkpoint/resume | Everything |
| **L1 Routing and isolation** | Worker profiles, capabilities, eligibility, env construction, PATH resolution, API and harness adapters | Multi-vendor work |
| **L2 Async** | Supervisor, liveness, completion hooks, effort timeouts, failure classification | Long or remote-Director work |
| **L3 Sub-processes** | `foreach`, `repeat_until`, instances, iterations | Slice loops, review-fix loops |
| **L4 Reviews** | Findings gates, dispositions, waivers, protected files, reviewer independence | Independent review |
| **L5 Work items** | Concurrent runs, board, workspace lock, `revise` | Real projects |
| **L6 Tailoring and adoption** | Complexity levels and ratings, triage, detect, research, crosswalks, seeding, baseline, framing (§11.6) | Existing projects; varied formality; goals that hold several work items |
| **L7 Experts** | SME consultation (project, platform, process, spec), platform facts and incidents, process feedback | Questions, platform issues, improvement |
| **L8 Deliverables** | Publishing to project paths, drift detection | Documents, drawings, photos, etc. returned as artifacts |
