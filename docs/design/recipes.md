## 5. Recipes

### 5.1 Example `recipe.yaml`

**What a step may change** (change `2026-11-model-assessment`). A worker step may declare `effect: none|reversible|irreversible`: what its work may do beyond its result. `none` changes nothing (a read or none step that calls no outside service); `reversible` changes only what can be undone (files in the working tree, kept in git); `irreversible` anything else. Undeclared means unknown, and such a step is never tried on a cheaper candidate model (§8.4): a read-only workspace does not show that a worker cannot reach an outside service. `repeatable: true` says the step, with its gates, is safe to evaluate more than once, which a shadow attempt needs (§8.7); it needs `effect: none` and a workspace other than `write` (`step.repeatable_needs_no_effect`, `step.repeatable_writes`). Decisions: [0179](../decisions/0179-trial-and-shadow-routing-details.md), items 2 and 6; [0182](../decisions/0182-assessment-grading-put-back-budget.md), item 5 (the shipped recipes declare them where the effect is clear: `recipe-builder@9`, `software-feature@2`; steps that may touch outside services, such as web research, stay undeclared).

```yaml
id: software-feature
version: 1
format: baton-recipe/1
capabilities_vocab: baton-capabilities/1
description: Take a feature request to an accepted, tested change.

run_inputs:
  schema: schemas/run_inputs.json      # e.g. title, kind, feature_request

defaults:
  max_attempts: 3

complexity:                            # recipe-owned scale, lowest to highest (§5.5)
  levels: [minor, standard, major]
  triage_step: triage

sme:                                   # optional per-subject expert requirements (§12)
  project: { capabilities: [long_form_writing, technical_reasoning, workspace_read], tier: strong }

steps:
  - id: triage
    title: Assess complexity
    requires: { capabilities: [structured_output, technical_reasoning], tier: standard }
    prompt: prompts/triage.md
    inputs:
      - { name: feature_request, from: run.inputs.feature_request, required: true }
      - { name: research,        from: research.findings,          required: false }   # present on adoption
    output_schema: schemas/triage_out.json        # level + reasons
    gates: [ { type: schema } ]

  - id: requirements
    title: Clarify requirements
    depends_on: [triage]
    applies_to: [standard, major]
    requires: { capabilities: [structured_output, long_form_writing], tier: strong, min_context_tokens: 64000 }
    prompt: prompts/requirements.md
    inputs:
      - { name: feature_request, from: run.inputs.feature_request, required: true }
    output_schema: schemas/requirements_out.json
    artifacts:
      - { name: requirements_doc, required: true, media_type: text/markdown,
          publish: { to: "{{ paths.specs }}/{{ run.slug }}-requirements.md" } }
    gates:
      - { type: schema }
      - { type: human, applies_to: [major], prompt: "Approve requirements before design?" }

  - id: design
    title: Technical design
    depends_on: [requirements]
    applies_to: [major]
    requires: { capabilities: [structured_output, long_form_writing, technical_reasoning], tier: strong }
    prompt: prompts/design.md
    inputs:
      - { name: requirements_doc, from: steps.requirements.artifacts.requirements_doc, required: true }
    output_schema: schemas/design_out.json
    artifacts:
      - { name: design_doc, required: true, media_type: text/markdown,
          publish: { to: "{{ paths.designs }}/{{ run.slug }}-design.md" } }
    gates:
      - { type: schema }
      - type: review                       # §9.2: findings with severities and dispositions
        advisory: true                     # recorded, never blocks
        reviewer_requires: { capabilities: [structured_output, technical_reasoning], tier: strong }
        independence: { from_step: design, level: different_vendor }
        rubric: prompts/design_review_rubric.md

  - id: plan
    title: Plan vertical slices
    depends_on: [design]
    applies_to: [standard, major]
    requires: { capabilities: [structured_output, long_form_writing, technical_reasoning, workspace_read], tier: strong }
    workspace: read
    prompt: prompts/plan.md
    inputs:
      - { name: requirements_doc, from: steps.requirements.artifacts.requirements_doc, required: true }
      - { name: design_doc,       from: steps.design.artifacts.design_doc,             required: true }
    output_schema: schemas/plan_out.json   # slices: [{id, title, outcome, criteria[], effort}]
    gates:
      - { type: schema }
      - type: review
        block_on: [critical, high]
        reviewer_requires: { capabilities: [structured_output, technical_reasoning], tier: strong }
        independence: { from_step: plan, level: different_vendor }
        rubric: prompts/plan_review_rubric.md
      - { type: human, prompt: "Approve the plan and its slices?" }

  - id: slices                             # a group (§5.4)
    title: Deliver each slice
    depends_on: [triage, requirements, design, plan]    # skipped dependencies count as satisfied
    foreach: steps.plan.output.slices
    foreach_if_source_skipped: once        # minor work: one instance with item = run inputs
    concurrency: 1
    repeat_until: group.steps.code_review.gates.passed and group.steps.accept.gates.passed
    repeat_from: implement
    max_iterations: 3
    steps:
      - id: implement
        effort_from: item.effort           # S | M | L → timeout band (§8.7)
        requires: { capabilities: [tool_use, file_write, shell, code_exec, repo_workspace], tier: strong }
        workspace: write
        protect: ["tests/acceptance/specs/**"]       # §9.4
        prompt: prompts/implement.md
        inputs:
          - { name: slice,           from: item,                              required: true }
          - { name: feature_request, from: run.inputs.feature_request,        required: true }
          - { name: design_doc,      from: steps.design.artifacts.design_doc, required: true }
          - { name: open_findings,   from: group.previous_iteration.findings, required: false }
        output_schema: schemas/implement_out.json    # includes commit_sha
        gates:
          - { type: schema }
          - { type: script, run: "{{ project.test_command }}", timeout_s: 900 }
      - id: code_review
        depends_on: [implement]
        requires: { capabilities: [structured_output, technical_reasoning, workspace_read], tier: strong }
        workspace: read
        independence: { from_step: implement, level: different_vendor }
        prompt: prompts/code_review.md
        inputs:
          - { name: slice,  from: item,                         required: true }
          - { name: change, from: group.steps.implement.output, required: true }
        output_schema: baton:findings      # the runtime-owned findings schema (§9.2)
        gates: [ { type: findings, block_on: [critical, high] } ]
      - id: accept
        depends_on: [code_review]
        requires: { capabilities: [human_judgment] }  # only human profiles have it
        prompt: prompts/slice_acceptance.md            # runnable-now steps only (§13.6)
        inputs:
          - { name: slice,  from: item,                           required: true }
          - { name: review, from: group.steps.code_review.output, required: true }
        output_schema: schemas/acceptance_out.json
        gates:                                         # a judge: rejecting sends the slice back to implement
          - { type: schema }
          - { type: human, prompt: "Accept this slice as done? Rejecting sends it back to implement with your note." }
```

Step keys: `id`, `title`, `depends_on`, `applies_to`, `requires`, `prompt`, `inputs`, `output_schema`, `artifacts`, `gates`, `workspace` (`none` | `read` | `write`; default `none`), `protect`, `effort` / `effort_from`, `independence`, `doc_template`, `proposes_runs`. Group keys: §5.4.

A step may declare `proposes_runs: true` (Decision: [0152](../decisions/0152-project-review-details.md)): its output proposes runs the owner chooses from, and the runtime gives it framing's selection (§11.6): the implicit `select` gate, the runs it starts, gaps, the process plan and `start --from-plan`. Its output is `baton-proposals/1`, `{goal?, parts[] {id, label, description, kind?, proposal {recipe, inputs} | {fit_check {idea, title?}}, reasons, bind? {role: [paths]}}, assumptions[]?}` (`bind`: the project documents the proposed run builds on, checked at selection, §11.6): `output_schema: baton:proposals` names the runtime-owned schema (`formats/baton-proposals-1.schema.json`), or a step's own schema may add top-level fields to it. Either way the output is checked against `baton-proposals/1` (part ids unique) once the step's declared gates pass, and a misfit fails the step like a schema gate (`gate_failed {gate: proposals}`), before the owner is asked. Additive in `baton-recipe/1`: a recipe without it loads, runs and hashes its packets exactly as before. The built-in `baton-frame@1`'s `frame` step predates the key and is treated as declaring it (its pinned hash cannot change); `baton-frame@2` declares it.

Two optional keys describe a recipe to people and to later authoring; neither affects a run (Decisions: [0103](../decisions/0103-recipe-provenance.md), [0105](../decisions/0105-recipe-scope-and-parent-additive.md)). Both are additive in `baton-recipe/1`: a recipe without them loads as before.

```yaml
scope:                                   # what the recipe covers, in the owner's terms
  covers:  ["a flower bed", "a raised bed"]                        # example jobs (at least one)
  not_for: [{ job: "a kitchen remodel", use: "home-renovation" }]  # near misses; `use` optional
  varies_by: ["size", "whether a permit is needed"]                # absorbed by inputs and levels
parent: { id: backyard-project, version: 2 }   # built from this recipe; `parent: null` = built from nothing
```

A recipe may also declare the **project documents** it would like, by role (Decisions: [0142](../decisions/0142-project-documents-bound-by-role.md), [0146](../decisions/0146-project-document-details.md), [0148](../decisions/0148-project-documents-framing-deferred.md)). Additive in `baton-recipe/1`: a recipe without `project_inputs` loads, runs and hashes its packets exactly as before.

```yaml
project_inputs:
  - role: business_plan                  # lowercase id; steps reference it as project.business_plan
    description: "The business's settled plan: its constraints and target customers"
    media_type: text/markdown            # optional: the type a bound document must have
    required: true                       # default true: an unbound role stops the first step that needs it
    many: false                          # default false; true takes one or more documents, in binding order
```

A role says what document the recipe needs, never which recipe or step made it, so a recipe stays shareable (§5.3). A run binds each role to a project document (§10.4) with the owner's confirmation (§8.6, §13.3).

A recipe may say what each run **hands on** (Decisions: [0195](../decisions/0195-continuity-and-handoff.md), [0196](../decisions/0196-handoff-contract-details.md)). `continuity` says what kind of process it is:
- `terminal` (the default when absent): its output is used and done.
- `feeder`: its output is input to other processes.
- `continuing`: each run evolves a standing body of work that the next run builds on.

This is separate from how a run iterates inside itself, which loops and groups handle. `project_outputs` lists the records a run hands on, by role. Additive in `baton-recipe/1`: a recipe without these keys loads, runs and hashes exactly as before.

```yaml
continuity: continuing
project_inputs:
  - { role: conventions, description: "How this product's code is laid out and named", required: false }
project_outputs:
  - role: conventions                    # standing: also a project_inputs role, so each run reads what the last left
    description: "How this product's code is laid out and named"
    from: steps.record.artifacts.conventions   # a top-level step's published artifact, at a fixed publish.to
    concurrency: reconcile               # standing roles only: reconcile (default), serialize or append
  - role: architecture
    description: "The product's architecture as built"
    from: steps.code.workspace           # or a file a top-level workspace: write step commits
    path: "{{ paths.docs }}/architecture.md"
  - role: release_brief
    description: "What this release changed, for other processes"
    from: steps.record.artifacts.brief
    standing: false                      # a document per run
steps:
  - id: survey
    when_unbound: [conventions]          # applies only when a role had no document at the run's start
```

- **Standing roles.** A *standing* role is one living document at a fixed path that every run updates, adding a version, not a new file. `standing` defaults to true in a continuing recipe and to false otherwise, so a feeder's roles are standing only when it says so. A standing role's path may not use `run.*`, and the role must also be a `project_inputs` role of the same name.
- **`concurrency`** says what happens when two runs update the same standing role at once. It applies only to a standing role.
- **Where a record comes from.** `from` names a top-level step: `steps.<id>.artifacts.<name>` for a published artifact, whose path is its `publish.to`, or `steps.<id>.workspace` with `path` for a file a step with `workspace: write` commits. The path is a template over `paths.*`, `project.*` and, for a record that is not standing, `run.*`.
- **`when_unbound: [roles]`** on a step, group or gate establishes a missing record: the node applies only when one of those roles had no document at the run's start (§5.5).
- **What Baton checks.** Baton enforces the shape of the handoff. Whether a record's content is true is the recipe's concern, through its gates (Decision 0195, item 3).

