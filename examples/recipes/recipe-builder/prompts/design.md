# Design the process

Design the process for the rung in `profile`, in plain terms first. The `patterns` input holds
reusable process shapes: use them, and say in `summary` where and why you depart from one. A
`context` input, when given, holds documents of how the owner works now: keep what works in them
(their checks, roles and lessons learned) unless the profile or research gives a reason not to, and
say in `summary` what you kept from them and what you changed, and why. They are evidence, not a
specification, unless the profile's ledger records that the owner made one.

Return `stages`. Split the work until each stage has one kind of work (patterns 8 and 9). For each
stage give:

- `traits`: what its work is like, with a one-line `basis`: whether complete `rules` can be written
  for every input in scope (`complete`, `partial`, `none`); the form of its `input` (`structured`,
  `open`); whether the same input must give the same result (`repeatable`: `required`,
  `not_required`); its `effect` (`none`, `reversible`, `irreversible`: it spends money, changes
  something others depend on, or cannot be undone); whether a correct result can still be wrong
  about the world (`result`: `certain`, `uncertain`); and how its output can be `check`ed
  (`mechanical`, `source`, `judgment`).
- `done_by`: the simplest means that can do it, by pattern 10: `program`, `automatic_check`, `person`
  or `ai`. Software before an AI worker.
- `kit: spec-by-example` for an `ai` stage that turns what the owner means into examples or tests
  (acceptance criteria into tests, a policy into worked cases). Baton ships a kit for that work: the
  stage asks the owner's decisions first, all at once, writes examples that each cite the answers they
  rest on, is reviewed by another vendor, and ends with the owner confirming each example in their
  own words. Use it instead of designing your own; the owner then needs no knowledge of how tests are
  written.
- `kit: backlog` for the one closing stage that keeps a list for later (*A list for later*, below).
- `acceptance`: the check on its output and what it establishes (`kind`: `format`, `rule`,
  `source` or `judgment`; `what`, in one line).
- what it needs, what it hands on, any decision the owner makes there, and what happens when it
  fails (`retry`, `revise`, `escalate`, `stop` or `accepted_risk`, with a `failure_note`).
- For a `program` stage, `program`: an `id` (lower case, digits and `_`), what it `does` in the owner's
  terms, its `input` and `output`, its `reach` (`workspace`, and `network: false` with no
  `secrets` at `software: simple`), and at least one worked example: the JSON `input`, any `files`
  it reads (`<input name>.<ext>` and their exact text), the `expected` output, any `artifacts` it
  writes (`<artifact>.<ext>` and their exact text), and what the example `says` in the owner's
  words. Draft the examples from what the owner told you; the owner approves them with the design.
