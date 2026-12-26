---
id: 2026-12-backlog
title: "A project can keep one list of ideas and requirements from its first day, in place of the notes file; framing sorts it into pieces of work, and a body of work whose recipe was built for it keeps a detailed backlog of its own"
status: user-testing
level: major
decisions: ["0063", "0065", "0067", "0070", "0191", "0200", "0205", "0208", "0218", "0230", "0238", "0245", "0248", "0249", "0250", "0252"]
touches: [principles.md, design/recipes.md, design/runtime.md, design/persistence.md, design/adoption-and-framing.md, design/director-interface.md, design/layouts.md, design/packets.md]
manual: [user/keep-a-list-for-later.md, user/start-with-a-goal.md, recipes/baton-frame.md, recipe-sources/baton-frame.md, admin/director-commands.md, admin/files-and-paths.md, admin/project-settings.md, admin/recipes-and-vendoring.md, context.yaml, reference/commands.md, reference/project-settings.md, reference/diagnostics.md, reference-notes.yaml, recipes/recipe-builder.md, recipe-sources/recipe-builder.md, anchors.yaml]
---

# A project can keep one list of ideas and requirements from its first day, in place of the notes file; framing sorts it into pieces of work, and a body of work whose recipe was built for it keeps a detailed backlog of its own

> **Proposed, 2026-12-25,** from the owner's discussion the same day (Decision [0249](../decisions/0249-backlog-belongs-to-a-body-of-work.md)). Written against `344a00a`. **Revised the same day** at the owner's direction: the project itself can keep a list from the very beginning, before framing or a fit check, and whether a body of work keeps a detailed one is settled when its recipe is built. **Revised again the same day:** the project list replaces the notes file, and the owner is never asked to sort an idea from a requirement while they are giving them. **Open questions answered the same day,** all as suggested (Decision [0250](../decisions/0250-backlog-details.md)). **Request and Design approved by the owner the same day,** with four corrections found by checking them against the code (Decision [0252](../decisions/0252-backlog-acceptance-and-late-changes.md)).

## Request

### Problem

A project begins with ideas, concepts and requirements, often before anyone knows what the pieces of work are. Later, each piece that continues past one job collects more of its own. Baton keeps neither where the work will find them.

**At the start of a project:**

- **Framing** takes the owner's goal as one text (`words`), and the project's documents by path only, never their contents (§11.6). An idea the owner had last week reaches it only if they say it again.
- **Framing's process plan** lists the parts not chosen yet, but nothing can be added to it, and nothing shows which of the owner's ideas a part covers or which none does.
- **Notes** were meant for exactly this, but by design never reach a step (Decision 0065), so what the owner asked to have remembered shapes nothing. A second file beside the list would leave the owner to work out which is which.

**Inside a body of work:**

- **Optional standing records** (Decision 0205) are the right mechanism for a detailed list, but no shipped recipe offers one, and each recipe that wanted one would have to invent its format, checks and prompts.
- **Recipe-builder** marks what is left out on purpose as `excluded` in its ledger. The next build has no input that reads the ledger.
- **Between jobs**, a record can change only by editing the file and then attesting it. An edit that is not attested is ignored: the next run binds the last accepted version (§8.6).

### Two levels

| | The project list | A body of work's backlog |
|---|---|---|
| Holds | Ideas, concepts and requirements for the project as a whole, or not yet placed | Detailed items about that one subject |
| Exists | From the project's first day, if the owner wants one. No recipe is needed | When its recipe was built to keep one |
| Who decides | The owner, when the project starts or any time later | The owner, approving the recipe's design |
| Read by | Framing, and the Director when work starts | Each job of that body of work |

An item is open in one place at a time. It starts on the project list and moves to a backlog when there is one it belongs to. A requirement that applies to several pieces of work is the exception: it stays on the project list and goes to each of them.

### Acceptance criteria

**The lists**

1. Each list is one CSV file that opens in a spreadsheet program with its columns and accented characters intact.
2. An item keeps its id for good. No id is reused, and no item disappears without a recorded end: `done`, `dropped` or, on the project list, `placed`.
3. Columns the owner adds, and the order they put the rows in, survive every update Baton or a job makes.

**The project list**

4. A new project can keep a list before any framing, fit check or recipe. The first item creates it. It is the one place for anything the owner asks to have remembered: there is no separate notes file.
5. The Director offers it once, at the start, only on a sign that it would help: the owner brings several ideas or a list, worries about getting everything right up front, or puts something off. A project that is one small job is not offered one.
6. Framing receives every open item in the owner's words. Its breakdown says which items each part covers, and names every item no part covers. A breakdown that leaves an open item unmentioned is refused.
   It also says which items it reads as requirements, and the owner corrects that when they see the breakdown. Nobody asks them to classify an item when they give it.