Instead of one scale, a recipe may rate complexity on a few **axes** of its own (Decisions: [0144](../decisions/0144-tailoring-axes.md), [0147](../decisions/0147-tailoring-axes-details.md)). Additive in `baton-recipe/1`: `complexity.levels` and `complexity.axes` are mutually exclusive, told apart by key, and a recipe with `levels` (a one-axis recipe) loads, runs and hashes its packets exactly as before. In a recipe with axes, `applies_to` (on steps, groups and gates) maps an axis to the values at which it applies (§5.5):

```yaml
complexity:
  axes:                                  # each axis a recipe-owned scale, lowest to highest
    discovery: [low, medium, high]
    assurance: { scale: [low, medium, high], confirm_lowest: true }   # its lowest rating also asks the owner
  triage_step: triage                    # outputs ratings {axis: {value, reason}} (§5.5)
steps:
  - id: explore
    applies_to: { discovery: [medium, high] }
  - id: build
    gates:
      - { type: review, applies_to: { assurance: [high] }, reviewer_requires: { capabilities: [technical_reasoning, workspace_read] }, rubric: prompts/rubric.md }
```

A step may be done by a **program** the recipe ships instead of a worker: it names `program: <id>` in place of `requires` and `prompt` (§5.9). Additive in `baton-recipe/1`: a recipe without programs loads, plans and hashes exactly as before.

A recipe may declare `retired: {replaced_by: <id>}`: new work goes to the replacement, and pinned and vendored copies keep working (Decisions: [0149](../decisions/0149-one-software-recipe.md), [0173](../decisions/0173-builder-context-and-locks-details.md)). Additive in `baton-recipe/1`. A recipe is retired when the newest version known to the project (vendored or in the catalog) says so, so a new shipped version can retire a recipe a project vendored earlier. `recipes()` marks it (`retired {replaced_by}`) and `catalog.summaries` too (`retired {replaced_by, note}`, §5.2); framing's own listing leaves it out (its published schemas have no place for the mark, and it must not be proposed); a proposal that names it, from framing or any proposing step, is a gap naming the replacement (§11.6); `vendor` and `start` warn and go on (§13.1).

An absent `parent` marks a recipe that predates the field; `null` and a named parent both record where it came from, and all three are roots as far as the runtime goes. The loader rejects any other key under `scope` or `parent` (`recipe.unknown_key`) a missing required key (`recipe.missing_key`) and a malformed value (`recipe.invalid_value`).

### 5.2 Input references (closed grammar)

| Reference | Resolves to |
|---|---|
| `run.inputs.<key>` | Validated run input |
| `steps.<id>.output[.<json.path>]` | Output of a passed or imported step |
| `steps.<id>.artifacts.<name>` | CAS blob from a passed or imported step (never the published copy) |
| `steps.<id>.approvals` | The owner's decisions on the human gates of the top-level step or group `<id>` and every step under it, oldest first, as `[{step, gate, prompt, decision, owner_words, at}]` (`prompt` is the gate's question, or "approve the ratings" for a triage step's implicit approval), so a later step hears what the owner said when approving, such as a request for help (Decision: [0200](../decisions/0200-example-guidance.md)). `not_applicable` while there are none. `<id>` must be an ancestor via `depends_on`, as for `steps.<id>.output` |
| `steps.<group>.outputs` | From outside a group: one entry per live instance in item order, `{id, item, outputs: {<step_id>: output}}`, each step's accepted output in the instance's final iteration (superseded instances left out) |
| `item[.<json.path>]` | Inside a `foreach` group: the current item of the innermost `foreach` instance, with its runtime `id` set (§5.8) |
| `group.steps.<id>.output` / `.artifacts.<name>` | Inside a group: a sibling's result in the same instance and iteration (a sibling listed before `repeat_from` ran only in `i1`, and that result is used) |
| `group.previous_iteration.findings` | Inside a `repeat_until` group: `{iteration, findings, gate_reasons, owner_note?}` from the previous iteration's judges (every finding they returned, each with its `step`; the reasons their gates failed; the owner's note when the iteration started after an iteration-limit `retry`). `not_applicable` in iteration 1 |
| `group.previous_iteration.steps.<id>.output[.<json.path>]` / `.artifacts.<name>` | Inside a `repeat_until` group, naming a step of that same group: its accepted result in the previous iteration (for example, a review comparing this round's design with the last; Decision: [0193](../decisions/0193-loop-rounds-details.md)). `not_applicable` in iteration 1 and when the step has no accepted result there, so declare it `required: false`. A step that runs again receives its own previous result without declaring it (§7.1) |
| `static.<path>` | File shipped in the recipe |
| `human.<decision_id>` | A recorded human decision (including an expert answer the owner promoted as a decision, §12.2) |
| `human_revision.<step>.<artifact>` | The latest human edit to a published artifact that was explicitly ingested (§10.5); `not_applicable` while none is |
| `research.findings` | Adoption research result (§11.2) |
| `platform.facts` | The project's platform facts (§12.3) |
| `catalog.summaries` | A summary of each recipe the project can run (Decision: [0106](../decisions/0106-catalog-summaries-input.md)): every vendored recipe (its newest version), then every shipped recipe not vendored, as `{id, version, description, levels, axes?, run_inputs, vendored, scope, project_inputs?}` (`levels` is empty and `axes {axis: {scale, confirm_lowest?}}` present for a recipe with axes, §5.5), `scope` being the recipe's scope block (§5.1) or `null`, `project_inputs` its roles when it declares any (§5.1), `continuity` when it declares one and `project_outputs` (`{role, description, media_type?, standing}`) when it declares any (§5.1; Decision: [0196](../decisions/0196-handoff-contract-details.md)), `retired {replaced_by, note}` for a retired recipe (§5.1), and `governs` (the kinds of work the project policy's `governing` names it for, from the policy pinned at the run's start, §13.7) when it has any. The same listing framing receives (§11.6); `baton-frame@1`'s own listing has no `scope` or `project_inputs` (Decision: [0148](../decisions/0148-project-documents-framing-deferred.md)), and no `axes`, which its published schema predates (a recipe with axes shows `levels: []` there; found when `recipe-builder@4` became the first catalog recipe with axes); `baton-frame@2`'s has all three, but neither `continuity` nor `project_outputs`, which its published schema has no place for. Always resolvable: a project with no lockfile lists only the shipped recipes |
| `catalog.guides` | The guidance documents a quick run may follow (§5.7; Decisions: [0145](../decisions/0145-quick-runs-through-recipe-builder.md), [0163](../decisions/0163-quick-runs-details.md)): the project's own (`guides/`) and the shipped ones, as `[{id, version, title, description, produces, where, path, text}]` (`where` is `project` or `shipped`; `text` the whole guide, so a step can adopt or adapt one), sorted by id, a project guide before a shipped one with the same id, then by path. Only valid guides are listed. The same listing as `guides()` (§13.1), which has no `text`, without its `problems`. Always resolvable |
| `project.<role>` | The project document the run bound to a role the recipe declares in `project_inputs` (§5.1), from the run's record, never the living file (§8.6) |
| `project.policy` | The project policy pinned at the run's start (§13.7): `{sha256, floors, governing, permissions}`, for example for a release step that must state its authority. A packet holds it only when a step declares it (Decision: [0151](../decisions/0151-project-policy-details.md)); unresolvable in a run started before policy was pinned. `policy` is therefore not a role name (`project_inputs.reserved_role`) |
| `project.summary` | The project's state, for a step that reviews it (Decision: [0152](../decisions/0152-project-review-details.md)): `{runs, documents, bindings, upstream_changes, process_plans, policy}`. `runs`: every run but this one, `{run, recipe, title, kind, state, ratings?, proposed_by? {run, part}, unreadable?}`, plus for an active run `steps` (each step not passed, skipped, imported or waiting on its dependencies, with its state) and `waiting_on_owner [{ref, kind}]`. `documents`: every project document, `{path, kind, media_type, version, state, source}` (the source without the owner's note). `bindings` `[{run, role, documents [{path, version}]}]` and `upstream_changes` `[{run, role, path, change, bound_version, current_version}]` (§10.5), for active runs. `process_plans`: each finished selection (§11.6) `{run, recipe, goal, path, parts [{id, label, status (started, with run and recipe; gap, with reason; later)}]}`. `policy`: the policy pinned at this run's start (§13.7), or `null`. Built at packet build from the records only, deterministically (the same records give the same blob, so two reviews of the same state have the same input hash), and metadata only: no document's contents; contents reach a step only through its roles. `summary` is therefore not a role name |

"Required" applies only when the source step is included at the run's complexity level. Inputs from skipped steps are omitted and listed as `not_applicable` in the manifest. Expert answers are deliberately **not** referenceable; they enter a run only when promoted (§12.2).

### 5.3 Load-time validation and neutrality lint

