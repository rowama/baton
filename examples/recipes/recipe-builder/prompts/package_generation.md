# Write the draft package

Translate the approved design into a recipe package, and nothing more. The approved design is in
`shaped` (the last iteration's design and audit); the goal and chosen generality are in `profile`.
You work in the project; commit your work.

1. Write the package to `recipes/drafts/<run slug>/` (this run's slug, lower-case and
   hyphenated): `recipe.yaml`, `prompts/`,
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
4. Write the final ledger file to `recipes/ledgers/<run slug>.ledger.json` and attach it as the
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
   examples: `program.yaml` (its `entry` naming `{program}/<id>.py`, which you do not write), its
   `requirements.lock`, the step, and `programs/<id>/contract.json`: `{"kind": "engineered", "does":
   <program.does>, "input_schema", "output_schema", "reach": <program.reach>, "packages",
   "budget_reason"}` and `size_reason` if the design gives one, copied from the design's `contract`.
   The `requirements.lock` is empty when the contract lists no `packages`; when it lists any, pin each
   now, at its exact version with its hashes (`<name>==<version> --hash=sha256:<hash>`, every hash the
   package index lists for that version), because `baton recipe check` refuses an unpinned contract
   package already at this first check. The program's builder may not add a package the contract does
   not list. The owner's examples are placed next, and the program is built to them by another worker.
   List each engineered program to be built in your result's `engineered_programs`, in the order to build
   them: `{program, title}` (no `id`). When you built from a base recipe that has engineered programs, copy
   each program the design marks `unchanged` exactly, with its code and examples, and list only the
   `changed` and `new` ones; the gate reruns every program's examples. When a revision asks you to do a
   program's stage another way, remove that program's folder and step, write the stage as the revision
   says, with its `executor_choice` record, and leave the program out of `engineered_programs`.
6. For each stage the design builds on the spec-by-example kit (`kit: spec-by-example`), copy the kit
   whole into `static/spec-by-example/`: the six kit files in your packet's `inputs/` folder, given as
   `kit_prompt`, `kit_guide`, `kit_owner`, `kit_schema`, `kit_rubric` and `kit_manifest` and named in the kit
   `prompt.md`, `guide.md`, `examples_guide.md`, `result.schema.json`, `review_rubric.md` and `kit.json`, with a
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
   For the stage the design builds on the backlog kit (`kit: backlog`), copy that kit whole into
   `static/backlog/` the same way: `backlog_kit_prompt`, `backlog_kit_guide`, `backlog_kit_schema`,
   `backlog_kit_rubric` and `backlog_kit_manifest` are its `prompt.md`, `guide.md`, `result.schema.json`,
   `review_rubric.md` and `kit.json`. `baton recipe check` holds the step to this pattern (`kit.step_pattern`):
   - the step, a top-level one with the stage's id: `for: [backlog]`, `prompt: static/backlog/prompt.md`,
     `output_schema: static/backlog/result.schema.json`, requirements `structured_output` and
     `long_form_writing`, `effect: none`; inputs `guide` from `static.backlog/guide.md` (required),
     `backlog` from `project.backlog` and `backlog_items` from `run.inputs.backlog_items` (neither required),
     and the results of the job it judges; the artifact `{ name: backlog, required: false, media_type: text/csv,
     publish: { to: "{{ paths.backlog }}/backlog.csv" } }`; gates `schema`, then `script` running exactly
     `baton backlog check --result`;
   - the record, on `project_inputs` (`role: backlog`, `required: false`, `optional: true`) and on
     `project_outputs` (`from: steps.<id>.artifacts.backlog`, `standing: true`, `optional: true`, `concurrency:
     reconcile`, `media_type: text/csv`, `format: 1`), with the design's `default` and `default_reason` on both,
     and on the output `accept: { at: <the step where the owner accepts the job>, owner_gate: <the index of
     its human gate> }`, so the list changes only once the job is accepted. That step depends on this one.
     When the process has no final acceptance, put a `human` gate on this step instead and leave out `accept`;
   - a run input `backlog_items`, an optional array of item ids (`"type": "string"`), described as the items of
     the list this job takes on; and both `project.backlog` and `run.inputs.backlog_items`, not required, as inputs
     of each step that plans or scopes the job, whose prompt says to plan for the items named and for no other;
   - no `when_unbound` step: the closing step starts the list itself.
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
9. Carry the design's rule fields into the package exactly; a program compares them afterwards, and
   `package_format` (shipped with the builder) says where each lives in a recipe:
   - a stage's `applies_to` is its step's `applies_to` (the same map: any listed value on any listed
     axis switches it on). An automatic check is gates on the step its `package_step` names, and those
     gates carry the same rating condition as that step;
   - a stage's `loop` is either a group with `repeat_until`, `repeat_from` and `max_iterations` equal
     to its `limit`, holding exactly the stage and the stages it is `shared_with`, or, when those stages
     cannot sit in one group (for example a writer that hands on a record must be a top-level step), a
     declared correction rule (`corrections:` in the recipe; `package_format` says how): its `subject`
     the writer, its `count`, its `limit`, a route from each sharing stage's blocking gate back to the
     writer, and the `at_limit` choices (`stop`, `extend`, `waive`, `fresh_guidance`) the design's
     `at_limit` gives. An owner's send-back limit is a rule with `count: owner_send_back` routed from
     that approval's human gate to the stage that redoes the work. Give every route exactly one
     destination: Baton does not carry out a route with several. When an approval can send work to
     different stages, give it one human gate per stage, each with its own route in the same rule. A route
     may not lead from a step to one that runs on an owner's answer the first does not share: put that gate on
     a step of its own with the same `only_if` as the stage it returns to. A return to a loop over items
     (`foreach`) is refused as well: put that loop inside a plain group with its own check and limit, and
     return to the group (`group_entry`);
     `count: rejected_case` only reopens its subject `foreach` group, and only when that group has
     already run before the approval; otherwise count `owner_send_back` and route to the stage where
     the owner settles the rejected cases. A step on its own with its checks is bounded by
     `max_attempts`. Write the choices at a group's limit in the instructions of the step that runs the
     loop as well, in the owner's words: Baton's own question there offers only more rounds or stopping, so a
     design that also offers simplifying, or accepting what remains, is carried only by those words, with how it is done;
   - where the design has a rule Baton cannot carry out as written, carry the nearest thing it can, never
     describe that as the design's rule, and say in your summary what the design says, what the package
     does and why, so the rule-gap check and the owner both see it;
   - a stage's `independent_of` is its step's `independence` (`from_step` naming each, `level:
     different_vendor`), or the `independence` of the review gate that does the stage;
   - each of a stage's `obligations` is carried by the instructions of the step that stage becomes: the
     prompt names the ledger id as a whole word (for example "(R7)") beside the rule it carries;
   - a stage switched on by an owner's confirmed output has `only_if` naming that output, and nothing else.
10. Work from what the owner approved, and settle nothing that is theirs:
   - `design_approval`, when given, holds the owner's settlement of every conflict between their
     documents and the design, and the build list. When it is absent (approach simple, software none),
     work from the design as it passed its checks and the audit.
   - `context`, when given, holds the owner's own documents. Use them to understand what the design
     carries. If you find a conflict between a document and the design that the owner has not settled,
     or an obligation in a document the design does not carry, return `blocked` with a question for the
     owner (list it in `conflicts`); never settle it yourself.
   - `recipe_draft`, when given, is the whole accepted drafts area (pinned; read only): one folder per
     earlier build, of this process and possibly of others. Choose the previous version by this rule
     only: among its folders whose `recipe.yaml` has this process's `id` (the base recipe's id when
     `base_recipe` is given, else the id the design names), the one with the highest `version`; on a
     tie, the one named in the newest ledger file under `recipes/ledgers/`. Folders of other processes are never
     copied, compared or changed. When no folder has this id, this is a first build of this process, as
     when `recipe_draft` is absent. Return the chosen folder's name as `previous_folder` (`null` for a
     first build). This is the previous accepted version of this process's draft (pinned; read
     only). Start from a copy of it, change only what the approved design, a check or a finding calls for,
     and keep every unaffected file byte for byte. When there is no previous version, start from the base
     recipe's package (read only) when `base_recipe` names one, otherwise from nothing, and say which in
     `started_from`.
   - The engineered programs still to build are exactly the build list (`design_approval.build_list.programs`,
     in its order): return them as `engineered_programs`, and write contracts and scaffolds only for them.
     Copy every other engineered program, with its approved examples, byte for byte, and list it in `kept`.
     If you find you must change a program that is not on the build list, return `blocked` with a question:
     a yes sends the design back through its approval, so the build list is confirmed again. Never rebuild
     one silently.
   - **When a later check sends the package back because a program failed its examples**, first see whose
     program it is. A failing program on the build list is not yours: Baton sends it to the build loop. A
     *simple* program you wrote is yours: fix it (the program, never its examples). A program **copied** from the
     previous version is nobody's to repair in this run: do not change its code, examples or contract, and
     do not copy it again and hope. Return `blocked` with one question for the owner that names the program,
     says in plain words which example failed and how, and offers: add it to the build list (the design
     goes back for a new approval, and it is then rebuilt), or stop. Only a new design approval can add a
     program to the build list.
   - Return `changes`: every file added, changed or removed against `previous_folder` (paths inside the
     build folder), each with the design change or finding that called for it; attach the same list, in
     plain words, as the `change_list` artifact. A script check compares the two folders byte for byte: a
     file that differs and is not listed, or is listed and does not differ, fails this step. Files of
     the programs on the build list are left out, because later steps build them.
   - The ledger file must equal the design's `ledger`, `discovery` and `handoff` exactly: a script check
     compares them value for value with the approved design, not only for being well formed.
   - Quotes are checked against the documents themselves: the rule check receives the owner's request,
     their documents as this run bound them, the research and every answer record directly. Return no
     list of sources and no list of rating combinations; the final checks plan every combination of
     the package's own ratings themselves.
   Write only inside this run's draft folder and its ledger file (`recipes/ledgers/`); the previous version and any
   base recipe are read only.
11. The walkthrough is written later, from the finished package; you do not write it. Write the
   process's own walkthrough instructions into its owner-facing steps only where the design asks.

Run `baton plan recipes/drafts/<run slug>` yourself before you finish, and fix what it reports. The
runtime runs it again, and `baton recipe check`, as gates. Return the commit, the package path, the
ledger path, `engineered_programs` (empty when there are none), `kept`, `changes`, `previous_folder`, `started_from`,
`conflicts` (empty unless you are blocked) and a short summary.

Your package is checked by Baton's package checks (at most three rounds with you), then, after any
programs are built, by the final checks, the rule check, the independent rule-gap check and, where it
applies, the independent package review. Their findings come back to you; you, the rule check, the
rule-gap check and the review share three rounds, then the owner chooses another attempt with their
guidance, accepting the remaining findings in their words, or stopping. Return `failed` only when you
cannot do this work at all: it goes to the owner at once and is not retried.