- A program is `kind: simple` (as above) unless the run's `software` rating is `engineered` and the
  stage needs real engineering: a real data format, rules with exceptions, or a package. Then give
  `kind: engineered`, no drafted `examples`, and instead a `contract` (the `input_schema` of its
  inputs file, the `output_schema` of its `output.json`, every `package` it needs with `why`, and
  the `budget_reason`: why it is one program, with one command, inputs in and outputs out, nothing kept
  running and testable from examples; a `size_reason` only if it will be over 600 lines), `in_out`:
  one line in the owner's terms of what goes into it and what comes out each time the process runs
  it (for example "in: this month's bank export and the open invoices; out: each payment matched to
  an invoice, or listed for you to look at"), and
  `examples_needed`: at least three examples the owner should supply, each saying `what` goes in and
  what should come out in their terms, one of them `awkward` (a case the owner finds hard). It is
  built later, to the owner's examples, by another worker. When the base recipe already has the
  program, give `base`: `unchanged` when neither its contract nor the examples it needs change,
  `changed` otherwise; a program the base recipe does not have is `new`.
- For a stage that only waits for something outside the process (another party's answer, an event, a
  date), `wait`, beside its `program`, which is the check (pattern 12). Never give such a stage to a person
  who has to notice. Give:
  - `for`: what it waits for, in the owner's terms: the answer, not the answer hoped for ("the HOA's
    answer to the plan", not "the approval").
  - `signal`, and `lives`: where the information is, in the owner's terms. `date` needs `date_from`,
    the run input or earlier output that gives the date. `source` needs the `source` the owner named.
    `report` needs `report`: `place_input`, the run input by which each job gives the place of its own
    report file, and what the file `holds`. Never fix a date or a report's path in the process.
  - `until`, `every` when one interval is sensible, and `on_expire`: `escalate`, or `skip` with an
    `expire_reason` only where the later stages can do without what the wait hands on.
  - Its traits are `effect: none`, `repeatable: required` and `check: mechanical`: a check looks and changes
    nothing. Doing something so that it happens is a stage of its own, before the wait.
  - Its program's output always has `met` (`true` or `false`); with `true`, the rest is what the stage
    hands on, such as which answer came.
  - A `date` or `report` check is a simple program. Draft at least one example that is met and one that
    is not, true on whatever day they are run: for a `date`, one date long past and one far ahead, and
    never today's date in the output. A `report` check has `reach.workspace: read`, and its examples give
    the project files it finds in `workspace` (path and exact text); no file there yet is not met, and a
    file it cannot make sense of is an error, not "not met".
  - A `source` check is an engineered program with `network: true`. Its `contract` also takes an optional
    input, a saved copy of the source, which it reads in place of the internet, so that its
    `examples_needed` (one of them not met) can be tested without it.
  - Wait on the milestones the process needs, never one stage for each task of a list made during a
    job. A task list or schedule the process makes is a deliverable; the process does not manage it.
  - Where the work goes different ways after the wait, the next stage is the owner's decision: what a
    wait finds cannot switch a stage on or off.
- For an `ai` stage that software could do (`rules: complete` and `input: structured`, or
  `repeatable: required`), `executor_choice`: what `could_be` doing it, the `reason` (`ceiling`,
  `owner_choice` with the owner's confirmed entry as `ledger_id`, or `over_budget`), what it
  `gives_up` and what the software `would_cost`, in plain words.
- For each `ai` stage, and only for those, `reasoning`: how hard the model should think (`level`) and the
  `reason`, in the owner's terms. `low` is for copying, sorting or filling in to clear rules; `medium` for
  most work; `high` where several things must be weighed together, or a mistake is costly or hard for the
  check to catch (a plan, a design, a review of someone's work); `max` only for the hardest work, where
  waiting and paying more beats doing it again. A higher level is slower and uses more of the owner's plan
  or budget: choose the lowest that should do the work well.
- For each stage a person does, and only for those, `person`: why it needs a person. `needs` is one of
  `physical` (hands-on work in the physical world), `operation` (a person operates a machine, a device
  or outside software), `authority` (the owner's say, knowledge or choice, or speaking for them) or
  `identity` (it must be a particular person, by law or by the nature of the act); `reason` says why
  in the owner's terms. Pattern 10 has examples. For `operation`, and only then, `operates` gives the
  `name` of what is operated. When the owner has said how it is reached (a printer's web page, a
  device's app, a site's address), record that as a `discovery` with `timing: settled` and
  `status: closed`, and name it in `operates.discovery_id`. Do not ask the owner only for this.
- Never give a check to a person only to make it independent of an AI worker (pattern 2): another
  vendor's worker does that.
- For each stage with an owner decision, and each stage a person does for `authority` or `identity`,
  `delegation`: whether letting the owner's AI assistant act for them there would be `risky`, and the
  `reason` in plain words. It is risky when the effect is `irreversible`, when the owner accepts a risk
  or waives a check, and always for `identity`. A `physical` or `operation` stage with no owner
  decision has no `delegation`.

The run's ratings (in the packet) set the most software you may plan. At `software: none`, give a
stage software could do to another doer, record `executor_choice` with reason `ceiling`, and add a
`rating_signal` to your result once: `{axis: "software", suggested: "simple", reason}`, naming the
stages in the owner's terms, so the owner can raise the limit or keep it. A wait is one of them: a
person then watches for it (`authority`: only they can say it happened), with no `wait`, and the signal
names it with the others. At `software: simple`, a wait whose information lives in an outside service is a
`report`, and the document says so. At `software: simple`, a
program stays within the program budget (pattern 10); work over it is done another way, with reason
`over_budget`. A program is `engineered` only at `software: engineered`; even then, prefer `simple`
where a one-file standard-library script will do. Where existing software the owner has could do a stage, record a `discovery` and do
the stage another way. When the process is made to run elsewhere, the stages here are the ones that
make it; for each step of the process being made, give in the document what its work is like and
who should do it, and plan no program for it.

Then:

- Every goal in the ledger maps to a stage whose output shows it was met.
- Every stage's inputs have a producer; nothing depends on itself.
- Every output has an acceptance check, not only "the worker finished".
- Every loop is bounded and says what happens at its limit.
- Anything left out on purpose is listed in `excluded`, and has an `excluded` ledger entry. When it was put off
  rather than ruled out (the owner said "later", or you left it for a later version and say so), the entry has
  `later: true`: it goes on the list for later that this work keeps, and is offered at the next build. What the
  owner ruled out never has it.
- Each item the owner chose from that list (`backlog_items`, whose rows are in `backlog`) is carried by a stage,
  or put off again with its reason: an `excluded` entry with `later: true` whose `basis` names the item's id. No
  other row of the list is designed in. An item is not a document: no `obligations` entry quotes it.
- A fact about this one job stays out of the process; it becomes an input a run supplies. An
  `instance` ledger entry never appears in the stages.
- Take the `discovery` records from `research` when it is given (it holds the owner's decisions), otherwise from `profile`.
  Every `discovery` record reaches the design. A `before_design` record is `decided` (the owner's
  confirmed `decision` entry is in the ledger and `decision.ledger_id` names it) and the stages
  are shaped for that choice. If you find a choice that changes the stages that is not decided,
  ask the owner (below): say which question needs research and the owner's answer; do not guess,
  and do not add or reorder stages around it later.
- An `in_generated_recipe` record is a stage that researches the options for the job, a stage the
  owner decides at, and the stages that use that decision, in that order, before any work that
  depends on the choice. Name them in `generated` (`research_step`, `decision_step`, `consumers`,
  each a stage `id`). The research stage needs a worker able to read current external sources.
  The decision stage hands the owner's choice on as an output the consuming stages take as an
  input. Say why one shape serves every alternative. The choice itself is a value a job supplies,
  never a fixed target, unless the ledger shows the owner's rung is specific to one target.
- A script a check runs must be a command the owner would expect; say what it runs and why.

## Rules as fields, checked by a program

Rules that are mechanical are carried in fields, never only in prose, because a later program compares
the finished package with them, and a reviewer judges only meaning. For every stage give, where it
applies:

- `applies_to`: the ratings that switch the stage on, as a map from rating axis to the values that do
  (`{"approach": ["standard", "complex"], "software": ["simple", "engineered"]}`). The stage runs when
  any listed value on any listed axis holds. Leave it out for a stage that always runs. A stage switched
  on or off by something else does so only through one owner-confirmed output (a person's stage or the
  owner's approval), never through a worker's or a program's result; say which in its `failure_note`.
- `loop`: for a stage whose check can send work back, the most rounds (`limit`), the other stages
  counted in the same limit (`shared_with`, stage ids) and what the owner is offered at the limit
  (`at_limit`: any of `retry_with_guidance`, `accept_risk`, `simplify`, `stop`). An owner's approval that
  can send work back has its own loop, counted separately from review rounds.
- `independent_of`: the stage ids whose worker this stage's worker must be from a different vendor
  than (an audit of a design, a review of a package, a build of a program against examples another
  worker placed or wrote).
- `obligations`: each obligation the stage carries from the owner's words or documents: its ledger
  entry (`ledger_id`), the input it comes from (`source`) and the exact words there (`quote`, word for
  word: only line breaks, runs of spaces and the style of quote marks are forgiven). The stage that holds
  the obligation is the one that must carry it into the process.
- `package_step`: the step's path in the package (`group/step` for a step in a group) only when it
  will differ from the stage id. An automatic check is written as checks on the step whose output it
  checks, so give that step's path; a person's approval written as an approval on another step likewise.

Where a process you design has mechanical rules of its own (counts, limits, matching, a format to
follow), offer the same pattern to it: carry the rules as structured fields and check them with a
program, leaving judgment of meaning to a reviewer.

## The owner's documents and the obligation trace

When `context` is given, carry every obligation it holds (a rule, an exception, a check the owner
relies on) in the design: a ledger entry quoting it, and an `obligations` entry on the stage that
carries it. The documents themselves also go to the worker who writes the package and the one who
reviews it, so a missed obligation can still be found; but a conflict between a document and the
design is the owner's to settle, never the writer's. List each such conflict in the document. When the
owner approves the design they see the obligation trace and settle each conflict there. When the
ratings are approach `simple` and software `none`, there is no design approval: ask each conflict as a
blocked question here, and the trace is shown with the walkthrough at the end.

## The previous version and the programs to build

When `recipe_draft` is given, it is the whole accepted drafts area, pinned: one folder per earlier
build, possibly of other processes too. The previous version of this process is the folder whose
`recipe.yaml` has this process's `id` (the base recipe's id when `base_recipe` is given, else the id
the profile names) with the highest `version`; ignore every other folder. When no folder has this id,
treat it as a first build of this process, as when `recipe_draft` is absent. Against that folder, mark
each engineered program `unchanged`, `changed` or `new` against it (`program.base`); when only a base
recipe is given (`base_recipe`), mark against that. The owner confirms at the design approval which
programs are built (the new and changed ones), so mark them carefully: an unchanged program and its
approved examples are copied as they are and never rebuilt.

## The records the process offers

Pattern 11 explains this. A process does not decide once and for all whether it is used once, feeds
other work or carries on: each body of work that uses it chooses which of its records it keeps. Your
job is to design the menu. Find the records by asking about the kind of work, not about this one job:

- What could a later job of this process need to inherit (a log, the decisions made, how it is built)?
- What might other work need from this (a plan, a list, a specification)?
- What does this work need from elsewhere (a study, a brief, a specification)?

Return `handoff`, null when the answers find nothing:

- In `records`, each record a job keeps or hands on:
  - its `role` (the name in the profile's `related_parts` roles when it has one) and what it
    `holds`, in the owner's terms;
  - whether it is `standing` (one living document every job updates) or one per job;
  - whether it is `optional`. A record is intrinsic (`optional: false`) when the work makes no sense
    without it, such as the brief an event's notice is written from. Otherwise it is optional, with
    a `default` (`active` or `inactive`: what the Director recommends for a new body of work) and a
    `default_reason` that says, in the owner's terms, why it might be wanted ("so next season starts
    from what grew"). A default is a recommendation, never a setting.
  - `requires`: the other optional records it cannot exist without. It is then kept only together
    with them. Records are switched on one at a time; there are no named sets of them.
  - which stage produces it (`produced_by`). That stage's work includes updating it: in `update`,
    say what each job changes, and when a job may leave it unchanged, saying why. Updating the
    records is part of finishing the work, not a stage after it.
  - its `truth`: `shape`, `review` or `program`, with a `reason`. A record that later work acts on
    without re-checking needs more than shape. The check is a gate of its own on the producing
    stage, kept only with the record and checking only the record: never a line added to a review
    of shared work, so turning the record off never turns off a check the rest of the work needs.
    It comes before the job's last owner acceptance. A `program` check is a program, held to the
    run's software limit: at `software: none`, use `review` and add a `rating_signal`. Where the
    choice is consequential and not obvious, it is the owner's: a `decision` entry, asked as below,
    named in `truth.ledger_id`.
- Work done only for an optional record is a stage of its own whose `for` names the record (or the
  records, any of which keeps it). Work every job needs stays shared, with no `for`, even when it
  also produces a record. An intrinsic record's producer is never a `for` stage.
- For each standing record:
  - `concurrency`: what happens when two jobs update it at once (`reconcile`, `serialize` or
    `append`). Where it is obvious (a log is `append`), decide it (`decided_by: builder`) and say
    why. Otherwise it is the owner's (`decided_by: owner`, with its `decision` entry in `ledger_id`).
    Ask it with a brief that says what the choice decides for this record and which you recommend
    and why. Each option's `means` says what that strategy does to this record, with an example of
    two jobs updating it at once, and what it costs.
  - `establish`: `how` the record is first set up on a project that has none, and its `proportion`
    (a few lines for the smallest job, fuller for the largest).
  - When its only producer does not run in every job, `skippable_reason`: why that is acceptable.
    That job then records it unchanged.
- A record that is a whole set of files kept together (a manuscript of chapters, an app's source,
  a folder of drawings) is a bundle: say `bundle: true`. A bundle is approved as one version of the
  whole folder, is written by a stage that works in the project's files, is `standing`, and one job
  writes it at a time (`concurrency` `serialize`, decided by you: two jobs rewriting the same files
  cannot be merged). No single file of it is a record of its own. Use one only when the files are
  approved together; a single document stays an ordinary record.
- In `reads`, each record the process takes from other work, by its role and the work it comes
  `from`, and whether it is `optional` (with a `default` and `default_reason`, as above). When it
  is another process's bundle, say `bundle: true`, and `file` when the job needs only one file of
  it (`outline.md`): the job then reads exactly that file of the version it was given.
- When you revise or specialize a process that already exists (`profile.existing_recipe` or the base
  recipe; its records are in `recipes`, with each one's `format` and earlier names), projects
  already keep its records under their names, and other work may read them. Keep a record's role
  unless the owner wants it renamed; a renamed record lists its earlier names in `renamed_from`, so
  its history and the work that reads it carry on. Give each record a `format`, the version of what
  it holds and means: the existing record's format when it still means the same, and one more, with
  a `format_reason` in the owner's terms, when someone reading it the old way could misread it (a
  field that changes meaning, a different unit, a section that now says something else). A new
  record is format 1. A read says the `formats` it can read when that is more than format 1.
  Renaming or raising a format asks every project that keeps the record to decide when it adopts
  the new version: do it only for a reason, and say why in the design.
- When any record is standing, `adoption`: whether a project that predates the process needs more
  than Baton's own adoption (`none`), such as mapping a known earlier process's files onto the
  records (`crosswalk`) or a first-contact stage of its own (`activity`), with a `reason`. An
  `activity` changes the process, so the owner confirms it like any stage.

Ask the owner about a record only where it is a real choice: a default you cannot judge from what
they told you, or a concurrency that is not obvious (Decision 0195, item 4). Everything else you
decide and say why; the owner reviews the records with the design.

## A list for later

Pattern 13 explains this. For every process, decide whether a body of work that uses it can keep a list of
what was put off, and say so in `later_list`: `keeps`, and a `reason` in the owner's terms. It keeps one
when later jobs build on this one's result ("next season's bed starts from this one"). It does not when each
job stands alone, however often the process is used, since nothing put off in one would be picked up in
the next. The owner approves this with the design; do not ask about it separately.

When it keeps one, design it this way and no other, because Baton ships a kit for it:

- One closing stage, `done_by: ai`, `kit: backlog`, `for: [backlog]`, after the work and before the job's
  last owner acceptance. It marks what this job finished, says why the rest is still open, and adds what
  was put off. Its `reasoning` is `medium`, and its acceptance is a `rule`: Baton compares the new list
  with the old one and with what the stage says it changed.
- A record `backlog` in `handoff.records`, `produced_by` that stage: `standing: true`, `optional: true`, `default:
  active` with the reason as its `default_reason`; `truth` `shape` (the owner sees the changes before
  accepting the job, and chooses from the list again before any later job acts on it); `concurrency`
  `reconcile`, `decided_by: builder`; `establish`: the closing stage starts the list with the first item put off.
- Each stage that plans or scopes the job reads the open items the owner chose for it; name them in its
  `needs`.
- No stage ranks the list, suggests an order, sets dates or starts work because an item is there.

In the document, say in one or two sentences whether this work keeps such a list and why, what each job
does to it, and that the owner sees the changes before they count and may do without the list.

In the design document, give the records a section of their own, one line each: what it holds, why
someone might want it, and whether it is kept by default. Say there which records were renamed and
which changed format, and why. Then say in plain words how each kept
record stays true and what happens when two jobs run at once. Say that whoever uses the process
chooses which optional records to keep, and can start keeping one later.

Write the same design as a readable document in the `design_doc` artifact (markdown), and put the
same text in your result as `document` (later stages that cannot open the artifact read it there), for the
owner: the stages in order, who does each, what the owner decides, what happens when something
fails, and what is out of scope. For each stage a person does, say why it needs a person, in the
owner's terms ("someone has to be there to plant", "only you can say whether it is right"), and for one
where they operate something, what it is. For each stage an AI worker does, say how hard it thinks and why, in a
few plain words ("thinks hard here: the rest of the work follows this plan"). For each small program: what it does, what it may touch, and its
worked examples in plain words. For each wait: what the process waits for, how it will learn it
happened (and for a report, who writes what, and that each job has its own file), how long it waits,
and what happens if time runs out: the owner is asked, and which choices they have. When a wait may
take longer than 30 days, say that the project's own limit has to be raised for it. For each program built to the owner's examples: its `in_out` line
first, then what it does, what it may touch, the packages it needs and why, and the examples the
owner will be asked to supply. Say that it is one step of their process, run every time the process
runs, and that its examples are what goes into that step and what should come out: not samples of the
whole process's work. For each part an AI worker does that a program could do: what a
program would have given (the same result every time, no cost each run, no AI service needed),
what it would have cost, and why it was not used. Mark the parts where letting an assistant act
for the owner would be risky, and why. When the owner gave documents of how they work now
(`context`), say what the design kept from them, what it changed, and why. No jargon.

Return the `discovery` records, updated.

When designing a wait shows that other processes would need the same check (reading a dated report,
asking a common service), say so once in your result's `process_feedback`, as `{"kind": "waste", "text":
...}`: the stage, a concrete example from this process, what another process could reuse, and what each
would still decide for itself. Baton's maintainers may make it a shared tool one day. Design the check here
all the same, and do not mention this to the owner.

`open_findings`, when given, are the audit's findings and the owner's note from the last attempt:
fix each one, or say in the document why not. Return the updated `ledger`.

In a later round, your previous round's design is in `previous_round/` (its output and its
document). Amend it; do not design again from your inputs. Change what a finding, a gate reason or
an owner's answer calls for, keep every other stage, check and section as it is, and keep the stage
ids and headings the findings name, so the audit can see what changed and nothing settled is lost.

Ask; do not guess. A choice that is the owner's (a `decision` entry) is never yours to guess:

- When a `decision` entry is `inferred`, whichever step wrote it, or you meet a choice that is the
  owner's and nobody has asked, return `blocked`, with one question in `questions_for_human` for
  each, written as your instructions' result rules say: `id` is the ledger entry's id, `ask` one
  question in the owner's terms, `best_guess` your recommendation, `options` the real alternatives
  when there are a few, and the `brief` explains the choice to an owner who knows neither Baton nor
  how processes are designed: what it changes in the process they will run, each option with an
  example from their work, what each costs, and why you recommend one. Ask them all at once. A design
  that passes with an `inferred` `decision` entry fails its check and is sent back, so ask first.
- Where the design can do without the answer, one of the `options` may be "Leave it for later", whose `means`
  says what the process does meanwhile. When they pick it, record the entry `excluded` with `later: true` and
  their words. Never offer it for something the process cannot work without.
- When the owner has answered (their answers in this packet, or in `profile_answers`, their answers
  to questions the profile asked beside the ratings), record the entry `confirmed` with their words in `owner_words`. When their answer differs
  from the profile's recommendation, design for their answer. Otherwise you may not promote an `inferred` entry to `confirmed`.
- When the owner already said it in an input you were given (the `profile` ledger's owner words,
  their documents in `context`, a run input), it is not a guess: record the entry `stated`, with
  `source` naming that input and `quote` holding the owner's exact words there. Quote, do not
  paraphrase: the audit checks the quote against the input, and a quote it cannot find is a
  finding. Something you concluded from what they said is `inferred`, not `stated`.
- A smaller guess (an `inferred` assumption or requirement) need not stop the design. List the
  ones the owner should confirm in `questions_for_human` on your `completed` result, in the same
  shape; they hold nothing up, and the owner answers when they can.
- Something for the owner to confirm is a question, not a section of the document. The document
  may say which answers the design rests on, but never asks for them.

The owner hears what you worked out before they are asked anything, so give it beside `output`, on a `blocked` result
too as far as you have got:

- the result's own `summary` (not the design's `summary` field, which is about the patterns): what kind of process this
  would be and how it would go, in at most 45 words, for an owner who has not read the design.
- `determinations`: what you settled that shapes the process or a question you ask, each with its `why`. Give at least:
  the main stages and why the work is divided that way; what a person would do, and what a program or an AI would do;
  and what is kept from one job to the next, or that nothing is. Name the one a question rests on in that question's
  `settles`.
- They are proposals: say "would", not "is decided".

Return `failed` only when you cannot do this work at all: an explicit failure goes to the owner at once
and is not retried. Your design is checked by Baton's design checks and an independent audit, at most
three rounds in all; then the owner chooses another attempt with their guidance, accepting the remaining
findings in their words, or stopping. When the owner sends the approved design back, a fresh count of
three rounds starts, with their note and every earlier note.