7. When a body of work with a backlog is set up, the Director offers in one question to move the items that belong to it. A moved item keeps its words and says where it came from; the project list says where it went.
8. Items that never find a home stay on the project list, open and visible.

**A body of work's backlog**

9. Whether a process keeps a backlog is settled when its recipe is built. Recipe-builder considers it for every process and says why or why not; the owner approves it with the design.
10. Before a job starts in a body of work with open items, the Director shows them and the owner says which this job takes on, if any. The job's steps receive the chosen items in full.
11. An item an active job has taken on is shown as taken, by which job. If that job is abandoned, the item is simply open again.
12. At the end of a job, each item it took on is marked done, or left open with a reason. What the job put off is added. The owner sees both before accepting the job, and neither counts until they do.
13. A check refuses an update that removes an item, reuses an id, changes the wording of an existing item, or drops the owner's columns.
14. Recipe-builder keeps a backlog for the processes it builds, so what was left out for later reaches the next build.

**Adding, at either level**

15. The owner says "add this to the list" and it is recorded in their words, accepted and committed in one call.
16. A project that already has a notes file keeps the file as it is, and the Director offers once to bring its notes into the list, in their original words.
17. When the owner edited the file themselves, the Director says what changed and asks once whether to use it. Their edit is never silently ignored, overwritten or accepted.
18. An item is never lost because the file is open in a spreadsheet program: it is held in the project log, shown as waiting, and added once the file is free. The same holds while a job is drafting the list.

**Changing an item later**

21. The owner may change an item at any time: its words, whether it is a requirement, or its status. Before a job has taken it on, the change just applies.
22. A change to an item a job has taken on, or has finished, is raised with the owner. Until they answer, only the steps that depend on that item wait. Other steps of the job, and other jobs, go on.

**Limits**

19. Baton never ranks items, suggests an order, sets dates or reminders, or starts work from a list (§1.3; Decisions 0063, 0218).
20. A project without a list, a recipe without the record, and a body of work that does not keep it behave exactly as before.

### Out of scope

- Outside apps (Google Tasks, Notion, Dynalist, a hosted spreadsheet), one-way or two-way (Decision 0249, item 6).
- Helping the owner flesh out ideas and find missing requirements. That is change [2026-12-idea-elicitation](2026-12-idea-elicitation.md), which uses this list.
- A list view in the local page (§13.9).
- A native `.xlsx` file. The owner may open the CSV in Excel, but formatting and formulas are not kept in it.

### Open questions

None. All were answered by the owner on 2026-12-25, recorded as Decisions [0249](../decisions/0249-backlog-belongs-to-a-body-of-work.md), [0250](../decisions/0250-backlog-details.md) and [0252](../decisions/0252-backlog-acceptance-and-late-changes.md).

## Design

> Approved by the owner, 2026-12-25, with the Request (Decision [0252](../decisions/0252-backlog-acceptance-and-late-changes.md)).

### The file

Both levels use one format, so an item moves without being rewritten. Each list is one UTF-8 CSV file with a byte order mark, which Excel uses to recognize the encoding. It is a project document of type `text/csv`, format 1.

| Column | Holds |
|---|---|
| `id` | `P1`, `P2`, … on the project list; `B1`, `B2`, … in a backlog. One more than the highest ever used in any accepted version. Never reused |
| `item` | The idea, in the owner's words when it came from them |
| `kind` | Empty, or `requirement`. Set when the owner says so or confirms framing's reading. Never asked for |
| `status` | `open`, `done` or `dropped`; on the project list also `placed` |
| `about` | Optional: the part of the work it concerns |
| `comment` | Optional: why it was dropped, why a job left it open, anything the owner writes |
| `source` | `owner`, `note <date time>` for one brought in from an old notes file, `job <run id>`, or `project <id>` for a moved item |
| `added` | Date, `YYYY-MM-DD` |
| `closed_by` | The run that finished it, or `owner` |
| `placed_in` | Project list only: the bodies of work it went to, with its id there (`app B4`) |

