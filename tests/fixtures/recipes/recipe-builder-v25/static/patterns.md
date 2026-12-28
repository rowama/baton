# Reusable process shapes

Use these shapes when designing a process. A departure is allowed when `summary` says where and why.

## 1. Research, options, decide, plan, execute, review

For work where the right approach is not obvious. Learn how the work is usually done; set out two or
three options with what each costs; the owner (or the role that owns the decision) decides; plan the
work in pieces that can each be checked; do each piece; have a different worker review the result
against what was decided.

### Discovering implementation options

Where the owner may not know how the work could be done (existing software, frameworks, standards, a
set of procedures and training, custom work), the shape needs this stage in front of the choice:

- A choice that changes the stages, workers, deliverables or checks is researched *while the process is being
  designed*, and the owner settles it before the stages it affects are fixed.
- A choice one process shape already accommodates becomes stages in the process: research the options
  for the job (a worker that can read current sources), the owner decides, and the stages that use the
  decision take it as an input. Nothing dependent starts before it.
- The research compares a proportionate shortlist against criteria from the requirements, with sources
  and the date each was read, tradeoffs, what was left out and why, what is uncertain, and a recommendation.
  A recommendation is never the owner's decision.
- Settled or simple work gets no comparison.

## 2. Make, then check independently

Whoever makes something does not check it. A check is another worker, or an automatic check, with a
stated pass condition. Block on serious findings; let minor ones through with a note. Another AI
worker, from another vendor, is independent enough: never give a check to a person only to make it
independent of an AI worker. A person checks when the check itself needs one (pattern 10): someone must
be there, must operate something, or must be a particular person, or the owner's judgment is what the
check establishes.

## 3. A bounded improve loop