The loader (`recipe.py`) rejects a recipe unless:
- Every `steps.<id>` reference names an ancestor via `depends_on` (transitively); there are no cycles; files exist; schemas are valid JSON Schema 2020-12.
- Gate types are known; every capability used is in the declared vocabulary.
- `publish.to` uses only `paths.*`, `run.*` (`id`, `slug`, `title`, `kind`, `inputs`) and `project.*` variables, and only on top-level steps (`publish.in_group`, §10.4).
- Complexity: `levels` or `axes`, never both (`complexity.levels_and_axes`) and not neither (`complexity.no_scale`). The triage step exists and has no `applies_to`. One scale: it outputs `level` constrained to the declared levels, and every `applies_to` is a list of declared levels (a map is `complexity.applies_to_by_axis`). Axes: names match `^[a-z][a-z0-9_]*$` and are not `level` (`complexity.reserved_axis`); every `applies_to` is a map (a list is `complexity.applies_to_list`) naming declared axes (`complexity.unknown_axis`) and values (`complexity.unknown_level`); the triage output schema requires `ratings`, an object with `additionalProperties: false` that requires every axis, each requiring `value` (enum exactly its scale) and `reason` (a string, `minLength` at least 1) (`complexity.ratings_schema_mismatch`); an axis nothing applies by is a warning (`complexity.axis_unused`). For each level, or each combination of ratings, every included step is reachable: a nested step never applies where an enclosing group does not (`complexity.unreachable`). `baton plan <recipe>` prints the per-level table; for a recipe with axes, what always runs and what each rating adds, or with `--rating axis=value` for every axis the table for that combination.
- Ids: per §5.8 (unique, no positional ids; `foreach` items declare an optional `id`).
- Groups: per §5.4; `item` and `group.*` appear only inside groups; `independence.from_step` names the step itself or an ancestor (inside a group: one in the same group, or a top-level ancestor of the group; Decision: [0164](../decisions/0164-builder-engineered-tools-details.md)), or is a non-empty list of such steps, each named once (Decision: [0200](../decisions/0200-example-guidance.md), item 10); `protect` appears only on `workspace: write` steps. A human gate's `locks` globs are relative to the project root and inside it, and not under `.git` or `.baton`, which a lock never matches (`gate.lock_path`; §9.4). With `repeat_from`, every step named in `repeat_until` must be at or after it (`group.judge_not_repeated`), and a step listed before it may not depend on one at or after it (`group.depends_on_repeated`).
- A recipe being built can be checked by `baton recipe check <package> --ledger <file>` (Decision: [0108](../decisions/0108-recipe-check-command.md)), which a script gate runs. It reads a requirements ledger (a list of `{id, statement, kind, scope, status, basis, owner_words?}`, `scope` being `class` or `instance`, `status` one of `confirmed`, `researched`, `inferred`, `open`, `excluded`) and reports, one `ERROR <path>: <message>` line each: a malformed ledger or entry; an `open` entry; a `confirmed` entry without `owner_words`; and any `instance` entry whose `statement`, `value` or `owner_words` (at least 8 characters after lower-casing and collapsing whitespace) appears in the package's `prompts/` or `static/` files. The ledger file may be an object `{ledger, discovery}`; with `--require-discovery` it must be, and its `discovery` records (recipe-builder@3, §5.7) are checked: each record's fields and vocabulary; a choice that shapes the process is `decided`, with a comparison that lists options, cites dated sources or states its uncertainty and recommends, and a `decision` naming a confirmed `decision` entry that carries the owner's words; and a choice deferred to the recipe names research, decision and consuming steps that exist in `recipe.yaml`, the research step requiring `web_access`, the decision step having a `human` gate and taking the research output as a required input, and each consuming step taking the decision step's output as a required input. It also checks the program budget's mechanical rules for each engineered program in the package (§5.9; Decision: [0164](../decisions/0164-builder-engineered-tools-details.md)). Exit 0 when clean, 1 otherwise. It judges nothing else: whether a design meets its goals, or a comparison is relevant and adequate, is a reviewer's work.
- A recipe package may hold `baselines.json` (`format: baton-baselines/1`): per step (its qualified id without the recipe, §5.8), the median and sample count of each measure the off-baseline detector compares (§12.4), with `derived {from, runs, recipe_versions, date}`. It is part of the package and its hash, so it changes only with a recipe version, and is read only by that detector; a malformed one is noted and ignored. `baton recipe baselines <package> [--project <dir>]...` writes it from the completed runs of that recipe (any version) in the projects named, this project by default, medians only (Decision: [0187](../decisions/0187-process-stats-details.md), item 2); `from` lists the projects' folder names, never their paths. For now baselines come from the owner's own runs, as reference owner (Decision: [0185](../decisions/0185-self-improvement-direction.md), item 3).
- A design can be checked for guessed choices by `baton recipe check-guesses <ledger file> | --result` (Decision: [0186](../decisions/0186-builder-asks-not-guesses.md)), which a script gate runs. It reports, one `ERROR` line each, every ledger entry `kind: decision` whose `status` is `inferred`: a choice that is the owner's, still a guess. Each line quotes the entry's statement (cut at 200 characters) and says to return `blocked` with a question for it (§7.2), or to record the owner's answer as `confirmed` with their words. An inferred entry of any other kind is not reported: a design may ask the owner to confirm it without blocking (Decision: [0184](../decisions/0184-answers-outside-a-blocked-step.md)), and the audit judges whether it matters. With `--result`, in a script gate, it reads the `ledger` in the output of the latest result submitted for the step being verified, from the run's record (`BATON_RUN_ID`, `BATON_STEP_PATH`, §9.1), as `guides check --artifact` does; a step with no submitted result, or an output with no `ledger`, is a problem too. Exit 0 when clean, 1 otherwise. It is a command of its own, not a rule of `recipe check`, so the gates of a recipe already pinned keep their behavior (§5.8).
- Project documents: every `project.<role>` names a declared role (`ref.unknown_role`); roles are unique (`project_inputs.duplicate_role`) and none is named `policy` or `summary` (`project_inputs.reserved_role`, as `project.policy` is the project policy and `project.summary` its state, §5.2); a malformed entry is `recipe.missing_key`, `recipe.unknown_key` or `recipe.invalid_value`. A role's name or description may not name another recipe or its steps (`neutrality.role_names_recipe`): a qualified reference (`<recipe>@<n>`, `<recipe>@<n>/<step>`), a step reference (`steps.<id>`, `group.steps.<id>`), or the id of a recipe shipped with or built into the runtime (with `_` read as `-`).
- **Records a recipe hands on** (§5.1; Decision: [0196](../decisions/0196-handoff-contract-details.md)):
  - **`from`:** a malformed `from` is `project_outputs.bad_from`. It must name a top-level step: an unknown step or a group is `project_outputs.from_unknown`, and a step inside a group is `project_outputs.from_in_group`.
  - **Artifact source:** the step must publish the named artifact (`project_outputs.not_published`), and the entry takes no `path` (`project_outputs.path_with_artifact`).
  - **Workspace source:** the step must have `workspace: write` (`project_outputs.not_workspace`) and the entry must name `path` (`project_outputs.path_required`). The path uses only publish variables (`publish.bad_variable`).
  - **Standing roles:** a standing role's path may not use `run.*` (`project_outputs.standing_path_varies`), and the role must also be in `project_inputs` (`project_outputs.standing_not_read`). `concurrency` is only for a standing role (`project_outputs.concurrency_not_standing`).
  - **Roles:** role names are unique (`project_outputs.duplicate_role`) and follow the role rules above (reserved names, neutrality).
  - **Continuity:** a terminal recipe declares no `project_outputs` (`project_outputs.terminal`). A continuing recipe with no standing role is a warning (`continuity.no_standing_role`).
  - **`when_unbound`:** it names declared `project_inputs` roles (`when_unbound.unknown_role`), is not empty (`recipe.invalid_value`), and never appears on the triage step (`when_unbound.on_triage`).
