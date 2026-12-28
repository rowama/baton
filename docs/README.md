# Baton docs

How the docs are laid out, and where every § lives. Section numbers (§) are stable: code, tests, skills and the README cite them, so a heading's number never changes, and a new section takes the next free number in its file. `tests/test_docs.py` checks that every § reference resolves through the index below and that relative links in `docs/` resolve.

## Map

| Path | Purpose | When to read |
|---|---|---|
| [principles.md](principles.md) | Ground rules (§0), principles, guarantees, non-goals and key design decisions (§1), the concept budget (§2) | Always |
| [design/](design/) | The design, one file per topic (§3–§15), plus the testing strategy and definition of done (§17, §19) | The files a change doc lists under `touches:`, and any § you follow from them |
| [decisions/](decisions/) | One record per owner decision (`NNNN-<slug>.md`: context, decision, date, status). `status: proposed` is an open decision: never decide it silently | The records a change doc lists under `decisions:`; any `proposed` record the work touches |
| [changes/](changes/) | One change doc per piece of work (`YYYY-MM-<slug>.md`), from [TEMPLATE.md](changes/TEMPLATE.md): request, design, plan and log. [REGISTER.md](changes/REGISTER.md) lists every change with its status | The register, to find work or a status; then the one you are working on |
| [../manual/](../manual/) | The manual: what owners and administrators read (guide, recipes, admin, generated reference), in the setup page, `baton help` and the site. Edited in the same slice as any change that alters what they see | When a change alters what an owner sees or an administrator configures |
| [history/build-phases.md](history/build-phases.md) | §16: the build order of Phases 1–17, frozen | When you need to know how something was first built |

The design files:

| File | Topic |
|---|---|
| [design/roles-and-topology.md](design/roles-and-topology.md) | §3 Roles and Topology |
| [design/layouts.md](design/layouts.md) | §4 Layouts |
| [design/recipes.md](design/recipes.md) | §5 Recipes |
| [design/workers.md](design/workers.md) | §6 Worker Profiles and Execution |
| [design/packets.md](design/packets.md) | §7 The Packet Protocol |
| [design/runtime.md](design/runtime.md) | §8 Runtime |
| [design/gates-and-reviews.md](design/gates-and-reviews.md) | §9 Gates and Reviews |
| [design/persistence.md](design/persistence.md) | §10 Persistence, Handoff and Deliverables |
| [design/adoption-and-framing.md](design/adoption-and-framing.md) | §11 Adoption and Triage of Existing Projects; Framing New Work |
| [design/experts.md](design/experts.md) | §12 Experts: Project, Platform and Process |
| [design/director-interface.md](design/director-interface.md) | §13 The Director Interface |
| [design/versioning.md](design/versioning.md) | §14 Versioning and Trying New Versions |
| [design/platform-and-security.md](design/platform-and-security.md) | §15 Cross-Platform and Security |
| [design/testing.md](design/testing.md) | §17 Testing Strategy, §19 Definition of Done |

## § index