- **No priority or due-date column.** Row order belongs to the owner. An owner may add such a column themselves; Baton keeps it and never acts on it.
- **Reading is tolerant.** Accepted: with or without the byte order mark, comma or semicolon separators, either line ending, columns in any order, extra columns, and blank rows. A row with an `item` and no `id` is a new item the owner typed in: it gets an id, `open`, `owner` and today's date. A file not in UTF-8 is read as Windows-1252, and the Director shows the changed rows for confirmation.
- **Writing is exact.** Rows and columns keep the order they were found in; new items go at the end.
- **Text that a spreadsheet would run.** An item that begins with `=`, `+`, `-` or `@` may be treated as a formula. It is written with a leading apostrophe, which reading removes, so the recorded words stay the owner's. A spreadsheet may show the apostrophe.
- **A changed date.** Spreadsheet programs may rewrite dates in the local style. For an existing id, `added` is always taken from the accepted version.

**Where they live.** The project list is `<paths.backlog>/project.csv`, `docs/backlog/project.csv` by default. A body of work's record publishes to `{{ paths.backlog }}/backlog.csv`. Two bodies of work may not share a standing path (`workstream.path_shared`), so turning the record on also sets that body of work's own `paths.backlog` to `docs/backlog/<workstream id>`, in the same recorded decision, unless it already has one.

### The project list

It belongs to the runtime, as the process plan does (Decision 0068), so it needs no recipe and no body of work. It is a project document, versioned and accepted like any other.

**It replaces the notes file.** `note` and its offer (Decisions 0065, 0067, 0070, 0191) are removed outright, with no alias: Baton is still in development. What carries over is the part that protects the owner's words: recorded verbatim, a leading `note:` removed, no confirm-back.

- "Remember…", "note that…", "write this down" and "it must…" all go to the same place, so the Director has nothing to decide. An item may be as long as the owner makes it.
- The one-time offer goes too. An owner who asks to have something remembered has already said yes: the first item creates the list, and the Director says where it is.
- An item that is only a reminder ("ask Dana about the permit") does no harm. Framing returns it as unplaced, and the owner closes it.
- An existing `notes.md` is never changed or deleted, and old `note_recorded` events still load. When a project has one, the Director offers once to bring the notes in, one item per note, with their dates.

**Framing reads it.** `baton-frame@5` adds a run input, `ideas`: the open items at the moment framing starts, `[{id, item, kind?, about?, comment?}]`. A framing run already started on `@1` to `@4` keeps its version and does not get them.

- Each part gains `ideas: [ids]`, the items it covers. An item may be in several parts. `baton-proposals/1` gains the same optional field, since it refuses a part with a field it does not know.
- The output gains `requirements [{id, why}]`: the items it reads as things the result must do or respect, not ideas to consider. An item already marked is always among them.
- The output gains `unplaced [{id, why}]`: too vague, about something outside the goal, or in conflict with another item.
- Before the breakdown reaches the owner, Baton checks that every id it was given is in a part or in `unplaced`, and that no other id appears. A miss sends the step back like a schema failure.
- The Director presents each part with the items behind it, then the unplaced ones, requirements first, and says plainly which ones the work is treating as musts. The owner corrects any in the same conversation, and the selection records it: `decide <run> frame select --items <parts> --requirements <ids>`. Without `--requirements`, the reading shown stands.
- The process plan lists each part's items under it. Applying the selection marks the confirmed requirements on the list. Framing changes nothing else there: a part is a proposal, and the owner may never start it.
- With items on the list and no stated goal, the Director still asks for the goal in a sentence. A list is not a goal.

**A fit check, or a recipe started directly,** has no input of its own for the items. The Director shows the open ones, the owner says which belong to this work, and their words go into the idea the run starts from.

**Placing an item.** An item is placed when it lands somewhere that will act on it:

- **In a backlog.** When a body of work that keeps one is named, the Director offers the items its framing part covered, and any others the owner adds, in one question. `backlog_move` copies each into the backlog under a new id and marks it `placed`, both in one commit.
- **A requirement for several pieces of work** is given to each and stays `open` on the project list, with every place it went in `placed_in`. The owner closes it.
- **When the work keeps no backlog,** the item went in as part of the job's idea. It stays open on the project list until the owner says it is done. The Director asks when that job finishes.

### The kit for a body of work

`examples/kits/backlog/`, the second kit, under the rules of the first (Decision 0200, item 1): copied whole into `static/backlog/`, never edited, hashed by `kit.json`.

| File | For |
|---|---|
| `guide.md` | Workers: the columns, what makes a usable item, and what a job may and may not change |
| `prompt.md` | The closing step: bring the list up to date from what the job did |
| `result.schema.json` | Its result: `closed [{id, why}]`, `left_open [{id, why}]`, `added [{item, about?, why}]`, or `unchanged {role, reason}`; with the updated file as artifact `backlog` |
| `review_rubric.md` | For a recipe that has the record reviewed: is each closed item really done? |

A recipe built on it has:

- a `backlog` role in both `project_inputs` and `project_outputs`: standing, `optional: true`, `concurrency: reconcile`, `media_type: text/csv`, and `accept` naming the step where the owner accepts the job, so the update is handed on only then (Decisions 0230, 0252). `append` does not fit, because closing an item changes an earlier row;
- an optional run input `backlog_items`, a list of ids;
- `project.backlog` and `run.inputs.backlog_items` as inputs of each step that plans or scopes the job;
- one closing step, `for: [backlog]`, on the kit's prompt and schema, before the job's last owner acceptance, with the script gate `baton backlog check --result`.

`baton recipe check` holds a step on the kit to that pattern (`kit.step_pattern`, as for spec-by-example).

`baton backlog check --result` is deterministic. It compares the new file with the version the run last saw and refuses:

- a missing id, a reused one, or one out of sequence;
- a changed `item`, `source` or `added` on an existing row;
- a lost column, or existing rows in a different order;
- an item the job took on that is in neither `closed` nor `left_open`;
- any difference the result does not list.

The closing step does not judge whether an item should exist. The final acceptance shows its three lists in the owner's terms. A recipe with no final acceptance puts a human gate on the closing step, and needs no `accept`: the update is handed on when that gate passes.

### Choosing items for a job

Choosing happens in the conversation before the job starts, so it needs no step and costs nothing when the list is empty.

1. When work is about to start in a body of work that keeps the list, the Director reads `backlog` and shows the open items in file order, without recommending any. It leaves out those already taken.
2. The owner names some, all or none. Confirmed back, their ids go in `backlog_items` with the job's other inputs.
3. `start` refuses an id that is not an open item (`backlog.unknown_item`, `backlog.closed_item`) or that an active run has taken (`backlog.taken`, naming the job).

### Calls

`list` names which list: `project` (the default when the project has no named body of work) or a workstream id. `project` is therefore refused as a workstream id.

| Call | What it does |
|---|---|
| `backlog(list?)` | The list as accepted: each item, with `taken_by {run, title}` derived from the `backlog_items` of active runs, `in_part [refs]` for a project item a process plan covers, and `edited {added, changed, removed}` when the living file differs. Records nothing |
| `backlog_add(list, text, kind?, about?)` | Adds one item in the owner's words and accepts the new version. CLI: `baton backlog add "<words>" [--to <list>]`. Several at once from a file with `--from <csv or text file>`, one item per row or line, for an owner who arrives with a list; `--from <paths.notes>/notes.md` takes one item per dated note |
| `backlog_move(ids, to, note)` | Moves project items into a body of work's backlog, as above. `--keep-open` for a requirement that applies to more than one |
| `backlog_close(list, id, status, note)` | Marks an item `done` or `dropped`, with the owner's reason as its comment |
| `backlog_mark(list, ids, requirement, note)` | Marks items as requirements, or not. CLI: `baton backlog mark <ids> --requirement yes\|no` |
| `backlog_accept(list, note)` | Accepts the owner's own edits after they confirm them |

- **Record.** `add`, `move`, `close`, `mark` and `accept` each record `human_decision {kind: backlog, decision, list, ids, note, decision_id}` and `document_attested` for the new version, then commit a project checkpoint. An added item needs no confirm-back: the words are recorded as given (as notes were, Decision 0067).
- **Existing rules then apply unchanged.** The new version is a project document version like any other. A run that is still going, and later updates the list, is held and merges it (§8.9).
- **The owner's edits.** `add`, `move`, `mark` and `close` on a file edited since it was accepted change nothing and return `needs_owner` with what differs. One confirmation accepts the edits and applies the call. `accept` refuses an edit that breaks an id (`backlog.bad_edit`), in plain words ("Item B4 is in the list twice"). A row the owner deleted is restored as `dropped`, and the Director says so.
- **At `frame`**, which reads every open item, an edited list returns `needs_owner` the same way, instead of silently using the older version. The owner may still choose the accepted one. **At `start`** it does so only when the edit touches an item this job takes on; otherwise the job starts on the accepted version and the result says the list has unconfirmed edits. This applies to these lists only.
- **When the file is not free.** The file can't be written, or a job is drafting it (from its closing step until the owner accepts the job). The item is recorded in the project log at once, as `backlog_held {list, item, kind?, about?, source, why}`, and the result says `held`. The words are masked for secrets, as everything in a log is. The next `backlog` call that can write adds it with its id and records `backlog_written`; Baton also tries when a job that was drafting the list ends.
- **Waiting items are shown, from the log.** `backlog` and `board` list them (`backlog_waiting [{list, item, why, since}]`), and so does the project summary. One function derives them from the log, for any later status board to use. For an open spreadsheet, the Director asks the owner to close it.
- **Refusals.** `backlog.not_kept` when the body of work keeps no backlog, saying whether its recipe offers one. The Director then puts the item on the project list, with `about` naming the work.