- Proposing steps: at most one step declares `proposes_runs` (`recipe.several_proposing_steps`), and it is a top-level step (`step.proposes_runs_in_group`), with `output_schema: baton:proposals` or a schema of its own that declares a `parts` array (`step.proposes_runs_needs_schema`; `baton:findings` is refused).
- Steps and programs: a step has `requires` and `prompt`, or `program` and neither (`step.program_and_worker`; a worker step missing either is `recipe.missing_key`). The program's rules are in §5.9. The spelling before Decision [0166](../decisions/0166-tools-renamed-programs.md) is refused, naming the new one, with no alias: a step's `tool:` is `recipe.renamed_key`, and a `tools/<id>/tool.yaml` in the package is `recipe.renamed_folder`. The format stays `baton-recipe/1`, an exception made before release (Decision: [0167](../decisions/0167-program-steps-details.md), item 1).
- Guides (§5.7): `baton guides check <file>` (CLI only, a helper for script gates) and the listings refuse a guide without front matter, with a missing or unknown front-matter field, a `format` other than `baton-guide/1`, an `id` that is not lower-case words joined by `-`, a `version` below 1, an empty `title`, `description` or `produces`, a missing or empty section of the four, or any vendor string from the vocabulary's denylist anywhere in the file (an error, not a warning: a guide is all instruction). With `--artifact <name>`, in a script gate, it checks the artifact of that name the step's latest submitted result registered, from the run's record (`BATON_RUN_ID`, `BATON_STEP_PATH`, §9.1), before it is published. A project guide may be named freely (a builder publishes under its run's name); a shipped one is named by its id.
- **Interaction hints** (Decision: [0170](../decisions/0170-interaction-requests-details.md), items 3 and 8): a step, or a human gate, may declare `interaction: {hints: <file>}`, a YAML or JSON file in the package that advises how its interaction request is shown (§13.1): for a step a person does, the answer's fields; for a human gate, the gated step's output. A hints file holds only `order` and `summary` (lists of field names), `groups` (`[{title, fields}]`) and `fields` (`{<field>: {widget, help, label, detail}}`, `detail` being a longer explanation of what the field is for, in the owner's terms, shown with it or one step away (Decision: [0198](../decisions/0198-layered-questions.md)), `widget` one of `radio`, `dropdown`, `checkboxes`, `textarea`, `table`, `slider`); a field inside a group or a table row is named with a dot (`matches.item`). The loader refuses a hints file it cannot read, an unknown hint or widget, a field the step's output schema does not have (`interaction.bad_hints`), and hints on a step without `output_schema` (`interaction.needs_output_schema`). Hints are advice: a renderer may ignore any of them and still give a valid answer. A recipe ships no script for rendering (Decision: [0169](../decisions/0169-interaction-requests.md), item 4).
- **Retirement:** `retired.replaced_by` is a recipe id and not the recipe's own (`recipe.retired_by_itself`). In the shipped catalog the replacement must be a shipped recipe that is not retired itself (checked when the catalog loads); vendoring a recipe whose replacement is neither vendored nor shipped warns.
- **An output schema with no instance** is a warning, never a refusal (`schema.no_instance`, naming the step and the schema file; Decision: [0190](../decisions/0190-recipe-contract-checks-placement.md)): a step whose output schema no output satisfies can't be passed by an honest worker, and fails until the circuit breaker stops it (§8.8). For each step's own output schema, `schema_instance.py` builds a few candidates at each node from `type`, `required`, `properties`, `additionalProperties`, `enum`, `const`, `items`, `minItems`, `maxItems`, `contains`, `minLength`, `maxLength`, `minimum`, `maximum`, `if`/`then`/`else`, `allOf`, `anyOf`, `oneOf` and `$ref` within the schema (a `pattern` or `format` from a fixed list of strings), and keeps one only if the JSON Schema validator, with intake's format checker, accepts it; so an instance it finds is always valid, and finding none (`not`, an unusual pattern, or the search bound) is not a proof. The search is bounded and cached per schema. `plan` prints the warning, and `vendor` returns it (and still vendors). It sees only the schema: a contradiction between a step's prompt and its schema, like recipe-builder@7's (a `blocked` result asked of research, a decided choice required by the schema), is for recipe-builder's package review (§5.7).
- **Neutrality:** no keys `worker`, `model`, `adapter`, `provider`, `profile`, `api_key`, `auth`; no values matching the vocabulary's vendor denylist, in `recipe.yaml` and in each `program.yaml`. Prompts, templates and programs' files are scanned too, with warnings only (prose may mention a vendor).

### 5.4 Groups (sub-processes)

A step with its own `steps:` is a group.

| Key | Meaning |
|---|---|
| `foreach` | Array in an ancestor's validated output; one **instance** per item; instance ids are runtime-assigned (§5.8) |
| `foreach_if_source_skipped` | `once` (single instance, `item` = run inputs) or `skip` (the group is `skipped`). Required when the source can be skipped |
| `concurrency` | Max instances active at once (WIP limit); default 1. An instance is active from its first iteration until it passes or is abandoned; one escalated at its iteration limit keeps its slot |
| `repeat_until` | Condition over gates of steps in the group (`group.steps.<id>.gates.passed`, joined by `and`); the steps it names are the iteration's **judges** |
| `repeat_from` | Where a new iteration starts (default: first step). An iteration after the first runs `repeat_from` and every step listed after it |
| `max_iterations` | Required with `repeat_until` (1–10); reaching it escalates |

A group without `foreach` has a single instance. Every instance, including that one and the `once` instance, gets a runtime-assigned id (§5.8).

**Judges** (Decision: [0026](../decisions/0026-judges.md)). When a judge's declared blocking gate (findings, review, human or script) fails, the judge did its work and the iteration's work is not done: its result is kept (`step_passed` with `condition.gates_passed: false`), the steps after it in that iteration never start, and the next iteration starts at `repeat_from` carrying the open findings and gate reasons, and each step that runs again (reviewers excepted) receives its own result of the iteration before, to amend rather than rebuild (§7.1; Decision: [0192](../decisions/0192-loop-rounds-carry-the-previous-work.md)). Rejected results, schema failures, failed workers and timeouts still retry the judge as attempts.

Groups nest at most one level (supported with the same rules). `foreach` and `repeat_until` may be combined (the loop runs per instance). Runtime semantics: §8.5.

**Attempts versus iterations.** An *attempt* retries one step after its own gate fails (tests failed). An *iteration* reruns part of a group because the group's exit condition isn't met (the independent review still has open high findings). Each is bounded separately.

### 5.5 Complexity levels and triage

- The recipe owns its scale and criteria (in the triage prompt). The runtime only applies the result.
- **Axes** (Decisions: [0144](../decisions/0144-tailoring-axes.md), [0147](../decisions/0147-tailoring-axes-details.md)): instead of one scale, a recipe may declare a few axes, each with its own ordered scale (§5.1), so a concern that varies on its own changes only the steps and gates it affects. A run's **ratings** give each axis a value. A step, group or gate with `applies_to: {axis: [values], …}` applies when **any** listed axis's rating is among its values (OR across axes and within one; there is no AND); one with no `applies_to` always runs. Gates that differ by axis are separate gate entries (for example a same-vendor reviewer at `assurance: [medium]` and a different-vendor one at `assurance: [high]`; §8.4's independence levels are unchanged). Internally a recipe with `levels` is a recipe with one axis named `level`, so one code path applies both; its events and outputs keep their `level` field. Nothing but `applies_to` is rating-driven.
- **`when_unbound`** (§5.1; Decision: [0196](../decisions/0196-handoff-contract-details.md), Q2): a step, group or gate that declares it applies only when one of its roles had no document at the run's start (`run_started.roles_unbound`, §8.6). With `applies_to` too, both must hold. It is decided at the start, before any rating: a step or group it excludes is skipped at once (`step_skipped {cause: when_unbound, roles}`), a gate it excludes never runs, and a re-triage never brings either back. Binding the role later in the run changes nothing.
- After triage passes (`complexity_set`), every step and gate whose `applies_to` excludes the level (or the ratings) is marked `skipped`. Steps without `applies_to` always run. The Director has no say.
- **Ratings** (axes): the triage step outputs `ratings {axis: {value, reason}}`, every axis with a non-empty reason (the loader requires the schema to say so, §5.3), so a missing axis or reason fails its schema check and triage is retried. `complexity_set {ratings, reasons, approval}` records them; `step_skipped` carries `ratings`. Each step's packet carries the run's ratings (§7.1); `status`, `board`, `explain`, step records and the run summary show them, each axis with its reason.
- **Approval** (§18 #8): a triage result at the lowest level is applied at once (`complexity_set`, `approval: auto`). With axes, every axis at its lowest is applied at once, unless an axis marked `confirm_lowest: true` is among them (Decision: [0147](../decisions/0147-tailoring-axes-details.md)); any other set of ratings waits on one implicit `triage` gate for the whole set, its prompt giving each axis's value and reason, and approving or rejecting works as for a level. Above it, once the triage step's declared gates pass, an implicit human gate (`gate: "triage"`) asks the owner to approve the level; approving records `step_passed` then `complexity_set`. Rejecting fails the gate: triage gets another attempt with the owner's note as feedback (Decision: [0027](../decisions/0027-triage-rejection-retries.md)). In a run created by adoption the level is approved by the baseline instead (§11.5). `revise` is refused on the triage step; re-triage is the way to change a level.
- **Floors** (project policy, §13.7; Decisions: [0143](../decisions/0143-project-policy.md), [0151](../decisions/0151-project-policy-details.md), [0153](../decisions/0153-policy-upgrade-and-baseline-floors.md)): the project's `policy.floors` give the lowest value an axis may get, for one recipe (by id) or for every recipe (`"*"`, applying only to a recipe that declares that axis with that value); a one-axis recipe's floor is on `level`, and of two floors on one axis the higher applies. After the triage result's schema check, and before the approval rule above, each rating below its floor is raised to it. The triage step's own output keeps the worker's ratings; the implicit gate's prompt gives the raised ratings and says which project policy raised (`Project policy raised assurance from low to medium (decision d5).`), and the gate records `policy_sha256` and `floors_applied`. A raised rating is above the lowest, so it always waits on the owner. `complexity_set` records `floors_applied [{axis, rated, floor, decision_id}]` and `policy_sha256`. The first triage applies the policy pinned at the run's start (`run_started.policy_sha256`, §8.2); a re-triage applies the policy current when it runs, and `retriage_applied` records its hash and `floors_applied`. An adoption baseline's ratings are raised the same way when it is proposed (§11.5).
- **Skipping:** steps and groups excluded at the level are marked `skipped` as soon as the level is set (`step_skipped {level, cause}`; a group's own path carries it); steps inside groups are marked when their instance's iteration starts. A skipped group's steps never get events.
- **Re-triage** (Decision: [0028](../decisions/0028-retriage.md)): `retriage(run, reason)` reruns triage behind a human gate. It records `retriage_requested {reason, previous_level}` and a `step_revised` of the triage step (`retriage: true`; no dependent is made stale), so triage gets a new attempt whose packet holds the previous result and the reason (§7.1); until it is decided, the triage step is not accepted, so nothing that depends on it can start. The new result always waits on the owner (implicit `triage` gate, whatever the level). **Approve:** `step_passed`, `retriage_applied {level, previous_level, decision_seq, skipped, unskipped, pre_retriage}`, then `step_skipped` / `step_unskipped` for every step that has not started: no attempt dispatched (`blocked_on_deps`, `ready` never dispatched, `skipped`), including steps of a live instance's current iteration; an unexpanded group is skipped or unskipped as one. Started, passed and imported steps never change; passed and imported steps the new level would have skipped or gated differently are listed in `pre_retriage` and flagged in their records. **Reject:** the old level stands and the triage step's earlier result is accepted again (`step_passed` repeating it, `retriage_rejected`). Refused while any attempt of the run is in flight, while another re-triage is pending, or before a level is set. With axes, `retriage(run, reason, axes?)` (`--axis`, repeatable) names the axes to reassess: they are recorded in `retriage_requested {reason, previous_ratings, axes}` and given to the worker with the revision (§7.1), the triage step still rates every axis, and the owner's prompt names each axis that changes and those kept. `retriage_applied` lists each axis's previous and new rating (`axes {axis: {previous, rating}}`) besides `ratings` and `previous_ratings`; skipping, unskipping and `pre_retriage` follow the same rules, evaluated over the ratings.
- **Rating signals** (Decision: [0147](../decisions/0147-tailoring-axes-details.md)): any step's result may carry `rating_signal {axis, suggested, reason}` (§7.2). Intake checks it and records `rating_signal_recorded` (§8.10). While the run is active and its ratings are set, signals on an axis since the ratings were last set or the owner last decided on it, suggesting a value other than the current one, form one pending owner decision `rating:<axis>` (kind `rating_signal`, with every signal's step and reason): a second signal on the axis joins it. It blocks no step and does not hold completion. `retriage` re-triages that axis with the workers' reasons and the owner's note as its reason (refused, and nothing recorded, when a re-triage could not start now); `dismiss` keeps the rating. In a one-axis recipe the axis is `level`.
- Keep levels few (three is a good default), each visibly different in steps or gates.

### 5.6 Capability vocabulary (`baton-capabilities/1`)

```yaml
id: baton-capabilities/1
capabilities:
  structured_output:   "Reliably returns JSON conforming to a supplied schema"
  long_form_writing:   "Produces coherent multi-page documents"
  technical_reasoning: "Sound multi-step technical analysis"
  tool_use:            "Can call tools / functions"
  file_write:          "Can write files to a given directory"
  shell:               "Can execute shell commands"
  code_exec:           "Can run code and observe results"
  repo_workspace:      "Can operate inside a git working tree and commit"
  workspace_read:      "Can read (not modify) files in a working tree"
  loopback_network:    "Can bind and connect to localhost ports (socket/integration tests)"
  vision:              "Accepts image inputs"
  web_access:          "Can fetch / search the web"
  human_judgment:      "A person: manual verification, acceptance, physical-world work"
tiers: [basic, standard, strong]
numeric:
  min_context_tokens: "Profile context_tokens must be >= this"
sme_defaults:
  project:  { capabilities: [long_form_writing, technical_reasoning], tier: strong }
  platform: { capabilities: [technical_reasoning, shell], tier: strong }
  process:  { capabilities: [long_form_writing, technical_reasoning], tier: strong }
vendor_denylist: ["openai/", "anthropic/", "gpt-", "claude-", "gemini", "grok", "llama", "mistral"]
```

Unknown names are load errors for recipes and profiles. New capabilities mean a new vocabulary version; the runtime supports several side by side.

**What a tier rests on** (Decisions: [0175](../decisions/0175-model-assessment.md), [0178](../decisions/0178-evaluation-tiers.md)). A recipe asks for a tier; a profile's tier comes from the known-workers data or the owner's overlay (§6.4), where a model's `tier_basis` says why: `evaluation`, results of published evaluations that the shipped mapping `defaults/evaluation-tiers.yaml` turns into the tier (on the Artificial Analysis Intelligence Index v5.0.1: `strong` at 50 or above, `standard` at 25, `basic` below), or `judgment`, with a reason. A model with neither is `basic` (Decision [0110](../decisions/0110-unjudged-model-default-tier.md), amended by 0175). Recipes are unchanged: they still name only a tier.

**Tooling capabilities** (`web_access`, `shell`, `file_write`, `code_exec`, `repo_workspace`, `workspace_read`) are provided by a harness's tools and the args its adapter passes, not by the model behind it: a harness provider's tool map in the known-workers data says which args turn each one on, and a step gets only the ones it requires (§6.3; Decision: [0085](../decisions/0085-harness-tool-maps.md)). Recipes name them like any other capability; the vocabulary is unchanged. Baton's own API runner provides some of them too, through a bounded tool loop (`workspace_read`, and `web_access` where the model's provider search can be used; §6.3, §6.1; Decision: [0168](../decisions/0168-step-tool-harness-details.md)), so a step that needs only those can go to an API model. Such a step may set **`tool_calls: <n>`**, the most tool calls one attempt may make (default 40, a starting figure to tune from use); reaching it without an answer is a `failed` attempt. A program step cannot set it (`step.tool_calls_needs_worker`). These are the tools of the word's kept sense, something a model or a harness calls; a script a recipe ships to do a step with no model is a program (§5.9; Decision: [0166](../decisions/0166-tools-renamed-programs.md)).

### 5.7 Shipped example recipes

| Recipe | Purpose | Exercises |
|---|---|---|
| `fit-check` | Decide whether the work an owner asks for suits Baton, before investing in it | A minimal recipe: one level, no groups, one human gate |
| `software-feature` | The §5.1 example: a feature from request to accepted slices | Complexity levels, groups, reviews, publishing |
| `backyard-project` | A non-software project (a flower bed vs a shed) | Manual workers, photo artifacts, human gates, levels |
| `recipe-builder` | Turn an owner's described process into a validated recipe they have approved | A judge loop (design and audit), a requirements ledger, script gates, a published process plan, `scope` and `parent` |
| `quick-run` | Produce one document good enough to use by following a guide, instead of a full process | One step, no triage, no review: a required role (`guide`) and an optional `many` role (`context`), `workspace: none`, a published deliverable behind one human gate |
| `project-review` | Recommend which pieces of work to start next, with reasons, an order where it matters and the documents each builds on | `proposes_runs`, `project.summary`, optional roles (one `many`) |

**Retired recipes** (§5.1; Decision: [0173](../decisions/0173-builder-context-and-locks-details.md)): none yet. `software-feature` is to be retired in favour of `software` once that is built (Decision: [0149](../decisions/0149-one-software-recipe.md), as amended by [0172](../decisions/0172-software-recipe.md)), by a new version that declares `retired`.

**`recipe-builder`** is the guided authoring path (§15.3; the change that added it is `2026-11-recipe-builder`). It is version 3 (version 2: a process to be run is not rewritten into a process for building something else, and the system a developed process will run on (a workflow engine, a BPMN or CMMN model, a set of procedures and software) is a fact about the deliverable, never a reason to refuse it; the recipe it produces is still a Baton recipe, not an exporter for an external engine, Decision: [0140](../decisions/0140-fit-check-assesses-requested-work.md); version 3: implementation discovery, below, Decision: [0141](../decisions/0141-implementation-discovery-timing.md)). It is version 4: it is rated on two axes, below, and designs each step for the simplest means that can do it (Decisions: [0155](../decisions/0155-recipe-builder-builds-software.md), [0162](../decisions/0162-builder-step-design-details.md); change `2026-11-builder-step-design`). It is version 5: after checking existing recipes, `profile` recommends a full process or a quick guided run, and the quick path ends with a guide instead of a recipe (Decisions: [0145](../decisions/0145-quick-runs-through-recipe-builder.md), [0163](../decisions/0163-quick-runs-details.md); change `2026-11-quick-runs`). It is version 6: engineered programs, below. It is version 7: the owner's documents of how they work now, below. Version 10: the design asks the owner about a choice that is theirs, and a gate holds it to that, below. Version 11: the package review checks each step's prompt against its output schema, below. Version 14: the owner is told what a program's examples are for, below. A project's pinned `recipe-builder@2` to `@10` keeps its behavior (§5.8). The owner talks about their work, never about recipes; the recipe is an ordinary one and adds no concept (§2). Its steps and gates:

| Step | Ratings | Does | Gates |
|---|---|---|---|
| `profile` (triage) | all | Checks `catalog.summaries` for a recipe that already covers the job, then recommends a full process or a quick guided run and, for a quick one, which guide in `catalog.guides` to adopt or adapt, or that a new one is needed (`guide_choice`); including any discovery the job needs (a matching subject is not enough); restates the goal; infers first, with a basis for each inference; separates this job's facts (`instance`) from the class of jobs; finds the owner's generality (Decision: [0099](../decisions/0099-owner-owns-generality.md)); detects related processes and reads `recipes/plans/` (Decision: [0102](../decisions/0102-process-plan-location.md)); records `discovery` (below); rates `approach` and `software` (below) | schema (the ratings' approval, which always waits, is its one owner question) |
| `guide` | approach quick | Adopts a listed guide as it is, adapts one (a new id, its changes listed) or writes one, from the guides' texts in `catalog.guides`; the artifact `guide` publishes to `guides/<run slug>.md`, a project document once approved | schema; `baton guides check --artifact guide`; human ("Use this guide?") |
| `research` | approach standard, complex | Finds how the work is usually done; adds `researched` ledger entries with sources; compares ways to do each choice that shapes the process; asks the owner (`blocked`) and records their decision | schema |
| `shape` (group, at most 3 iterations) | approach simple and above | `design` makes the process in plain terms, using `static/patterns.md`; `audit` (a different vendor) judges it against `static/readiness.md` and the patterns | design: schema; `baton recipe check-guesses --result` (@10). audit: findings (block on critical, high); human (approach standard, complex, or software simple or engineered) |
| `generate` | approach simple and above | Writes the package to `recipes/drafts/<run slug>/` with its `scope` and `parent`, the final ledger beside it, and a plain-language walkthrough; for an engineered program, everything but the program and its examples | schema; `baton plan`; `baton recipe check`; `baton programs test --require-examples --allow-unbuilt`; review (approach complex, or software simple or engineered; @11 also checks each prompt against its schema) |
| `example_plan` | software engineered | A person's step: with the Director, the owner hears what examples are for (`static/examples_guide.md`) and any earlier request of theirs for help, chooses for each engineered program how many examples they supply and how many are drafted, is warned when they supply fewer than three, and has their files attested and bound to the role `examples` | schema |
| `examples` | software engineered | Copies the owner's files byte for byte into each engineered program's `examples/`, writes JSON only from what the owner stated, drafts the rest, each with `about.json`; writes no code | schema; `baton programs examples --run`; human ("Build the programs to these examples?") |
| `build_programs` (group, one instance per engineered program, one at a time, at most 3 iterations) | software engineered | `implement` (a vendor other than `examples`'s, examples protected) writes the program to its examples and locks its packages; `review` (a vendor other than `implement`'s) checks it against its contract with `static/program_review_rubric.md` | implement: schema; `baton programs test --program {{ item.program }} --repeat 2 --require-examples`; `baton recipe check`. review: findings (block on critical, high) |
| `accept` | approach simple and above | The owner reads the walkthrough, and each engineered program's result (`steps.build_programs.outputs`), and decides | schema; human |

The requirements ledger carries every requirement, assumption and decision from `profile` to `generate`, so no step relies on a summary: each entry has a `scope`, a `status` (`confirmed`, `researched`, `inferred`, `open`, `excluded`) and a `basis`, and a worker may never promote its own `inferred` entry to `confirmed`. `baton recipe check` enforces the mechanical rules (§5.3). The builder never vendors: after `accept` the Director asks the owner and runs `vendor` on the draft (Decision: [0096](../decisions/0096-vendor-after-accept.md)), and a vendored recipe is never edited in place (Decision: [0097](../decisions/0097-builder-never-edits-vendored.md)). Scenario testing waits for `baton simulate` (Decision: [0098](../decisions/0098-no-scenario-testing-yet.md)).

**Ratings (recipe-builder@4 to @7).** `profile` rates two axes, each with a reason the owner reads when approving them (§5.5):

- `approach: [quick, simple, standard, complex]` (version 5; version 4 has no `quick`): how much process the builder adds. `simple` to `complex` are the same three sizes as version 3's levels, adding the same steps and gates. `quick` builds no process: only `guide` runs after `profile`, and a quick run (`quick-run`, above) then produces the document. The profile schema requires `guide_choice` and `software: none` with `quick` (Decision 0162, item 3; `applies_to` joins axes with OR, so the rule is the schema's), and `guide_choice: null` otherwise. A choice that shapes the process makes it at least `standard` (the profile schema enforces it).
- `software: [none, simple, engineered]` (version 6; versions 4 and 5 have no `engineered`): the most software the builder may write for the process, a ceiling the owner sets (Decision 0155, item 2). `simple` is one-file standard-library scripts (Decision 0162, item 4); `engineered` adds programs built to the owner's examples (below; Decision: [0164](../decisions/0164-builder-engineered-tools-details.md)). `profile` recommends `simple` when the idea shows rule-like work (calculating, converting, matching, recording), otherwise `none` (0162, item 7). At `simple` the owner approves the design and the package is reviewed, whatever the approach.

In version 5 `approach` is marked `confirm_lowest`, so every pair of ratings waits on the owner's approval (§5.5), and `profile` has no human gate of its own: that approval is the one question at `profile`, confirming what the process should do and the recommended approach together; rejecting it sends `profile` back with the owner's note (Decision 0163, item 1). In version 4, `approach: simple` with `software: none` applies at once, as a `simple` build of version 3 did, any other pair waits, and `profile` asks its own "Is this what the process should do?".

**Step design (recipe-builder@4).** The design splits the process until each stage has one kind of work, one doer and one output that can be checked; a stage that both interprets open-ended material and applies rules becomes two, interpret then enforce (`static/patterns.md` shapes 8 and 9). Each stage in `design_out.json` records:

- `traits {rules, input, repeatable, effect, result, check, basis}` (Decision 0162, item 1): whether complete rules can be written for every input in scope (`complete`, `partial`, `none`), its input (`structured`, `open`), whether the same input must give the same result (`required`, `not_required`), its effect (`none`, `reversible`, `irreversible`: it spends money, changes something others depend on, or cannot be undone), whether a correct result can still be wrong about the world (`certain`, `uncertain`), and how its output can be checked (`mechanical`, `source`, `judgment`), with a one-line basis;
- `done_by`: `program`, `automatic_check`, `person` or `ai`, the simplest means that can do it, software before an AI worker (shape 10);
- `acceptance {kind, what}`: what the check establishes (`format`, `rule`, `source`, `judgment`); the schema refuses `format` for a stage with an effect or an uncertain result;
- for a `program` stage, `program {id, does, input, output, reach, examples}`, at least one example `{name, input, files?, expected, artifacts?, says}` drafted from the owner's words (Decision 0162, item 9); only a program stage has one;
- for an `ai` stage whose rules are complete and input structured, or that must repeat, `executor_choice {could_be, reason, gives_up, would_cost, ledger_id?}`, `reason` being `ceiling`, `owner_choice` (with the owner's confirmed ledger entry) or `over_budget` (Decision 0155, item 3); only an AI stage has one;
- for each stage a person does and each with an owner decision, `delegation {risky, reason}`, `risky` being required when the effect is irreversible (Decision: [0161](../decisions/0161-ai-delegates.md), item 6). The marks enter the generated recipe when `2026-11-ai-delegates` gives Baton a way to act on them.

The program budget (Decision 0155, item 4) is: one entry command, inputs in and outputs out, no service kept running, no state beyond what it declares, one effort band, testable from worked examples; at `software: simple` also one file, the standard library only, no network and no secrets. At `software: none`, a stage software could do goes to another doer with reason `ceiling`, and `design` sends one `rating_signal {axis: software, suggested: simple}` naming those stages (Decision 0162, item 6); the runtime joins any further signal into the same pending owner decision (§5.5). A stage existing software could do is a discovery record, done another way (0162, item 2); for a process made to run elsewhere, the design records traits and the recommended doer for each of its steps and plans no program for them (0162, item 8). The design document shows each program with its examples, each AI stage a program could do with both sides of the trade, and the delegation marks. `static/readiness.md` checks 21 to 27 (all high) make the audit send back a design that breaks any of this.

**What `generate` writes for a program stage (recipe-builder@4).** `programs/<id>/<id>.py` (one file, the standard library only, reading the inputs file and writing `output.json` and its artifacts), `program.yaml` (`runtime: python >=3.10`, `entry: ["python", "{program}/<id>.py", "{input}", "{output}"]`, the design's `reach`), an empty `requirements.lock`, each of the design's examples as `examples/<name>/` (§5.9), and a step naming the program, with an owner's approval before any program that spends money or changes something others depend on. It runs `baton programs test --require-examples` itself, fixing the program and never an approved example, and the gate runs it again. The package review (always at `software: simple`) checks that each script does what the design says, uses only the standard library, touches only what it declares, and keeps the approved examples. The walkthrough lists each program (what it does, what it needs installed, what it may touch) and each AI step a program could do, with what a program would have given and cost and why it was not used, and marks the steps that are risky to delegate. The vendored draft brings its programs to the owner for approval like any recipe's (§5.9).

**Engineered programs (recipe-builder@6;** Decisions: [0155](../decisions/0155-recipe-builder-builds-software.md), [0164](../decisions/0164-builder-engineered-tools-details.md)**).** At `software: engineered`, `profile` recommends `engineered` only when the idea shows rule-like work with exceptions or real data formats, and says what it asks of the owner (real examples, more decisions, upkeep when the work changes); from recipe-builder@14 the reason also names the steps it thinks would be programs and says, in the owner's terms, that a program is one step of the process being built, run every time the process runs, and that its examples are what goes into that step and what should come out, not samples of the process's work (Decision [0200](../decisions/0200-example-guidance.md)). A program stage's `program` gains `kind` (`simple` when absent; `engineered`, which the audit allows only at that rating, readiness check 28, since the schema cannot see the run's ratings). An engineered program has no drafted `examples`; it carries `contract {input_schema, output_schema, packages [{name, why}], budget_reason, size_reason?}`, `in_out` (one line in the owner's terms of what goes in and what comes out each time the process runs it, which the design document gives first; the schema requires it for an engineered program and refuses it for a simple one, and readiness check 30 judges it; Decision: [0200](../decisions/0200-example-guidance.md)) and `examples_needed` (at least three `{name, what, awkward}`, one awkward; check 29). `generate` writes its `program.yaml`, its empty lock, its step and `programs/<id>/contract.json` (§5.9), but not the program or its examples, so the draft loads with `program.unbuilt` and `generate`'s `programs test` gate passes `--allow-unbuilt`. Then the recipe declares a project input role `examples` (`many`, optional), and two steps run at `software: engineered` only:

- `example_plan`, a person's step (`human_judgment`): it first frames the ask (recipe-builder@14; Decision 0200): the Director reads out `static/examples_guide.md` in the owner's words (a program is one step of the process, run every time it runs; an example is what goes into that step and what should come out, not a sample of the whole process's work; small, real, one rule each; what awkward means; where real inputs come from) and each program's `in_out`, and reads the owner's words on their earlier approvals (`steps.profile.approvals`, `steps.shape.approvals`, §5.2), leading with help when one asked for it. Then, for each engineered program, how many examples the owner `supplied` and how many are `drafted`. The Director asks for at least three good examples of the owner's own, one awkward; an owner who supplies fewer is warned plainly that the program is then more likely to differ from what they expect, and may go ahead (the schema requires `warned: true` and their `owner_words` when any are drafted). Their files go under `examples/<program>/<example>/` in the project, are attested with their words and bound to `examples` in one binding (§13.3, Decision 0164, items 1 and 2).
- `examples` (workspace write): copies each owner's file byte for byte into `programs/<id>/examples/<name>/` (`inputs/`, `expected/`), writes `input.json` and `expected.json` only from what the owner stated, drafts the missing examples, and writes each example's `about.json`; it writes no code. Gates: schema (at least three examples per program, one awkward); `baton programs examples recipes/drafts/<run slug> --run {{ run.id }}` (§5.9); human, "Build the programs to these examples?", rejecting it sends the step back with the owner's note.

`generate` lists the engineered programs to build in `engineered_programs [{program, title}]`, the source of the `build_programs` group: one instance per program, `concurrency: 1`, `repeat_until` its `review` passes, `repeat_from: implement`, `max_iterations: 3`. `implement` (shell, file write; `independence: {from_step: examples, level: different_vendor}`, a top-level ancestor of the group; `protect` on `recipes/drafts/**/programs/*/examples/**` with `on_violation: fail`) writes the program to the contract and its examples, locks only the named packages with hashes (`uv pip compile --generate-hashes`, which needs the network: the vocabulary has no network capability, so a worker without it returns `blocked`), may add its own tests in the program's `tests/`, and returns each example passed in the owner's terms, what the program needs and what it touches. Its gates run `baton programs test --program {{ item.program }} --repeat 2 --require-examples` (§5.9; `item` in a gate command, §9.1) and `baton recipe check` (the budget). `review` (a vendor other than `implement`'s) checks the program against its contract (`static/program_review_rubric.md`: does what the contract says, touches only what it declares, only the named packages, the awkward case handled by a rule and not by recognising it, nothing kept running, one job). At the iteration limit the owner chooses (§13.3): `retry` with a note; simplify, by revising `generate` with their words (it does the stage another way, with its `executor_choice`, and leaves the program out of `engineered_programs`), after which `example_plan` and `examples` are stale and confirmed unchanged, and the group re-expands without that program (Decision 0164, item 7); or `abandon` the instance and then the run. `accept` depends on `examples` and `build_programs` as well as `generate` (a skipped step or group counts as satisfied) and takes `steps.build_programs.outputs`, so the owner sees each program's result. A later run from a base recipe marks each engineered program `base: unchanged | changed | new`; `generate` copies unchanged ones and lists only the others, and its gate reruns every program's examples (item 9).

**The owner's documents (recipe-builder@7;** Decision: [0173](../decisions/0173-builder-context-and-locks-details.md)**).** The recipe declares a second project input role, `context` (`many`, optional): documents of how the owner works now (a procedures manual, a checklist, an earlier process, notes of lessons learned), bound when the run starts like any role (§8.6, Decision 0142). `profile`, `research` and `design` take `project.context` as an optional input; no other step does. The profile prompt reads them as evidence of how the owner works, never as a specification unless the owner says so (then a `confirmed` ledger entry with their words); where a document and the idea disagree, the idea is the owner's current word, recorded as an `open` entry. Research compares usual practice with what the documents show; the design keeps what works in them unless the profile or research gives a reason not to, and its `summary` and design document say what it kept, what it changed and why. A project's pinned `recipe-builder@6` keeps its behavior (§5.8).

**Tiers per step (recipe-builder@8;** Decision: [0181](../decisions/0181-first-use-feedback-routing-and-answers.md)**).** Only the steps that need judgment ask for `strong`: `profile`, `research`, `shape`'s `design` and `audit`, the programs' `review`, and `generate`'s package review. The steps that transcribe or follow a design the owner approved, which a review then checks, take `standard`: `guide`, `generate`, `examples` and the programs' `implement`. `@7` is kept as a frozen copy for projects pinned to it (§5.8).

**Step effects (recipe-builder@9;** Decision: [0182](../decisions/0182-assessment-grading-put-back-budget.md), item 5**).** Each step declares what it may change (§5.1): `profile`, `guide`, `shape`'s `design` and `audit` and the programs' `review` `effect: none`, and all but `guide` `repeatable`; `generate`, `examples` and the programs' `implement` `effect: reversible` (they change only files in the project, kept in git). `research` (it searches the web) and the person's steps declare none. `generate` declares effects in the recipes it writes, where they are clear. `@8` is frozen in `tests/fixtures/recipes/recipe-builder-v8`. `software-feature@2` declares the same way: `triage` and `requirements`, `design`, `plan` and `code_review` `effect: none` (all but `triage` `repeatable`), `implement` `reversible`; `@1`, which declares none, keeps its behavior.

**Asking, not guessing (recipe-builder@10;** Decision: [0186](../decisions/0186-builder-asks-not-guesses.md)**).** A choice that is the owner's is asked, never guessed. Found in run `r_20261119_ee96` (`@7`): a design guessed five choices that change the stages, listed them in its document and passed; the audit failed it (readiness checks 17 and 20) and the group's last round was spent. The stages do not name the ledger entries they rest on, so the rule is drawn on the entry's kind: `design` has a script gate, `baton recipe check-guesses --result` (§5.3), that fails a completed design while any `decision` entry in its ledger is `inferred`, whichever step wrote it, and tells the worker to return `blocked` with a question for each (§7.2). A smaller guess (an inferred assumption or requirement) passes; the design asks the owner to confirm it with `questions_for_human` on its `completed` result, which hold nothing up (Decision: [0184](../decisions/0184-answers-outside-a-blocked-step.md)). The prompt says it beside the ledger rules: when the owner has answered, the entry becomes `confirmed` with their words; something for the owner to confirm is a question, never a section of the document. The audit and its rubric are unchanged; checks 6, 17 and 20 still judge whether a guess matters, a decision written down as an assumption included. `@9` is frozen in `tests/fixtures/recipes/recipe-builder-v9`; a run keeps the version it started with.

**Prompts checked against their schemas (recipe-builder@11;** Decision: [0190](../decisions/0190-recipe-contract-checks-placement.md)**).** A step whose prompt asks for what its output schema forbids, or whose schema requires what its prompt forbids, can't be passed by an honest worker. Found in run `r_20261119_ee96` (`@7`): research's prompt told it to return `blocked` with the owner's choice still open, while the schema required every `before_design` record to be `decided`; each schema was satisfiable on its own. The package review rubric has a row for it (`high`): a prompt that requires what the schema forbids or forbids what it requires, and a rule the prompt states (a disposition, an answer, an evidence rule, a result status such as `blocked` with questions) that no output the schema accepts can meet; the finding names both files, and an output that validates only by inventing an owner's answer does not meet the rule. It is the package review's and not `audit`'s, because `audit` sees the design before any prompt or schema is written. The review keeps its scope (approach `complex`, or software `simple` or `engineered`), so a simpler build without software is not checked by it; the loader's `schema.no_instance` warning (§5.3) covers a schema that contradicts itself in every build. `@10` is frozen in `tests/fixtures/recipes/recipe-builder-v10`.

**Rounds that amend, and the owner's word checked (recipe-builder@12;** Decisions: [0192](../decisions/0192-loop-rounds-carry-the-previous-work.md), [0193](../decisions/0193-loop-rounds-details.md)**).** Found in run `r_20261119_ee96` (`@7`): round 5's design got the audit's findings but not the design they named, rebuilt it, and the audit reopened four settled findings and raised seven new ones; and five of the six points the owner was asked to confirm (finding F33) restated his own brief, which the audit never saw. Every version gets the first fix from the runtime: a step that runs again starts from its previous round (`previous_round`, §7.1). `@12` adds the rest. The design prompt says to amend `previous_round`, keeping the stage ids and headings findings name. The audit also receives `previous_design` and `previous_document` (`group.previous_iteration.steps.design`, §5.2) and the designer's evidence: `profile` (required), `research` and `context`. The ledger (every schema that carries it) has the status `stated`: the owner said it in an input, with `source` naming the input and `quote` the owner's exact words there (both required by the schema when `stated`). The audit finds each quote in its input and treats a matching entry as the owner's word, as a `confirmed` one; a quote it cannot find is a `high` finding. `baton recipe check` and `check-guesses` (§5.3) accept a `stated` decision with its input and quote as the owner's, and treat one without them as a guess.

**Questions in two levels (recipe-builder@13, fit-check@6, quick-run@2;** Decision: [0198](../decisions/0198-layered-questions.md), item 9**).** These three prompts spelled out the question shape (`{id, ask, why, best_guess?, options?: [{id, label}], …}`), which would contradict the packet's result rules once every question carries a `brief` and every option a `means` (§7.2). Each now points to the instructions' result rules instead, and recipe-builder's `design` says what its briefs must explain to an owner who knows neither Baton nor process design: what the choice changes in the process they will run, each option with an example from their work, what each costs, and why one is recommended. `recipe-builder@12`, `fit-check@5` and `quick-run@1` are kept as test fixtures. `project-review` and `software-feature` only name `questions_for_human` and are unchanged.

Recipe builder still generates one-axis recipes (`levels`); generating axes is a follow-up after eng-process (Decision: [0147](../decisions/0147-tailoring-axes-details.md)).

**Implementation discovery (recipe-builder@3).** The owner may know the outcome without knowing how it could be done. The builder identifies material unresolved implementation choices; signals such as recurrence, integrations, durable records, approvals, regulation and bulk data identify *questions*, never a technology (no keyword selects a target). Each choice is a `discovery` record `{id, question, signals?, target_status, named_targets?, timing, timing_reason, graph_effect?, status, comparison?, decision?, generated?}` that `profile` creates, `research` and `design` carry, and the ledger file (`recipes/drafts/<slug>.ledger.json`, now `{ledger, discovery}`) keeps. `target_status` says how the owner named a target: `firm_constraint` (settled, never compared away), `preference`, `example` or `none`. `timing` is:
- `before_design`: the choice changes the stages, workers, deliverables or checks, so it is researched while the process is being authored and the owner decides it before the affected design. `research` fills `comparison` (criteria tied to the requirements; options of any kind, existing products, frameworks, standards, manual procedures or custom work, each with what building the process would need and its sources and the date each was read; exclusions; uncertainty; a recommendation), returns `blocked` with one structured question per choice, and, when the owner's confirmed answers arrive (`prior_feedback.answers`, recorded by the runtime), sets `status: decided` with a `decision` entry in the ledger (`kind: decision`, `confirmed`, with the owner's words). A choice that shapes the process makes the work at least `standard`: the profile's schema rejects `simple` alongside it, so research is reachable (a skipped step is never dispatched). The research and design schemas refuse an unanswered choice, so a shaping choice discovered later returns through `blocked` and a revision of research, never by adding stages.
- `in_generated_recipe`: one process shape accommodates the alternatives, so the generated recipe researches the options for each job, has the owner decide, and hands the choice to the stages that use it. The design names them in `generated {research_step, decision_step, consumers}` and `generate` writes them as ordinary steps (research, then a `human`-gated decision, then the consumers, each taking the decision as a required input); the walkthrough says when the owner will choose. `profile` recommends an existing recipe only if its own steps would do the discovery the job needs. Whether the target is a run input or part of the agreed scope follows the owner's chosen generality (Decision: [0099](../decisions/0099-owner-owns-generality.md)).
- `settled` and `not_needed` records carry only their reason. At least one record is always returned, so discovery cannot disappear silently; a small, settled job gets one line and no comparison.

`baton recipe check --require-discovery` (§5.3) enforces the form mechanically; `audit` (rubric checks 16 to 20) judges relevance, adequacy and timing. A recommendation is never the owner's choice, and a deliberate `in_generated_recipe` record is a settled requirement of the process, not an `open` entry the ledger check would stop. Excluded: an engine directory, built-in exporters, operating external systems, a universal preferred target, new SME subjects, dynamic recipe rewriting. Decision: [0141](../decisions/0141-implementation-discovery-timing.md); change: [2026-11-recipe-implementation-discovery](../changes/2026-11-recipe-implementation-discovery.md).

**`fit-check`** keeps itself to minutes, or it defeats its purpose. It is version 5 (version 2: the profile gained `assumptions`; version 3: `assess` takes the optional `catalog.summaries` input and a `fits` verdict names the existing recipe that covers the idea, as `recipe: {id, version}`, or `null` when none does; version 4: the optional `context` run input, a short text summary of an existing project the idea is about, written by the Director and never read from files by the worker, Decision: [0134](../decisions/0134-fit-check-takes-optional-project-context.md); version 5: it assesses the *work the owner asks for*, and `operations_engine` becomes the general `not_recommended`, Decision: [0140](../decisions/0140-fit-check-assesses-requested-work.md). A published version is never edited in place, §5.8, so a project's pinned `fit-check@4` and its recorded `operations_engine` verdicts keep their meaning), and `init` vendors it (§11.6):
1. **`describe`:** a worker establishes what work is being asked for and profiles one unit of *that* work. `scope` has a `kind` (`developing_a_process`, `executing_a_process` or `other_work`), a `statement`, and an optional `target`: where a developed process will run or be used (a workflow engine, a BPMN or CMMN model, a set of procedures, templates and software). The target describes the deliverable; it is never scored, so a finished process's volume, speed, inference needs or dedicated environment cannot disqualify the project that develops it. `work` holds frequency, judgment, dependent reasoning, handoffs, duration, participants and sign-offs, record value, and latency, integration and bulk-processing demands. **It infers first** (Decision: [0029](../decisions/0029-fit-check-infers-first.md)): it fills the profile from the request as far as it reasonably can, lists each inference under `assumptions` (`{field, value, basis}`) for the Director to confirm, and asks only about what it cannot infer, as structured questions (§7.2) in the owner's terms; a clear request needs none. The recipe's own words ("scope", "dependent reasoning", "bulk processing") are internal. A request that holds distinct work (building a process *and* running it, setting up a business *and* running it) is never forced into one profile and never silently narrowed: the worker says so (`status: blocked`, one question offering the parts as options), and the Director suggests framing it (§11.6).
2. **`assess`:** scores the profile against a fixed rubric (static file in the recipe), one reason per row, each stating which way the row leans and whether it rests on a `stated` fact or an `assumed` one:

   | Row | Leans Baton | Leans against Baton |
   |---|---|---|
   | coordination | Several workers or people, handoffs, sign-offs, consistency across steps | One worker, one short step, nothing to hand off |
   | dependent_reasoning | Later work depends on earlier reasoning that should be checked | Little reasoning, or independent pieces |
   | recurrence | Each occurrence substantial and worth its own run | So many or so small that a run each costs more than it returns |
   | duration | Minutes to days | Seconds; latency matters |
   | record | A repository record is a benefit | Needs live integration, uptime or bulk processing a run cannot supply |

   Frequency and duration are signals, never standalone cutoffs. Output: `verdict` (`fits` \| `fits_per_occurrence` \| `not_recommended`), `assessed_work` (which work was scored), reasons tied to rubric rows, and a concrete next step. `not_recommended` carries an `alternative` (a script, asking an assistant directly, an existing tool, a manual procedure, an operations engine) and, for work that was to be executed, may carry a `development_offer`; neither appears with another verdict.
3. **Human gate** on the verdict, with its own labels ("That verdict sounds right" / "I don't think that's right", §13.8). Next steps by verdict:
   - `fits`: an existing recipe that covers *all* the assessed work, or recipe authoring (§15.3) when none does. Missing recipe coverage, or a deliverable `software-feature` does not produce, is never a negative verdict, and `software-feature` is not forced onto work it does not cover.
   - `fits_per_occurrence`: each occurrence fits and is substantial, and something external starts the runs: a recipe plus an external scheduler that calls `baton start` for each occurrence. A scheduler does not make unsuitable execution fit.
   - `not_recommended`: the `alternative`. Accepting the verdict does not select the replacement project: developing a suitable process or system is a separate goal the Director confirms with the owner (§13.8) before anything starts, and adoption stops (§11.1).

**`software-feature`** is the §5.1 recipe exactly, shipped with working prompts and review rubrics. Its slice acceptance is a judge (Decision: [0030](../decisions/0030-slice-acceptance-judge.md), found in Phase 16): in the original example `accept` had no gate, so a person answering `accepted: false` still passed the slice; with the human gate in `repeat_until`, rejecting it starts the next iteration at `implement` with the owner's note.

Because it is small, `fit-check` is also the builder's first end-to-end recipe: with the `manual` adapter it is the Phase 4 toy run, and with an API worker it is the first real run in Phase 5.

**`project-review`** (Decisions: [0150](../decisions/0150-project-review-opt-in.md), [0152](../decisions/0152-project-review-details.md), [0157](../decisions/0157-project-review-starts-as-a-run.md)) is project guidance the owner chooses, never built in: a short run, repeated whenever the owner wants another, that reads the project's state and recommends. Its one step, `recommend`, declares `proposes_runs` (§5.1) and returns `baton:proposals`; its inputs are `project.summary` and `catalog.summaries` (§5.2), the owner's question (`run.inputs.words`, optional) and two optional roles, `project_plan` (the charter or plan) and `decisions` (`many`), so a review of a project that has them is grounded in their content. Each recommendation is a recipe with its inputs or a fit check (a quick run is not proposable yet), may `bind` project documents, and may carry `position {rank, reason}` and `waits_on [{on, reason}]`: a suggested order, shown in its process plan and never enforced (§11.6). Existing work outside Baton is never a proposal (adoption is §11.1); a review may say so in its reasons. It is in the catalog and vendored by name with the owner's words (`vendor project-review --note`, §13.3), and is specializable with `recipe-builder` like any recipe.

**`spreadsheet-reconcile`** (Decision: [0160](../decisions/0160-tool-steps-ship-spreadsheet-reconcile.md)) is the first shipped recipe with a program (§5.9). The owner binds two CSV files as the roles `before` and `after` and names the key column (`run.inputs.key`; `purpose` optional). `compare` is done by the program `csv_diff` (standard library only, an empty lock, `reach` none): it outputs the counts (`rows_before`, `rows_after`, `added`, `removed`, `changed`, `unchanged`, `columns_added`, `columns_removed`, `changed_by_column`) and the artifact `differences` (CSV: `change, key, column, before, after`), and refuses, with a plain reason on its error output, a table without the key column, with an empty key or with a key twice. `explain` (an ordinary worker: `structured_output`, `long_form_writing`) turns them into a `summary`, `highlights` and `questions`, plus a Markdown `report`, behind a human gate. Being in the catalog, framing and project review may propose it; choosing its part approves its program, which the part's `next` describes in the owner's terms (§11.6).

**Planned `eng-process` recipe:** the proposed engineering workflow preserves eng-process phases and checkpoints using Baton state, handoff and worker machinery. It does not require the eng-process CLI or duplicate authoritative process-state files. Engineering deliverables remain project artifacts. The remaining process policy and implementation are proposed in [2026-11-eng-process-recipe](../changes/2026-11-eng-process-recipe.md). Decision: [0138](../decisions/0138-eng-process-uses-baton-machinery.md). Medium/large plan review is blocking; code review is advisory, with vendors selected through worker profiles. Decision: [0139](../decisions/0139-eng-process-review-policy.md).

**Guidance documents** (Decisions: [0145](../decisions/0145-quick-runs-through-recipe-builder.md), [0163](../decisions/0163-quick-runs-details.md)). A guide is harness-neutral Markdown that tells a worker how to produce one document well enough to use, for a quick run instead of a full process. Its front matter has `format: baton-guide/1`, `id` (the file name), `version`, `title`, `description` and `produces` (what the run returns); its body has four sections: `## Purpose`, `## What to produce`, `## What good looks like` and `## What to ask the owner`. The check is in §5.3. Guides ship under `examples/guides/` beside the recipe catalog: `lean-business-plan`, `marketing-plan`, `standard-operating-procedure`, `project-charter` and `decision-record`; more are added from real use. A project keeps its own under `guides/` (`guides copy` names the file by the id; recipe builder's quick path publishes `guides/<run slug>.md`). `guides()` lists both (§13.1), and `catalog.guides` gives a step the same listing (§5.2). A guide is a recipe input, not a new concept (§2): a run uses a project's guide as a project document bound by role (§8.6), so a shipped guide is first copied into the project with the owner's attestation (`guides copy`, §13.1).

**`quick-run@2`** (Decisions: [0145](../decisions/0145-quick-runs-through-recipe-builder.md), [0163](../decisions/0163-quick-runs-details.md)) dispatches a guide to one worker, so a part of the project that does not deserve a full process still gets an accepted deliverable with provenance, needing no attestation. Run inputs `title` and `request` (the owner's words); roles `guide` (required, `text/markdown`) and `context` (optional, `many`). Its one step, `produce`, has `workspace: none` (what the run used is exactly what was bound), returns `summary`, a `checklist` of the guide's "What good looks like" with how each point is met, and `assumptions`, and the artifact `deliverable`, one Markdown document published to `{{ paths.documents }}/{{ run.slug }}.md` (`paths.documents` defaults to `docs`, §10.4). Gates: schema, then one human gate ("Is this good enough to use?"); rejecting it retries with the owner's note, within `max_attempts: 3`. No triage, research or review. The worker asks the owner, through `blocked` questions (§13.8), only what the guide's "What to ask the owner" needs and the request and context do not answer. Once approved, the deliverable is a project document (§10.4) that later runs, quick or full, bind by role.

### 5.8 Identifiers

Ids name **roles, never positions**. Recipes and plans change over time; an id that encodes order or sequence gets renumbered or reused, and history then attaches to different work. Every rule below exists to keep provenance unambiguous across recipe versions and plan revisions.

- **Step ids** are readable role names (`design`, `code_review`), unique across the whole recipe including groups. The loader rejects positional ids (`step.positional_id`): a positional word (`step`, `stage`, `phase`, `part`, `task`) followed by digits as the whole id or its first segment (`step1`, `phase_3`, `step01_design`); `s` or `p` followed by digits as the whole id (`s2`, `p_3`); or any id ending in `_<digits>` (`review_2`). Role names that merely contain digits (`oauth2_setup`, `s3_upload`) are fine. Readability matters because ids appear in references, step paths, records and the Director's explanations; opaque ids would make recipes hard to author and review.
- **A retired id is never reused** for a different step in a later recipe version. The lockfile records, for every vendored recipe version, its step ids and a per-step signature (kind step/group, enclosing group, output schema hash, required capabilities). When a recipe is vendored or upgraded (§14.2), the runtime compares against all recorded versions and flags: a kept id whose signature changed; an id that was retired and now reappears. Each flag needs an owner decision, recorded with the vendoring.
- **Anything aggregated across runs keys on the qualified id** `<recipe_id>@<version>/<step_path>`, never the bare id: review statistics (§9.2), process statistics and lessons (§12.4), crosswalk targets (§11.3). Inside a run, the run's pinned recipe version and hash (§14.2) qualify every id.
- **`foreach` instance ids are assigned by the runtime**, never by workers. At first expansion each item gets an opaque random token (e.g. `x7f3a9c2`), recorded in `group_expanded`; it is not derived from order or content. Groups without `foreach` get one too. The item stored for an instance (what `item` resolves to) carries its id; change detection compares items without it. The source step's item schema must declare `id` as an *optional* string property and must not require it (`group.foreach_items_need_id`, `group.foreach_id_required`). When the source step is revised, its packet includes the previous items with their ids; the worker echoes the id of every item it keeps (changed or not) and omits `id` on new items. Intake rejects an unknown or duplicated id (an id on the first expansion is unknown). People see item titles; the board shows the title with the id.
- **Attempts and iterations** (`attempt-1`, `i1`) are ordinal by nature: append-only, never renumbered or reused, so their order is their meaning.

### 5.9 Programs in a recipe

A **program** is a script the recipe ships that does a step with no model (Decisions: [0154](../decisions/0154-tool-steps.md), [0156](../decisions/0156-tool-steps-details.md), [0158](../decisions/0158-tool-steps-no-python-download-scratch-cwd.md)). A step names it in place of `requires` and `prompt`; its inputs, output schema, artifacts and gates are declared as for any step, and its output and artifacts feed later steps in the same way.

```yaml
- id: backtest
  title: Test the strategy against past prices
  depends_on: [parameters]
  program: backtest                       # programs/backtest/ in this package
  workspace: none                      # must match the program's reach.workspace
  inputs:
    - { name: parameters, from: steps.parameters.output, required: true }
  output_schema: schemas/backtest_out.json
  artifacts:
    - { name: trades, required: true, media_type: text/csv }
  gates: [ { type: schema } ]
```

The program lives in `programs/<id>/` (§4.2), so it is vendored, hashed and pinned with the recipe: a changed program file is a changed recipe (§15.2). `programs/<id>/program.yaml` says what it is:

```yaml
id: backtest                           # the folder's name
description: Runs a strategy over a price history and reports its trades and returns.
runtime: { kind: python, version: ">=3.11" }
entry: ["python", "{program}/backtest.py", "--input", "{input}", "--output", "{output}"]
dependencies: { lock: requirements.lock }
reach: { workspace: none, network: false, secrets: [] }
```

- **`runtime`**: the kind (only `python` for now) and an optional version specifier (comma-separated clauses such as `>=3.11,<3.14`).
- **`entry`**: the command, one word per item; no shell runs it. Its first word is a bare command name found in the program's environment. The only placeholders are `{input}` (the inputs file), `{output}` (the directory the program writes `output.json` and its artifacts into; required), `{program}` (the program's folder; the program runs in a fresh scratch folder, never in its own, Decision 0158) and `{workspace}` (only when `reach.workspace` is not `none`). A word `{program}/<path>` must name a file in the program's folder.
- **`dependencies.lock`**: a requirements file in the program's folder with every dependency at one exact version with its hashes, as `uv pip compile --generate-hashes` writes it. Nothing else may appear: no options, no editable or URL requirements. An empty lock is a program that needs only the standard library.
- **`reach`**: what the program may touch: its workspace mode (the step's `workspace` must match it), whether it reaches the network, and the names of the secrets it needs. It is shown to the owner at vendoring and recorded; §15.2 says what is enforced.

The loader rejects: an unknown program (`program.unknown`); a `program.yaml` whose `id` is not its folder (`program.id_mismatch`); a runtime other than `python` (`program.unknown_runtime`) or a malformed version (`program.bad_runtime_version`); an entry whose first word is a path or holds a space (`program.bad_entry_command`), with an unknown placeholder (`program.unknown_placeholder`), without `{output}` (`program.entry_needs_output`), or passing `{workspace}` with no workspace reach (`program.workspace_placeholder`); a step whose workspace differs from its program's (`step.program_workspace_mismatch`); a secret name that is not letters, digits and `_` (`program.bad_secret_name`); a missing lock or entry file (`file.missing`, or `file.outside_recipe` for a path leaving the program's folder); and in the lock, a requirement not pinned to one version (`program.unpinned_dependency`), one with no sha256 hash (`program.unhashed_dependency`) or an option line (`program.lock_option`), each located by its line. A malformed `program.yaml` is `recipe.missing_key`, `recipe.unknown_key` or `recipe.invalid_value`. A folder in `programs/` that no step names is a warning (`program.unused`).

**A program ships worked examples** (Decision: [0162](../decisions/0162-builder-step-design-details.md), items 5 and 10). Each is a folder `programs/<id>/examples/<name>/`, hashed with the recipe like any program file:

```
programs/csv_diff/examples/price-change/
├── input.json             # the JSON inputs: { "key": "id" } (optional; {} when the program takes none)
├── inputs/before.csv      # each file input, named <input name>.<ext>
├── inputs/after.csv
├── expected.json          # what output.json must equal, as JSON
└── expected/differences.csv   # each artifact to compare byte for byte, named <artifact>.<ext>
```

A program that reaches the workspace may add `workspace/`, copied as its workspace for the example (else it gets an empty one). The loader rejects a malformed example (`program.bad_example`): a name other than lower-case letters, digits, `-` and `_`; a missing `expected.json`; a file that is not valid JSON or holds no object; an input given both in `input.json` and in `inputs/`; two files for one input or artifact; anything else in the folder. Example files are compared byte for byte, so a repository keeps git from converting them (`**/programs/*/examples/** -text` in `.gitattributes`; a project's vendored recipes are covered by `.baton/.gitattributes`, §15.1).

`baton programs test <package>` (§13.1) runs each program of the package on each example as a dispatch would: in the program's environment (built if needed, as `programs setup` does), under its constructed environment variables and through the program runner (§6.3), with an inputs file built from `input.json` and `inputs/` exactly as from a packet (Decision: [0159](../decisions/0159-tool-runs-env-inputs-build-outputs.md), item 2) and only the expected artifacts declared, so any other file the program leaves fails the example. `output.json` must equal `expected.json` as JSON (a number is never a boolean; `1` equals `1.0`), and each `expected/<artifact>` must equal the artifact byte for byte. The report names the program, the example and the first difference (the JSON path, or the first differing line); nothing is recorded in any run. A program with no examples passes, unless `--require-examples` is given, as recipe builder's `generate` gate does (§5.7). A script gate's reduced environment passes `BATON_HOME` through, so the command builds environments in the runtime's Baton home. `--program <id>` tests one program; `--repeat <n>` runs each example n times, each run compared with the expected result, so a program must give the same result every time (Decision: [0164](../decisions/0164-builder-engineered-tools-details.md), item 10); `--allow-unbuilt` skips an engineered program not built yet, listing it.

**An engineered program** (Decisions: [0155](../decisions/0155-recipe-builder-builds-software.md), [0164](../decisions/0164-builder-engineered-tools-details.md)) is one recipe builder builds from the owner's examples (§5.7). It carries `programs/<id>/contract.json`, written from the design: `kind: engineered`, `does`, `input_schema`, `output_schema`, `reach`, `packages [{name, why}]`, `budget_reason` and, when it is over the size cap, `size_reason`; the loader refuses a malformed one (`program.bad_contract`). Each of its examples carries `about.json`: `source` (`owner`, `guided` or `drafted`), `awkward` (a case the owner considers awkward) and `from`, mapping each file copied from the owner (`inputs/<file>`, `expected/<file>`, `expected.json`) to the project path of the document it was copied from. A `guided` example, written by a spec expert from the owner's rulings (Decision: [0200](../decisions/0200-example-guidance.md)), also carries `rulings` (the ids of the owner's answers its expected result follows from, at least one) and `confirmed` (`{request, owner_words}`: the approval in which the owner confirmed it, in their own words); the other sources carry neither. A malformed one is `program.bad_example`. Until its entry file is written, an engineered program is *unbuilt*: the recipe loads with a warning (`program.unbuilt`), and `vendor` refuses it (`vendor.program_unbuilt`). A simple program's missing entry file stays `file.missing`.

`baton programs examples <package> [--run <run>]` (§13.1) checks each engineered program's examples: at least three, one marked awkward, each with `about.json`; for an owner's example, every file under `inputs/` and `expected/` listed in `from`, and each byte-identical (by sha256) to the document of that path the run last bound to the role `examples` (§8.6). Files a guided example's expert wrote are not listed in `from`; any it copied from a real file of the owner's are, and are proved the same way. It lists the drafted examples, the guided ones (already confirmed by the owner), and the owner's examples whose JSON was written from their words, for the owner's approval.

**The program budget's mechanical rules.** `baton recipe check` (§5.3) checks each engineered program: its `program.yaml` reach equals the contract's; every package the contract names is pinned in its lock; and its code (every text file in the program's folder except `examples/`, `tests/`, `program.yaml`, `contract.json` and the lock) is at most 600 lines, or the contract gives `size_reason` (Decision 0164, item 6). One entry command with inputs in and outputs out is the shape of `program.yaml` itself, and the program runner ends anything a program leaves running (§6.3). The rest of the budget is the audit's judgment.

**The owner approves programs with the recipe.** Vendoring a recipe that brings a program the project has not approved (new, or with different files from every approved version of the same recipe) returns `needs_owner` with a flag `{code: program, program, does, needs, touches, sha256, changed}` per program, in the owner's terms: what it does (its description), what it needs installed (the Python and the pinned packages) and what it may touch (files, the internet, the secrets it names); the owner's words approve it as for step-id flags (§14.2, `vendor --approved --note`). The lock entry of a recipe with programs records `programs {id: sha256}`, so an unchanged program is not asked about again. Recipes without programs vendor and lock exactly as before.

**A program step may wait** for a condition outside the run: a price reaching a level, a signed contract coming back, enough answers arriving (Decisions: [0154](../decisions/0154-tool-steps.md), item 5; [0165](../decisions/0165-waiting-steps-details.md)). Its program is then a *check*: it looks and reports, and is run again until the condition is met (§8.7).

```yaml
- id: price_reached
  program: price-check
  workspace: none
  wait: { until: 14d, every: 30m, on_expire: escalate }
```

- **`until`**: the longest wait, from the first check that found the condition not met; cut to the project's `waits.max` (default `30d`).
- **`every`**: how often a check is worth running, as advice for a scheduler; Baton enforces no interval.
- **`on_expire`**: `escalate` (default) or `skip`. With `skip` the owner may go on without the step when its wait ends: it is then `skipped`, which satisfies what depends on it, so inputs taken from it should not be `required`.

A check writes `output.json` with `met: true` or `met: false`. Met, the rest of the object is the step's output, checked against its schema, with its artifacts as usual. Not met, nothing else is kept. A missing or non-boolean `met` fails the check. Durations are `30m`, `12h`, `14d` and the like. The loader rejects `wait` on a step that is not a program step (`step.wait_needs_program`), a duration that is not positive (`step.bad_wait_duration`), and a waiting step with `workspace: write` (`step.wait_workspace_write`): a check may look but not change anything, and a write step would hold the working tree for the whole wait. Only program steps wait (Decision 0165, item 8).

A program step has one attempt unless it raises it with `max_attempts: <n>` (allowed only on a program step: `step.max_attempts_needs_program`; Decision 0156, item 4), and its effort is `S` unless it declares one (§8.7). `baton plan` shows a program step as done `by program <id>`. A program step has no routing (§8.4): its program is its one executor, and the Director cannot substitute a worker. How a program runs (its environment, its inputs file, its output folder) is the `program` adapter (§6.3); what `dispatched` records is in §8.2.

