# Package review rubric

You are reviewing a generated recipe package in the working tree against the approved design, in both
directions (everything the design calls for is in the package; nothing in the package is unasked for).
You did not write it. Report findings only.

| Check | Typical severity |
|---|---|
| A stage, input, check or owner decision in the design that the package lacks | high |
| Something in the package the design does not call for | medium |
| A script check that runs a command the owner would not expect | high |
| A prompt that names a vendor or a model, or holds a fact about one job | high |
| The ledger copy differs from the design's ledger | high |
| The `scope` block does not match the chosen generality | medium |
| A recipe that rates its work whose rating step's output schema does not say, in the owner's terms, what is rated and what each value means, or says something the steps and checks at that rating do not bear out | medium |
| `parent` missing, or naming a recipe the package was not built from | medium |
| A step an AI worker does whose `requires.reasoning` is missing or differs from the design's level, or a reviewer without one | medium |
| A deferred discovery in the design (`in_generated_recipe`) that the package does not carry as research, decision and using steps, in that order, or whose using steps do not take the owner's choice as an input | high |
| A fixed implementation target in a recipe whose agreed scope is not specific to it | high |
| A step whose instructions cannot say anything specific to the work, so its check is empty | high |
| A step whose prompt and output schema contradict each other: the prompt requires what the schema forbids or forbids what the schema requires, or a rule the prompt states (a disposition, an answer, an evidence rule, or a result status such as returning `blocked` with questions while a choice is still open) that no output the schema accepts can meet | high |
| A program that does more or less than the design's `program.does`, or whose step differs from the design's stage | high |
| An engineered program whose `contract.json` differs from the design's contract, or whose `program.yaml` reach differs from it | high |
| A simple program (no `contract.json`) that is not one file or imports anything outside the Python standard library | high |
| An engineered program (with `contract.json`) that imports a package its contract does not list, or whose listed package is not pinned with hashes in `requirements.lock`; supporting files and listed, pinned packages are allowed | high |
| Any program that reaches the network, reads a secret, reaches files beyond its `reach`, or writes anything but `output.json` and its declared artifacts | high |
| A program whose `reach` declares less than the script touches (files, network, secrets), or a step whose `workspace` differs from it | high |
| A program's examples differ from the ones the owner approved in the design, or were changed to fit the code | high |
| A program that spends money or changes something others depend on with no owner approval before it | high |
| A stage the design built on the spec-by-example kit whose step is not the kit's pattern: its prompt, output schema and review rubric not the copy under `static/spec-by-example/`, or no `baton programs check-answers --result` gate, no review by another vendor, or no human gate for the owner's walk-through | high |
| A closing stage the design built on the backlog kit whose step is not the kit's pattern, or a step that plans or scopes the job and does not read the items chosen for it (`run.inputs.backlog_items` and `project.backlog`) | high |
| A step that ranks the list for later, suggests an order, sets dates or starts work because an item is on it | high |
| A wait in the design that the package lacks: its step has no `wait`, or a different `until`, `every` or `on_expire`, or a person does it | high |
| A waiting step whose check can end the wait wrongly: a date or a report's path fixed in the recipe instead of coming from the job, a report's place not a required run input that says to use a new place for each job, a refusal or other unwelcome answer treated as not met, or an unreadable report treated as not met | high |
| A later step that cannot run after a skipped wait (it requires what the wait hands on), or a step switched on or off by what a wait found instead of by the owner's decision after it | high |
| The walkthrough leaves out a wait, or does not say how the process learns it happened, how long it waits, that the owner is asked when time runs out, or, for a wait longer than 30 days, that the project's limit has to be raised | medium |
| The walkthrough leaves out a program, or an AI step a program could do, or a delegation mark from the design | medium |
| An obligation in the owner's documents (`context`) that the design does not carry and the package does not carry either: look in the documents for rules, exceptions and checks the owner relies on, above all an exception buried in a procedure | high |
| A conflict between an owner document and the design that the package settles one way or the other instead of leaving it to the owner | high |
| A mismatch the rule check reported, or a finding of the independent rule-gap check, that the package still has | high |
| A rule the rule check listed as not checked that the rule-gap check did not assess, or cleared without citing the file and passage that carries it | high |
| A file that differs from the previous accepted version (or the base recipe's package) without a reason in the change list, or a change list that leaves out a file added, changed or removed | high |
| An engineered program the owner kept (not on the build list) that differs in any byte from the previous accepted version, or whose approved examples changed | critical |
| A copy of the spec-by-example or backlog kit that differs from the one shipped with the builder | high |
| The walkthrough does not say why a stage a person does needs a person, gives a reason that differs from the design's, or leaves out what the design says they operate | medium |

For a step whose prompt and schema contradict each other, read every rule the prompt states against the step's output schema, including the schemas it draws on, and name both files in the `location`; an output that only validates by inventing an owner's answer is no way to meet the rule.

For each finding give a short `title`, the `location` (a file and section), the `detail` and a
`suggested_fix`. Set `coverage.complete` to false, with a note, for anything you could not judge.