### An item changed after work began on it

A change to an item's words, `kind` or `status`, by a call or by an edit the owner confirmed, is compared with the jobs that used the item. A job's own closing step is not such a change.

| The item is | What happens |
|---|---|
| Not in any job | The change applies. Nothing is raised |
| Taken on by an active job | That job gets a pending decision, `item:<id>`, showing before and after: `use` the change, or `keep` working from the item as it was |
| Finished by an earlier job | The call returns `needs_owner` with the job that finished it: reopen the item for later work, or leave it done. The finished job is never reopened |

- **What waits.** Only steps not yet started that read the list, `backlog_items` or, for a project item that went in as words, the run input it went into, and the steps that depend on those. A step already running is left to finish.
- **`use`** rebinds the job's list to the new version, with the existing rules for a rebind (§8.9): accepted steps that read it become stale. **`keep`** changes nothing in the job; its closing step still merges into the newer list and may not undo the owner's change.
- **A finished item another job builds on.** When an active job has bound a deliverable of the job that finished the item, that active job gets the pending decision too, and only its steps that read that deliverable wait.
- It is derived from the lists and the job logs, so nothing is raised twice. The answer is `human_decision {kind: backlog_item, decision, list, id, note}` in the job's log.

### The Director

The skill gains a short section, *Ideas and lists*:

- **At the start of a project,** when the owner brings several ideas or a list, says they are worried about missing something, or puts something off ("later", "version two"): offer the project list once, and record the answer with their words so another Director does not ask again. When they simply ask to have something remembered, add it and say where it is; no offer is needed. "We don't have to settle everything now. I can keep an ideas list for the project, and we'll use it when we work out the pieces."
- **When the owner brings a list,** add the items as they wrote them. Do not merge, reword or sort them, and do not ask what kind each one is.
- **While ideas are still coming,** don't push toward framing. Say once that you can work out the pieces of work whenever they are ready.
- **Where an item goes:** to the list of the work it is plainly about, when that work keeps one; otherwise to the project list. Say which.
- **For a body of work,** make no separate offer. Its recipe settled whether it keeps a backlog. When the work is named, say that it does, as part of the same confirmation; the owner may still decline.
- **When a thought also reads as an instruction for the work in hand,** record it first, then ask once whether it should shape that work now (Decision 0191).
- **Never** rank the items, recommend an order, or start work because an item is there. An owner who wants advice on order can ask for a project review (Decision 0150).

A decline is `human_decision {kind: backlog, decision: decline, list}`. The owner can still ask for a list later.

### Recipe-builder

- **Pattern 13, *A list for later*.** Whether a process keeps a backlog is decided here, for every process. It does when later jobs build on this one's result; it does not when each job stands alone. The design says which, and why, in the owner's terms, and the owner approves it with the design. A backlog is an `optional` record with `default: active`, so a body of work gets it without being asked about it again, and can still go without (Decision 0205).
- **`design`** may set `kit: backlog` on a closing stage. The schema's `kit` list gains it. `package_generation` copies the kit whole.
- **Readiness checks:** every design says whether the process keeps a backlog, with a reason that holds; and no stage ranks or schedules the list.
- **Its own list.** The builder offers the `backlog` record itself. `intake` reads the open items about the process being built, and the project items the owner said belong to it arrive in its idea. In the ledger, an `excluded` entry gains `later: true` when it was put off rather than ruled out, and the closing step adds those to the list. What the owner ruled out stays out of it.
- **When the owner is unsure** during a build, the builder's questions may offer "leave it for later" as a choice, where the design can do without the answer.

### Doc edits

- `principles.md` §1.3: Baton may keep a project's list of ideas and requirements and a body of work's backlog, without ranking, scheduling or starting anything (Decision 0249 amends 0063). §2: they add no concept: the project list is a project document the runtime writes, as the process plan is, and a backlog is an optional standing record.
- `design/recipes.md` §5.7 (recipe-builder), §5.9 (*Kits*: the backlog kit and its step pattern), §5.3 (`kit.step_pattern`, `backlog check`).
- `design/runtime.md` §8.2 (`human_decision {kind: backlog}` and `{kind: backlog_item}`, `backlog_held`, `backlog_written`), §8.6 (`backlog_items` at start, the edited list), §8.9 (an item changed after work began on it).
- `design/persistence.md` §10.4 (the files, their paths, how an edit is accepted).
- `design/adoption-and-framing.md` §11.6 (`baton-frame@5`, items in parts, `unplaced`, the plan).
- `design/director-interface.md` §13.1 (the calls; `note` removed), §13.3 (the skill: *Notes* becomes *Ideas and lists*).
- `design/layouts.md` (`paths.backlog` in place of `paths.notes`).

