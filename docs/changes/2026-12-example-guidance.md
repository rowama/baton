---
id: 2026-12-example-guidance
title: "The owner understands what a program's examples are for, and can have a spec-by-example expert guide them to examples they sign off with confidence"
status: proposed
level: major
decisions: ["0164", "0197"]
touches: [principles.md, design/recipes.md, design/experts.md, design/director-interface.md]
manual: [recipes/recipe-builder.md, recipe-sources/recipe-builder.md]
---

# The owner understands what a program's examples are for, and can have a spec-by-example expert guide them to examples they sign off with confidence

> **Proposed, 2026-12-06,** from the owner's first engineered-rated recipe-builder run (`r_20261205_c5e1` in `baton-recipes/sw-dev`, building the software recipe). **Revised the same day** at the owner's direction: guidance is a full option given by a spec-by-example expert, offered both as a shipped role any recipe can use (primary) and as an expert subject to consult (optional). It applies Principle 6, *Comfortable for non-experts* (Decision [0197](../decisions/0197-comfortable-for-non-experts.md)). The owner will restart the sw-dev run once this lands, so the software recipe can use the role. Open questions below are unanswered; as a `major` change, the owner approves Request and Design before the Plan is worked.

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

1. **Where the role lives.** Recipes are self-contained and the recipe tree is on hold. (a) A kit shipped with the runtime that recipe builder **copies** into a recipe that needs it, versioned and hashed with that recipe like any of its prompts; (b) a runtime-provided step kind recipes reference by name; (c) a shared library recipes import. Suggested: (a). It adds no runtime concept and no import mechanism, keeps recipes portable, and a later builder run can update the copy.
2. **Is the role a step, or part of `examples`?** In recipe builder, (a) the guided path runs inside the existing `examples` step with the role's prompt, or (b) as its own step (`guided_examples`) before `examples`, which then copies its files like the owner's. Suggested: (b). It keeps `examples`'s job unchanged (place files, write no code) and makes the guided work separately recorded and reviewable.
3. **How the walk-through and confirmation happen.** The walk-through needs conversation; workers do not talk to the owner. Suggested: the role's result carries the walk-through per example (the rule, the input, the result, in the owner's terms) as an interaction request; the Director presents it, the owner confirms or corrects in their own words, and a correction sends the step back with their note. A second-tier, richer interaction is the on-hold Director/human interaction proposal's business, not this change's.
4. **Can one guided session cover several programs?** Suggested: yes, rulings are asked per program but in one batch, using the layered question format (`2026-11-layered-questions`) when it has landed.
5. **Decision 0164's amendment.** Suggested: item 2 gains a third path, guided, presented evenly, with no warning; the minimum of three and the awkward requirement are unchanged; drafted keeps its warning.
6. **The `spec` subject's references and requirements.** Suggested: the references of the `project` subject plus `recipe` (to read a program's contract) and `step:` for the run's examples; `sme_defaults` asks for a strong reasoning model, no workspace write.
7. **Concept budget.** Suggested: the role adds no concept (it is a recipe's prompt and schema, copied in); `source: guided` is a field value; the `spec` subject extends the SME row of §2 ("by subject: project, platform, process or spec").
8. **The worked example in the manual.** Suggested: matching a bank export to invoices, since the manual already names it as the engineered case.
9. **Sequencing with the sw-dev run.** Suggested: the owner restarts the software-recipe run after this change's slices for the role and the guided path have landed, so its design can place the role in the software recipe instead of inventing its own spec step.

## Design

### Doc edits

- `principles.md` §2: the SME row names the `spec` subject.
- `design/recipes.md` §5.7 (recipe builder): the `software` rating's reason gives the step-not-sample framing; the design approval shows each engineered program's in-and-out line; `example_plan` offers the three paths and takes the earlier approval notes; the guided step and its gates; `about.json` `source: guided`; the check's rule that a guided expected result cites a ruling. §5.9: the shipped spec-by-example kit and how a recipe declares it.
- `design/experts.md` §12.1: the `spec` subject, its references and defaults.
- `design/director-interface.md` (examples for a program the builder builds): framing before asking; the three paths; presenting the walk-through and recording the owner's confirmation.

### Manual edits

- `manual/recipes/recipe-builder.md` (and its source): "What the examples are for, and how to choose them", with the worked program and the three paths; the profile bullet says a program is a step of the process.
- A topic on the spec-by-example expert (file to be named at design time, likely under `manual/user/`).

### Decisions

- Amends [0164](../decisions/0164-builder-engineered-tools-details.md) item 2 (a third path, guided).
- Applies [0197](../decisions/0197-comfortable-for-non-experts.md).
- New decision (number on acceptance) for the answers to the open questions.

## Plan

Provisional, pending the owner's approval of Request and Design.

### Framing at the rating, the design and the ask

- **Outcome:** the owner reads at `profile`, at the design's approval and at `example_plan` what a program is and what its examples are for.
- **Criteria:**
  - `profile`'s `software: engineered` reason names the candidate steps and the step-not-sample framing.
  - The design approval lists each engineered program's in-and-out line.
  - `example_plan` shows the examples guide per program before asking, and the earlier approval notes reach it.
- **Effort:** S

### The spec-by-example kit and the guided path

- **Outcome:** an owner who chooses guided makes the rulings, confirms the walk-through, and gets examples the program is built to.
- **Criteria:**
  - The kit ships and recipe builder copies it into its guided step.
  - Rulings are recorded as owner decisions; every guided expected result cites one, and the check fails one that does not.
  - `source: guided` is accepted and reported at the approval gate; guided examples count toward three without the warning.
- **Effort:** L

### Recipe builder places the role in recipes it designs

- **Outcome:** a designed recipe with a step that turns intent into tests carries the kit.
- **Criteria:**
  - The design can name the role for a step; `generate` copies the kit; the package review checks it is unchanged.
- **Effort:** M

### The `spec` expert subject

- **Outcome:** `ask_sme spec` answers questions about examples and tests, as advice.
- **Criteria:**
  - Routing, allowed references and refusals are tested; promotion works as for any subject.
- **Effort:** S

### Manual

- **Outcome:** the manual explains purpose, choice and the three paths, with one worked program, and the spec expert.
- **Criteria:**
  - The new sections and their anchors exist and are linked from `#engineered-programs`.
- **Effort:** S

## Log