| § | File | Section |
|---|---|---|
| §0 | [principles.md](principles.md) | Ground Rules for the Building Agent |
| §1 | [principles.md](principles.md) | What We Are Building, and the Principles That Bound It |
| §1.1 | [principles.md](principles.md) | Principles (every feature is judged against these) |
| §1.2 | [principles.md](principles.md) | Guarantees |
| §1.3 | [principles.md](principles.md) | Non-goals |
| §1.4 | [principles.md](principles.md) | Key design decisions |
| §2 | [principles.md](principles.md) | Concepts (the Concept Budget) |
| §2.1 | [principles.md](principles.md) | Core and layers |
| §3 | [design/roles-and-topology.md](design/roles-and-topology.md) | Roles and Topology |
| §4 | [design/layouts.md](design/layouts.md) | Layouts |
| §4.1 | [design/layouts.md](design/layouts.md) | Runtime repository (installed as a pinned tool) |
| §4.2 | [design/layouts.md](design/layouts.md) | Recipe package (shareable, model-neutral) |
| §4.3 | [design/layouts.md](design/layouts.md) | Project (what lives in the adopting repo) |
| §4.4 | [design/layouts.md](design/layouts.md) | Machine-local (never in any repo) |
| §5 | [design/recipes.md](design/recipes.md) | Recipes |
| §5.1 | [design/recipes.md](design/recipes.md) | Example `recipe.yaml` |
| §5.2 | [design/recipes.md](design/recipes.md) | Input references (closed grammar) |
| §5.3 | [design/recipes.md](design/recipes.md) | Load-time validation and neutrality lint |
| §5.4 | [design/recipes.md](design/recipes.md) | Groups (sub-processes) |
| §5.5 | [design/recipes.md](design/recipes.md) | Complexity levels and triage |
| §5.6 | [design/recipes.md](design/recipes.md) | Capability vocabulary (`baton-capabilities/1`) |
| §5.7 | [design/recipes.md](design/recipes.md) | Shipped example recipes |
| §5.8 | [design/recipes.md](design/recipes.md) | Identifiers |
| §5.9 | [design/recipes.md](design/recipes.md) | Programs in a recipe |
| §6 | [design/workers.md](design/workers.md) | Worker Profiles and Execution |
| §6.1 | [design/workers.md](design/workers.md) | Profiles (`~/.baton/workers.yaml`, overridable by `.baton/workers.local.yaml`) |
| §6.2 | [design/workers.md](design/workers.md) | Environment and PATH |
| §6.3 | [design/workers.md](design/workers.md) | Adapters |
| §6.4 | [design/workers.md](design/workers.md) | Worker setup |
| §7 | [design/packets.md](design/packets.md) | The Packet Protocol |
| §7.1 | [design/packets.md](design/packets.md) | Packet (runtime → worker) |
| §7.2 | [design/packets.md](design/packets.md) | Result (worker → runtime) |
| §8 | [design/runtime.md](design/runtime.md) | Runtime |
| §8.1 | [design/runtime.md](design/runtime.md) | The state machine |
| §8.2 | [design/runtime.md](design/runtime.md) | Events (the single list) |
| §8.3 | [design/runtime.md](design/runtime.md) | Store |
| §8.4 | [design/runtime.md](design/runtime.md) | Routing and independence |
| §8.5 | [design/runtime.md](design/runtime.md) | Groups at runtime |
| §8.6 | [design/runtime.md](design/runtime.md) | Packet builder (the critical module) |
| §8.7 | [design/runtime.md](design/runtime.md) | Dispatch, supervision, completion and timeouts |
| §8.8 | [design/runtime.md](design/runtime.md) | Failure classification |
| §8.9 | [design/runtime.md](design/runtime.md) | Work items, concurrency and corrections |
| §8.10 | [design/runtime.md](design/runtime.md) | Intake |
| §9 | [design/gates-and-reviews.md](design/gates-and-reviews.md) | Gates and Reviews |
| §9.1 | [design/gates-and-reviews.md](design/gates-and-reviews.md) | Gate types |
| §9.2 | [design/gates-and-reviews.md](design/gates-and-reviews.md) | Findings and dispositions |
| §9.3 | [design/gates-and-reviews.md](design/gates-and-reviews.md) | Waivers |
| §9.4 | [design/gates-and-reviews.md](design/gates-and-reviews.md) | Protected files |
| §10 | [design/persistence.md](design/persistence.md) | Persistence, Handoff and Deliverables |
| §10.1 | [design/persistence.md](design/persistence.md) | Checkpoint commits |
| §10.2 | [design/persistence.md](design/persistence.md) | Leases |
| §10.3 | [design/persistence.md](design/persistence.md) | Resume |
| §10.4 | [design/persistence.md](design/persistence.md) | Publishing |
| §10.5 | [design/persistence.md](design/persistence.md) | Two copies and drift |
| §10.6 | [design/persistence.md](design/persistence.md) | Records and explain |
| §11 | [design/adoption-and-framing.md](design/adoption-and-framing.md) | Adoption and Triage of Existing Projects; Framing New Work |
| §11.1 | [design/adoption-and-framing.md](design/adoption-and-framing.md) | Flow |
| §11.2 | [design/adoption-and-framing.md](design/adoption-and-framing.md) | Research |
| §11.3 | [design/adoption-and-framing.md](design/adoption-and-framing.md) | Crosswalks |
| §11.4 | [design/adoption-and-framing.md](design/adoption-and-framing.md) | Seeding |
| §11.5 | [design/adoption-and-framing.md](design/adoption-and-framing.md) | The baseline |
| §11.6 | [design/adoption-and-framing.md](design/adoption-and-framing.md) | Framing new work |
| §12 | [design/experts.md](design/experts.md) | Experts: Project, Platform and Process |
| §12.1 | [design/experts.md](design/experts.md) | Consulting an expert |
| §12.2 | [design/experts.md](design/experts.md) | Isolation and promotion |
| §12.3 | [design/experts.md](design/experts.md) | The platform area |
| §12.4 | [design/experts.md](design/experts.md) | The process SME and process feedback |
| §13 | [design/director-interface.md](design/director-interface.md) | The Director Interface |
| §13.1 | [design/director-interface.md](design/director-interface.md) | The API (engine; one table) |
| §13.2 | [design/director-interface.md](design/director-interface.md) | CLI and MCP |
| §13.3 | [design/director-interface.md](design/director-interface.md) | Skills |
| §13.4 | [design/director-interface.md](design/director-interface.md) | `doctor` |
| §13.5 | [design/director-interface.md](design/director-interface.md) | `check` |
| §13.6 | [design/director-interface.md](design/director-interface.md) | Owner communication contract |
| §13.7 | [design/director-interface.md](design/director-interface.md) | Action permissions |
| §13.8 | [design/director-interface.md](design/director-interface.md) | The conversation layer |
| §13.9 | [design/director-interface.md](design/director-interface.md) | The local setup page (`baton ui`) |
| §13.10 | [design/director-interface.md](design/director-interface.md) | The manual and `baton help` |
| §14 | [design/versioning.md](design/versioning.md) | Versioning and Trying New Versions |
| §14.1 | [design/versioning.md](design/versioning.md) | What is versioned |
| §14.2 | [design/versioning.md](design/versioning.md) | Compatibility and migration |
| §14.3 | [design/versioning.md](design/versioning.md) | Trying a new version on a real project |
| §14.4 | [design/versioning.md](design/versioning.md) | Recipe upgrades and obligations |
| §15 | [design/platform-and-security.md](design/platform-and-security.md) | Cross-Platform and Security |
| §15.1 | [design/platform-and-security.md](design/platform-and-security.md) | Cross-platform |
| §15.2 | [design/platform-and-security.md](design/platform-and-security.md) | Security |
| §15.3 | [design/platform-and-security.md](design/platform-and-security.md) | Future: guided process authoring (design implications now) |
| §16 | [history/build-phases.md](history/build-phases.md) | Build Order |
| §17 | [design/testing.md](design/testing.md) | Testing Strategy |
| §17.1 | [design/testing.md](design/testing.md) | Test tiers (quick gate, full suite, background full run) |
| §18 | [README.md](README.md) | Open Decisions (ask the owner before choosing) |
| §19 | [design/testing.md](design/testing.md) | Definition of Done |

## 18. Open Decisions

