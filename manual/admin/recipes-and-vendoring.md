---
id: admin.recipes-and-vendoring
title: Recipes, vendoring and trust
audience: admin
order: 90
summary: How a process is added to a project, pinned and verified, and what to review first.
related: [admin.network-and-security, recipes.software-feature]
anchor_aliases: {tools: programs}
---

## Here, now {#here-now}

A **recipe** is a shareable process: a folder with `recipe.yaml`, schemas, prompts and static files. A project uses a recipe by **vendoring** it: copying it to `.baton/recipes/<id>@<version>/` and pinning its hash in `baton.lock`. Runs keep the recipe version they started with.

```baton
baton vendor path/to/recipe
baton recipes
baton plan path/to/recipe
```

`vendor` copies and pins; `recipes` lists what the project has; `plan` validates a recipe and prints each level's parts and checks (for a recipe that rates work on several axes, see [below](#axes)). `baton init` vendors the starter process (`fit-check`); framing vendors a shipped recipe when the owner chooses a piece of work that uses it. The shipped ones are described in [Recipes](recipes.fit-check#here-now).

## Review before you vendor {#review}

> **Warning:** Recipes are trusted code. A recipe's script checks run commands on the machine. Read them first. `baton check` and `baton doctor` verify the vendored hashes afterwards, so a later edit is reported.

Things to read: every `script` check's command, any [program](#programs) it ships, any `command` adapter a profile would run for it, the files it publishes and where (`publish: to:`), and the capabilities each part requires. Recipes declare the capabilities they need, never a model or vendor, and Baton's loader rejects a recipe that names one.

`baton vendor` and `baton plan` warn about a part whose output no answer could satisfy: `WARNING work.output_schema: [schema.no_instance] schemas/out.json: no output this schema accepts was found`. Its schema's rules contradict each other, so a worker can't pass that part, and Baton stops it once the same check fails twice in a row. The recipe still vendors and runs; ask the recipe's author to fix the schema before you use it. Baton tries a range of answers but can't prove a schema impossible, so now and then the warning comes up for a schema that is fine.

## New versions and retired ids {#versions}

A published version is never edited in place; a change is a new version. When a new version changes a kept part's signature, or reuses an id an earlier version retired, vendoring needs the owner's decision: `vendor` exits 4 and lists the flags, then:

```baton
baton vendor path/to/recipe --approved --note "the owner's words"
```

### What a new version changes for your bodies of work {#version-obligations}

A body of work that names its process without a version (`recipe: software`) follows the newest vendored one, and so does unnamed work. So vendoring a new version can change what those bodies of work keep and hand on. Before it does, Baton compares the new version with the one they follow, record by record: a record renamed or kept somewhere else, a changed format, a check removed, a record dropped or newly required, and anything a body of work reads in a format the new version doesn't read. For each, it names the other bodies of work that read the record and any job still writing it on the old version.

When any of that changes, `vendor` exits 4 with the report and vendors nothing. See it first with:

```baton
baton obligations --source path/to/recipe
```

Then either approve it (`baton vendor path/to/recipe --approved --note "the owner's words"`), or first pin the bodies of work that should stay where they are (`baton workstream set <id> --recipe <recipe>@<version> --note "..."`), so the new version doesn't reach them. Approving records the adoption for each body of work, and renames its own settings for any renamed record in the same commit. Other bodies of work that read a renamed record keep reading it under its old name.

A body of work pinned to a version moves with `baton workstream set <id> --recipe <recipe>@<new version>`. When that changes its records, the command exits 4 with the same report and changes nothing; repeat it with `--approved` once the owner agrees. Jobs already started keep their version. A version that would move a set of files kept together to another folder is refused; keep the folder through the body of work's `paths`.

## Retiring a recipe {#retiring}

When one recipe replaces another, the old one says so in a new version of its own:

```yaml
id: software-feature
version: 3
retired: { replaced_by: software }
```

From then on new work goes to the replacement, and nothing that already uses the old one breaks:

- `baton recipes` marks it `[retired: software replaces it]`, and the list of processes your assistant and the builder read marks it too.
- Framing and project reviews never propose it. A proposal that names it anyway is refused, naming the replacement.
- `baton vendor` and `baton start` still work, with a warning naming the replacement; a project with the old recipe pinned keeps running it.
- A new version shipped with Baton can retire a recipe your project vendored earlier: the newest version known to the project decides.