### Manual edits

- `manual/user/keep-a-list-for-later.md` (new): the project's ideas list and a piece of work's own list, how to add to them, opening them in a spreadsheet, bringing in an old notes file.
- `manual/user/start-with-a-goal.md`: starting from ideas, and how they shape the pieces of work.
- `manual/admin/director-commands.md`, `manual/reference/commands.md`, `manual/reference/diagnostics.md`, `manual/reference-notes.yaml`: the `backlog` commands, in place of `note`.
- `manual/admin/files-and-paths.md`, `manual/admin/project-settings.md`, `manual/reference/project-settings.md`: the files and `paths.backlog`.
- `manual/admin/recipes-and-vendoring.md`: the backlog kit and its check.
- `manual/recipe-sources/baton-frame.md`, `manual/recipes/baton-frame.md`: the items each piece covers, and correcting the musts.
- `manual/recipe-sources/recipe-builder.md`, `manual/recipes/recipe-builder.md`: the list a process can keep, and the builder's own.
- `manual/context.yaml`, `manual/anchors.yaml`, `manual/terms.yaml`.

### Decisions

- [0249](../decisions/0249-backlog-belongs-to-a-body-of-work.md) (new, accepted): two levels, CSV, in place of the notes file, outside apps wait. Amends 0063 and supersedes 0065, 0067 and 0070, which are marked so when slice 1 lands. From 0191, the leading label and the ask-once rule carry over.
- Existing: 0218 (what Baton does not manage), 0200 (kits), 0205 and 0208 (optional records).
- [0252](../decisions/0252-backlog-acceptance-and-late-changes.md) (new, accepted): when a job's update counts, where a waiting addition is kept and shown, how requirements are corrected, and what happens when the owner changes an item after work began on it.
- [0250](../decisions/0250-backlog-details.md) (new, accepted): how taken items are shown, who may add, what the lists are called, the `about` column, and when the recipe-builder slices start.

## Plan

> Slices 5 and 6 waited until `2026-12-builder-successor` (`recipe-builder@24`) was accepted, which the owner did on 2026-12-25. They ship as the next builder version (Decision 0250, item 5).

### 1. The project list

- **Outcome:** an owner can capture ideas and requirements in a new project before anything else happens, by telling the Director or in a spreadsheet, and there is no second place for it.
- **Criteria:** 1, 2, 3, 4, 5, 8, 15, 16, 17, 18, 19. Files saved with a semicolon, in Windows-1252, with extra columns and with rewritten dates are read correctly. `note` is gone from the CLI, MCP, the skill and the manual; a project with an old notes file and old events still loads.
- **Effort:** M

### 2. Framing works from it

- **Outcome:** the breakdown accounts for every idea the owner gave.
- **Criteria:** 6, with a requirement the owner corrects. A breakdown that forgets an item is sent back; a framing run started on `@4` still finishes.
- **Effort:** M

### 3. A body of work's backlog: the record and the kit

- **Outcome:** a recipe can offer a backlog, and a job updates it safely.
- **Criteria:** 12, 13, 20. A job rejected at its final acceptance leaves the accepted list as it was. An add while the list is being drafted waits in the log, shows on the board, and is written once the job is accepted. A test recipe's run takes on two items, closes one, leaves one open and adds one. Each refusal of `backlog check` has a test. An add while a run is going is merged by that run.
- **Effort:** M

### 4. Moving items down and choosing them for a job

- **Outcome:** project items reach the backlog they belong to, and a job starts from chosen items.
- **Criteria:** 7, 10, 11, 21, 22. Includes a requirement given to two bodies of work. For a changed item: a step that reads it waits while an unrelated step of the same job is dispatched.
- **Effort:** L

### 5. Recipe-builder designs it

- **Outcome:** whether a process keeps a backlog is settled when its recipe is built.
- **Criteria:** 9. A build of a continuing process ships the kit unedited; a one-off process says why it keeps none.
- **Effort:** M

### 6. Recipe-builder keeps its own

- **Outcome:** what one build put off is shown at the next.
- **Criteria:** 14. Two builds of one process, end to end with scripted workers.
- **Effort:** M

**User testing:** start a new project with a handful of ideas and requirements, frame it, and see where each one went. Open the list in the owner's own spreadsheet program, edit and save it, add an item while it is still open, then start a job from it.

