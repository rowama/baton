# Where the design's rules live in a baton-recipe/1 package

This reference ships with the builder so that no later run needs an earlier builder to find these names.
It was established once, when this version of the builder was written, from Baton's own recipe format and
its loader (baton 0.1.0, format `baton-recipe/1`). The rule check program fixes the same names in its code.

## The manifest

- The package's manifest is `recipe.yaml` at the folder's root, in **YAML**; schemas are JSON files; a
  program's settings are `programs/<id>/program.yaml` (YAML).
- `steps` is a list. Each entry is a **step** (has `requires` and `prompt`, or `program`) or a **group**
  (has `steps`). A step inside a group has the path `<group>/<step>`; step ids are unique in the whole
  recipe.

## The four rules

| Design field | Where it lives in the package |
|---|---|
| `applies_to` (rating condition) | `applies_to` on a step, a group or a gate: a map from axis to the values that add it. It holds when **any** listed value on **any** listed axis holds (OR across axes). Absent: always. A step inside a group also needs its group's condition to hold. A gate with its own `applies_to` is added only at those ratings. |
| `loop.limit` and its members | A group with `repeat_until`, `repeat_from` and `max_iterations` (the limit); its members are the group's `steps`. A single step with its gates is bounded by `max_attempts` (the step's own, else `defaults.max_attempts`). |
| `loop` shared by steps that cannot sit in one group | A top-level **correction rule** (`corrections:`), each `{id, subject, count, limit, routes, rows?, at_limit}`: `subject` the writer (`{step: <id>}`) or a `foreach` group (`{group: <id>}`, per item); `count` one of `review_round` (late reviews of one writer's drafts: `findings`, `review` or `program_verdict` gates), `gate_failure` (failed `script`/`schema` gates), `owner_send_back` (an approval's `human` gate rejected) or `rejected_case` (rejected examples per item and case; needs `rows: {input, subject_id, case_id}`, the approval's input whose rows are the cases); `routes` each `{when: {step, gate (index, or type when the step has one), outcome}, to: [{step: <earlier top-level step>} | {group_entry: <group>}]}`, the outcome being `blocking` (findings, review), `defect` (program verdict), `rejected` (human) or `failed` (script, schema). **Give each route exactly one destination.** The loader accepts several, but the runtime carries out a return only when its route has one, and offers no choice between them; the outcome then only fails the step. A rule may have several routes, each from its own gate, sharing one count: an approval that can send work to different stages has one human gate per stage. The loader refuses a route whose destination has an `only_if` its source does not share, so a gate that returns to such a stage sits on a step of its own with the same `only_if`; it also refuses a return to a `foreach` group (except by `rejected_case`), so such a loop sits inside a plain group with its own `repeat_until`, and the route names that group. The source of a route must be a top-level step. `rejected_case` always reopens its subject group, whatever `to` says, and only a group that ran before the approval; its rows must carry the group's own item ids, which Baton assigns. `baton plan` prints each rule as it resolves. |
| `loop.at_limit` | For a group: Baton offers the owner one more round or a stated number up to the limit, or stop, and nothing else; write every choice the design gives in the loop step's instructions, with how one that Baton does not offer (simplifying, accepting what remains) is carried out. For a declared correction rule (below): its `at_limit` list, which a program can read: `stop`, `{extend: [n, ...]}`, `{waive: {step, gate}}` (one of the rule's own checks, a gate a waiver may cover) and `{fresh_guidance: n}` (`review_round` only). |
| `independent_of` | `independence: { from_step: <id or list>, level: different_vendor }` on a step, or on a `review` gate. `from_step` must name the step itself or one of its ancestors. |
| obligations | Carried by the instructions of the step: its `prompt` file. The prompt names the ledger id as a whole word. |
| switched by an owner's answer | `only_if: steps.<id>.output.<path>`, naming one output of a person's step (`requires: { capabilities: [human_judgment] }`) or of the step that sets the ratings; true when the value is true, non-zero, or a non-empty text, list or object. |

## Stages that are not steps

- An **automatic check** stage is a set of gates (`schema`, `script`, `findings`) on the step whose output
  it checks; give that step as the stage's `package_step`.
- An owner's approval may be a `human` gate on a step rather than a step of its own.
- The step that sets the ratings (`complexity.triage_step`) is always run, and the owner approves the
  ratings on it.

## Other settings a design may need

- **A binding program verdict.** A program step that checks work can hold it: a `program_verdict` gate
  (`subject`: a required input that is a step's output or artifact, a project document or a run input;
  `passed`: a boolean field of its report; optional `defects` and `unresolved`, arrays of objects with
  `id` and `description`). The step must be `workspace: none` and read only pinned inputs; work that
  depends on it waits for its clearance.
- **A record handed on only once accepted.** On a `project_outputs` entry: `accept: {at: <later top-level
  step>, checks: [{step, gate}], owner_gate: <human gate on at>, together: <set name>}`, and for a
  workspace record `amend_by: [<other workspace writers>]`. Each check is a top-level step that reads
  `candidate.<role>` as a required input. Until `at` passes, no other work sees the draft.