§18 of the build guide listed the decisions the owner had to make; each is now a decision record, numbered to match (§18 #N is record N). Suggested answers were given in brackets, and a `proposed` record's suggestion is assumed until the owner decides. New decisions take the next free number.

| § | Record | Status |
|---|---|---|
| §18 #1 | [0001 Inputs too large for an API worker are a hard error](decisions/0001-large-api-inputs.md) | accepted |
| §18 #2 | [0002 No eligible worker escalates the step, never fails the run](decisions/0002-no-eligible-worker.md) | accepted |
| §18 #3 | [0003 Independent top-level steps of one run may run in parallel](decisions/0003-parallel-top-level-steps.md) | accepted |
| §18 #4 | [0004 The runtime maintainer owns the capability vocabulary and classification rules](decisions/0004-vocabulary-maintenance.md) | accepted |
| §18 #5 | [0005 Leases last one hour, renewed on activity; takeover approval is skill-enforced](decisions/0005-lease-defaults.md) | accepted |
| §18 #6 | [0006 Checkpoint commits are on by default, to the current branch](decisions/0006-checkpoint-commits.md) | accepted |
| §18 #7 | [0007 Git LFS is optional, with a 5 MB threshold](decisions/0007-git-lfs.md) | accepted |
| §18 #8 | [0008 Triage auto-accepts at the lowest level and asks the owner above it](decisions/0008-triage-approval.md) | accepted |
| §18 #9 | [0009 Effort bands are 45 min / 2 h / 4 h, extended once](decisions/0009-effort-bands.md) | accepted |
| §18 #10 | [0010 Concurrent write steps share one workspace lock; worktree isolation deferred](decisions/0010-workspace-lock-only.md) | accepted |
| §18 #11 | [0011 Baton invokes no platform SME itself; on_platform_failure does](decisions/0011-platform-sme-invocation.md) | accepted |
| §18 #12 | [0012 Worker dispositions are provisional until an independent review confirms them](decisions/0012-worker-dispositions.md) | accepted |
| §18 #13 | [0013 Expert transcripts are kept in full, redacted](decisions/0013-sme-transcripts.md) | accepted |
| §18 #14 | [0014 Adoption research is limited to 10k files / 200 MB](decisions/0014-research-scope.md) | accepted |
| §18 #15 | [0015 The launcher installs with uv; runtimes read the current and previous format](decisions/0015-launcher-and-format-window.md) | accepted |
| §18 #16 | [0016 Optional OpenTelemetry export of events](decisions/0016-opentelemetry-export.md) | proposed |
| §18 #17 | [0017 Relay is the formal expert mode; handoff is a runtime-made prompt](decisions/0017-sme-handoff.md) | accepted |
| §18 #18 | [0018 Erroneous worker dispositions: mediation deferred](decisions/0018-erroneous-worker-dispositions.md) | deferred |
| §18 #19 | [0019 Phase 17 additions need no format version bump](decisions/0019-phase-17-format-versions.md) | accepted |
| §18 #20 | [0020 One communication style per project](decisions/0020-communication-style-scope.md) | accepted |
| §18 #21 | [0021 Decision labels: runtime defaults plus recipe gate labels](decisions/0021-decision-labels.md) | accepted |
| §18 #22 | [0022 fit-check stays standalone; framing proposes it](decisions/0022-framing-and-fit-check.md) | accepted |
| §18 #23 | [0023 A single framed part still needs the owner's selection](decisions/0023-framing-single-part.md) | accepted |
| §18 #24 | [0024 Partial answers are allowed with --partial](decisions/0024-partial-answers.md) | accepted |

Decisions recorded inline in the guide (0025–0052; each design doc links its record where the note was), then later ones:

| Record | Status |
|---|---|
| [0025 Deterministic machinery, human conversation](decisions/0025-deterministic-machinery-human-conversation.md) | accepted |
| [0026 A judge's failed blocking gate ends the iteration and keeps its result](decisions/0026-judges.md) | accepted |
| [0027 Rejecting a triage level retries triage](decisions/0027-triage-rejection-retries.md) | accepted |
| [0028 Re-triage reruns triage behind a human gate](decisions/0028-retriage.md) | accepted |
| [0029 fit-check's describe infers first and asks only what it cannot infer](decisions/0029-fit-check-infers-first.md) | accepted |
| [0030 software-feature's slice acceptance is a judge](decisions/0030-slice-acceptance-judge.md) | accepted |
| [0031 questions_for_human is structured](decisions/0031-structured-questions.md) | accepted |
| [0032 A stale step is never readied automatically](decisions/0032-stale-steps-not-auto-readied.md) | accepted |
| [0033 A busy workspace queues write dispatches](decisions/0033-workspace-queue.md) | accepted |
| [0034 revise inside groups is deferred](decisions/0034-revise-in-groups-deferred.md) | accepted |
| [0035 A disposition takes effect at the next evaluation](decisions/0035-dispositions-next-evaluation.md) | accepted |
| [0036 Waiver naming, recording and scope](decisions/0036-waivers.md) | accepted |
| [0037 A protected-path change in warn mode waits on the owner](decisions/0037-protected-warn-waits-on-owner.md) | accepted |
| [0038 Publishing: when, where and conflicts](decisions/0038-publishing.md) | accepted |
| [0039 Drift of published deliverables](decisions/0039-drift.md) | accepted |
| [0040 Adoption is an adoption run plus one baseline decision](decisions/0040-adoption-mechanics.md) | accepted |
| [0041 Crosswalk format baton-crosswalk/1](decisions/0041-crosswalk-format.md) | accepted |
| [0042 Framing vendors a catalog recipe on selection](decisions/0042-vendoring-on-selection.md) | accepted |
| [0043 init vendors the starter recipes](decisions/0043-starter-recipes-at-init.md) | accepted |
| [0044 Framing existing projects is deferred](decisions/0044-framing-mature-projects-deferred.md) | accepted |
| [0045 An SME is never a person; people are reached through a proxy](decisions/0045-sme-never-a-person.md) | accepted |
| [0046 Resolving a platform incident readies its step once](decisions/0046-platform-incident-one-retry.md) | accepted |
| [0047 A skipped blocking gate is surfaced to the owner immediately](decisions/0047-skipped-gate-surfacing.md) | accepted |
| [0048 MCP over stdio, and over loopback HTTP with a token](decisions/0048-mcp-transports.md) | accepted |
| [0049 Two owner communication styles ship: conversational and operator](decisions/0049-communication-styles.md) | accepted |
| [0050 Explicit push with categories; permission checks for Director actions](decisions/0050-action-permissions.md) | accepted |
| [0051 The launcher is the package's own entry point](decisions/0051-launcher-mechanics.md) | accepted |
| [0052 Format families, migrate, upgrade and step-id signatures](decisions/0052-format-window-migrate-upgrade.md) | accepted |
| [0053 Codex directs Baton through MCP, not shell commands](decisions/0053-codex-director-via-mcp.md) | accepted |
| [0054 What counts as a sandboxed Director](decisions/0054-sandbox-detection.md) | accepted |
| [0055 The Codex README section ships before the live check, marked unverified](decisions/0055-codex-readme-before-live-check.md) | accepted |
| [0056 Codex setup includes a config line so Baton's tools need no per-call approval](decisions/0056-codex-tool-approval.md) | accepted |
| [0057 BATON_OWNER_EXIT=0 makes owner-needed exit 0; the default stays 4](decisions/0057-owner-needed-exit-code-opt-out.md) | accepted |
| [0058 A Director with no wake path is warned, never refused](decisions/0058-detached-director-warned-not-refused.md) | accepted |
| [0059 The Director tells the owner before a dispatch it might not be woken for](decisions/0059-warn-owner-before-unwoken-dispatch.md) | accepted |
| [0060 No wake notice or warning when the work is a person's](decisions/0060-wake-notice-skips-manual-workers.md) | accepted |
| [0061 No wake path is a doctor warning; detect shows it only as a problem](decisions/0061-wake-warning-in-doctor-not-detect.md) | accepted |
| [0062 Framing's select keeps its mechanism; only its presentation is fixed](decisions/0062-framing-mechanism-kept-presentation-fixed.md) | accepted |
| [0063 Baton manages no backlog as a feature, but may write a backlog and notes as deliverables](decisions/0063-backlog-and-notes-are-deliverables.md) | accepted |
| [0064 Framing publishes its breakdown; unchosen parts can be started later](decisions/0064-framing-publishes-its-breakdown.md) | accepted |
| [0065 Owner notes: recorded verbatim, only when asked, in an opt-in notes file; never fed into a step](decisions/0065-owner-notes.md) | superseded |
| [0066 A part is started later with start --from-plan, from the framing run's record](decisions/0066-start-from-plan.md) | accepted |
| [0067 note(text): no tag, an append-only file, no confirm-back](decisions/0067-note-call.md) | superseded |
| [0068 The runtime renders framing's breakdown from the record; no new framing version](decisions/0068-breakdown-rendered-by-runtime.md) | accepted |
| [0069 Framing's breakdown is a process plan: it lists process starts, never orders or schedules them](decisions/0069-process-plan-lists-not-schedules.md) | accepted |
| [0070 The owner's answer to the notes-file offer is a project decision](decisions/0070-notes-offer-recorded-as-project-decision.md) | superseded |
| [0071 next is an optional option field; framing's options carry it first](decisions/0071-next-on-framing-options.md) | accepted |
| [0072 A process-plan conflict at --from-plan waits on the run it started](decisions/0072-plan-republish-conflict-on-started-run.md) | accepted |
| [0073 A process plan's goal slug is shortened by rule, never summarized](decisions/0073-goal-slug-shortened-not-summarized.md) | accepted |
| [0074 Worker research, machine resource management and project setup are separate](decisions/0074-worker-research-and-resources-separate.md) | accepted |
| [0075 Profiles separate a model's identity from the route used to reach it](decisions/0075-model-identity-separate-from-route.md) | accepted |
| [0076 An unknown model identity is never proof of independence](decisions/0076-unknown-identity-not-independent.md) | accepted |
| [0077 The resource manager is baton workers status, setup and declare](decisions/0077-workers-command.md) | accepted |
| [0078 Machine resources are declared in ~/.baton/resources.yaml, each with an explicit kind](decisions/0078-machine-resources-file.md) | accepted |
| [0079 Generated profiles live one per file in ~/.baton/workers/, owned by content hash](decisions/0079-generated-profiles-directory.md) | accepted |
| [0080 Known-workers data: models, providers and routes, with research and verification kept apart](decisions/0080-known-workers-format.md) | accepted |
| [0081 Live verification runs only on request; unverified generated profiles are eligible, flagged](decisions/0081-live-verification-on-request.md) | accepted |
| [0082 Machine-dependent capabilities need an owner declaration or a passing probe](decisions/0082-machine-dependent-capabilities.md) | accepted |
| [0083 The maintainer researcher is one Baton dispatch through a profile the maintainer names](decisions/0083-researcher-dispatches-through-a-profile.md) | accepted |
| [0084 Capabilities carry a state, likely, verified or absent, kept machine-wide outside profiles](decisions/0084-capability-states.md) | accepted |
| [0085 Tooling capabilities belong to the harness: researched tool maps, least privilege, verified by use](decisions/0085-harness-tool-maps.md) | accepted |
| [0086 capability_absent re-routes without spending an attempt; absent everywhere escalates at once](decisions/0086-capability-absent-reroutes.md) | accepted |
| [0087 structured_output is absent after three schema-gate failures in a row on one profile](decisions/0087-structured-output-by-schema-gate.md) | accepted |
| [0088 A researched capability needs a basis, not proof, and ships as likely](decisions/0088-capability-basis.md) | accepted |
| [0089 Research is refused when a harness's creator has a model with no pinned harness route and no stated gap](decisions/0089-harness-coverage-check.md) | accepted |
| [0090 Harness CLI flags are researched data, reviewed in the diff; drift goes to the platform SME](decisions/0090-harness-flags-are-researched-data.md) | accepted |
| [0091 The researcher gets tool maps, starting URLs and LiteLLM entries; model availability is verified by use](decisions/0091-researcher-inputs-and-model-listing.md) | accepted |
| [0092 Slice commits are gated by a quick gate; finish commits by a green full run of their exact SHA](decisions/0092-two-tier-test-gate.md) | accepted |
| [0093 An undocumented test-only time-scale environment variable is allowed](decisions/0093-test-time-scale.md) | accepted |
| [0094 Diagnostics are a separate, machine-local, bounded channel](decisions/0094-diagnostics-channel.md) | accepted |
| [0095 Generated recipe drafts live in recipes/drafts/<run slug>/](decisions/0095-drafts-location.md) | accepted |
| [0096 The Director vendors a finished recipe only after the owner accepts, and the builder never vendors](decisions/0096-vendor-after-accept.md) | accepted |
| [0097 The builder never edits a vendored recipe in place](decisions/0097-builder-never-edits-vendored.md) | accepted |
| [0098 The builder ships without scenario testing; it is added as a gate when baton simulate exists](decisions/0098-no-scenario-testing-yet.md) | accepted |
| [0099 The owner owns a recipe's generality; the builder defaults to the narrowest rung and always shows the next](decisions/0099-owner-owns-generality.md) | accepted |
| [0100 When several recipes fit, the owner's own come first, then the most specific, then the more general](decisions/0100-recipe-matching-rule.md) | accepted |
| [0101 When a new idea nearly fits an owner's recipe, the builder offers a widened new version first](decisions/0101-widen-on-evidence.md) | accepted |
| [0102 A process plan is a published file at recipes/plans/<plan id>.md](decisions/0102-process-plan-location.md) | accepted |
| [0103 A generated recipe records parent: {id, version}, or parent: null when built from scratch](decisions/0103-recipe-provenance.md) | accepted |
| [0104 static/patterns.md is a design input and an audit rubric, enforced](decisions/0104-patterns-file.md) | accepted |
| [0105 scope and parent are optional fields in baton-recipe/1; no format bump](decisions/0105-recipe-scope-and-parent-additive.md) | accepted |
| [0106 Steps can take the vendored and catalog recipe summaries as an input source](decisions/0106-catalog-summaries-input.md) | accepted |
| [0107 A script gate's command can use run.slug](decisions/0107-gate-run-slug.md) | accepted |
| [0108 Ledger and instance-leak checks are a built-in command, baton recipe check](decisions/0108-recipe-check-command.md) | accepted |
| [0109 Listings come first from OpenRouter, then other providers through the same mechanism](decisions/0109-listing-sources.md) | accepted |
| [0110 A listed model with no researched entry is tier basic with no judgment capabilities](decisions/0110-unjudged-model-default-tier.md) | accepted |
| [0111 Research can run on the owner's machine for chosen models, into a machine-local overlay](decisions/0111-owner-run-assessment.md) | accepted |
| [0112 A listing id takes its identity from a matching researched route, else its canonical slug](decisions/0112-listing-model-identity.md) | accepted |
| [0113 Profiles are generated only for text models meeting the adapter contract; the owner can exclude](decisions/0113-listing-filter-and-exclude.md) | accepted |
| [0114 Quota exhaustion is a classified platform condition that re-routes without spending an attempt](decisions/0114-quota-exhausted-reroutes.md) | accepted |
| [0115 Price is a profile field and a routing preference, not an owner concept](decisions/0115-price-is-not-a-concept.md) | accepted |
| [0116 The launcher's default extras include api](decisions/0116-launcher-default-extras-include-api.md) | accepted |
| [0117 The provider directory is the providers section, extended and researched separately from models](decisions/0117-provider-directory.md) | accepted |
| [0118 openai_compatible is a provider kind needing only a base URL and an optional key](decisions/0118-openai-compatible-kind.md) | accepted |
| [0119 Providers that are not OpenAI-compatible stay directory entries with their LiteLLM prefix](decisions/0119-non-openai-providers-stay-directory-entries.md) | accepted |
| [0120 Owner-run assessment fetches its recipe pinned to the runtime's version and reuses the runtime's validator](decisions/0120-assessment-recipe-fetched-pinned.md) | accepted |
| [0121 An optional UI is allowed as a client over the CLI and MCP; Baton never requires one](decisions/0121-optional-ui-is-a-client.md) | accepted |
| [0122 The first UI is the stable only: a stdlib JSON API with a dependency-free front end](decisions/0122-ui-scope-and-packaging.md) | accepted |
| [0123 The UI stores an API key in the OS keyring, else in an owner-only file, and keyring joins the launcher's default extras](decisions/0123-keys-keyring-then-file.md) | accepted |
| [0124 Routing preferences have a machine level that project preferences override](decisions/0124-machine-level-preferences.md) | accepted |
| [0125 The setup page adds no concept; it is an interface like the CLI](decisions/0125-ui-adds-no-concept.md) | accepted |
| [0126 One manual, written once, read three ways, lives in a top-level `manual/`](decisions/0126-manual-one-corpus.md) | accepted |
| [0127 The manual has user, admin and recipe parts; recipe-author documentation is a later change](decisions/0127-manual-audiences-and-recipes.md) | accepted |
| [0128 The manual is a restricted Markdown subset, rendered by a small shipped renderer, to a clean, professional, modern standard](decisions/0128-manual-markdown-subset-and-visual-bar.md) | accepted |
| [0129 `baton ui` serves the whole manual, not only the context panel](decisions/0129-ui-serves-the-whole-manual.md) | accepted |
| [0130 A static site is built from the same files; hosting is the owner's separate step](decisions/0130-manual-site-build.md) | accepted |
| [0131 The Director can read the manual through a read-only `help` action](decisions/0131-director-reads-the-manual.md) | accepted |
| [0132 Every change doc names its manual edits, or says why there are none](decisions/0132-change-docs-name-their-manual-edits.md) | accepted |
| [0133 Generated manual reference is committed and checked for drift](decisions/0133-generated-reference-is-committed.md) | accepted |
| [0134 fit-check takes optional project context as text; it never reads the project](decisions/0134-fit-check-takes-optional-project-context.md) | accepted |
| [0135 The Director writes fit-check's project context from detect and a shallow look](decisions/0135-director-writes-the-project-context.md) | accepted |
| [0136 adopt with no recipe returns a recipe-needed status that points at fit-check](decisions/0136-adopt-without-recipe-returns-recipe-needed.md) | accepted |
| [0137 The manual's adopt example no longer uses fit-check as the recipe](decisions/0137-fix-the-adopt-manual-example.md) | accepted |
| [0138 The eng-process recipe uses Baton machinery without duplicate process state](decisions/0138-eng-process-uses-baton-machinery.md) | accepted |
| [0139 The eng-process recipe blocks on plan review and keeps code review advisory](decisions/0139-eng-process-review-policy.md) | accepted |
| [0140 Fit-check assesses the requested work and can recommend against Baton for any unsuitable goal](decisions/0140-fit-check-assesses-requested-work.md) | accepted |
| [0141 Implementation options are discovered before recipe design when they change its structure, otherwise within the generated recipe](decisions/0141-implementation-discovery-timing.md) | accepted |
| [0142 Runs bind accepted or attested project documents as inputs, by role](decisions/0142-project-documents-bound-by-role.md) | accepted |
| [0143 A small project policy in project.yaml is enforced on every run](decisions/0143-project-policy.md) | accepted |
| [0144 Complexity is rated on a few recipe-owned axes instead of one scale](decisions/0144-tailoring-axes.md) | accepted |
| [0145 Recipe builder offers a quick guided run as an alternative to a full recipe](decisions/0145-quick-runs-through-recipe-builder.md) | accepted |
| [0146 Project documents: bind the living file, roles may take several, identity is the path](decisions/0146-project-document-details.md) | accepted |
| [0147 Tailoring axes: additive format, guarded lowest ratings, rating signals wait on the owner](decisions/0147-tailoring-axes-details.md) | accepted |
| [0148 Project documents: framing does not show roles yet, and a role is required unless it says otherwise](decisions/0148-project-documents-framing-deferred.md) | accepted |
| [0149 Baton has one software recipe, eng-process, tailored deeply enough for every scale](decisions/0149-one-software-recipe.md) | accepted |
| [0150 Project guidance is an opt-in review process run in short, repeatable runs](decisions/0150-project-review-opt-in.md) | accepted |
| [0151 Project policy: permissions are the release authority, hand edits wait for confirmation, re-triage takes current policy](decisions/0151-project-policy-details.md) | accepted |
| [0152 Project review: framing's selection generalized, a catalog recipe, metadata-only summary, bindings in proposals](decisions/0152-project-review-details.md) | accepted |
| [0153 Project policy: the file is in force until the first record, and floors raise baseline ratings](decisions/0153-policy-upgrade-and-baseline-floors.md) | accepted |
| [0154 A step may be run by a tool: pinned, with declared dependencies, in three forms, built in three changes](decisions/0154-tool-steps.md) | accepted |
| [0155 Recipe builder builds software within a budget: one recipe, an owner-set ceiling, software preferred to an AI worker, 0149 narrowed](decisions/0155-recipe-builder-builds-software.md) | accepted |
| [0156 Tool steps: uv environments from a hash-locked file, Python first, declared network reach, one attempt, readiness checked at start and dispatch](decisions/0156-tool-steps-details.md) | accepted |
| [0157 Project review: it reads the policy and governing recipes, proposes recipes or fit checks only, and starts as an ordinary run](decisions/0157-project-review-starts-as-a-run.md) | accepted |
| [0158 Tool steps: uv never downloads a Python, and a tool runs in a fresh scratch folder](decisions/0158-tool-steps-no-python-download-scratch-cwd.md) | accepted |
| [0159 Tool runs: environments named by lock and Python, an inputs file of values and file references, built at dispatch, undeclared output files fail](decisions/0159-tool-runs-env-inputs-build-outputs.md) | accepted |
| [0160 Tool steps: the first shipped recipe with a tool is spreadsheet-reconcile](decisions/0160-tool-steps-ship-spreadsheet-reconcile.md) | accepted |
| [0161 An owner may have an AI delegate act for them: warned and waived where risky, never the Director, recorded as the delegate](decisions/0161-ai-delegates.md) | accepted |
| [0162 Builder step design: six traits, two rating axes, standard-library simple tools, examples in the tool's folder with file inputs beside them](decisions/0162-builder-step-design-details.md) | accepted |
| [0163 Quick runs: the quick rating and the builder's one question, one Markdown result, default paths, a starter set of guides, guides copied by attestation, no workspace](decisions/0163-quick-runs-details.md) | accepted |
| [0164 Engineered tools: three examples per tool, from the owner or drafted and approved, placed by their own step, a bounded loop, mechanical budget rules, every run repeated](decisions/0164-builder-engineered-tools-details.md) | accepted |
| [0165 Waiting steps: a waiting state, a check that reports met, three failed checks escalate, submit may deliver, advisory intervals, a 30-day ceiling, install on request, Task Scheduler on WSL, tool steps only, skip where the recipe allows](decisions/0165-waiting-steps-details.md) | accepted |
| [0166 A recipe's tool is renamed a program, outright; "tool" keeps its industry meaning of something a model or harness calls](decisions/0166-tools-renamed-programs.md) | accepted |
| [0167 Programs rename: the format stays baton-recipe/1, shipped recipes edited in place, modules renamed, old environments left alone, completeness checked by one recorded search](decisions/0167-program-steps-details.md) | accepted |
| [0168 Tool loop for API workers: part of litellm_api, web access needs search and fetch, any LiteLLM search provider or SearXNG, replies through finish, 40 calls by default, fetch limited to found or given URLs when a step also reads the project, no routing preference, no programs as tools, searches counted](decisions/0168-step-tool-harness-details.md) | accepted |
| [0169 Baton asks the owner through renderer-neutral interaction requests; how one is shown is the client's choice at the time, and recipes ship no script](decisions/0169-interaction-requests.md) | accepted |
| [0170 Interaction requests: confirmed in the renderer with an optional note, a small schema subset, a closed set of hints, context by reference, the delegate's format, no MCP elicitation yet, no expiry, hints in their own file, every pending decision but no call-time confirmation, an id that changes with what is asked, files by path](decisions/0170-interaction-requests-details.md) | accepted |
| [0171 Request pages: one server for the machine serving several projects at a lasting address from the project's name, a list that refreshes itself, no local-page extensions yet, no desktop window, files uploaded through the page, the owner's own answer needs no lease](decisions/0171-interaction-ui-details.md) | accepted |
| [0172 Baton's one software recipe is named software, designed fresh by recipe-builder with eng-process as evidence; commercial work is its highest ratings, with business concerns in other processes](decisions/0172-software-recipe.md) | accepted |
| [0173 Approved file sets: content hashes of the matching files, binding every later step of the run, released when the step is revised; recipe-builder's context role in the next version; a retired recipe stays listed, marked](decisions/0173-builder-context-and-locks-details.md) | accepted |
| [0174 First-use feedback: who does person steps is asked at start and kept in project policy; the owner keeps every decision; a built-in owner profile](decisions/0174-first-use-feedback-people.md) | accepted |
| [0175 Models are assessed by capability checks run once, tiers from published evaluations, and evidence from use: shadow attempts on strong steps, gated trial routing on the rest, replay later](decisions/0175-model-assessment.md) | accepted |
| [0176 Model assessment: independent evaluations preferred, short code-graded checks, checks add only what they fully prove, gates grade candidates, 5 passes to prove and 2 failures to demote, off until the owner turns it on, machine-wide evidence, no new concept](decisions/0176-model-assessment-details.md) | accepted |
| [0177 Capability checks: no vision check until a step needs image input; each call's tokens, cost and response time are recorded](decisions/0177-capability-check-details.md) | accepted |
| [0178 Tiers from evaluations: the Artificial Analysis index decides (strong 50+, standard 25+, per index version), LMArena supports; standard or better grants technical_reasoning; a failed check task is run once more](decisions/0178-evaluation-tiers.md) | accepted |
| [0179 Trial and shadow routing: candidate selection, effects, reviews, budgets and evidence identity](decisions/0179-trial-and-shadow-routing-details.md) | accepted |
| [0180 Explicit worker failures escalate for review instead of automatically retrying](decisions/0180-worker-failures-escalate.md) | accepted |
| [0181 First-use feedback: cost-aware routing by default with subscriptions first; answers carried across rounds; the blocked output reaches its retry; recipe-builder's tiers per step](decisions/0181-first-use-feedback-routing-and-answers.md) | accepted |
| [0182 Model assessment: shadows graded by their own gates, shared failures forgiven; put back is one tier lower until promoted; $0 budget means free models only; shipped recipes declare effects where clear](decisions/0182-assessment-grading-put-back-budget.md) | accepted |
| [0183 A worker's fixed evidence is checked in the working tree; a claim that fails its check is dropped, not the result](decisions/0183-disposition-evidence-in-the-tree.md) | accepted |
| [0184 Questions without blocking: a result may ask the owner to confirm its guesses, answered at any time or with a retry, holding nothing up](decisions/0184-answers-outside-a-blocked-step.md) | accepted |
| [0185 Self-improvement: setting changes only through the digest, process statistics extended now, baselines from the owner's own runs](decisions/0185-self-improvement-direction.md) | accepted |
| [0186 Recipe builder's design may not rest on a guessed choice: a gate refuses any inferred decision, smaller guesses are asked without blocking](decisions/0186-builder-asks-not-guesses.md) | accepted |
| [0187 Process statistics: seen through the process SME, raw waits, late defects later, unmeasured subscription routes included, the included flag recorded at dispatch, one stop per held step](decisions/0187-process-stats-details.md) | accepted |
| [0188 Self-improvement: four slices now, the rest held; local patches, the circuit breaker, upstream-only skill fixes, promotion, digest, sharing and late defects settled](decisions/0188-self-improvement-open-questions.md) | accepted |
| [0189 Self-improvement: contract checks before runs leave the change; it handles problems that got past every check](decisions/0189-contract-checks-out-of-self-improvement.md) | accepted |
| [0190 Recipe contract checks: the prompt-against-schema check is a row of the package review as scoped; the no-instance warning is the loader's; vendor runs no model](decisions/0190-recipe-contract-checks-placement.md) | accepted |
| [0191 A note given before the notes-file offer is answered is held in the local cache; a leading "note:" is not recorded; a note that reads as work is recorded, then the owner is asked once](decisions/0191-held-notes-and-note-label.md) | accepted |
| [0192 In a review loop, a step that runs again receives its own previous round's accepted result, automatically, and amends it](decisions/0192-loop-rounds-carry-the-previous-work.md) | accepted |
| [0193 Loop rounds: every step that runs again, except reviewers, gets its previous round; other steps may ask for it by reference; recipe-builder's audit gets the designer's evidence and checks quoted `stated` entries](decisions/0193-loop-rounds-details.md) | accepted |
| [0194 The owner's answers to a step that asked nothing: a step not yet started or a loop instance takes them; each carries its question; guesses are not turned into questions, and findings raise no decision](decisions/0194-answers-to-a-step-that-asked-nothing.md) | accepted |
| [0195 A process is terminal, a feeder or continuing; Baton enforces the shape of what a run hands to the next, and the recipe enforces its truth where that matters](decisions/0195-continuity-and-handoff.md) | accepted |
| [0196 Handoff contract details: a continuing recipe reads its own standing records without asking, reconcile is the default, a coding step's commit can update a record, a skipped producer counts as unchanged, and feeder roles are only proposed](decisions/0196-handoff-contract-details.md) | accepted |
| [0197 Baton, recipe-builder and every recipe run are as comfortable and intuitive as possible for non-expert owners: a principle](decisions/0197-comfortable-for-non-experts.md) | accepted |
| [0198 Layered questions: briefs, the detail setting, drafts and rollout](decisions/0198-layered-questions.md) | accepted |
| [0199 A change doc whose slices are built and green, but which the owner has not yet tried, has status user-testing](decisions/0199-user-testing-status.md) | accepted |
| [0200 Example guidance: a spec-by-example kit copied into recipes, a guided step that asks the owner's rulings, and a spec expert subject](decisions/0200-example-guidance.md) | accepted |
| [0201 A step or group may run only if an owner-answered output holds: one reference, no expressions](decisions/0201-only-if.md) | accepted |
| [0202 "Role" is a generic abstraction, qualified by what fills it: a document role is one kind, not the only one](decisions/0202-role-is-generic.md) | accepted |
| [0203 Builder continuity details: continuity is an open question beside the ratings, truth checks are gates on the producing step, feeder roles are named in the process plan, and recipe-builder declares no continuity of its own](decisions/0203-builder-continuity-details.md) | accepted |
| [0204 A workstream is the lasting identity of one body of work in a project; the Director speaks of it in the subject's own terms, a bundle's responsible workstream is its steward, and producer and consumer replace feeder](decisions/0204-workstreams.md) | accepted |
| [0205 A recipe offers the records it can keep, supply or read; each workstream selects which are active; continuity is derived, not declared; and work done only for a record is conditioned on it](decisions/0205-records-selected-per-workstream.md) | accepted |
| [0206 Coordination between workstreams stops at reporting: a newer upstream version is shown, never propagated, and Baton has no project-wide triggers, routing or cascades](decisions/0206-coordination-stops-at-reporting.md) | accepted |
| [0207 A bundle is a set of files accepted together as one record; it has one steward workstream at a time and changes hands only by an owner-confirmed handover; a project is not tied to one repository](decisions/0207-bundles.md) | accepted |
| [0208 Workstream details: configuration in project.yaml by owner decision, implicit workstreams named only when useful, existing records stay active, activation applies from the next run, standing bindings across workstreams, for: combines by AND, and the delivery order](decisions/0208-workstreams-details.md) | accepted |
| [0209 Builder workstream details: records are designed and approved in design, builder-continuity is superseded once this lands, and the software recipe's records become optional](decisions/0209-builder-workstreams-details.md) | accepted |
| [0210 Bundle details: one writer at a time with evidence the old worker stopped before reassignment, tree-hash snapshots, the role lease as the write grant, a handover command, and recovery refs](decisions/0210-bundles-details.md) | accepted |
| [0211 Which runs share an implicit workstream: each run has its own, except that unnamed runs of a recipe with intrinsic standing records share one per recipe](decisions/0211-implicit-workstream-scope.md) | accepted |
| [0212 Bundle mechanics: a bundle is a directory below the root, its steward a named workstream, edits outside a grant decided by the owner, stray writes set aside, handover leaves records alone, refs keep versions retrievable, and the effort band marks a grant stalled](decisions/0212-bundle-mechanics.md) | accepted |
| [0213 Upgrade obligations: the comparison is a report and changing an active obligation needs the owner's decision; adoption happens at vendoring and at a workstream's recipe change; authors declare formats and renames; old writers are named and cannot publish an older format; removed outputs stay available](decisions/0213-upgrade-obligations-details.md) | accepted |
| [0214 Upgrade obligation mechanics: unstated reads read format 1, a same-format schema change needs no decision, unnamed runs count when they owe something, workstream set asks before adopting, an older format is decided by abandon or waive, and the recipe builder designs renames and formats](decisions/0214-upgrade-obligations-mechanics.md) | accepted |
| [0215 Builder person needs: four reasons a stage needs a person, physical, operation, authority and identity; the delegation mark follows from the reason; what is operated is named; and the reason stays in the design for now](decisions/0215-builder-person-needs-details.md) | accepted |
| [0216 The recipe explorer uses a process map and opens recipes from the local Baton catalog or GitHub](decisions/0216-recipe-explorer-process-map.md) | accepted |
| [0217 Recipe explorer scope for local copies, GitHub access and customizable detail](decisions/0217-recipe-explorer-scope.md) | accepted |
| [0218 Time management stays outside Baton: a process may produce a task list or a schedule, but a person, an app or an agent manages it and reports back where the process agreed](decisions/0218-time-management-outside-baton.md) | accepted |
| [0219 Builder waiting stages: a wait is a program stage with a wait block and one of three signals, a report is a file whose place each job supplies, an outside source needs an engineered check, and the owner decides after the wait](decisions/0219-builder-waiting-stages-details.md) | accepted |
| [0220 A waiting step's check that sees the project's files change is run again at the next check, and goes to the owner only after three in a row](decisions/0220-wait-check-sees-files-change.md) | accepted |
| [0221 Recipe builder's profile recommends small programs when a process mostly waits, as it does for rule-like work](decisions/0221-profile-recommends-programs-for-waiting.md) | accepted |
| [0222 Recipe explorer details: wording from the recipe's own titles and rules, a damaged recipe is shown with its problems, GitHub copies last as long as the page, and no new command](decisions/0222-recipe-explorer-details.md) | accepted |
| [0223 Recipe explorer after the first trial: lines read along the arrow, output lines can be hidden, and lines, names and ratings explain themselves](decisions/0223-recipe-explorer-explains-itself.md) | accepted |
| [0224 Recipe builder writes what each rating means into every recipe that rates its work](decisions/0224-builder-explains-ratings.md) | accepted |
| [0225 A Director can register a webhook that Baton calls itself to wake it: signed, approved once by the owner entering its key, per Director, retried, and dropped from the wake path when it fails](decisions/0225-director-webhook-wake.md) | accepted |
| [0226 A Director may ask Baton to open a native system dialog for a secret only the owner can give; it is optional, falls back to the terminal, and counts as the owner's own act](decisions/0226-owner-input-dialogs.md) | accepted |
| [0227 Baton enforces declared correction routes and limits across steps](decisions/0227-bounded-corrections.md) | accepted |
| [0228 An extension allows exactly the number of additional rounds the owner approves](decisions/0228-exact-extensions.md) | accepted |
| [0229 A recipe can make a structured program verdict binding independently of execution and report validity](decisions/0229-program-verdicts.md) | accepted |
| [0230 Production, verification and acceptance for handoff can occur at different points in a run](decisions/0230-record-acceptance.md) | accepted |
| [0231 Which returns, resets, extensions and recovery attempts Baton may authorize](decisions/0231-correction-choices.md) | accepted |
| [0232 How to handle incomplete inspection and exceptions to a program verdict](decisions/0232-verdict-choices.md) | accepted |
| [0233 Which records can wait for acceptance and what happens to related or rejected work](decisions/0233-acceptance-choices.md) | accepted |
| [0234 How a program verdict identifies its subject and resolves adverse evidence](decisions/0234-program-verdict-resolution.md) | accepted |
| [0235 When a correction limit holds work, and how a fresh allowance or restart is scoped](decisions/0235-correction-limit-boundaries.md) | accepted |
| [0236 How a recipe allows one safe restart, and which interruptions qualify](decisions/0236-safe-restart-declaration.md) | accepted |
| [0237 At most one full-suite run at a time; only the last slice of a change must have one](decisions/0237-one-full-run-at-a-time.md) | accepted |
| [0238 How a recipe authorizes a checked draft and protects related records](decisions/0238-record-acceptance-details.md) | accepted |
| [0239 Further harness CLIs: Gemini CLI is only listed, an account's own model list narrows its routes, permissions match Claude Code, and xAI is x-ai](decisions/0239-harness-landscape-choices.md) | accepted |
| [0240 The recipe step chooses its model's reasoning effort, in a change of its own; until then Antigravity runs at high](decisions/0240-model-reasoning-effort.md) | accepted |
| [0241 Grok Build steps load the hooks and MCP servers set up for Claude Code and Cursor](decisions/0241-grok-loads-claude-setup.md) | accepted |
| [0242 A step's reasoning level is low, medium, high or max; a step that names none gets medium; an owner's retry may ask for more thinking](decisions/0242-reasoning-level-choices.md) | accepted |
| [0243 Grok Build read steps approve every call inside Grok's own sandbox; a model at capacity is left out for 15 minutes](decisions/0243-grok-read-steps-and-capacity.md) | accepted |
| [0244 Review rounds: the first finds everything, the second justifies anything new, later ones only confirm; every miss is a quality hit](decisions/0244-review-rounds.md) | accepted |
| [0245 Building recipes is a body of work of its own, one per project, set up when the builder is added](decisions/0245-builder-body-of-work.md) | accepted |
| [0246 A build's requirements ledger is published at recipes/ledgers/<run slug>.ledger.json](decisions/0246-builder-ledger-location.md) | accepted |
| [0247 A deferred record whose whole job is skipped is recorded as unchanged; the fault is fixed with the new recipe builder](decisions/0247-skipped-deferred-records.md) | accepted |
| [0248 The new recipe builder: its own script checks the reasoning level, its trial counts for the changes it really uses, and answers already on record are a separate proposal](decisions/0248-builder-successor-open-questions.md) | accepted |
| [0249 A project can keep one list of ideas and requirements from its first day, in place of the notes file; a body of work keeps a detailed backlog when its recipe was built to; both are CSV files, and outside list apps wait](decisions/0249-backlog-belongs-to-a-body-of-work.md) | accepted |
| [0250 Backlog details: a taken item is derived from the active jobs, only a job's worker may propose items without the owner's words, plain names for the lists, an about column, and the recipe-builder part waits for @24](decisions/0250-backlog-details.md) | accepted |
| [0251 The Director may help the owner draw out ideas and requirements: the one skill it has besides directing, and it never supplies the ideas](decisions/0251-director-draws-out-ideas.md) | accepted |
| [0252 A job's update to its backlog counts only once the job is accepted; an addition that cannot be written yet waits in the project log and the board shows it; the owner may change an item at any time, and a change to one a job has started or finished is raised, holding only the work that depends on it](decisions/0252-backlog-acceptance-and-late-changes.md) | accepted |
| [0253 How the Director helps the owner draw out ideas: one offer, one call that records the answer and returns the guide, a mark on what the Director worded, details that name their item by its words, and answers to framing's questions kept on the list](decisions/0253-idea-elicitation-details.md) | accepted |
| [0254 The owner is never asked to decide in the dark: determinations as data, a briefing Baton builds, choices with pros and cons, an overview at three depths, and answers that are used](decisions/0254-informed-decisions.md) | accepted |
