# Build the recipe package

Translate the approved design into a recipe package, and nothing more. The approved design is in
`shaped` (the last iteration's design and audit); the goal and chosen generality are in `profile`.
You work in the project; commit your work.

1. Write the package to `recipes/drafts/<run slug>/` (the run slug is the one `profile` was
   published under; use the same words, lower-case and hyphenated): `recipe.yaml`, `prompts/`,
   `schemas/` and `static/` as needed. Use the recipe format the other shipped recipes use. Name no
   model or vendor of a worker in the recipe: require capabilities, never a model. A product or
   standard the owner's work is *about* (a legitimate target of what the process delivers) may be named
   when the agreed scope is specific to it; otherwise the target is a run input.
2. Include a `scope` block that states what the recipe covers, what it is not for (naming a recipe
   that is, when you know one) and what varies by job. Set `parent: {id, version}` to the recipe in
   `profile.existing_recipe`/the base recipe when you built from one, otherwise `parent: null`.
   If the recipe rates its work (`complexity`), say what each rating means, for an owner who has not
   read the recipe, in the rating step's output schema: a `description` on `level` that says what is
   rated, then one line for each value, `<value>: <what it means>`. (For a recipe with axes, the first
   goes on each axis and the lines on its `value`.) Use the owner's terms and plain words. Where a
   rating's name could be taken for something in the owner's own work, say which it is not. Describe the
   ratings the design has; never add one to have something to describe.
3. A fact about the owner's one job (an `instance` ledger entry) goes in no prompt and no static
   file. Write it into an example run input instead.
4. Write the final ledger file to `recipes/drafts/<run slug>.ledger.json` and attach it as the
   `ledger` artifact: a JSON object `{"ledger": <the design's ledger, copied exactly>, "discovery":
   <the design's discovery records, copied exactly>, "handoff": <the design's handoff>}`, each
   copied exactly. Do not edit any of them.
   A record with timing `in_generated_recipe` is part of the process: write its research stage
   (it requires `web_access`), its decision stage (a human gate, taking the research output as a
   required input) and the stages named in `generated.consumers`, each taking the decision stage's
   output as a required input, with the ids `generated` names. The target is a run input of the
   recipe, never a fixed value.
5. For each stage the design gives to a `program`, write the program and the step that runs it (§5.9 of
   the format; `spreadsheet-reconcile`'s `programs/csv_diff/` is a worked example):
   - `programs/<id>/<id>.py`: one file, the Python standard library only, no network, no secrets. It
     reads the inputs file named by its first argument (one JSON object keyed by input name; a
     file input is `{"path", "media_type"}`), writes `output.json` (a JSON object) and any
     artifacts (`<artifact>.<ext>`) into the folder named by its second argument, and nothing else.
     On input it cannot handle it prints a plain reason on stderr and exits 1. It does exactly what
     the design's `program.does` says, no more.
   - `programs/<id>/program.yaml`: `id`, `description` (the design's `does`), `runtime: { kind: python,
     version: ">=3.10" }`, `entry: ["python", "{program}/<id>.py", "{input}", "{output}"]`,
     `dependencies: { lock: requirements.lock }` and `reach` from the design
     (`{ workspace: none, network: false, secrets: [] }` unless the design says otherwise).
   - `programs/<id>/requirements.lock`: empty (a simple program needs only the standard library).
   - each of the design's examples as `programs/<id>/examples/<name>/`: `input.json` (the JSON
     inputs), `inputs/<input name>.<ext>` (each file input), `expected.json` (the output, exactly)
     and `expected/<artifact>.<ext>` (each artifact, byte for byte; Python's `csv` module ends
     lines with `\r\n`).
   - the step: `program: <id>` in place of `requires` and `prompt`, `workspace` equal to the program's
     `reach.workspace`, its inputs, an `output_schema` for `output.json`, its artifacts and a
     `schema` gate. A program that spends money or changes something others depend on runs only after
     a step where the owner approves (a `human` gate before it).
   For a stage the design gives a `wait`, the program is a check that Baton runs again until it is met:
   - the step, keeping the stage's id, adds `wait: { until, every, on_expire }`, copied from the design
     (no `every` when the design gives none), and names its title for what it waits for. Its `output_schema`
     leaves out `met`: Baton takes `met` off before it checks the output. Never `workspace: write`.
   - the program always writes `met`: `{"met": false}` and nothing else while it has not happened, and
     `met: true` with what the stage hands on when it has. It changes nothing.
   - for a `date`, the step takes the date from the run input or output the design's `date_from` names;
     the program compares it with today and never writes today's date.
   - for a `report`, the run input named by `place_input` is required in the run inputs schema, with a
     `description` that says what goes in the file, gives an example place, and says to use a new place for
     each job. The step takes it as an input and has `workspace: read`; `program.yaml` passes the project as
     the third argument (`"{workspace}"`). The program looks only there, refuses a place outside the
     project, treats no file as not met, and exits 1 on a file it cannot make sense of (Baton looks again,
     and tells the owner after three such looks in a row). Write each example's project files under
     `examples/<name>/workspace/`.
   - for a `source`, the program is engineered (below): write its step with its `wait` all the same.
   - after `on_expire: skip`, no later step may have what the wait hands on as a `required` input.
   - where the design has the owner decide after a wait, that is a person's step whose output says what
     they chose, and later steps that depend on it have `only_if` naming that output, never the wait's.
   Run `baton programs test recipes/drafts/<run slug> --require-examples --allow-unbuilt` yourself and
   fix the program (not the example) until every example passes; the runtime runs it again as a gate.
   An example the owner approved is never changed to fit the code.
   For a program the design gives as `kind: engineered`, write everything but its code and its
   examples: `program.yaml` (its `entry` naming `{program}/<id>.py`, which you do not write), the empty
   `requirements.lock`, the step, and `programs/<id>/contract.json`: `{"kind": "engineered", "does":
   <program.does>, "input_schema", "output_schema", "reach": <program.reach>, "packages",
   "budget_reason"}` and `size_reason` if the design gives one, copied from the design's `contract`.
   The owner's examples are placed next, and the program is built to them by another worker.
   List each engineered program to be built in your result's `engineered_programs`, in the order to build
   them: `{program, title}` (no `id`). When you built from a base recipe that has engineered programs, copy
   each program the design marks `unchanged` exactly, with its code and examples, and list only the
   `changed` and `new` ones; the gate reruns every program's examples. When a revision asks you to do a
   program's stage another way, remove that program's folder and step, write the stage as the revision
   says, with its `executor_choice` record, and leave the program out of `engineered_programs`.
6. For each stage the design builds on the spec-by-example kit (`kit: spec-by-example`), copy the kit
   whole into `static/spec-by-example/`: the six kit files in your packet's `inputs/` folder (`prompt.md`,
   `guide.md`, `examples_guide.md`, `result.schema.json`, `review_rubric.md`, `kit.json`), with a
   shell copy, byte for byte, never retyped or edited; `baton recipe check` refuses a copy that differs
   (`kit.modified`). When you build from a base recipe whose copy is older, replace it whole with this
   one and say so in your summary. Write the step to the kit's pattern: `prompt:
   static/spec-by-example/prompt.md`, `output_schema: static/spec-by-example/result.schema.json`, an
   input `guide` from `static.spec-by-example/guide.md` plus what the stage needs (the owner's intent
   it turns into examples), requirements `structured_output`, `long_form_writing` and
   `technical_reasoning` at tier `strong`, and gates `schema`; `script` running `baton programs
   check-answers --result`; a `review` by a different vendor (`independence: { from_step: <this step>, level:
   different_vendor }`) with `rubric: static/spec-by-example/review_rubric.md`, blocking on critical
   and high; and a `human` gate, "Do these examples say what you mean?". The step that builds to the
   examples is `independence`-bound to this one at `different_vendor`.
7. For each step an AI worker does, copy the design's `reasoning.level` for the stage to
   `requires.reasoning`. A `review` gate's `reviewer_requires` says one too: `high` when the reviewer has
   to weigh the work, `medium` when it compares it with a short list. Never pair tier `strong` with
   `reasoning: low` (`baton recipe check` warns). A step a person or a program does has none.
   For each worker step, declare what it may change, when that is clear from what it does: `effect:
   none` for a step that only reads and writes its result, `effect: reversible` for one that changes
   only files in the project (kept in git), `effect: irreversible` for one that spends money, sends
   something or changes something outside the project. Leave `effect` out when you cannot tell (for
   example a step that searches the web or calls another service). A step with `effect: none` whose
   gates can be run again safely also gets `repeatable: true`. Baton tries cheaper models only on
   steps declared `none` or `reversible`.
8. Write the records the process offers from the design's `handoff` (pattern 11; §5.1 of the
   format). Write no `continuity`: it follows from the records each body of work keeps.
   `baton recipe check` holds the recipe to the design:
   - For each record, a `project_outputs` entry: its `role`, a `description` (what it `holds`), and
     `from` the step of the stage that produces it, keeping the stage's id as the step's id:
     `steps.<id>.artifacts.<name>` for an artifact that step publishes to a fixed `publish.to`, or
     `steps.<id>.workspace` with a `path` for a file a `workspace: write` step commits. Say
     `standing: true` for a standing record. A standing record's path never uses `run.*`.
   - A standing record is also a `project_inputs` role of the same name (`required: false`), which
     the producing step reads (`project.<role>`), and has the design's `concurrency` (leave it out
     for `reconcile`, the default).
   - An optional record says `optional: true`, with the design's `default`, `default_reason` and
     `requires`, copied exactly, on both its `project_outputs` and its `project_inputs` entry. An
     intrinsic record says none of them.
   - A stage the design does only for records keeps its `for` as the step's `for: [<role>]`. Shared
     work has no `for`. An intrinsic record's producer has no `for`.
   - The producing step's prompt says to update each record as part of its work, or to declare it
     unchanged with a reason (`unchanged` in its result), as the design's `update` says.
   - Establish each standing record as the design's `establish` says: a step (or a gate, such as
     the owner checking the first version) with `when_unbound: [<role>]`, which runs only when the
     project had no such record, sized as the design's `proportion` says.
   - A `review` truth level is a `review` gate on the producing step, with a rubric that compares
     the record with the work; a `program` truth level is a `script` gate on it running the
     program that checks the record. For an optional record it is a gate of its own with
     `for: [<role>]`, checking only the record: never a criterion added to a
     shared review, so a body of work that does not keep the record still gets every check the
     rest of the work needs. Both come before the run's last owner approval.
   - Do not make a standing record's only producer depend on a rating, `only_if` or
     `when_unbound`, unless the design gives a `skippable_reason`.
   - A bundle record (`bundle: true`) says `bundle: true` on both its `project_outputs` and its
     `project_inputs` entry. It comes `from: steps.<id>.workspace` of a `workspace: write` step,
     with a `path` that is the folder (`{{ paths.<name> }}`, never the project's root and never a
     file), and `concurrency: serialize`. Publish no artifact and keep no other record inside that
     folder.
   - A record with `renamed_from` says the same `renamed_from` on both its `project_outputs` and its
     `project_inputs` entry; a record whose `format` is above 1 says that `format` on its
     `project_outputs` entry, and its `project_inputs` entry reads it (`formats` with that format,
     and the earlier ones the producing step can still read). Never rename a role or change a
     format the design does not.
   - Each record the design `reads` from other work is a `project_inputs` role of that name
     (`required: false`), with `optional: true`, `default` and `default_reason` when the design
     marks it optional, `bundle: true` (with its `file`, when the design names one) for another
     process's bundle, and the design's `formats` when it gives them.
   In the walkthrough, say which records the process can keep, which are kept unless the owner says
   otherwise and why, what each job leaves for the next, how it is kept true, and what happens when
   two jobs run at once, in the owner's words.
9. Write the `walkthrough` artifact (markdown) for the owner: what the process does, who does each
   stage, why each stage a person does needs a person (the design's `person` reason, in the owner's
   terms, and what they operate where it names something), what they decide, what happens when something fails, and what it covers and does not.
   Say plainly when and how the owner will choose how the work is done (decided now, in what they
   approved, or at a stage of the process before the work that depends on it), and what the process
   will do to find the options. Then these lists:
   - **Small programs in this process:** each program, what it does, what it needs installed (Python,
     nothing else, or the packages a program built to your examples needs) and what it may touch
     (for example "does not open your files and does not use the internet"). Say which programs will
     be built to examples you supply, and what those examples are.
   - **What this process waits for:** each wait: what for, how it will learn that it happened (for a report:
     who writes the file, what goes in it, and that each job has its own), how long it waits, and that the
     owner is asked when time runs out, with their choices. Say that the process looks whenever their
     assistant picks the work up, that this computer can also look regularly if they want it to, and that
     nothing needs to stay open. When a wait is longer than 30 days, say that the project's own limit has
     to be raised first, or the wait is cut to it.
   - **Parts an AI helper does that a program could do:** each one, what a program would have given
     (the same result every time, no cost each run, no AI service needed), what it would have cost,
     and why it was not used (your limit on programs, your choice, or too big for a small program).
   - **Examples you will work out with an expert:** for each stage built on the spec-by-example kit,
     what it turns into examples, that an expert will ask you only the decisions that are yours, and
     that you confirm each example in your own words before anything is built to it.
   Leave out a list that would be empty. Mark the parts where letting your own AI assistant act for
   you would be risky, and say why. No file names, no jargon.

Run `baton plan recipes/drafts/<run slug>` yourself before you finish, and fix what it reports. The
runtime runs it again, and `baton recipe check`, as gates. Return the commit, the package path, the
ledger path, `engineered_programs` (empty when there are none) and a short summary.
