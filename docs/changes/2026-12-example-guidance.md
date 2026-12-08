---
id: 2026-12-example-guidance
title: "The owner understands what a program's examples are for, and can have a spec-by-example expert guide them to examples they sign off with confidence"
status: user-testing
level: major
decisions: ["0164", "0197", "0198", "0200", "0201", "0202"]
touches: [principles.md, design/recipes.md, design/experts.md, design/director-interface.md, design/runtime.md]
manual: [recipes/recipe-builder.md, recipe-sources/recipe-builder.md, admin/recipes-and-vendoring.md, reference/commands.md, admin/director-commands.md, user/get-help-with-examples-and-tests.md, anchors.yaml, terms.yaml, reference-notes.yaml]
---

# The owner understands what a program's examples are for, and can have a spec-by-example expert guide them to examples they sign off with confidence

> **Proposed, 2026-12-06,** from the owner's first engineered-rated recipe-builder run (`r_20261205_c5e1` in `baton-recipes/sw-dev`, building the software recipe). **Revised the same day** at the owner's direction: guidance is a full option given by a spec-by-example expert, offered both as a shipped role any recipe can use (primary) and as an expert subject to consult (optional). It applies Principle 6, *Comfortable for non-experts* (Decision [0197](../decisions/0197-comfortable-for-non-experts.md)). The owner will restart the sw-dev run once this lands, so the software recipe can use the role. **Open questions answered 2026-12-07** (Decision [0200](../decisions/0200-example-guidance.md)); **Request and Design approved by the owner the same day** ("Approved, proceed.").

## Request

### Problem

At `software: engineered`, recipe builder asks the owner for at least three examples per engineered program, one awkward (Decision 0164). The rule and its mechanics are sound. What fails is the owner's understanding of what is being asked, and the absence of help in answering it.

Evidence, from the owner's own run:

- At `profile`, triage told the owner: "Each program needs at least three real examples from you, one of them an awkward case." The owner approved with: *"It seems like the right size but I will need help in coming up with the examples."* Nothing acted on that note; the run moved on to `research`.
- Later, preparing the examples outside the run, the owner did not know how much detail was needed, what level of complexity, or what "awkward" meant.
- When given candidate examples, the owner said: *"It seems like they are test cases for TDD, but I thought they were example software projects for the software engineering recipe."* He had read "examples" as samples of the work the whole process does, not as input and expected output for one deterministic step inside it.
- It took three more exchanges to settle: (1) a program is a step of the process being built, run during every run of that process; (2) its examples are its spec and its gate at build time, and ship in the recipe as its regression tests; (3) they test that program only, not the recipe. The owner's conclusion: *"If I'm having trouble understanding it ... then I can see having trouble again on a future run of recipe-builder. Other users would also have trouble."*
- Asked what would make it comfortable, the owner wanted *"the option to have a strong AI guide them in creating the tests ... basically a spec writing TDD SME. The user would still need to be guided in expressly understanding the spec/tests so that they could sign off with confidence ... an assuring option that would give the user a way to confidently move forward without the stress and fear of getting it wrong."* And: *"this type of spec driven TDD could also apply to any software project, so maybe it's not just part of recipe-builder, but a baton level SME that all recipes would have access to."*

Why it happens:

