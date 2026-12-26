# Readiness rubric

A design is ready when every check below passes. Report a finding, at the severity shown, for each
that does not. Complete means complete within the agreed scope: every material requirement and
foreseeable failure is handled, and anything left out is an `excluded` ledger entry the walkthrough
names.

| # | Check | Severity |
|---|---|---|
| 1 | Every goal in the ledger maps to a stage whose output shows it was met | high |
| 2 | Every stage's inputs have a producer, and nothing depends on itself, directly or in a loop | high |
| 3 | Every output has an acceptance check, not just "the worker finished" | high |
| 4 | Every foreseeable failure has a disposition: retry, revise, escalate, stop, or accepted risk | high |
| 5 | No `open` ledger entry reaches the design | high |
| 6 | Every consequential `inferred` entry was confirmed by the owner. Consequential: it changes who does a stage, what a check requires, or what the owner gets at the end | high |
| 7 | Every `confirmed` entry carries the owner's words | high |
| 8 | Loops are bounded and say what happens at the limit | medium |
| 9 | Too narrow: a job the owner placed inside the chosen rung would need a stage the design lacks | high |
| 10 | Too broad: a stage's instructions cannot say anything specific to the work, so its check is empty | high |
| 11 | A script check runs only commands the owner would expect | high |
| 12 | No fact about the owner's one job (`instance` scope) appears in the stages | high |
| 13 | The design follows `patterns.md`: its process shape, bounded loops and failure dispositions match the reusable shapes there, or a stated departure is justified | high |
| 14 | Something left out on purpose has an `excluded` ledger entry and is listed in `excluded` | medium |
| 15 | The document is in the owner's terms, with no jargon, and shows who does each stage, what the owner decides, what happens on failure, and what is out of scope | medium |
| 16 | Every discovery record reaches the design, with its timing reason; none was dropped or left unexamined because the work was rated simple | high |
| 17 | A choice that changes the stages, workers, artifacts or checks is decided by the owner (a confirmed `decision` entry with their words) before the stages it affects | high |
| 18 | A comparison rests on sources actually read, with the date each was read, and says what each option needs from the process; an unsupported claim is not marked researched | high |
| 19 | A deferred choice has a research stage, an owner decision stage and the stages that use it, in that order, with the decision handed on as an input; the claim that one shape serves every alternative is argued | high |
| 20 | A recommendation, inference or a worker's claim of approval does not stand in for the owner's choice; a firm constraint the owner named is not compared away, and a fixed target appears only where the agreed scope is specific to it | high |
| 21 | One kind of work per stage: no stage both interprets open-ended material and applies rules, has two doers, or has outputs that need different checks (patterns 8 and 9) | high |
| 22 | Every stage's `traits` are given with a basis that fits the work, and its doer follows from them by pattern 10 | high |
| 23 | An AI stage that software could do (complete rules and structured input) carries its `executor_choice`, and the reason holds: the software rating is `none`, the owner chose it (a confirmed ledger entry with their words), or the work is over the program budget | high |
| 24 | A stage that must give the same result every time is not done by an AI worker unless the owner chose so, or the software rating is `none` and that is recorded | high |
| 25 | Each acceptance check names what it establishes, and a stage with an effect or an uncertain result has a check that establishes more than format | high |
| 26 | A program is within the program budget for the software rating, declares everything it touches, and, if it is simple, has at least one worked example the owner can read and judge | high |
| 27 | Each owner decision, and each stage a person does for `authority` or `identity`, says whether delegating it is risky, with a reason the owner would understand; one whose effect cannot be undone, where the owner accepts a risk or waives a check, or that must be a particular person's, is marked risky | high |
| 28 | An engineered program appears only at the `software` rating `engineered`, and only where a simple program would not do; its contract gives input and output schemas, every package with a reason, and a budget reason that holds (one command, inputs in and outputs out, nothing kept running, testable from examples) | high |
| 29 | An engineered program's `examples_needed` are at least three, one awkward, each saying in the owner's terms what goes in and what should come out, so the owner can supply them | high |
| 30 | An engineered program's `in_out` says in one line, in the owner's terms, what goes into it and what comes out each time the process runs it, and the design document gives that line first and says the examples are for that one step, not samples of the whole process's work | medium |
| 31 | A stage that turns what the owner means into examples or tests is `done_by: ai` with `kit: spec-by-example`, rather than a design of its own that lets the AI settle what the right results are | high |
| 32 | Every optional record has a default (kept or not) and a reason in the owner's terms that says why someone would want it; a record the work makes no sense without is intrinsic, not optional | high |
| 33 | Every standing record has a producing stage, an update rule (what each job changes, or when it may be left unchanged and why), a truth level with a reason that follows pattern 11's rule of thumb, a concurrency strategy with a reason (the owner's choice where it is not obvious), and an establish path in proportion to the job; its truth check comes before the job's last owner acceptance | high |
| 34 | Every record the process reads from other work names its role and the work it comes from, and says whether it is optional | high |
| 35 | Each optional record brings what it needs: work done only for it is a stage whose `for` names it, shared work has no `for`, and the records it cannot exist without are in its `requires` | high |
| 36 | No standing record's only producer is a stage that does not run in every job that keeps it, unless `skippable_reason` says why that is acceptable | high |
| 37 | A record's own truth check checks only that record: no gate kept for a record also checks shared work, and no check the rest of the work needs is folded into a record's gate | high |
| 38 | A record that is a set of files approved together is a bundle (`bundle: true`) produced by a stage that works in the project's files, standing and `serialize`; a single document is not made a bundle; no other record lives inside a bundle; a read of one file of another process's bundle names that `file` | high |
| 39 | When the process revises an existing one, each of its records keeps its role and format unless the design says why: a renamed record lists its earlier names (`renamed_from`), and a raised format (one more than before) has a `format_reason` saying what an old reader would misread; a format is not raised for a change that cannot be misread | high |
| 40 | Each stage a person does says why it needs a person (`person`), and the reason fits the work; an `operation` stage names the machine, device or outside software, and its `discovery_id`, when given, is a discovery record that says how it is reached; no stage is given to a person only to make a check independent of an AI worker | high |
| 41 | A stage whose only work is to wait for something outside the process is a waiting stage (`wait`), not a person's stage that relies on someone noticing (at `software: none` a person watches, and the rating signal names it) | high |
| 42 | Each wait says in the owner's terms what it waits for and where the information lives, by a signal that fits; it waits for the answer either way, not only for the one hoped for; and a report's place is supplied by each job, never a path fixed in the process, so an earlier job's report cannot end it | high |
| 43 | The process waits on milestones it needs: no waiting stage for each task of a list made during a job, and no stage that manages tasks (reminders, due dates) | high |
| 44 | No date a wait depends on is written into the process: it is a run input or an earlier stage's output | high |
| 45 | Each wait has a limit that fits what it waits for and says what happens then; `skip` is used only where every later stage can do without what the wait hands on, with a reason that holds; a wait that may pass 30 days says the project's limit has to be raised | high |
| 46 | Nothing is switched on or off by what a wait found: where the work goes different ways, an owner decision follows the wait | high |
| 47 | Each AI stage says how hard the model should think (`reasoning`), with a reason that fits the work: not `low` where things must be weighed, not `high` or `max` where rules or a form settle it | medium |
| 48 | Every stage switched on by ratings carries them in `applies_to` (any listed value on any listed axis), and nothing else switches a stage except one owner-confirmed output named in its `failure_note`; a rule about which ratings add a stage left only in prose is a defect | high |
| 49 | Every stage whose check can send work back carries `loop` with its limit, the stages sharing it and what the owner is offered at the limit; every owner approval that can send work back has its own bounded loop, counted separately from review rounds, with every earlier note carried | high |
| 50 | Every review or build that must be independent of another worker names that stage in `independent_of` (an audit of its design, a review of its package, a build against examples another worker wrote or placed, a review of the build) | high |
| 51 | Every obligation taken from the owner's words or documents is carried in `obligations` on the stage that must carry it, with its ledger id, source and exact quote; an obligation in a document that no stage carries, or a conflict between a document and the design settled by the designer instead of the owner, is a defect | high |
| 52 | Where the stage and its step in the package will differ (an automatic check written as checks on another step, an approval written on another step, a step inside a group), `package_step` names the step | medium |
| 53 | When a previous accepted version or a base recipe is given, every engineered program is marked `unchanged`, `changed` or `new` against it, and only changed and new programs are planned to be built | high |
| 54 | The design says whether this work keeps a list for later (`later_list`), and the reason holds against pattern 13: it keeps one when later jobs build on this one's result, and none when each job stands alone | high |
| 55 | A process that keeps a list for later has the kit's closing stage before the job's last owner acceptance, and each stage that plans or scopes the job reads the items chosen for it | high |
| 56 | No stage ranks the list for later, suggests an order, sets dates or reminders, or starts work because an item is on it | high |

Judge 54 to 56 against pattern 13.

Judge 32 to 39 against pattern 11. Whether a body of work keeps an optional record is not the
design's to decide: do not report a record for being optional, only for a default or a reason that
does not hold.

Judge 40 against patterns 2 and 10, and 41 to 46 against pattern 12.

Judge 48 to 52 against the design's own fields: a later program compares them with the finished package, so a rule missing from a field is a rule no program will check.

Judge 23, 24, 26, 28 and 41 against the run's `software` rating (the packet carries the run's ratings).

Judge 9 and 10 against the rung recorded in the ledger, not against what you think the owner should
have chosen. The owner decides how general a process is.