- **One safe restart.** `restart: once` on a worker step that can run again from the same packet: an
  interrupted worker (no result, or out of time) is restarted once without spending an attempt; a second
  interruption goes to the owner.
- **Gate reports are not inputs.** A later step cannot read what a `script` gate printed. When a later
  step or the owner must see a check's report, a step runs the same command (read only) and returns its
  output, with the command itself as its gate.

## Gaps found (things the format or runtime cannot do)

1. **A loop that returns to a record's producer** is a declared correction rule, not a group: Baton counts
   it and sends the work back (this builder's `late_checks`). Its destinations must be top-level steps or
   a group's entry; a return to a step inside a group (one program's builder), or to a loop over items, is
   not possible. So the per-program loop sits inside the plain group `build_programs`, which a failed final
   check of a built program reopens: every program on the build list goes round again, and one that still
   passes is left as it is. That group needs a check of its own to be reopened: `built_programs_check`. The
   reopened builder is not handed the failing check's report; it runs the tests itself.
2. **A standing folder named for each run.** A standing record's path may not use `run.*`. The builder's
   kept draft (`recipe_draft`) is therefore the drafts folder as a whole (`recipes/drafts`), one writer at a
   time; each job adds a fresh folder named for its run inside it, and earlier folders stay for readers.
   The ledger file of each run is a record of its own, so it sits outside that folder, in
   `recipes/ledgers/`: Baton refuses to start a job that would write another record inside a kept folder.
3. **A group's outputs.** `steps.<group>.outputs` arrives as a list of rounds, each
   `{"id", "item", "outputs": {<step id>: <its output>}}`; a step inside a group cannot be referred to
   from outside it, and the results of a group inside the group are left out. A program that needs the design receives this list and takes the last entry's
   `outputs.design`.
4. **Guided examples by name.** Baton's examples check looks up the owner's answers and approvals of guided
   examples on a step named `guided_examples`; the builder's guided-authorship stage keeps that step id.
5. **What the owner is offered at a group's limit** is Baton's own: more rounds or stop. Only a correction
   rule's `at_limit` is a setting a program can read, and no setting offers simplification. The approved
   design gives the owner a third choice when a program's rounds run out, simplification through a revised
   package; it is written in `prompts/program_build.md`, and carried out by revising `package_generation`.
   The rule check lists it as not checked, and the rule-gap check reads the instructions for it.
6. **Answers on record for drafted examples.** `baton programs check-answers` accepts only answers given
   to the authoring step itself, so a drafted case resting on an earlier recorded answer needs the owner's
   one-line confirmation in that step.
7. **Rejected examples: one count for the whole set, and one destination for each answer.** The approved
   design says: a rejected case returns to the source that wrote it, or to the routing when another source
   is to fill it, and each program may be sent back at most three times. The rule check cannot confirm
   either part, so read both here.
   - *Where it goes.* Baton sends one answer to one place. Each source therefore has its own question
     (`supplied_approval`, `guided_approval`, `drafted_approval`), whose no goes straight to that source;
     the last question (`examples_approval`) goes to the routing. When one answer rejects cases from several
     sources, it goes to the routing once, which passes each case to its own source.
   - *How it is counted.* **This differs from the design.** Baton counts per program only when the work to
     be redone sits inside one loop per program (`rejected_case`). These stages cannot: Baton finds the
     owner's answers to guided examples only on a top-level step (gap 4). So rule `examples_send_back` counts
     every return once, for all programs together. No program can go back more than three times without the
     owner allowing it, but with several programs the owner is asked sooner than the design says.
8. **What a returned step sees.** The step a rule reopens gets its previous result and the note that sent it
   back; the steps after it run again without theirs. Only the latest note is carried, so each note repeats
   the earlier ones that still stand. Reopening a group also uses one of that group's own rounds.
9. **A binding verdict reads only pinned inputs.** The approved design gives the rule check read access to
   the project. Baton refuses that for a step whose verdict is binding, and requires the step, `program.yaml`
   and the contract to declare the same reach, so all three say `workspace: none`. The design's four inputs
   (`design`, `package`, `sources`, `combinations`) keep their names and shapes; the saved package arrives
   beside them as `package_files` and each cited document as a field of its own, which
   `static/quote_sources.json` names for each source. Its report keeps the design's `mismatches` and adds
   `defects`, the form Baton's verdict reads. The contract's `budget_reason` lists every difference.
10. **Checks that need the recipe's own file.** A script gate runs in the project, where the recipe is at
   `.baton/recipes/<id>@<version>/`. `static/package_checks.py` is run from there, so its path in the gates
   changes with the recipe's version.
11. **Rating combinations Baton cannot rule out.** Every combination of the axes is valid to the loader,
   even one the rating step's schema forbids (for example quick with software); a full-build step's
   condition may need to name such a combination so its checks always run with its writers.