1. **Two levels, one word.** Recipe builder works one level above the process it builds. "Examples" naturally reads as examples of *that process's work* (here, software projects). Nothing at the moment of asking says "for this one step of your process". The confusion is worst when the process being built is itself software or process work, but it is not limited to that.
2. **Told too early, too abstractly; asked too late, too bare.** At `profile` there are no programs yet, only a rating, so "three examples per program" has nothing to attach to. At `example_plan` the Director reads out `examples_needed` and makes folders, but gives no frame: what the program does during a run, what goes in a folder, how small an example should be, what makes a case awkward, where real ones come from.
3. **The only help is drafting, and drafting is warned against.** Decision 0164 offers the owner's own examples or drafted filler that the owner approves, with a warning. There is no path where an expert does the spec-writing work and the owner keeps what matters: the rulings.
4. **The owner's request for help is lost.** A note on an approval is recorded, not carried to the later step it is about.
5. **The manual explains the mechanics, not the purpose.** `manual/recipes/recipe-builder.md#engineered-programs` says what happens to the examples, not what they are for, how to choose them, or what an awkward case looks like. There is no worked example of an engineered program's examples.
6. **It is not only recipe builder's problem.** Any recipe that turns an owner's intent into tests (the software recipe's acceptance criteria into tests, above all) asks the same thing of a non-expert owner, and today each would have to solve it alone.

### The line that keeps it safe

Owner examples exist so a program does what the owner means, and so the AI that builds it is not grading its own work. Guidance keeps that only if **the expert writes the spec and the owner makes the rulings**:

- The expert raises every ruling explicitly, as an owner decision with a short form and a full brief ("Does an error count as a test failing for the right reason?"). The owner decides each; the expert never settles one by assumption.
- Every expected result follows from a ruling the owner made. Nothing in an expected result is the expert's own judgment.
- Where an input's format matters, the expert asks the owner for one real artifact (a real JUnit report, a real export) and builds the variations from it.
- Before sign-off, the expert walks the owner through each example as "given this, your rule says that", and the owner confirms in their own words, which are recorded. Signing off means the owner can say what each example checks and why.
- The expert's worker is of a different vendor from the worker that implements the program (as `examples` and `implement` already are, Decision 0164 item 4).

### Acceptance criteria

**Understanding (any path)**

- Wherever the owner is first told about engineered programs' examples (the `software` rating's reason, and the Director's relay of it), they read, in their own terms, that a program is a step of the process being built that runs every time the process runs, and that its examples are what goes into that step and what should come out. They are not samples of the process's work.
- At `example_plan`, for each program, before asking: what the program does during a run of the process (from the design, in the owner's terms); what one example folder holds; that examples should be small, real and show one rule each; what "awkward" means (a case where the owner's rule has an exception, standing for a class of such cases, with the rule stated in one sentence); and where real inputs usually come from (the owner's own past work in that step).
- The design's approval shows, per engineered program, one line of what goes in and what comes out, so the owner sees the examples' shape while it is still cheap to make a program `simple` or do the step another way.

**Guided path**

- At `example_plan` the owner chooses, per program, among three paths, presented evenly with what each asks of them: **supply** their own examples; **guided**, where the spec-by-example expert leads them to examples they sign off; **drafted**, where examples are drafted for their approval (with Decision 0164's warning, unchanged for this path).
- The guided path follows *the line that keeps it safe* above: rulings asked as owner decisions, expected results only from rulings, real artifacts where format matters, a walk-through and a recorded confirmation before sign-off.
- Guided examples are recorded as `source: guided` in `about.json`, with the rulings they rest on and the owner's confirmation; `baton programs examples` accepts the value and reports guided examples to the approval gate as it reports drafted ones. Guided examples count toward the minimum of three without the drafting warning.
- A note on an earlier approval that asks for help with the examples reaches `example_plan`, where the guided path is offered first.

**Baton-level: the spec-by-example role (primary)**

- Baton ships a spec-by-example kit: a prompt, a short guide (what an example is, how small, what awkward means, how rulings are asked), the result schema (examples, rulings, walk-through, confirmations) and a review rubric. A recipe that turns an owner's intent into tests declares a step with this role instead of writing its own.
- Recipe builder's guided path uses it, and recipe builder can place it in a recipe it designs wherever a step turns intent into tests (the software recipe's acceptance criteria into tests is the first expected use).
- Rulings it asks are owner decisions in the run's record, so they satisfy gates and later steps can take them as input.

**Baton-level: the `spec` expert subject (optional)**

- `ask_sme` gains a subject, `spec`: an expert on turning intent into examples and tests. Like every subject, its answers are advice: recorded, outside the step graph, reaching step work only through the owner's promotion (§12.2).
- It serves questions mid-run ("is this case worth an example?", "what am I ruling on here?") and owners working outside a recipe step. It never produces examples a gate accepts.

**Manual and tests**

- The manual's recipe-builder topic gains a section on what examples are for and how to choose them, with one fully worked program (its three folders, the awkward one explained) and the three paths; a manual topic explains the spec-by-example expert in the owner's terms. Recipe builder's design doc, the experts design and the Director interface say the same.
- Tests: `source: guided` is accepted and reported; the earlier note reaches the `example_plan` packet; a guided example whose expected result does not cite a recorded ruling fails the check; the `spec` subject routes and refuses references it is not allowed; the manual sections and anchors exist.

### Open questions

All ten answered by the owner on 2026-12-07 ("Accept all"), recorded as Decision [0200](../decisions/0200-example-guidance.md). Questions 3 and 4 were revised before they were asked, to use the layered questions and the answers between rounds that now exist, and question 10 was raised while checking the others against the design:

1. Where the role lives: a kit shipped with the runtime that recipe builder **copies** into a recipe (item 1).
2. The guided work is its own step, `guided_examples`, before `examples` (item 2).
3. Rulings are the step's blocked questions; the walk-through is a human gate whose approval records the owner's confirmation in their own words (item 3).
4. One guided session covers every guided program; rulings come in one batch, grouped by program (item 4).
5. Decision 0164 item 2 gains the guided path, presented evenly and with no warning (item 5).
6. The `spec` subject reads what `project` reads, plus `recipe`; a strong reasoning model, no workspace write (item 6).
7. No new concept; §2's SME row names the subject (item 7).
8. The worked example: matching a bank export to invoices (item 8).
9. The sw-dev run restarts after Slices 1 to 3 (item 9); after Slices 1 to 4 once `only_if` became a slice of its own.
10. `independence.from_step` may name several steps (item 10).

## Design

> The Design below says "rulings"; after the slices were built it was renamed in the owner's words (see the Log, *Rename "rulings"*): `rests_on`, `questions_asked`, `baton programs check-answers --result`.

### Where the examples are explained

- **At `profile`.** At `software: engineered`, the rating's reason names the steps it thinks would be programs. It says, in the owner's terms, that a program is a step of the process being built that runs every time the process runs, and that its examples are what goes into that step and what should come out: not samples of the process's work. The Director's relay says the same (the Director skill, §13.3).
- **At the design's approval.** Each engineered program in the design carries `in_out`, one line on what goes in and what comes out, in the owner's terms. The approval's summary lists them, so the owner sees the examples' shape while it is still cheap to make a program `simple`. The audit checks that each engineered program has one (a new readiness check).
- **At `example_plan`.** The step's packet carries `static/examples_guide.md`. This is the owner-facing half of the kit's guide: what an example folder holds, small and real and showing one rule each, what awkward means (a case where the owner's rule has an exception, standing for a class of such cases, with the rule in one sentence), and where real inputs come from. The Director reads it out for each program before asking, together with what the program does during a run (its `in_out` and `does`).
- **Earlier notes reach `example_plan`.** A new input reference, `steps.<id>.approvals`, resolves to the owner's recorded words on that step's human-gate decisions, `[{gate, decision, owner_words, at}]`, oldest first. It is `not_applicable` when there are none (§5.2). `example_plan` takes `steps.profile.approvals` and `steps.design.approvals`. When one of them asks for help with the examples, the Director offers the guided path first. The Director judges this from the words, and the packet only carries them. The reference is general: any step can take the owner's approval notes on an earlier step.

### The three paths

`example_plan`'s output becomes, per program, `{program, supplied, guided, drafted, warned?, owner_words}`. The Director presents the three paths evenly, each with what it asks of the owner:

- **Supply:** their own files, as today.
- **Guided:** a spec expert asks them the rulings, writes examples from their answers, and walks them through each one before they sign off.
- **Drafted:** examples are drafted for their approval. Decision 0164's warning applies to this path only.

The schema requires `warned: true` with `owner_words` when `drafted > 0`. A JSON schema cannot add the counts, so the minimum of three is held where it already is: `baton programs examples` counts every program's examples before the build. A program may mix paths, for example two supplied and one guided for the awkward case.

### The spec-by-example kit (§5.9)

- **Where it lives.** It ships at `examples/kits/spec-by-example/`, next to the catalog: `prompt.md`, `guide.md` (for the expert: what an example is, how small, what awkward means, how a ruling is asked as a question with a short form and a brief, how a walk-through reads), `examples_guide.md` (the owner-facing half), `result.schema.json`, `review_rubric.md` and `kit.json` (`{id: spec-by-example, version, files: {path: sha256}}`).
- **In a recipe.** A recipe that uses it carries a byte-identical copy at `static/spec-by-example/`. Its step's `prompt` and `output_schema` point into that copy.
- **The check.** `baton recipe check` checks each `static/<kit>/kit.json` it finds: every listed file is present and matches its hash (`kit.modified`, naming the file). A recipe may not edit its copy. A refresh replaces it whole with a newer shipped version.
- **The result schema.** `examples [{program, name, awkward, inputs {file: content | from_artifact}, expected, rulings [answer ids], walk_through {given, rule, result}}]`, `rulings_asked [{id, program, ask}]` and `artifacts_requested [{program, what, why}]`.
- **The safety line, enforced in code.** Every expected result lists at least one ruling id. Every id must be an answer the owner confirmed to this step (`prior_feedback.answers` or `answers_earlier`). A check rejects an example whose expected result cites no ruling, or an id with no confirmed answer, so the step retries.
- **Real artifacts.** When an input's format matters, the first attempt asks for a real one (a question whose answer is a file the owner attests and binds to `examples`). The expert builds the variations from it. A file copied from one carries it in `from`.
- **The rubric** (for the step's review): each expected result follows from the rulings it cites and from nothing else; one rule per example; the awkward case stands for a class; the walk-through is in the owner's terms.

### Recipe builder's guided step (§5.7)

`guided_examples` runs at `software: engineered` only, after `example_plan` and before `examples`, with `only_if: steps.example_plan.output.guided` (§5.5; Decision [0201](../decisions/0201-only-if.md)): `example_plan` lists there the programs the owner chose to be guided for, so with none the step is skipped and nothing is asked. (The Design first had the step run and pass empty, which would have reviewed nothing and asked the owner to confirm an empty walk-through; the owner chose the narrow `only_if` over a group of zero or one instance.) It requires `long_form_writing` and `technical_reasoning` at tier `strong`, with no workspace write. Its inputs are the design's programs (`contract`, `examples_needed`, `in_out`), `example_plan`'s output and the bound `examples` documents (for real artifacts). Its prompt and schema are recipe builder's own copy of the kit.

1. **First attempt.** It returns `blocked` with the rulings for every guided program in one batch, as layered questions grouped by program (each question's id names its program), plus any request for a real artifact.
2. **Answers.** The owner answers through the blocked step's `retry` request. Their confirmed answers come back with ids.
3. **Next attempt.** It writes the examples (as artifacts, with the inputs and the expected results), each citing its rulings, with a walk-through per example. If an answer raises a new ruling, it blocks again. Every attempt is bounded by the step's usual attempt limits.
4. **Gates.** Schema; the rulings check (above, as `baton programs rulings --result`, a helper a script gate runs, like `recipe check-guesses --result`); a findings review against the kit's rubric, by a vendor other than the step's; and a human gate, "Do these examples say what you mean?". Its request shows each example's walk-through. Approving records the owner's confirmation in their own words (a note is required). Rejecting with a note sends the step back.

`examples` then copies the guided examples into `programs/<id>/examples/<name>/` as it copies the owner's, writing `about.json` with `source: guided`, `rulings` (the answer ids), and `confirmed` (the approval's request id and the owner's words). `implement` gets `independence: {from_step: [examples, guided_examples], level: different_vendor}`.

### `about.json` and `baton programs examples` (§5.9, §13.1)

`source` takes `owner | guided | drafted`. A guided example requires `rulings` (non-empty) and `confirmed`, and a malformed one is `program.bad_example`. `programs examples --run` checks each guided example's rulings against the run's recorded answers to `guided_examples` and its `confirmed` against the run's approval of that gate. It lists guided examples for the "Build the programs to these examples?" gate, as it lists drafted ones, marked as already confirmed. Guided examples count toward three without the warning.

### `only_if` (§5.5; Decision 0201)

A step or group may declare `only_if: steps.<id>.output[.<path>]`: it runs only when that value is truthy, and is otherwise skipped (`step_skipped {cause: only_if}`). The source must be a person's step or the triage step, so only the owner's answer, never a worker's output, switches a step off. One reference, no expressions; decided when the node's dependencies are met; revising the source unskips what it skipped. The loader also refuses an `independence` that names a group, which routing silently ignored.

### `independence` takes a list (§5.3, §8.4)

`independence.from_step` is a step id or a non-empty list of them, each meeting today's rule. Eligibility removes every profile that fails the level against any named step's accepted worker. Recipes with one id are unchanged. This is additive in `baton-recipe/1`.

### Recipe builder places the kit in recipes it designs

The design may give a stage `role: spec-by-example` when the stage turns the owner's intent into tests (the software recipe's acceptance criteria into tests is the first expected use). `generate` copies recipe builder's own copy of the kit into the draft's `static/spec-by-example/` and writes the step to the kit's pattern: blocked rulings, then examples, a rubric review and a human walk-through gate. The package review's readiness checks require the copy to pass `recipe check`'s kit check and the step to have that gate. A later builder run replaces an older copy with the shipped version and says so in its changes. All of this is a new recipe-builder version (the next free one when the slice lands; `2026-12-builder-continuity` also takes one). The previous version is kept as a test fixture.

### The `spec` subject (§12.1)

The `spec` subject is an expert on turning intent into examples and tests. Its references are those of `project` plus `recipe` / `recipe:<id>@<version>`. The vocabulary's `sme_defaults` gains `spec: {capabilities: [long_form_writing, technical_reasoning], tier: strong}` (a new vocabulary version if adding a key needs one; checked at build). Its packet's guidance includes the kit's `guide.md`, so it advises as the guided step works. It is advice: it never produces examples a gate accepts, and its answers reach step work only through promotion (§12.2).

### Doc edits

- `principles.md` §2: the SME row names `spec`.
- `design/recipes.md`: §5.2, `steps.<id>.approvals`. §5.3, `independence` as a list, and the kit check in `recipe check`. §5.6, `sme_defaults.spec`. §5.7, recipe builder's profile framing, `in_out` and its readiness check, `example_plan`'s three paths and guide, `guided_examples`, `examples` copying guided examples, `implement`'s independence, and placing the kit in designed recipes. §5.9, the kit, `about.json` `source: guided`, and `programs examples`.
- `design/experts.md` §12.1: the `spec` subject.
- `design/director-interface.md`: §13.1, `programs examples` and guided examples. §13.3 (*Examples for a program the builder builds*), the framing, the three paths, offering guided first after a note asking for help, and presenting the walk-through and recording the owner's confirmation. *Questions*, `ask_sme spec`.

### Manual edits

- `manual/recipes/recipe-builder.md` (and `manual/recipe-sources/recipe-builder.md`): a new section, "What the examples are for, and how to choose them". It covers a program as a step of the process, one fully worked program (matching a bank export to invoices: its three folders, the awkward one explained) and the three paths. The profile bullet says a program is a step of the process. It links from `#engineered-programs`.
- `manual/user/get-help-with-examples-and-tests.md` (new): the spec expert in the owner's terms, both as a guided step in a recipe and as an expert to ask.
- `manual/anchors.yaml`: the new anchors.

### Decisions

- [0200](../decisions/0200-example-guidance.md): the answers to the open questions.
- [0201](../decisions/0201-only-if.md): `only_if`, and `independence` never names a group (Slice 2).
- [0202](../decisions/0202-role-is-generic.md): "role" is generic, qualified by what fills it; `kit:` stays (after Slice 6, from the owner's question about Slice 4's key).
- Amends [0164](../decisions/0164-builder-engineered-tools-details.md) items 2 and 4 (the guided path and its step).
- Applies [0197](../decisions/0197-comfortable-for-non-experts.md) and builds on [0198](../decisions/0198-layered-questions.md) (rulings as layered questions).

## Plan

Approved 2026-12-07. Slices 1 to 4 are what the sw-dev run waits for (0200 item 9; `only_if` became Slice 2, Decision 0201).

### Slice 1: framing, the three paths' plumbing, and earlier notes

- **Outcome:** the owner reads, at `profile`, at the design's approval and at `example_plan`, what a program is and what its examples are for, and a note asking for help reaches `example_plan`.
- **Criteria:**
  - `steps.<id>.approvals` resolves, and is `not_applicable` with none.
  - `independence.from_step` accepts a list, and eligibility honors every named step.
  - `about.json` accepts `source: guided` with `rulings` and `confirmed`.
  - `example_plan` reads out the examples guide and takes the owner's earlier approval notes. (Its schema takes the guided path in Slice 3, with the step that does it, so no recipe-builder version offers a path it cannot follow.)
  - The design's `in_out` and its readiness check are in place.
  - The Director skill's framing is updated.
- **Effort:** M

### Slice 2: `only_if`

- **Outcome:** a step or group can run only when an owner's answer calls for it, so the guided step never runs, or asks anything, when nothing is guided.
- **Criteria:**
  - The loader accepts one reference to a person's step's or the triage step's output, and refuses any other source, an expression, a non-ancestor and the triage step itself.
  - The engine skips the node when the value is not truthy and runs it when it is; revising the source decides it again.
  - `baton plan` and the manual's parts table show it.
  - The loader refuses an `independence` that names a group.
- **Effort:** S

### Slice 3: the spec-by-example kit and the guided step

- **Outcome:** an owner who chooses guided makes the rulings, confirms the walk-through, and gets examples the program is built to.
- **Criteria:**
  - The kit ships, and `recipe check` refuses a modified copy.
  - `guided_examples` blocks with the rulings, then writes cited examples.
  - The rulings check rejects an uncited result or an unknown id.
  - The walk-through gate records the owner's words.
  - `examples` copies guided examples with `source: guided`.
  - `programs examples` checks and reports them.
  - An end-to-end run with scripted workers covers it.
- **Effort:** L

### Slice 4: recipe builder places the kit in recipes it designs

- **Outcome:** a designed recipe with a step that turns intent into tests carries the kit and the step's pattern.
- **Criteria:**
  - The design can give a stage the role.
  - `generate` copies the kit.
  - The readiness checks require the kit check and the walk-through gate.
  - The previous recipe-builder version is kept as a fixture.
- **Effort:** M

### Slice 5: the `spec` expert subject

- **Outcome:** `ask_sme spec` answers questions about examples and tests, as advice.
- **Criteria:**
  - Routing, allowed references and refusals are tested.
  - Promotion works as for any subject.
- **Effort:** S

### Slice 6: manual

- **Outcome:** the manual explains purpose, choice and the three paths, with one worked program, and the spec expert.
- **Criteria:**
  - The new sections and topic exist, their anchors are published, and they are linked from `#engineered-programs`.
- **Effort:** S

Earlier slices edit the manual wherever they change what the owner sees; this slice holds the worked example and the new topic.

## Log

### Slice 1: framing, the plumbing, and earlier notes

- **Built:** `steps.<id>.approvals` (`refs.py`, `recipe.py` checks it names an ancestor step or group, `packet.py` `approvals()` resolves the owner's gate decisions at or under it, `not_applicable` with none). `independence.from_step` takes a list (`models.Independence.steps`, `named()`; `recipe.py` checks each; `engine.Api._routing` maps each step to its result's path; `routing.eligible_workers(sources=…)` excludes a profile that is not independent of any of them, and names them all in its reasons; `packet.py` takes the first for a reviewer's answers). `about.json` `source: guided` with `rulings` and `confirmed` (`programs._about`); `baton programs examples` reports `guided` examples, proves any file they copied from the owner, and does not ask the expert's own files to be listed in `from` (`example_check.py`, `cli.py`).
- **recipe-builder@14** (`@13` frozen as `tests/fixtures/recipes/recipe-builder-v13`): `profile`'s `engineered` reason names the candidate steps and says a program is one step of the process, run every time it runs, and its examples are what goes in and comes out, not samples of the process's work; the design gives each engineered program `in_out` (the schema requires it for engineered and refuses it for simple), the design document gives that line first, and readiness check 30 judges it; `example_plan` takes `static/examples_guide.md` (the owner-facing guide) and `steps.profile.approvals` / `steps.shape.approvals`, and its prompt frames the ask before asking and leads with help when an earlier note asked for it.
- **Director skill** (`SKILL.md` and §13.3): the step-not-sample framing at the rating, the `in_out` lines at the design's approval, the guide and earlier notes at `example_plan`.
- **Design docs:** `recipes.md` §5.2 (`steps.<id>.approvals`), §5.3 (independence list), §5.7 (version 14, profile framing, `in_out`, `example_plan`), §5.9 (`about.json` guided, `programs examples`); `runtime.md` §8.4 (independence list); `director-interface.md` §13.1, §13.3.
- **Manual:** `recipe-sources/recipe-builder.md` (rebuilt into `recipes/recipe-builder.md`): the rating bullet and *Programs built to your examples* say a program is one step of the process, and that the owner is told what examples are for, sees the `in_out` line at the design, and is remembered if they asked for help.
- **Changed from the plan:** `example_plan`'s schema takes `guided` in Slice 3, with the step that does it. The Design's "schema requires the sum to be at least three" is corrected: a JSON schema cannot add counts, and `programs examples` already holds the minimum.
- **Tests:** `tests/test_example_guidance.py` (the reference's grammar and ancestry; a later step receives the owner's words on an earlier approval, and `not_applicable` with none; independence from two steps excludes each step's vendor and names both; a list is checked like one step, and duplicates are refused; guided examples are accepted, reported and count toward three; malformed guided `about.json` refused; recipe-builder@14's guide, inputs and prompts, @13 kept; `in_out` required for an engineered program, check 30; the Director skill's framing). Version references in `test_recipe_builder.py`, `test_recipe_builder_runs.py` and `test_layered_questions.py` moved to @14.

### Slice 2: `only_if`

- **Why a slice:** building the guided step showed that, as designed, it would run at every engineered rating, review nothing and ask the owner to confirm an empty walk-through when nothing was guided. Three options went to the owner, along with why Baton had kept away from conditional steps (no decision record rejects them; the habit came from §1.4 item 10, the small runtime and the concept budget, and from three unwritten reasons: ratings fix the run's shape up front, a worker's output must not switch off its own review, and conditions grow into a language). The owner chose the narrow `only_if` (Decision [0201](../decisions/0201-only-if.md)).
- **Built:** `models.py` (`only_if` on steps and groups; `PlanStep.only_if`); `recipe.py` (`_check_only_if`: one `steps.<id>.output` reference to an ancestor that is a person's step or the triage step, never on the triage step; `independence.names_group`; `baton plan` shows `only if <ref>`); `engine.py` (`truthy`, `only_if_holds`, the skip in `_advance` with `step_skipped {cause: only_if, only_if}`, and `revise` unskipping what its source skipped, `step_unskipped {cause: only_if_source_revised}`); `manual_gen.py` (the parts table says the part runs only if the owner's answer at the earlier part calls for it).
- **Design docs:** `principles.md` §1.4 item 10; `recipes.md` §5.1 (step keys), §5.3 (checks), §5.4 (group key), §5.5 (`only_if`); `runtime.md` §8.2 (the tailoring events).
- **Manual:** `admin/recipes-and-vendoring.md` (a part that depends on the owner's earlier answer).
- **Tests:** `tests/test_example_guidance.py` (the loader's checks: an owner-answered source, a worker's refused, a run input, an expression, a non-ancestor, the triage step read but never skipped; `independence` naming a group refused; `truthy`; a step skipped when the answer is empty, its dependent ready, the event's data, and run again after the owner revises the answer; `baton plan`).

### Slice 3: the spec-by-example kit and the guided step

- **Kit:** `examples/kits/spec-by-example/` (`prompt.md`, `guide.md`, `examples_guide.md` (Slice 1's owner guide, now with the three ways), `result.schema.json`, `review_rubric.md`, `kit.json` with each file's hash). `recipe_check.kit_problems`: `baton recipe check` refuses a copy under `static/<kit>/` that was edited, lacks a file or holds one more (`kit.modified`).
- **Rulings:** `example_check.py` `GuidedRecord`, `guided_record` (the owner's confirmed answers to `guided_examples` and their approvals of it), `ruling_problems`, `check_rulings_result`; `baton programs rulings --result` (`cli.py`), a script-gate helper like `recipe check-guesses --result`; `programs examples --run` proves each guided example's `rulings` and `confirmed` against the run. `packet.approvals` entries carry `request`.
- **recipe-builder@14:** carries the kit at `static/spec-by-example/` (Slice 1's `static/examples_guide.md` moved into it). `example_plan` offers the three ways evenly and returns `guided` per program and the `guided` list. `guided_examples` (new): `only_if: steps.example_plan.output.guided`, `effect: none`, strong tier, the kit's prompt, schema and guide; gates schema, `baton programs rulings --result`, a review by another vendor against the kit's rubric, and "Do these examples say what you mean?". `examples` depends on it, takes `steps.guided_examples.output` and `.approvals`, places guided examples as written with `about.json` `source: guided`, `rulings`, `confirmed`. `implement`'s independence names `[examples, guided_examples]`. `profile`'s `engineered` row names the three ways.
- **Director skill** (and §13.3): the three ways, offered evenly; holding the guided step's rulings like any questions, never answering one; real files attested and bound; the walk-through at "Do these examples say what you mean?", approved in the owner's words; guided examples named at the build gate.
- **Design docs:** `recipes.md` §5.2 (`approvals` `request`), §5.3 (`recipe check` kit check), §5.7 (`example_plan`, `guided_examples`, `examples`, `implement`), §5.9 (kits); `director-interface.md` §13.1 (`programs examples` guided proof, `programs rulings`), §13.3.
- **Changed from the plan:** the rulings check is its own command, `baton programs rulings --result`, rather than a `programs examples` flag: it reads the step's result as `recipe check-guesses --result` does, and needs no package. The walk-through confirmation records `request` only when it came through an interaction request; `decide` leaves it out, and the check then matches the owner's words.
- **Manual:** `recipe-sources/recipe-builder.md` (rebuilt): the three ways, and what being guided asks of the owner. `admin/recipes-and-vendoring.md`: guided `about.json`, the spec-by-example kit and its check, `baton programs rulings --result`. `reference/commands.md` regenerated.
- **Also:** recipe-builder tests that pin its steps' tiers, effects, `examples`' dependencies and `implement`'s independence name the new step; the `example_plan` prompt keeps Decision 0164's warning word for word.
- **Tests:** `tests/test_example_guidance.py` (the kit ships whole with right hashes and recipe builder's copy is exact; an edited, missing or extra kit file is refused; the result schema needs a ruling and a walk-through; `ruling_problems`; `programs examples` proves guided rulings and confirmation; recipe builder's guided step, gates and independence). `tests/test_recipe_builder_runs.py`: an end-to-end guided run (the expert blocks with two rulings, the owner answers, a result citing a ruling nobody asked is refused by the gate, the reviewer sees the answers, the owner confirms, `examples` hears their words, the placed `about.json` cites its ruling, and the program is built by another vendor than the expert); with nothing guided, the step is skipped by `only_if` and nothing is dispatched or asked. Existing person outputs for `example_plan` carry `guided`.

### Slice 4: recipe builder places the kit in recipes it designs

- **recipe-builder@14:** a design stage may carry `kit: spec-by-example` (the schema allows it only with `done_by: ai`); the design prompt says when to use it (a stage that turns what the owner means into examples or tests) instead of a design of its own; readiness check 31 holds the audit to it. `generate` takes the six kit files as inputs (`kit_manifest`, `kit_prompt`, `kit_guide`, `kit_owner`, `kit_schema`, `kit_rubric`), copies them whole with a shell copy into the draft's `static/spec-by-example/`, writes the step to the kit's pattern, replaces an older copy whole when building from a base recipe, and lists the stage in the walkthrough. The package review rubric gains the kit pattern.
- **Module:** `recipe_check.py` `_spec_by_example_steps`: `baton recipe check` refuses a step on the kit without the kit's prompt and output schema, the rulings gate, a review by another model or vendor with the kit's rubric, and a human gate (`kit.step_pattern`). Recipe builder's own `guided_examples` passes it.
- **Changed from the plan:** the design key is `kit: spec-by-example`, not `role:`, since `role` already names project document roles.
- **Design docs:** `recipes.md` §5.3 (`kit.step_pattern`), §5.9 (placing the kit).
- **Manual:** `admin/recipes-and-vendoring.md` (the pattern check; the builder places the kit), `recipe-sources/recipe-builder.md` (rebuilt: designed processes work the same way).
- **Tests:** `tests/test_example_guidance.py` (a kit stage is an AI stage; check 31, the design and generate prompts; a step on the kit that drops its pattern is refused). `tests/test_recipe_builder_runs.py` (a designed recipe carries the kit: generate's first draft edits the kit's guide and its `recipe check` gate refuses it, the second copies it whole and passes; generate's packet carries the six kit files).

### Slice 5: the `spec` expert subject

- **Module:** `sme.py`: subject `spec` (its role in the packet's instructions); references `step`, `record`, `summary`, `project`, `recipe`, and `kit`, the spec-by-example kit's guide, carried automatically in every `spec` packet; its index lists the run's steps and recipes. `requirements` falls back to `SUBJECT_DEFAULTS` (`spec`: `long_form_writing`, `technical_reasoning`, tier `strong`). `models.py`: recipe `sme.spec`, project `sme.spec.preferred_profiles`; `recipe.py` checks `sme.spec`. CLI and MCP help name the subject.
- **Changed from the plan:** no new vocabulary version. `baton-capabilities/1` is published and pinned by every recipe, so it cannot gain `sme_defaults.spec`, and a version 2 would reach only recipes that pin it; the runtime's default for a subject newer than the pinned vocabulary routes `spec` everywhere now, and a later vocabulary or a recipe's `sme.spec` overrides it.
- **Director skill** (and §13.3): `ask_sme spec` in the routing line, advice only.
- **Design docs:** `experts.md` §12.1 (the subject, its references and requirements); `recipes.md` §5.6 (a subject newer than the vocabulary); `principles.md` §2 (expert routing, SME, L7).
- **Manual:** `admin/director-commands.md` (`ask-sme` subjects). The owner's topic comes in Slice 6.
- **Tests:** `tests/test_experts.py` (`spec` is routed like `project` although the vocabulary predates it, and its references are exactly those; a consultation carries the kit's guide automatically, names its role, refuses `facts`, `stats` and `events`, and its answer is promoted like any).

### Slice 6: manual

- **Manual:** `recipe-sources/recipe-builder.md` (rebuilt into `recipes/recipe-builder.md`): a new section, "What the examples are for, and how to choose them" (`#choosing-examples`): a program as one step of the process; examples as its specification, its check and its regression tests, testing that program only; one fully worked program (`match_payments`: `exact`, `no-reference`, and the awkward `split` explained); and how to choose among the three ways. Linked from `#engineered-programs`. `user/get-help-with-examples-and-tests.md` (new): the spec expert in the owner's terms, being guided (rulings, examples resting on them, the walk-through), where the owner meets it (recipe builder, designed processes, `ask_sme spec`) and what it never does. `anchors.yaml`: the new anchors.
- **Tests:** `tests/test_example_guidance.py` (the section and its worked folders exist and are linked from `#engineered-programs`, the generated topic is current, the new topic names the walk-through question and links back, and the anchors are published). `tests/test_manual.py` checks the wording and anchors.

### Rename "rulings" in the owner's words

- **Why:** asked to review the finished change, the owner did not know what "rulings" meant; the manual never defined it, yet it showed in a command name, the administrator page and `about.json`. The owner chose the rename before pushing, so recipe-builder@14 and kit version 1 ship with the final words and need no new version.
- **Renamed:** `about.json` and the kit's result `rulings` → `rests_on`; `rulings_asked` → `questions_asked`; `baton programs rulings --result` → `baton programs check-answers --result` (usage code `programs.check_answers_usage`; the old command anchor stays as an alias); `example_check.ruling_problems` / `check_rulings_result` → `answer_problems` / `check_answers_result`. Prose says "the owner's decisions" for what is asked and "the owner's answers" for what results rest on.
- **Kit:** `guide.md`'s section "Rulings" is now "The owner's decisions"; prompt, rubric and schema descriptions reworded; `kit.json` hashes regenerated; recipe builder's copy replaced whole.
- **Guard:** `manual/terms.yaml` lists "ruling" and "rulings" as internal words, so owner-facing pages cannot use them.
- **Modules:** `programs.py`, `example_check.py`, `cli.py`, `recipe_check.py`, `sme.py`. **Recipe:** recipe-builder@14 (`recipe.yaml`, prompts `design`, `examples`, `generate`, `package_review_rubric`, schemas `design_out`, `example_plan_out`). **Skill** and §13.3. **Design docs:** `recipes.md` §5.3, §5.7, §5.9; `experts.md` §12.1; `director-interface.md` §13.1. **Decision:** a wording note on 0200. **Manual:** `admin/recipes-and-vendoring.md`, `reference/commands.md` (regenerated; `reference-notes.yaml` alias), `anchors.yaml`, `terms.yaml`.
- **Tests:** `tests/test_example_guidance.py` and `tests/test_recipe_builder_runs.py` use the new names and messages.