## Log

### Before slice 1: a repair (2026-12-25)

The full run on `a09f87a`, the commit this change started from, was red on one test: `tests/test_ui_accounts.py::test_the_page_and_the_cli_write_the_same_files`. The fault is older than this change. `resources.status` and `resources.setup` bound `discover` as a default argument, so the test file's fake never took effect and the test searched the real machine twice. When the two searches disagreed about an installed CLI, the files differed. Both now look `discover` up when called. Making the searches disagree on the old code reproduces the failure; with the repair the test no longer searches the machine.

### Slice 1: the project list (2026-12-25)

`src/baton/backlog.py` (new) holds the file format, the comparison of the owner's edits with the accepted version, and the changes; the engine, CLI and MCP calls are thin. `note` is gone from all of them. The old notes tests went with it; `tests/test_backlog.py` replaces them.

**Settled while building,** where the design left room:

- **`backlog` writes what was waiting.** The design has the next `backlog` call that can write add a held item, and also says `backlog` records nothing. Reading the list is what a Director does after the owner closes the spreadsheet, so it writes waiting items, and nothing else.
- **LibreOffice's lock file counts as "open".** On Linux nothing stops Baton writing under an open LibreOffice window, which would then save its older copy over the new item.
- **A broken edit also holds an added item.** An add to a list with a duplicate id, for example, is recorded in the log as waiting, and the result says what is wrong with the file. Nothing the owner said depends on the file being in order.
- **Edits are compared by item,** so a file a spreadsheet program merely saved again raises nothing.
- **`backlog_decline`** is a call of its own, for a no to the list or to bringing old notes in.
- **`attest` refuses the list's file** (`attest.is_list`), since it would skip the checks.
- **`project.summary` shows waiting items without their words** (`list`, `why`, `since`). It is metadata only (§5.2), and it goes to a step; `backlog` and `board` show the words.
- **`list` is spelled `list_id`** in the API and MCP (`--list` and `--to` in the CLI) and defaults to `project`, the only list until slice 3.
- **An unread hold from the old notes offer** (`.baton/cache/notes-held.json`, notes given but never answered) is left where it is, unread.

Checked on Linux only: a program that locks the file, as Excel does on Windows, is simulated by a write that fails.

### Slice 2: framing works from it (2026-12-25)

`builtin/baton-frame-5/` is started by `frame`; `@1` to `@4` are untouched and their open runs finish as before (golden records). The check, the owner's view, the plan and the marks are in `src/baton/frame.py`. Tests: `tests/test_frame_ideas.py`.

**Settled while building:**

- **An item is in a part or unplaced, never both,** and an item already marked as a requirement must be among `requirements`. Either miss is sent back with the item named in the owner's words.
- **`--requirements` gives all the musts,** so leaving out an item that was already marked unmarks it. That is the owner's correction, recorded with the selection.
- **The selection stands if the list can't take the marks** (it is open, or edited). The result says which marks are missing and the command that makes them.
- **`frame` also asks when an item is still waiting to be written,** not only on an unconfirmed edit: otherwise framing would silently miss it. `--list-as-accepted` goes on without.
- **`in_part`** on `backlog`'s items gives each part's `label` and started `run` beside its `ref`, so a Director need not read ids to the owner.
- **The shipped recipes are loaded once per process** (`project.catalog`). Showing one breakdown loaded and checked them all 18 times, which took minutes on a slow drive. This predates the slice. `vendor` still reads and hashes the package it copies.
- A started run does not see the list, so the prompt tells the worker to write the covered items into the proposal's inputs.

### Slice 3: a body of work's backlog, the record and the kit (2026-12-25)

`examples/kits/backlog/`; `backlog.py` (the lists of bodies of work, `update_problems`, `check_update`, `update_shown`); `baton backlog check --result`; the kit's pattern in `recipe_check.py`. Tests: `tests/test_backlog_kit.py`.

**Settled while building:**

- **Each reason stands in the row's `comment`,** checked word for word, so the list itself says why an item is closed or open, and an earlier comment is kept.
- **`unchanged` is the result's existing field** (§7.2), not part of the kit's schema: the three lists are then empty.
- **An item the owner closed while the job ran** is no longer the job's to account for, and it may not touch it.
- **A job may close an item it did not take on,** if its result says so; the owner sees it before accepting. It never drops an item or marks a requirement.
- **A file with accented characters needs the byte order mark,** or a spreadsheet program would garble it. A plain ASCII file passes without one.
- **The runtime shows the three lists itself** (`list_update` on the pending approval), so a recipe need not.
- **An addition made after the job started but before its closing step** goes in at once, and the closing step is sent back to merge it before the owner is asked.
- **Naming a run's work (`--from-run`)** leaves the list in the folder that run used.
- **Repaired with slice 6:** a first job that put nothing off could not finish. The kit told it to report the list unchanged, which Baton refuses for a record with no version yet (§8.6). It now starts an empty list. Found by slice 6's builds; test in `tests/test_backlog_kit.py`.

