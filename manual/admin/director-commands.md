---
id: admin.director-commands
title: The commands an assistant uses
audience: admin
order: 100
summary: What each command that the Director calls does, grouped by purpose. The assistant runs these; an owner seldom does.
related: [admin.directors, reference.commands]
---

## Here, now {#here-now}

An owner talks to an assistant, and the assistant runs these commands (or the same calls as MCP tools, with the same names and arguments). They are listed here so an administrator can read a transcript or script around them. Every option is in the [command reference](reference.commands#here-now).

## Seeing where things stand {#seeing}

| Command | What it does |
|---|---|
| `detect` | The project's situation, each active run's situation and machine readiness; one line when healthy |
| `overview` | The project's shape: a summary of at most 150 words, one piece (`overview <piece>`), or everything with the reasons (`--full`). [What it shows](user.check-on-your-work#overview) |
| `board` | Every active piece of work: position, running and queued work, owner decisions owed. This and other calls carry `news`: what was worked out, or changed, since the owner last decided anything |
| `status <run>` | One run: ready and running parts, owner decisions owed, who holds it |
| `explain <run>` | Process facts only: what is done, where the run is, what remains and what other sizes would change |
| `trace <run>` | The run's recent events, one line each |
| `record <run> <step>` | A part's readable record |
| `summary <run>` | The finished work, in order |

## Doing the work {#doing}

| Command | What it does |
|---|---|
| `start <recipe>` | Start a run (a piece of work) and claim it |
| `start --from-plan <part>` | Start a part left for later in a plan (a breakdown's or a project review's), as it was proposed; a part that builds on project documents needs `--note "<words>"` |
| `vendor project-review --note "<words>"` | Add a recipe shipped with Baton to the project by its name, with the owner's words as their approval (how a project review is added the first time) |
| `eligible <run> <step>` | The helpers that may do a part, in preference order, with every exclusion's reason |
| `dispatch <run> <step>` | Build the part's inputs and hand them to a helper; returns once started (`--wait` blocks) |
| `wait <run>` | Block until dispatched work finishes and is recorded |
| `submit` | Hand in a person's result: intake and checks run now |
| `cancel` | Withdraw a dispatch queued for the working tree |
| `retry` | Start a new attempt of a part that was not accepted |
| `waits check` | Check each part that is waiting for something outside to happen, once, and exit: one that is met is taken in and the work goes on; one past its deadline goes to the owner. Safe to run at any time; two never overlap |
| `waits schedule` | Show the scheduler entry that would run `waits check` regularly on this computer; `--install` and `--remove` only when the owner asked ([scheduling the check](admin.scheduling-checks#here-now)) |
| `wake register --url <url> [--auth bearer\|standard-webhooks]` | An assistant that made its own wake address registers it, one per assistant. Until the owner has given its key, the answer says the owner is needed, with the words to pass on ([letting your assistant be woken](admin.directors#wake-webhook)) |
| `wake key <name> --gui [--from "<where>"]` | Open a box on the screen of the computer running Baton, where the owner pastes the key; only whether a key was kept comes back. Otherwise the answer says the owner is needed, with the command to type instead ([the box that asks for the key](admin.directors#wake-key-box)) |
| `wake test <name>` / `wake confirm <name> <code>` | Send a test message with a one-time code; the assistant hands the code back once the message has woken it, and only then does Baton count on that address |
| `wake list` / `wake remove <name>` | The wake addresses on this computer (the site only, never the full address) and whether each works; remove one and its key |

## The owner's decisions {#decisions}

| Command | What it does |
|---|---|
| `decide <run> <step> <decision> --note "<words>"` | Record an owner decision, with their words |
| `decide <run> <step> retry --harder --note "<words>"` | Try again, and think one level harder on the tries this allows (also with `extend`). Only where the pending decision offers it, and only when the owner asks |
| `decide <run> <step> fix --note "<words>"`, or `accept` | A review found a serious problem late (`late_finding`): give the work one more round to fix it, or record it as a risk the owner accepts |
| `decide <run> <step> answer --answers <file> --note "<words>"` | Record the owner's answers to a step's open questions: choices a finished part made on a best guess and asked the owner to confirm (`status` lists them under `open_questions`). Any time; nothing waits for them, and a partial set is fine. With `retry` (another round, a part tried again) or `reject` (a gate), `--answers <file>` records answers to the open questions under that step or piece of work along with the decision |
| `decide <run> <step> select --items <ids> --note "<words>"` | Record which proposed pieces of work the owner chose (a breakdown's `frame` step, a project review's `recommend` step); with `--requirements <item ids>`, the owner's correction of which items of their list are musts; the chosen ones start, with the documents they build on |
| `interactions` | Every open request for the owner, in every active run (`--run` for one): its id, what it is about, its message and when it was opened or last changed. `status` and `board` give each pending decision's `request_id` too. A part's open questions are a request too (`open_questions`), which nothing waits for, so it does not count as needing the owner |
| `interaction <id>` | One request in full, in the `baton-interaction/1` format: the message, what to show, the choices with what each does, and the fields a choice needs (a blocked part's questions, the pieces to choose from) |
| `answer <id> --choice <choice> --note "<words>"` | Record the owner's answer to a request, as `decide` would; `--file <answer.yaml>` gives the fields (`{choice, values, words, partial, harder, artifacts}`), `--via` names where the owner answered (default: in conversation, where the owner's words are required; `answer_file` when the owner filled the file in themselves). An answer with any `--via` but `conversation` is the owner's own: it is recorded with `recorded_by: owner` and needs no assistant's claim on the work, so it is never refused for one. A request that was answered, or changed since it was read, is refused (`interaction.stale`) and the open ones are named |
| `answer <id> --template` | Write an answer file to fill in (`answer-<id>.yaml`, or `--out <path>`): every field with its prefilled value and a comment saying what it is (for a question, its fuller explanation, what each option leads to, and the recommendation); nothing is recorded |
| `answer <id> --draft --file <answer.yaml> --note "<words>"` | Keep answers the owner confirmed on an open request without deciding it: nothing is recorded in the work, and `interaction <id>` returns them as `draft`, so an assistant picking up later, or the page, starts from them. Each call adds to the draft; `--clear <field>` takes one out. When the request changes (the work asked again), the answers to questions still asked the same way carry over; when it is answered, the answered ones leave the draft |
| `answer <id> --file <answer.yaml> --attach <name>=<path>` | A person's part: its fields as `values`, and each file it asks for by path; taken in as `submit` would take a result folder |
| `ui --request <id>` | Open the local page at one open request, for the owner to answer and confirm there (the assistant's `ui` call takes `request` too, and returns the page's link). Run in a project, `baton ui` also serves that project's requests at `/p/<name>/requests`, where `<name>` is `project.name` or the folder's name |
| `interaction <id> --item <item>` | One thing a request shows (the instructions, an input, what was produced, a file), by its item id: text inline, or the file's path |
| `waive` | Waive one failed check, as an owner decision |
| `disposition` | Record how a review finding was handled |
| `revise` | Correct an earlier part of a run, with approval: a new attempt, and what depended on it becomes stale |
| `restart-review <run> <step> --cause <cause> --note "<words>"` | Start a review over when the owner asks: its next round is a full first review. `work_changed`: the owner wants the work changed; `process_fault`: Baton or the recipe caused the trouble, so what the review missed so far is not counted |
| `retriage` | Rerun the sizing; the new size applies, once approved, only to work not yet started (`--axis` names the ratings to look at again) |
| `abandon` | Abandon a run |
| `ingest-revision` | Accept an edited, published file as a human revision |
| `lease` | Claim, release or take over a run's hold; taking over needs the owner's approval |

## Project documents {#documents}

| Command | What it does |
|---|---|
| `documents` | The project's documents: files a finished part published, and files the owner vouched for, each with when it was accepted and whether it was edited or deleted since |
| `attest <path> --note "<words>"` | Record that the owner vouches for a file in the project, with their words, so later work can build on it; again on the same file records a newer version |
| `bind <run> <role> <path>… --note "<words>"` | Give a run the project document the owner confirmed for one of its recipe's roles; at start, `start <recipe> --bind <role>=<path> --note "<words>"` does the same |
| `release-lease <run> <role> --note "<words>"` | Release a run's hold on a standing record whose recipe updates it one run at a time (`concurrency: serialize`), when the owner wants another run to go first; `status` shows `role_leases` and `waiting_on_lease`. If the other run updates the record first, the released run merges its update into the newer version before it publishes |
| `guides` | The guides a quick run can follow: the project's own, in `guides/`, and the ones that come with Baton, each with what it produces; files in `guides/` that are not valid guides are named |
| `guides copy <id> --note "<words>"` | Copy a guide that comes with Baton into the project's `guides/` and record that the owner vouches for it, with their words, so a quick run can use it; never replaces a file already there |

## Bundles {#bundles}

A bundle is a set of files accepted together, such as a book's chapters or an app's source, kept by one body of work (see [sets of files kept together](admin.recipes-and-vendoring#bundles)).

| Command | What it does |
|---|---|
| `bundles` | Each bundle: its directory, the body of work that keeps it, how many versions it has, the accepted version's tree and commit, and whether the directory still holds it (`unchanged`, `edited`, `deleted`). `start` refuses a job that would keep a bundle outside a named body of work (`bundle.needs_workstream`), at the project's root (`bundle.path`), or in or around another bundle (`bundle.overlap`); `workstream set` refuses the last two |
| `bind <run> <role> <bundle>[@<version>] --note "<words>"` | For a role that reads a bundle: bind it by id or folder, at its latest version or the one named; with the recipe's `file`, just that file of it. A version whose files this repository lacks is refused at dispatch (`bundle.objects_missing`), naming the ref to fetch |

| `handover <bundle> --to <id> --note "<words>"` | Hand a bundle to another body of work with the owner's words; only its jobs write it from then on. Refused while a job is writing it (`handover.grant_held`), and unless the other body of work keeps a bundle record at that folder (`handover.invalid`). The previous body of work keeps its settings; the result says it can no longer write the bundle |
| `grant <bundle> resume\|recover\|revoke --note "<words>" [--stopped]` | The job writing a bundle: let it carry on, keep a copy of its edits (`refs/baton/recovery/<run>/<attempt>`), or revoke its grant. Revoking needs the worker to have stopped: Baton must see it has exited, or the owner confirms it with `--stopped` (`grant.writer_running`, `grant.writer_unknown` otherwise). The edits are kept first, the folder is put back, and the step is ready again without using up an attempt. If the old worker comes back, its result is refused (`bundle.grant_revoked`) and its edits are kept under `<ref>-returned` |
| `recovery <ref> discard\|restore --note "<words>"` | Edits kept aside wait until the owner decides: discard them (the ref is deleted), or restore them into the folder for the next job that writes it (only while no job holds it). A handover waits for them (`handover.recovery_pending`) |
| `decide <run> bundle:<id> accept\|set_aside --note "<words>"` | A bundle was changed with no piece of work holding it (`bundle_edited` in `status`; work that writes waits): keep the changes as its next version (Baton commits them), or set them aside under `refs/baton/recovery/outside/<id>/<n>` and put the files back |

`bundles`, `status` and `board` show the job writing each bundle (its `grant`): who, since when, last active, whether Baton sees its worker running (`writer`: `running`, `exited`, or `unknown` for a person or another machine), the files edited since the approved version, and `stalled` when the worker exited mid-step or nothing happened for longer than the step's effort band. `doctor` warns about a stalled grant and about recovered edits waiting; a stall is only shown, never acted on.

Only the body of work that keeps a bundle writes it: `start` refuses another (`bundle.not_steward`), and its first writing step takes the bundle's write grant (shown like a hold on a record, `role_leases`), so a second piece of work waits. A step of other work that changes a bundle stops for the owner (`bundle_modified`); its change is kept under `refs/baton/recovery/<run>/<attempt>` and the files are put back. A job that would publish or keep a record inside a bundle is refused (`bundle.document_inside`), and so is vouching for a file in one (`attest.in_bundle`).

Approved versions live in git refs, `refs/baton/bundles/<id>/v<n>`, which Baton never pushes. `doctor` warns when the remote lacks any (`bundle_refs_unpushed`); push them with `git push origin 'refs/baton/*:refs/baton/*'`.

## Project policy {#policy}

| Command | What it does |
|---|---|
| `policy` | The rules every run follows (rating floors, governing recipes, permissions), each with the owner's decision that last changed it; `unconfirmed` when `project.yaml` was edited by hand or never recorded |
| `policy set --note "<words>"` | Change a rule with the owner's words: `--floor RECIPE.AXIS=VALUE`, `--remove-floor`, `--governing "WORK=RECIPE"`, `--remove-governing`, `--permission ACTION=allow\|ask\|deny`, `--person-steps owner\|"NAME"`; records it, rewrites `project.yaml` and commits both |
| `policy confirm --note "<words>"` | Record a hand edit of the policy (or a policy never recorded) as the owner's decision |

## Bodies of work {#workstreams}

A project can name the bodies of work it keeps going, such as "the firmware" and "the app", each with the process it uses and the records it keeps. Baton calls them *workstreams*; the assistant uses your own names for them.

| Command | What it does |
|---|---|
| `workstreams` | Each body of work: its name, process, the optional records it keeps, the documents bound to it, its own paths, and the owner's decision that last changed it; `unconfirmed` when `project.yaml` was edited by hand |
| `workstream set <id> --note "<words>"` | Create one (`--name "<the owner's term>" --recipe RECIPE[@VERSION]`) or change it: `--record`, `--no-record`, `--bind ROLE=PATH[,PATH]`, `--bind-from ROLE=OTHER.ROLE`, `--unbind ROLE`, `--path KEY=VALUE`, `--remove-path KEY`, `--remove`; records it, rewrites `project.yaml` and commits both. A change applies from its next job. `--from-run RUN --name "<term>"` names the work that run belongs to: its earlier jobs and their documents join the new one |
| `start --workstream <id>` | Start a job in that body of work. An input `backlog_items` names the items of its list [the job takes on](user.keep-a-list-for-later#choose); if one has an edit the owner has not confirmed, nothing starts and it exits 4, unless `--list-as-accepted`. Its process and version, records, paths and bound documents apply, so no recipe is needed. A job started without one gets one of its own (or, for a process that keeps records, shares one with the other unnamed jobs of that process). `start` refuses a job that would keep a record where another body of work keeps it (`workstream.path_shared`) and says which one to start it in |
| `workstream confirm --note "<words>"` | Record a hand edit of the workstreams as the owner's decision. A change of a body of work's process version, here or with `workstream set --recipe`, that changes its records exits 4 with what changes (see `obligations`) and changes nothing; repeat with `--approved` once the owner agrees |
| `obligations RECIPE@VERSION [--workstream <id>]` | What that version of a process would change for the records each body of work keeps, hands on and reads: renamed, moved or reformatted records, checks removed, records dropped or newly required, the bodies of work that read each one (and whether they read its new format), and jobs still writing it on an older version. Without `--workstream`, every body of work that would take the version by itself (those that don't pin a version, and unnamed work that kept a record); `--source <folder>` compares a recipe not vendored yet. Changes marked "needs your decision" are the owner's to accept; the rest carry forward. Going back to an older version also names any record it can't read, and the earlier version that could be recovered. Read-only |

## Experts {#experts}

| Command | What it does |
|---|---|
| `ask-sme <subject> "<question>"` | Consult an expert by subject: `project`, `platform`, `process` or `spec` (examples and tests) |
| `sme-eligible` | The profiles that may answer as a subject's expert |
| `sme`, `sme-followup`, `sme-handoff` | Read a consultation, take its next turn, or print a prompt to continue with the expert directly |
| `promote-sme` | Bring an expert's answer into the work, with the owner's agreement |
| `platform-fact`, `platform-incident` | Record a durable platform fact; list and resolve platform incidents |
| `feedback` | Record process feedback, a case (what happened, its evidence, the owner's words, where its fix lives) |
| `backlog` | Show the project's [list of ideas and requirements](user.keep-a-list-for-later#here-now), an edit of it not confirmed yet, and items waiting to be written. `--list <body of work>` names [its own list](user.keep-a-list-for-later#own-list) on this and the commands below (`--to` on `backlog add`) |
| `backlog add "<words>"` | Add an item word for word; the first creates the list. `--from <file>` adds a CSV, a text file or an old `notes.md`. Exits 4 and changes nothing when the owner edited the file and has not confirmed it: repeat with `--accept-edits "<their words>"` |
| `backlog add "<words>" --source talk --confirmed "<their yes>"` | Add an item the assistant worded and the owner confirmed; refused without their yes. `--detail-of P3` marks an item as saying more about another |
| `backlog talk yes\|no --note "<words>"` | Record whether the owner wants to [talk their ideas through](user.keep-a-list-for-later#talk-it-through) first. A yes prints the guide the assistant follows |
| `backlog close`, `backlog mark`, `backlog accept`, `backlog decline` | Mark an item done or dropped; mark items as requirements or not; accept the owner's own edits; record a no to the offer of a list |
| `backlog move <ids> --to <body of work> --note "<words>"` | Move open items of the project's list to that work's own list, where they get new ids. `--keep-open` leaves a requirement that several bodies of work share open on the project's list as well |
| `backlog mark`, `backlog accept` with `--finished reopen\|leave` | The owner's answer when the change touches an item an earlier job finished. Without it such a change exits 4 and changes nothing |
| `decide <run> item:<id> use\|keep --note "<words>"` | The owner [changed an item](user.keep-a-list-for-later#change-your-mind) after this job began on it (`backlog_item` in `status`; the steps under `waiting_on_item` wait): use the change, doing again what relied on it, or go on with the item as it was |
| `report <run> [<step>]` | Write a repro bundle for a Baton problem under `.baton/reports/`: a report to complete and the redacted evidence. Records nothing |

## Where an assistant starts {#start}

Each session an assistant runs `detect`, then `doctor`, then `board`. It interrupts the owner only for a real problem or a decision that is theirs. See [setting up an assistant](admin.directors#here-now).