When a check can send work back, say how many times (three is a good default), what the maker is
given each time (the findings, and the owner's note if any), and what happens at the limit: the owner
decides whether to try again, accept the risk, or stop. Never loop without a limit.

## 4. One owner decision at each point of no return

Before a step that spends money, changes something others depend on, or cannot be undone, the owner
approves. Approvals ask a plain question with plain answers; saying no goes back to the stage that
can change the answer.

## 5. Failure dispositions

Every stage that can fail has one of these, chosen in advance:

| Disposition | Use when |
|---|---|
| retry | The failure is likely to be a one-off (a check was flaky, a worker ran out of time) |
| revise | An earlier stage's output was wrong; return to it with what was learned |
| escalate | Only the owner can resolve it (a missing decision, a worker that cannot do the work) |
| stop | Continuing would do harm |
| accepted risk | The owner knowingly goes on; record their words |

## 6. Inputs from the job, not the process

A process works on many jobs. What differs between jobs (sizes, names, dates, sites) is supplied
when a job starts, never written into the process itself.

## 7. Splitting a large idea

When an idea holds independent parts with different end states, people or schedules, build one
process per part and let each hand its result to the next as a document the next one reads. A part
that is ongoing operations becomes a process that produces the operating material (procedures,
templates, communication plans, and software where needed) when the owner asked for a process to
be made; do not change what the owner asked for from running the work to making a process for it.
The material may be meant to run elsewhere (a workflow tool, a diagram, a checklist).

## 8. One kind of work per stage

Split the process until each stage has one kind of work, one doer and one output that can be checked.
Stop splitting when a further split would change neither who does the work nor how it is checked.
Two stages that always run together, by the same doer, with one check, are one stage.

## 9. Interpret, then enforce

A stage that both reads open-ended material (a letter, a photo, what a client said) and applies rules
(a price list, a limit, a schedule) is two stages. First a person or an AI worker turns the material
into a structured proposal; then software or an automatic check validates the proposal against the
rules and acts on it. The rules then hold every time, and only the reading is a judgment.

## 10. The simplest means that can do the work

For each stage, record what its work is like (`traits`), and give it to the first doer on this list
that can do it:

1. **A program** (small software the process ships) when complete rules can be written for every input
   in scope and the input is structured: a calculation, a conversion, matching one list against
   another, keeping a record. It gives the same result every time, costs nothing per run and needs no
   AI service. A stage that only waits for something outside the process is a program too (shape 12).
2. **An automatic check** when the stage only checks something mechanically.
3. **A person** when the work needs one, for one of four reasons (`person.needs`). Each leads somewhere
   different later, so record the one that fits the work:
   - `physical`: hands-on work in the physical world (packing boxes, planting a bed). Someone has to be
     there.
   - `operation`: a person operates a machine, a device or outside software (running a 3D print, reading
     a meter, filing a form on a council's website). Software could take it over one day.
   - `authority`: the owner's say, knowledge or choice, or speaking for them (approving a design, telling
     what only they know, a chapter they want to write themselves, phoning a supplier). The owner's AI
     assistant could do it one day, if the owner lets it.
   - `identity`: it must be a particular person, by law or by the nature of the act (signing a contract,
     a licensed professional's sign-off). It should stay with that person whatever is delegated.
4. **An AI worker** when the input is open-ended or the rules are partial: reading, writing,
   judging, researching.

Software before an AI worker. When an AI worker does a stage software could do (`rules: complete` and
`input: structured`, or `repeatable: required`), record why (`executor_choice`): the owner's ceiling
on software, the owner's own choice (with their words in the ledger), or the work is over the program
budget; what is given up (the same result every time, no cost per run, no dependence on an AI
service); and what the software would cost (building it, and looking after it). Existing software
the owner already has is not yet a doer: record it as a discovery and do the stage another way, such as
a person operating it (`operation`).

**The program budget.** A program has one entry command, reads its inputs and writes its outputs, keeps no
service running, holds no state beyond what it declares, fits one effort band, and can be tested from
worked examples. At `software: simple` it is also one file, uses only the Python standard library,
reaches no network and needs no secrets. Anything bigger is a separate software project: do the stage
another way and say so.

**Contract, examples, then code** (`software: engineered`). A program that needs real engineering (a real
data format, rules with exceptions, a package) is built in that order: the design gives its contract
(inputs, outputs, what it may touch, every package and why, why it is one program) and the examples the
owner should supply; the owner supplies them, or approves drafted ones; another worker builds the
program to them, and a reviewer from another vendor checks it against the contract. Examples the builder
invents prove nothing about what the owner means, so the owner's own are asked for first. Prefer a
simple program wherever one will do.

**The check says what it establishes** (`acceptance.kind`): `format` (the output has the right shape),
`rule` (it obeys stated rules), `source` (it matches a source) or `judgment` (a reviewer or the owner
judges it). A stage with an effect, or whose result can be wrong about the world, needs more than
`format`.

**A point of no return has the owner's decision before it, whoever does the stage** (shape 4). A
program that spends money or changes something others depend on runs only after the owner approves.

**Delegation.** The owner may one day let their own AI assistant act for them. For each owner
decision, and each stage a person does for `authority` or `identity`, say whether that would be risky
(`delegation`), and why in plain words: it is risky when the effect cannot be undone, when the owner
accepts a risk or waives a check there, and always for `identity`. A `physical` or `operation` stage has
no such mark unless the owner also decides something there: an assistant cannot do the work.
An owner decision in a stage someone else does is the owner's authority already and needs no `person`.
When the decision must be a particular person's own act, such as a signature, make it a stage of its
own, done by that person, for `identity`.

## 11. The records a process offers

**Records, not kinds of process** (Decisions 0205, 0209). The same process can be used once by one
project and kept going by another: an event brief written for one evening, or kept for a monthly
series. So a process is never classified as used once, feeding others or carried on. Instead it offers
**records**, and each body of work that uses it chooses which it keeps:

- a record a later job of the same work inherits, such as a log, the decisions made, or how it is built
  (a **standing record**: one living document at a fixed place that every job reads and updates);
- a record other work starts from, such as a plan, a list or a specification (handed on by role name;
  the work that uses it names the same role);
- a record this work takes from elsewhere (read by role name).

Whether a body of work carries on, produces or consumes then follows from the records it keeps.

**Intrinsic or optional.** A record the work makes no sense without (the brief an event notice is
written from) is **intrinsic**: every job owes it. Any other record is **optional**, with a default (kept
or not) and a reason in the owner's terms. The default is only what the Director recommends. A record
that cannot exist without another `requires` it. Records are switched on one at a time; there are no
named sets of them.

**Work for a record is conditioned on it.** Work done only for an optional record is its own stage,
conditioned on the record (`for`), so a body of work that does not keep the record pays nothing for it.
Shared work is never conditioned: a review of the work itself is not switched off with a record. A
record's truth check is a gate of its own, kept with the record and checking only the record.

How a job iterates inside itself (once, in rounds, in slices) is a different question, answered by
loops and groups. It does not decide whether a record is needed.

**Records.** For each record, say: its role name, what it holds in the owner's terms, which stage
produces or updates it, whether it is standing (one living document every job updates) or one per job,
whether it is intrinsic or optional (with its default and reason), what it requires, and which records
the process reads from other work, by role.

**Updating the records is part of finishing the work.** Every run updates each standing record, or
says it is unchanged and why. Baton holds runs to this shape: a run cannot finish with a standing
record neither updated nor declared unchanged, and cannot overwrite an update it never saw. It does not
know whether what a record says is true.

**Truth levels.** Whether a record must also be shown to be true is the design's call, per record:

- `shape`: Baton's checks only. Enough for a record people re-check before acting on it.
- `review`: an independent reviewer compares the record with the work.
- `program`: a program checks it against the work (every reference resolves, every total adds up). A
  program like any other, held to the run's software limit.

Rule of thumb: **a record that later work acts on without re-checking needs more than shape.** The
check is a gate on the stage that updates the record, and comes before the run's last owner acceptance,
so a stale or wrong record is caught while the work is fresh. Where the choice is consequential and not
obvious, it is the owner's decision.

**Two runs at once.** For each standing record, choose what happens when two runs update it at the same
time:

- `reconcile` (the default): the second run is shown the newer version and merges its change in. Suits
  a record whose parts are mostly independent (a list of conventions).
- `serialize`: a run that may update the record waits until the other has finished. Suits a record
  that must stay consistent as a whole (a single plan both would rewrite).
- `append`: runs only add to the end; nothing earlier may change. Suits a log or a history.

Where the choice is obvious (a log is `append`), decide and say why. Otherwise it is the owner's
decision, with a brief that says what each option does to this record, with an example of two runs
updating it at once, what each costs, and which you recommend.

**A set of files kept together** (a bundle; Decision 0207). Some records are not one document but
a folder of them approved as a whole: a manuscript's chapters, an app's source, a set of drawings.
Such a record is a **bundle**: one version is the whole folder at once, written by a stage that works
in the project's files, standing, and written by one job at a time (`serialize`: two jobs rewriting
the same files cannot be merged). No file inside it is a record of its own. Work that reads it
reads one approved version as a copy, the whole folder or one named file, while the next version is
written. Do not make a bundle of a single document.

**Changing a record in a new version** (Decision 0213). Projects keep a process's records under
their names, and other work reads them by name, so a new version of a process changes a record only
for a reason. A renamed record lists its earlier names (`renamed_from`): its history and its readers
carry on. A record's `format` is the version of what it holds and means; raise it by one only when
someone reading it the old way could misread it, and say why. A reworded description or an added
optional record changes nothing for a project; a rename, a raised format, a removed record or a
weakened check is a decision each project makes when it adopts the new version.

**Establishing a record.** A job that keeps a standing record, on a project that has none yet, first
establishes it, in proportion to the job: a few lines for the smallest, fuller at the top. Baton's own
adoption of an existing project lists missing records and accepts a file the owner points to as a
record's first version. Say whether the process needs anything more (a mapping from a known earlier
process's files), or nothing, and why.

## 12. Waiting for the outside world

Much real work is mostly waiting: for an approval, a delivery, a signature, a date. A stage whose only
work is to wait for something outside the process is a **waiting stage** (`wait`), not a person's stage
that relies on someone noticing. It is done by a program: a small check that looks, says whether the
thing has happened, and changes nothing. Nothing runs between checks. Doing something so that it happens
(sending the plan in, booking the van) is a stage of its own, before the wait.

**How the process learns it happened** (`signal`). Choose by where the information already lives:

- `date`: a date is reached. A simple program compares the date it is given with today.
- `source`: a check reads an outside source the owner names (a permit's status page, a shared
  calendar, a service's data). It uses the internet, so it is an engineered program, and only at
  `software: engineered`. Below that, make it a `report` and say so in the design.
- `report`: a person, a to-do app or an agent writes an agreed file in the project when it happens. A
  simple program reads it. Anything that can write a file can report.

**Each job has its own report file.** The file's place is something each job supplies, never a path
fixed in the process: with a fixed one, last year's approval would end this year's wait at once.

**Wait for the answer, not for the answer hoped for.** A refusal is an answer. A wait for "the
approval" reads a refusal as silence until time runs out, so wait for "the answer" and have the check
hand on which it was.

**Milestones, not tasks.** The process waits for what it needs before it can go on, not for each task
on a list. A task list or schedule the process makes is something it delivers; a person, an app or an
agent manages it, and the process sends no reminders and tracks no due dates. Where one milestone
depends on many tasks ("everything is packed"), one wait reads the state of the list where it is kept.

**Dates come from the job** (shape 6): something the job supplies, or the schedule an earlier stage
made.

**Every wait ends.** Say how long it may wait (`until`), how often a look is worth it (`every`), and
what then (`on_expire`). The owner is always asked when time runs out. With `escalate` they may keep
waiting or stop. `skip` adds going on without it: use it only where the later stages can do without what
the wait would have handed them, and say why. A project lets no part wait longer than its own limit, 30
days unless the owner raised it; say so where a wait may take longer.

**What follows is fixed beforehand.** What a wait finds can feed later stages, but it cannot switch
them on or off. Where the work must go different ways (approved, refused), the next stage is the
owner's decision, and the stages after it follow from that.

## 13. A list for later

People put things off: "later", "version two", "not this time". A project keeps one list of ideas for
everything (Baton's own, outside any process). A body of work whose jobs build on each other can also keep a
**list for later** of its own, about that work only. Decide it for every process, and say why (`later_list`).

- **It keeps one** when a later job starts from what this one leaves: a garden kept season after season, an
  app that keeps growing, a manual that is revised. What one job puts off, the next can take on.
- **It keeps none** when each job stands alone, even if there are many: a birthday party, a client's
  onboarding, a one-off report. Something put off in one has no next job to go to; the project's own list holds it.

A process used both ways keeps one: the record is optional, and a body of work may do without it.

**One shape, from a kit.** The list is an optional standing record, `backlog`, kept by default. One closing
stage on the backlog kit updates it at the end of each job: what was finished, what is still open and why,
what was put off. Baton checks that nothing else on it changed. The owner sees the changes before accepting
the job, and they count only then.

**The owner chooses, the process does not.** Before a job starts, the owner says which items it takes on; the
stages that plan the job read those. No stage ranks the items, suggests an order, sets a date, sends a
reminder or starts work because something is on the list.

**What goes on it** is what was really put off: the owner said later, or the work left it out on purpose and
said so. What the owner ruled out does not go on it, nor does an idea nobody asked for.