### Slice 4: moving items down and choosing them for a job (2026-12-25)

`src/baton/item_changes.py` (new) derives which active runs a changed item concerns, what waits, and the answer; `backlog.py` has the move, the check of a job's items and the offer; `engine.reach` and `reads_stale` are the rebinding rule, now shared by both. Tests: `tests/test_backlog_items.py`.

**Settled while building:**

- **Item 4 of Decision 0252 is read as covering words, the requirement mark and status.** The owner was told this and may narrow it.
- **An item is compared, not its edits counted.** Changed back before the answer, nothing is asked. After an answer, only a further change asks.
- **An unconfirmed edit stops a job only when it touches an item the job takes on,** or when the file can't be read at all. Otherwise the job starts on the accepted list with a warning.
- **`use` waits for a running step** that reads the item (`bind.in_flight`): the owner's answer can be given once it has finished.
- **A project item that went in as words** is traced through the framing part the run was started from. Words given directly to a fit check or a recipe leave no trace, so a later change to such an item raises nothing. The Director's rule to ask about those items when the job finishes still covers them.
- **Finished items are asked about in the call that changes them** (`finished`), since no active job may exist to ask. An edit that itself changes the item's status is already the answer.
- **The body of work's list is written before the project's,** and repeating a move that was cut off finishes it without a second copy.
- **`waiting_on_item` is also on the board,** beside `waiting_on_binding`.
- **`project.summary` counts a changed item** among what waits on the owner, by its reference only, not its words.

### Slice 5: recipe-builder designs it (2026-12-25)

`recipe-builder@25` (`@24` is frozen in `tests/fixtures/recipes/recipe-builder-v24`): pattern 13, `later_list` and `kit: backlog` in the design, the check `package_checks.py later_list` on the design step, readiness checks 54 to 56, the kit in `static/backlog/` and the writer's rules for it. Tests: `tests/test_builder_later_list.py`.

**Settled while building:**

- **The design states the choice in a field,** `later_list {keeps, reason}`, required for every process, so a design that forgot it cannot pass. A script holds it to the stages and records; the audit judges the reason.
- **The record's truth level is `shape`.** `program` would be refused in a process that allows no programs, and the kit's own gate already compares the list with the one before.
- **No `when_unbound` step is asked for:** the kit's closing step starts the list. `recipe_check.handoff_problems` knows this for a step on the kit's prompt only.
- **Two static files of one name in a packet** (both kits have a `guide.md`) were refused at dispatch (`packet.input_collision`), and the format gave a recipe no way round it. Each now goes in a folder named for its input; every other packet is as before (`src/baton/packet.py`, `design/packets.md`).

### Slice 6: recipe-builder keeps its own (2026-12-25)

Still `recipe-builder@25`, not yet released: record `backlog`, closing step `update_list` on the unedited kit, run input `backlog_items`, `later: true` in the five ledger schemas, and the skill's set-up command, which now keeps the record. Test: two builds of one process, in `tests/test_builder_later_list.py`.

**Settled while building:**

- **One list for all the processes built in a project,** since they are one body of work (Decision 0245). `about` names the process.
- **The list is accepted on its own,** not in the draft's set, so a list that changed meanwhile never holds a finished draft back.
- **An item the owner chose is a `confirmed` ledger entry** with `source: backlog`: choosing it is their answer. It is never quoted as an obligation, since the approved rule check knows no such source (Decision 0248).
- **`later` is allowed only on an `excluded` entry,** so nothing the design carries can also be on the list.
- **The builder's guidance is an input beside the kit's guide** (`static/list_assignment.md`), so its copy of the kit stays exact.
- **A quick build does not run the closing step.** Items it took on stay open until the owner says they are done.
- **A project already using the builder** keeps no list after moving to `@25` until the record is chosen (`workstream set recipes --record backlog`): a new optional record is off, with no question (`added_optional`, design/versioning.md). The manual says to ask for it.

### Ready for the owner to try (2026-12-26)

Every slice is built and the full suite is green on `4ef3f20`. Not tested: a real spreadsheet program on Windows holding the file open (the tests imitate the lock), and a build by real workers. See *User testing* under the Plan.