A recipe cannot be replaced by itself. A recipe shipped with Baton is replaced only by another shipped recipe that is not retired itself; vendoring a recipe whose replacement is neither vendored nor shipped warns you.

## Programs a recipe ships {#programs}

Some work is better done by plain code than by an AI worker: a calculation, a file conversion, a comparison. A recipe can ship a **program** for such a part: a Python script in `programs/<id>/` with a `program.yaml` and a lock file of exact dependency versions with their hashes. The part names it with `program: <id>`, and no worker can do that part instead.

Vendoring a recipe that brings a program needs the owner's approval. `vendor` exits 4 and says, for each program, what it does, what it needs installed and what it may touch; the owner's words approve it:

```baton
baton vendor path/to/recipe --approved --note "the owner's words"
```

A later version whose program files are unchanged is not asked about again; a changed program is.

The [recipe builder](recipes.recipe-builder#here-now) ships three programs: `write_plan` writes the plan of a work with several parts, `check_routes` checks where each example is to come from, and `conformance_check` compares the package with the approved design. None uses the network or a secret when it runs. The first run of `conformance_check` builds its environment, which fetches one pinned, hash-checked package (PyYAML) from the internet; `baton programs setup` does it ahead of time.

It also keeps its drafts (`recipes/drafts/`) as a [set of files kept together](#bundles), so it runs only in a named body of work. An assistant sets that up with your one approval; by hand:

```baton
baton vendor recipe-builder --approved --note "Yes, add it"
baton workstream set recipes --name "the processes we build" --recipe recipe-builder --record context --record earlier_plan --record backlog --note "Yes, keep them together"
baton start recipe-builder --workstream recipes --inputs '{"title": "Onboarding", "idea": "The same steps for each new client"}'
```

Two builds in one project take turns writing drafts: the second waits before it writes, until the first ends.

A program needs `uv` and a Python that matches its `runtime.version`. Baton never downloads a Python. If none matches, install one. On first use Baton builds the program's environment from its lock file, installing only the pinned, hash-checked packages, in `~/.baton/programs/<lock hash>-py<x.y>/`. Every project and program with the same lock and Python reuses that environment. To build it ahead of time, for example before going offline:

```baton
baton programs setup
```

`baton check`, `baton doctor` and `baton start` report a program that cannot run on this machine, and say what to install or set. Such a part is refused when it is dispatched, and the run waits until it is fixed.

What a program may touch is declared in its `reach`:
- **Files:** `workspace` is `none`, `read` or `write`, enforced as for any worker. A part that may not change the project and does is stopped for the owner to inspect.
- **Secrets:** a program gets none except the ones it names. Each is stored like any other [secret](admin.secrets#here-now); a missing one is reported before the part runs.
- **Network:** declared and shown at vendoring, but **not enforced**. Baton cannot stop a script from reaching the network unless it runs in an isolated container. Read a program that says `network: false` as a claim to check, not a guarantee.

A program runs in an empty scratch folder, never in its own folder, so it cannot change the recipe. Every run records which program ran, the hashes of its files and lock, the Python version and the environment.

A program can ship **worked examples**: inputs, and the result it must give for them. Each example is a folder `programs/<id>/examples/<name>/`. It holds `input.json` for the plain values, `inputs/<input name>.<ext>` for each file the program reads, `expected.json` for what the program's `output.json` must equal, and `expected/<artifact>.<ext>` for each file it must write, compared byte for byte. To run every program of a recipe on its examples, on this machine:

```baton
baton programs test path/to/recipe
```

Each example passes or fails, and a failure names the first difference, for example `artifact 'differences': line 4: expected '…', the program wrote '…'`. The command exits 0 only when every example passes. With `--require-examples`, a program that has no examples also fails; the recipe builder checks the programs it writes this way. Keep git from changing line endings in example files: this repository's `.gitattributes` has `**/programs/*/examples/** -text`, and Baton already protects vendored recipes in `.baton/`.

Two more options serve larger programs. `--program <id>` tests only that program. `--repeat <n>` runs each example `n` times, and every run must give the expected result, so a program whose result changes from one run to the next fails, and the report says which run differed:

```baton
baton programs test path/to/recipe --program reconcile --repeat 2
```

An **engineered program**, which the recipe builder builds from the owner's own examples, carries a `contract.json` beside its `program.yaml`. The contract says what the program does, its inputs and outputs, what it may touch, every package it needs and why, and why it is still one program. Each of its examples has an `about.json` that says whether the owner supplied it, worked it out with the spec expert (guided) or had it drafted, and which of its files were copied from the owner's documents. A guided example also names the owner's answers its result rests on, and the owner's words confirming it. Until the program is written, the recipe loads with a warning, `program.unbuilt`. `baton programs test --allow-unbuilt` lists such a program and skips it, and `vendor` refuses the recipe until the program is built. To check that an engineered program has enough examples, and that the owner's files were copied exactly:

```baton
baton programs examples path/to/recipe --run <run>
```

Each engineered program needs at least three examples, one of them marked as the awkward case. Every file copied from the owner must be byte for byte the document the run bound to the role `examples`. A guided example must rest on answers the owner gave in that run, and carry their confirmation. The report lists the examples the builder drafted, the guided ones, and those whose expected result was written from the owner's words, so the owner can approve them.

The guided examples come from the **spec-by-example kit**, which Baton ships for any recipe whose step turns what the owner means into examples or tests. A recipe copies the kit whole into `static/spec-by-example/`, and `baton recipe check` refuses a copy that was edited, or a step on it that drops part of its pattern: the kit's prompt and result format, the check below, a review by another provider, and the owner's walk-through. The recipe builder places the kit in the recipes it designs wherever a part turns what the owner means into examples or tests. A step built on it asks the owner's decisions first, then writes examples that each name the answers they rest on, which this gate helper checks:

```baton
baton programs check-answers --result
```

### The backlog kit {#backlog-kit}

A recipe that keeps [a list of its own](user.keep-a-list-for-later#own-list) copies the **backlog kit** whole into `static/backlog/`. Recipe builder does this for the processes whose design [keeps a list for later](recipes.recipe-builder#list-for-later). `baton recipe check` holds it to the kit's pattern: one closing step on the kit's prompt and result format, a `backlog` record the body of work may keep, and the owner's acceptance before an update counts. The closing step's gate compares the updated list with the one the job started from, and refuses anything its result does not say:

```baton
baton backlog check --result
```

Whatever a program starts must end before the program does. A program that leaves a process running fails, and the process is stopped. On Windows Baton holds the program in a job object to do this, and elsewhere in a process group, so a process that deliberately detaches itself is not found.

## Helpers for recipe authors {#authors}

`baton recipe check <package> --ledger <file>` is a helper that a recipe's own checks run: it verifies that no requirement is open and that every confirmed one carries the owner's words. For an engineered program it also enforces the parts of the program budget that can be checked mechanically: the program's `reach` is as its contract declares, every package the contract names is pinned in the lock, and the program has at most 600 lines of code (its examples and its own tests not counted) unless the contract says why it is still one program. `baton recipe check-guesses --result` is another such helper, which recipe builder's design step runs: it fails the design while any choice that is yours is still a guess, so the builder asks you instead of designing around it. Given a ledger file instead of `--result`, it checks that file. With `--require-handoff`, `recipe check` also holds a recipe the builder wrote to its design's records: the same records handed on, from the step that produces them, set up when missing, and checked as the design said; each optional record optional in the recipe too, with the design's recommendation, its reason and the records it requires; work done only for a record marked `for` it; and an optional record's check a gate of its own, marked `for` it, never part of a review the rest of the work needs. `baton recipe check-handoff --result` runs there too: it fails a design whose records name a step the design doesn't have, an optional record that requires one the design doesn't offer as optional (or, in a circle, itself), a part of the work done only for a record the design doesn't offer as optional, or a check by a program when you set no programs. `baton recipe baselines <package> [--project <dir>]...` writes a recipe's expected figures, `baselines.json`: the median attempts, time, cost, stops and questions of each step over the finished runs of that recipe in the projects named (this one by default). They become part of the recipe, and of its next version; Baton notes a run that strays well past them (see [machine settings](admin.machine-settings#preferences)). The recipe format is published as JSON Schema in the runtime's `formats/` data, so an assistant can pre-check what it writes. Writing recipes is covered by the design documents; a guided path is the [recipe builder](recipes.recipe-builder#here-now).

## Documents a recipe builds on {#project-inputs}

A recipe can ask for documents the project already settled, such as a business plan another process wrote or a policy the owner vouched for. It declares each one by role at the top level of `recipe.yaml`, and its steps use it as `project.<role>`:

```yaml
project_inputs:
  - role: business_plan
    description: "The business's settled plan: its constraints and target customers"
    media_type: text/markdown
    required: true      # the default; false makes it optional
    many: false         # true takes one or more documents
```

When a run starts, or when a part first needs a document, the assistant proposes one from the project's documents (`baton documents`) and the owner confirms it. Each step receives the version the owner confirmed. A role describes the document it needs, never the recipe or step that made it: `baton vendor` refuses a role that names another recipe (`software_feature_design`, `fit-check@4`) or a step (`steps.setup`), so the recipe stays shareable. A recipe without `project_inputs` works as before. The role name `policy` is reserved: a step that declares the input `project.policy` receives the [project policy](admin.project-settings#policy) its run started under (its floors, governing recipes and permissions, with its hash), for example a release step that must state its authority. Nothing else puts the policy in a packet.

## Records a recipe hands on {#project-outputs}

Some processes run again and again on the same work: one software job after another on the same product, or revisions of a website. Others feed their results to another process, the way a business plan feeds a marketing plan. A recipe says which kind it is with `continuity`, and lists what each run hands on with `project_outputs`:

```yaml
continuity: continuing    # terminal (the default), feeder or continuing
project_inputs:
  - { role: conventions, description: "How this product's code is laid out and named", required: false }
project_outputs:
  - role: conventions
    description: "How this product's code is laid out and named"
    from: steps.record.artifacts.conventions    # a published artifact of a top-level step
  - role: architecture
    description: "The product's architecture as built"
    from: steps.code.workspace                  # or a file a coding step commits
    path: "{{ paths.docs }}/architecture.md"
```

- **Standing records.** In a continuing recipe, each record is *standing* by default: one living document at a fixed path, which every run updates. Its path can't depend on the run (no `run.*`), and the recipe must also list it in `project_inputs` under the same name, so each run reads what the last one left. Set `standing: false` for a record that each run writes afresh. A feeder's records are of that kind unless it says otherwise.
- **Two runs at once.** No update is lost: a step whose record another run updated after this run started is held and asked to merge into the newer version, then checked again. `concurrency` adds to that: `reconcile` (the default) is the merge alone; `append` also sends back a new version that does not begin with the one the run saw, for a record that only grows; `serialize` lets one run at a time reach the step that updates the record, the others waiting until it finishes or the owner releases it (`baton release-lease`).
- **A missing record.** `when_unbound: [conventions]` on a step, group or check means it applies only when that record didn't exist yet when the run started. That's how a recipe sets up a record the first time.
- **What Baton checks.** Baton checks the handoff's shape: that each record was updated or declared unchanged with a reason, which version a run saw, and the declared `concurrency`. Whether a record's content is true is up to the recipe's own checks (a gate on the producing step), and `baton documents` shows how often a record was left unchanged.
- **Feeding other processes.** A role name another recipe reads (`project_inputs`) makes the producer a suggestion when work is framed or a role waits for a document: the assistant proposes the latest document, and the owner confirms it. Matching names never bind on their own, so name roles for what the document is, not for the recipe.
- **Adopting a project.** For a continuing recipe, the adoption baseline lists each standing record the project lacks; the owner may attest a file already at the record's path in the baseline.

`baton vendor` refuses these if they don't fit:

- a record that names no top-level step, names an artifact the step doesn't publish, or names a coding step that doesn't write the workspace;
- a standing record whose path changes per run, or that the recipe doesn't also read;
- `project_outputs` in a recipe that declares `continuity: terminal`.

A recipe without these keys works as before.

### Records a project may choose {#optional-records}

Not every use of a recipe needs every record. A one-time utility built with the software recipe doesn't need an architecture record kept up to date, while the product it ships with does. A recipe can offer a record as `optional`, and each body of work in the project chooses whether to keep it. A record that isn't kept costs nothing: no run binds it, waits for it, updates it or checks it.

```yaml
project_inputs:
  - { role: architecture, description: "The architecture as built", required: false, optional: true,
      default: active, default_reason: "Maintained software needs the next job to know how it is built" }
project_outputs:
  - { role: architecture, description: "The architecture as built", from: steps.code.workspace,
      path: "{{ paths.docs }}/architecture.md", standing: true, optional: true }
steps:
  - id: code
    workspace: write
    gates:
      - { type: human, prompt: "Does it behave as the spec says?" }
      - { type: human, prompt: "Is the architecture record true?", for: [architecture] }
```

- **`optional: true`** on a record, in both `project_inputs` and `project_outputs` when it's in both. A record not marked optional is always kept, so recipes written before this work as they did.
- **`default`** and **`default_reason`** are your recommendation. The assistant offers it to the owner when the record first matters, in the owner's terms. Nothing is switched on by itself: a new body of work starts with every optional record off.
- **`requires: [other]`** when a record makes no sense without another one, such as a device protocol that describes the architecture.
- **`for: [record]`** on a step, group or check means it runs only when one of those records is kept. Put it on the work done only for the record, never on shared work: the behavior check above runs either way, and the record's own check is a separate gate.
- **Leave `continuity` out** of a new recipe. Whether work carries forward, supplies others or uses others' work now follows from the records it keeps, so say `standing: true` on a living record.

`baton vendor` also refuses an optional record that isn't self-contained:

- a record marked optional as an input but not as an output, or the other way round;
- `requires` naming something other than another optional record, or `requires` or `default` on a record that's always kept;
- `for` naming an undeclared record, a record that's always kept, or put on the triage step;
- a step that can't do without an optional record (a required input of it, or of a step that runs only for it) but isn't conditioned the same way;
- an optional record whose producing step might not run when the record is kept. Only shared coding work may produce one without `for`.

### Sets of files kept together {#bundles}

Some records are many files that only make sense together: a book's outline and chapters, or an app's source. A recipe can keep a whole directory as one record, a *bundle*. A run accepts it all at once, and a later run carries it on from exactly the version accepted:

```yaml
project_inputs:
  - { role: manuscript, description: "The book's outline and chapters", required: false, bundle: true }
project_outputs:
  - role: manuscript
    description: "The book's outline and chapters"
    from: steps.write.workspace     # a step with workspace: write changes the files and commits them
    path: "{{ paths.book }}"        # a directory, not a file
    bundle: true
```

- **One version is one commit's directory.** When the step is accepted, Baton records the directory's git tree and the commit, and keeps a ref (`refs/baton/bundles/<id>/v<n>`) so that version stays retrievable. Changes elsewhere in the repository don't count. Uncommitted changes in the directory make the step try again: commit them first.
- **Always kept and one writer at a time.** A bundle is a standing record with `concurrency: serialize`; the recipe needn't say so, and may not say otherwise.
- **It belongs to a named body of work.** The first run to accept a bundle makes its body of work the bundle's keeper, so it must be started in one (`start --workstream`).
- **Its own directory.** A bundle is a directory below the project's root, never the root or anything inside `.baton`, and never inside or around another bundle.
- **Nothing changed?** As for any kept record, the step says so in its result (`unchanged`, with a reason).

`baton vendor` refuses a bundle that is not standing, has another `concurrency`, isn't written by a workspace step, or isn't read back as a bundle (`bundle: true` on its `project_inputs` role, with no `file`); `file:` on a role that isn't a bundle, or a `file:` path that leaves the bundle; and `many` on a bundle role.

### Records handed on only once checked {#deferred-records}

Usually a record is handed on as soon as the step that writes it is accepted. For something that still needs checking, such as a recipe folder whose programs are built later and which the owner must approve, the recipe can hold it back until a later step accepts the checked version. Until then other work keeps using the last accepted version:

```yaml
project_outputs:
  - role: package
    description: The recipe folder
    from: steps.generate.workspace
    path: "{{ paths.draft }}"
    bundle: true
    amend_by: [examples, implement]           # later steps that may change it too
    accept:
      at: accept                              # the step that hands it on
      checks: [{ step: inspect, gate: 0 }]    # the checks it must pass first
      owner_gate: human                       # the owner's approval on that step (leave out to hand it on once checked)
      together: draft                         # records handed on together, or not at all
  - role: ledger
    description: The requirements ledger
    from: steps.generate.workspace
    path: "{{ paths.draft }}.ledger.json"
    standing: true
    accept: { at: accept, checks: [{ step: inspect, gate: 0 }], owner_gate: human, together: draft }
```

- **Each check reads the draft.** A checking step takes `candidate.<role>` as a required input: this job's latest saved draft, not the version it started from (`project.<role>`).
- **In order.** The step that writes the record, then each step in `amend_by`, then the checks, then `accept.at`. A check can be on `accept.at` itself, before the owner's approval.
- **No way round the checks.** If some rating, chosen record or owner's answer lets a step change the record, the checks and the approval must run then too.
- **Together means together.** Records in one `together` set share the step and the approval, and a body of work keeps all of them or none.

`baton plan` lists each such record under *Handed on once accepted*. `baton vendor` refuses a declaration Baton couldn't enforce: a step or gate that isn't there, an advisory check, an owner's gate that isn't a human approval on the accepting step, steps out of order, a check that doesn't read the draft, a rating or choice that skips a check while the record can still change, a set that could be partly kept, or a draft kept where something else is published at once. While a job works on such a record, Baton keeps each draft its writers leave, and other jobs keep using the last accepted version (or find none, if there isn't one yet). The job doesn't finish until the record is accepted.

A project that uses this version of Baton keeps its lockfile in a format that older versions of Baton refuse, so an older version can't hand another job a draft that is still being checked.

### Changing a record in a new version {#record-changes}

Projects rely on the records a recipe keeps and hands on. When a new version of a recipe changes one, say so in the recipe, so Baton can show each project what changes for it:

```yaml
project_inputs:
  - { role: journal, description: "The notes as they stand", renamed_from: notes, formats: [1, 2] }
project_outputs:
  - role: journal
    description: "The notes as they stand"
    from: steps.draft.artifacts.doc
    standing: true
    renamed_from: notes       # it used to be called notes
    format: 2                 # what it holds means something different now
```

- **`renamed_from`** gives a record's earlier name (or a list of them). Projects keep their history and bindings: a run on the new version carries on from the last version kept under the old name, even if the record now lives somewhere else, and other work that reads it by the old name still gets it. Give it on both entries of a kept record.
- **`format`** is a whole number, 1 when you don't give one. Raise it when someone reading the record the old way could misread the new one. A change every reader still understands, such as a new optional section, keeps the same number. Each accepted version of the record notes its format, and `baton documents` shows it.
- **`formats`** on a role that reads a record lists the formats it can read. Without it, a role reads its own record's format, and any other role reads format 1. So when a producer raises a format, everything that hasn't said it reads the new one is pointed out.

`baton vendor` refuses a `format` below 1, an empty `formats` or one below 1, a kept record whose role doesn't read its own format or whose two entries give different earlier names, and a role renamed from itself, from a role the recipe still has, or from a name another role also claims.

## Rating work on several axes {#axes}

A recipe usually sizes work on one scale (`levels`, such as minor, standard and major). When concerns vary independently, for example how much is unknown and how much verification a change needs, a recipe can rate the work on a few **axes** instead, and each part or check applies by the axis it serves:

```yaml
complexity:
  axes:
    discovery: [low, medium, high]
    assurance: { scale: [low, medium, high], confirm_lowest: true }
  triage_step: triage
steps:
  - id: explore
    applies_to: { discovery: [medium, high] }
```

A part applies when any axis it lists is rated at one of its values; a part with no `applies_to` always runs. A recipe declares `levels` or `axes`, never both. Its first part rates every axis with a reason, and the owner approves the ratings unless every axis is at its lowest; `confirm_lowest: true` makes the owner approve that axis's lowest rating too. `baton plan` shows what always runs and what each rating adds; to see one combination, give a rating for every axis:

```baton
baton plan path/to/recipe --rating discovery=low --rating assurance=high
```

A part can also depend on what the owner answered at an earlier part: `only_if: steps.choose.output.guided` runs it only when that answer is not empty (or true, or not zero), and skips it otherwise. It names one answer, with no conditions combined, and that answer must come from a part the owner answers themselves (a person's part) or from the ratings. An AI helper's result can't switch a part off. If the owner changes that earlier answer, the part is decided again. `baton plan` shows it as `only if steps.choose.output.guided`.

## How a person's part is shown {#interaction-hints}

When a person does a part (a step a `manual` worker takes), or approves one at a human gate, Baton asks through an interaction request: what to fill in is the step's output schema, and the files it asks for are its declared artifacts. Any client may show it: the assistant in conversation, the answer file (`baton answer <id> --template`), or a page. A recipe may add advice on how to show it, in a hints file of its own:

```yaml
steps:
  - id: match
    output_schema: schemas/match.json
    artifacts: [{name: photo}]
    interaction: {hints: hints/match.yaml}
    gates:
      - type: human
        prompt: "Is the matching right?"
        interaction: {hints: hints/match.yaml}   # how to show what was produced
```

```yaml
# hints/match.yaml
order: [checked, matches]
groups: [{title: "The receipt", fields: [matches]}]
fields:
  matches: {widget: table, help: "One row per receipt line", label: "Receipt lines",
            detail: "Each line of the receipt is paired with the item it paid for, so the books show what was bought."}
summary: [matches]            # what to show before the owner confirms
```

The hints are `order`, `groups`, `fields` (each with `widget`: `radio`, `dropdown`, `checkboxes`, `textarea`, `table` or `slider`; `help`; `label`; `detail`, a longer explanation of what the field is for, in the owner's words, shown with it or one step away) and `summary`. They are advice: a client that ignores them still produces a valid answer. A field inside a group or a table row is named with a dot (`matches.item`). `baton vendor` refuses a hints file that names a field the step's output schema does not have, an unknown hint or widget, or a step without `output_schema` (`interaction.bad_hints`, `interaction.needs_output_schema`). A recipe ships no script for showing anything.

A form can hold: named fields; text (with choices, suggestions, a date); numbers with bounds; yes or no; several choices; a table of rows; a group of fields. An output schema that needs more (a `$ref`, conditions, a field of two types) still works: its request is marked `renderable: false`, and the person writes the values by hand in the answer file.

## Files an approval locks {#approved-files}

A human gate may lock the files its approval covers, so that nothing later in the run changes them without the owner deciding. Acceptance specs approved with a plan are the usual case:

```yaml
gates:
  - type: human
    prompt: "Are these the acceptance specs?"
    locks: { paths: ["tests/acceptance/specs/**"], on_violation: warn }   # or just: locks: ["tests/acceptance/specs/**"]
```

When the owner approves, Baton records every matching file with its hash. From then on, for the rest of the run:

- a step that changes, adds or deletes a matching file is caught when it finishes. With `warn` (the default) it waits for the owner to keep or undo the change; with `fail` that attempt fails;
- a change made between steps, by hand, stops the next step from starting until the owner keeps the change (`decide <run> lock:<step>#<gate> accept`) or the files are restored. The message names the commit to restore them from;
- writing a delivered file over a locked one asks the owner first, as for any file already there.

Revising the step whose gate locked the files releases the lock; approving it again locks the files as they are then. A lock cannot be waived. Globs follow the `protect` rules, are relative to the project and never match `.git` or `.baton`; `baton recipe check` refuses any other. `baton status` and `baton explain` show what is locked, by which approval, and any change found.

## Guidance documents {#guides}

A guide tells a worker how to produce one document well enough to use, without a full process: a lean business plan, a marketing plan, a standard operating procedure, a project charter, a decision record. Baton comes with these five; a project keeps its own in `guides/<id>.md`, beside its other files. `baton guides` lists both.

A guide is Markdown with front matter and four sections:

```markdown
---
format: baton-guide/1
id: shop-rota
version: 1
title: Shop rota
description: Who works which shift, week by week.
produces: a weekly rota (Markdown)
---

## Purpose
## What to produce
## What good looks like
## What to ask the owner
```

A guide that comes with Baton is named by its id; a project's may be named freely (`guides copy` uses the id, and recipe builder names the guide it writes after its own piece of work). Every field is required, every section must say something, and, as in a recipe, no model or vendor name may appear anywhere: a guide works with any worker. `baton guides check <file>` checks one, for a recipe's own checks to run; in a check that runs on a part's result, `baton guides check --artifact <name>` checks the guide that part returned, before it is published. A guide in `guides/` becomes something a run can build on once it is a project document: `baton guides copy <id> --note "<words>"` copies one that comes with Baton and records that the owner vouches for it.

