---
id: reference.commands
title: Command reference
audience: admin
summary: Every baton command and option.
order: 10
generated: true
anchor_aliases: {baton-note: baton-backlog-add, baton-programs-rulings: baton-programs-check-answers, baton-tools: baton-programs, baton-tools-examples: baton-programs-examples, baton-tools-setup: baton-programs-setup, baton-tools-test: baton-programs-test}
---

## Here, now {#here-now}

Every command takes `--json` for machine-readable output. Global options: `--project <path>` (or `BATON_PROJECT`), `--director <id>` (or `BATON_DIRECTOR`). Exit codes are in [setting up an assistant](admin.directors#exit-codes).

## baton abandon {#baton-abandon}

Abandon a run.

Explained in the manual: [The commands an assistant uses](admin.director-commands#here-now).

| Argument or option | What it does |
|---|---|
| `run <str>` | Run id. |
| `--reason <str>` | Why the work item is abandoned. |
| `--json` | Machine-readable output. |

## baton adopt {#baton-adopt}

Adopt this project: start the adoption run (research, then triage per work item, then one baseline decision), or show its progress.

Explained in the manual: [Bring in an existing project](user.bring-an-existing-project#here-now).

| Argument or option | What it does |
|---|---|
| `recipe <str>` | Recipe ref (vendored) or recipe directory (vendored first). Without one, nothing starts and the steps to find or build it are shown. |
| `--crosswalk <str>` | A crosswalk shipped with the recipe (by name) or a crosswalk file. |
| `--scope <str>` | Limit research to this path (repeatable). |
| `--json` | Machine-readable output. |

## baton answer {#baton-answer}

Answer an open request: checked against it, then recorded as decide or submit would record it.

Explained in the manual: [Answer questions and decide](user.answer-questions-and-decide#here-now).

| Argument or option | What it does |
|---|---|
| `request <str>` | Request id (from interactions, status or board). |
| `--choice <str>` | The choice made, one of the request's choices. |
| `--file <path>` | An answer file (YAML or JSON): {choice, values, words, confirmed, short, partial, harder}. |
| `--note <str>` | The owner's words, including their confirmation, recorded verbatim. |
| `--via <str>` | Where the owner answered: conversation (the default, which needs --note), or e.g. answer_file when the owner filled in the file themselves. |
| `--attach <str>` | A person's step: a file it asks for, as `<name>`=`<path>` (repeat). |
| `--short` | The owner really did answer in a few words. Without it, an answer the question didn't offer is refused when the owner's words for it are three or fewer. |
| `--harder` | With a choice that offers it: the owner asked for more thinking on the tries it allows. |
| `--template` | Write an answer file to fill in (answer-`<id>`.yaml, or --out) and record nothing. |
| `--out <path>` | With --template: where to write the answer file. |
| `--draft` | Keep the confirmed answers on the request without deciding it; interaction shows them. |
| `--clear <str>` | With --draft: a field to take out of the draft (repeat). |
| `--json` | Machine-readable output. |

## baton ask-sme {#baton-ask-sme}

Consult an expert by subject; the runtime assembles what it sees.

Explained in the manual: [The commands an assistant uses](admin.director-commands#here-now).

| Argument or option | What it does |
|---|---|
| `subject <str>` | project \| platform \| process \| spec |
| `question <str>` | The question, as the owner asked it. |
| `--ref <str>` | A reference the expert gets, by name (repeatable); see `baton sme-eligible`. |
| `--run <str>` | The run the question is about. |
| `--mode <str>` | relay (dispatch and record an answer) \| handoff (a prompt to paste elsewhere). |
| `--worker <str>` | Expert profile (default: the first eligible). |
| `--contact <str>` | A person consulted through the expert (name, role, how to reach them). |
| `--wait` | Block until the worker finishes and its result is recorded. |
| `--timeout <float>` | With --wait: seconds to wait at most. |
| `--json` | Machine-readable output. |

## baton attest {#baton-attest}

Record the owner's attestation of a project file, so processes can build on it (owner-approved).

Explained in the manual: [The commands an assistant uses](admin.director-commands#here-now).

| Argument or option | What it does |
|---|---|
| `path <str>` | A file in the project, relative to its root. |
| `--note <str>` | The owner's words, recorded verbatim. |
| `--json` | Machine-readable output. |

## baton backlog {#baton-backlog}

The lists of ideas and requirements: the project's, and a body of work's own.

Explained in the manual: [Keep a list for later](user.keep-a-list-for-later#here-now).

| Argument or option | What it does |
|---|---|
| `--list <str>` | Which list: project, the project's own, or the id of a body of work that keeps one. |
| `--json` | Machine-readable output. |

### baton backlog accept {#baton-backlog-accept}

Accept the owner's own edits of the list, once they confirmed them (a deleted row stays, as dropped).

Explained in the manual: [Keep a list for later](user.keep-a-list-for-later#here-now).

| Argument or option | What it does |
|---|---|
| `--note <str>` | The owner's words, recorded verbatim. |
| `--list <str>` | Which list: project, the project's own, or the id of a body of work that keeps one. |
| `--finished <str>` | reopen \| leave: the owner's answer when this changes an item an earlier job finished. |
| `--json` | Machine-readable output. |

### baton backlog add {#baton-backlog-add}

Add an item in the owner's words; the first one creates the list.

Explained in the manual: [Keep a list for later](user.keep-a-list-for-later#here-now).

| Argument or option | What it does |
|---|---|
| `text <str>` | The owner's words, verbatim. |
| `--to <str>` | Which list: project, the project's own, or the id of a body of work that keeps one. |
| `--requirement` | The owner said it is a requirement. |
| `--about <str>` | The part of the work it concerns. |
| `--from <str>` | Add every item of a file: a CSV (one per row), a text file (one per line), or an old notes.md (one per note). |
| `--source <str>` | talk: the Director worded it, from talking with the owner. Needs --confirmed. |
| `--confirmed <str>` | The owner's yes to an item the Director worded, in their words. |
| `--detail-of <str>` | The item of the list this one says more about, such as P3. |
| `--accept-edits <str>` | The owner's yes to using their own edits of the file, in their words. |
| `--json` | Machine-readable output. |

### baton backlog check {#baton-backlog-check}

Gate helper: a job's update of its body of work's list closes, explains and adds items as its result says, and changes nothing else (exit 0 when it does).

Explained in the manual: [Keep a list for later](user.keep-a-list-for-later#here-now).

| Argument or option | What it does |
|---|---|
| `--result` | In a script gate: check the list the step being verified returned (BATON_RUN_ID, BATON_STEP_PATH). |
| `--json` | Machine-readable output. |

### baton backlog close {#baton-backlog-close}

Mark an item done or dropped.

Explained in the manual: [Keep a list for later](user.keep-a-list-for-later#here-now).

| Argument or option | What it does |
|---|---|
| `item <str>` | The item's id, such as P3. |
| `status <str>` | done \| dropped |
| `--note <str>` | The owner's reason, recorded verbatim as the item's comment. |
| `--list <str>` | Which list: project, the project's own, or the id of a body of work that keeps one. |
| `--accept-edits <str>` | The owner's yes to using their own edits of the file, in their words. |
| `--json` | Machine-readable output. |

### baton backlog decline {#baton-backlog-decline}

Record that the owner does not want the list you offered, so nobody offers it again.

Explained in the manual: [Keep a list for later](user.keep-a-list-for-later#here-now).

| Argument or option | What it does |
|---|---|
| `--note <str>` | The owner's answer, recorded verbatim. |
| `--list <str>` | Which list: project, the project's own, or the id of a body of work that keeps one. |
| `--old-notes` | The no was to bringing an old notes file into the list. |
| `--json` | Machine-readable output. |

### baton backlog mark {#baton-backlog-mark}

Mark items as requirements, or as not.

Explained in the manual: [Keep a list for later](user.keep-a-list-for-later#here-now).

| Argument or option | What it does |
|---|---|
| `items <str>` | The items' ids, such as P3 P5. |
| `--requirement <str>` | yes \| no |
| `--note <str>` | The owner's words, recorded verbatim. |
| `--list <str>` | Which list: project, the project's own, or the id of a body of work that keeps one. |
| `--accept-edits <str>` | The owner's yes to using their own edits of the file, in their words. |
| `--finished <str>` | reopen \| leave: the owner's answer when this changes an item an earlier job finished. |
| `--json` | Machine-readable output. |

### baton backlog move {#baton-backlog-move}

Move items of the project's list to a body of work's own list.

Explained in the manual: [Keep a list for later](user.keep-a-list-for-later#here-now).

| Argument or option | What it does |
|---|---|
| `items <str>` | The items' ids on the project's list, such as P3 P5. |
| `--to <str>` | The body of work whose own list they go to. |
| `--note <str>` | The owner's words, recorded verbatim. |
| `--keep-open` | A requirement that applies to more than one body of work: give it to this one and keep it open on the project's list. |
| `--accept-edits <str>` | The owner's yes to using their own edits of the file, in their words. |
| `--json` | Machine-readable output. |

### baton backlog talk {#baton-backlog-talk}

Record whether the owner wants to talk their ideas through first; a yes prints the guide to that conversation.

Explained in the manual: [Keep a list for later](user.keep-a-list-for-later#here-now).

| Argument or option | What it does |
|---|---|
| `answer <str>` | yes \| no |
| `--note <str>` | The owner's answer, recorded verbatim. |
| `--json` | Machine-readable output. |

## baton bind {#baton-bind}

Bind a role of a run's recipe to project documents, as the owner confirmed (owner-approved).

Explained in the manual: [The commands an assistant uses](admin.director-commands#here-now).

| Argument or option | What it does |
|---|---|
| `run <str>` | Run id. |
| `role <str>` | A project document role the run's recipe declares. |
| `paths <str>` | The project document(s) to bind, as `documents` lists them; several only for a role that takes several. |
| `--note <str>` | The owner's confirmation, in their words (recorded verbatim). |
| `--json` | Machine-readable output. |

## baton board {#baton-board}

Every non-terminal run: position, running and queued work, owner decisions owed, lease holder.

Explained in the manual: [Check on your work](user.check-on-your-work#here-now).

| Argument or option | What it does |
|---|---|
| `--needs-me` | Only runs waiting on an owner decision. |
| `--json` | Machine-readable output. |

## baton bundles {#baton-bundles}

The project's bundles: sets of files accepted together, who keeps each, and its accepted version.

Explained in the manual: [The commands an assistant uses](admin.director-commands#here-now).

| Argument or option | What it does |
|---|---|
| `--json` | Machine-readable output. |

## baton cancel {#baton-cancel}

Withdraw a dispatch queued for the working tree.

Explained in the manual: [The commands an assistant uses](admin.director-commands#here-now).

| Argument or option | What it does |
|---|---|
| `run <str>` | Run id. |
| `step <str>` | Step path. |
| `--json` | Machine-readable output. |

## baton check {#baton-check}

Repository consistency for pre-commit and CI: one ERROR line per problem, exit 0 when clean.

Explained in the manual: [Troubleshooting and diagnostics](admin.troubleshooting#here-now).

| Argument or option | What it does |
|---|---|
| `--strict` | Treat drift of published deliverables and an unconfirmed policy as errors. |
| `--json` | Machine-readable output. |

## baton decide {#baton-decide}

Record the owner's decision, verbatim.

Explained in the manual: [Answer questions and decide](user.answer-questions-and-decide#here-now).

| Argument or option | What it does |
|---|---|
| `run <str>` | Run id. |
| `ref <str>` | What is being decided: the step path awaiting the owner, an instance path at its iteration limit, a step with open questions, or one not yet started, or a loop instance (answer), `<step>`#`<finding>`, skip:`<seq>`, publish:`<step>`.`<artifact>`, drift:`<step>`.`<artifact>` or lock:`<step>`#`<gate>`. |
| `decision <str>` | approve \| reject (gates); retry \| abandon (escalations); fix \| accept (a serious problem a review found late); retry \| extend \| abandon (a round limit); answer (with --answers: a step's open questions, or answers to what no question asked, each with its ask); accept-risk (a finding); confirm (a runnable stale step); acknowledge (a skip notice); overwrite \| keep \| alternate (a publish conflict); leave (drift); resolve (with --answers: a check's open items). |
| `--note <str>` | The owner's words, recorded verbatim. |
| `--path <str>` | alternate: the project path to publish at instead. |
| `--answers <path>` | A JSON file [{id, answer, owner_words, confirmed?}] of the owner's confirmed answers (confirmed: their reply when you read it back) (keep it outside .baton/): to a blocked step's questions (retry), to a step's open questions or, each with `ask` (the question as the owner confirmed it), to what no question asked, for a step not yet started (answer), or to the open questions under the ref, with a retry or a reject. For resolve: {verdict, items: [{id, outcome: satisfied\|defect, evidence}]}. |
| `--partial` | With --answers to a blocked step: record a deliberately partial set (a needed question left open). Answers to open questions may always be partial. |
| `--items <str>` | select (a framing run's frame gate): the chosen part ids, comma-separated; empty for none. |
| `--requirements <str>` | select (a breakdown that read the project's list): the item ids the owner says are musts, comma-separated, when they correct the reading shown; empty for none. Left out, the reading stands. |
| `--rounds <int>` | extend (a repeated piece of work at its round limit): how many more rounds the owner allows, from 2 to its group's max_iterations. retry gives exactly one. |
| `--without-answers` | select: the owner said to choose without the answers they gave after the breakdown was worked out. The plan lists them as not used. |
| `--short` | The owner really did answer in a few words. Without it, an answer the question didn't offer is refused when the owner's words for it are three or fewer. |
| `--harder` | retry or extend, where the decision offers it: the owner asked for more thinking, so the tries this allows run one reasoning level higher. |
| `--json` | Machine-readable output. |

## baton detect {#baton-detect}

The project's situation, each active run's situation and machine readiness. One line when healthy.

Explained in the manual: [Troubleshooting and diagnostics](admin.troubleshooting#here-now).

| Argument or option | What it does |
|---|---|
| `--json` | Machine-readable output. |

## baton diag {#baton-diag}

What Baton has been working around on this machine: counts per code against the usual rate, unusual first.

Explained in the manual: [Troubleshooting and diagnostics](admin.troubleshooting#here-now).

| Argument or option | What it does |
|---|---|
| `--since <str>` | A number of usage days, or a date (YYYY-MM-DD). Default: the last 7 usage days. |
| `--code <str>` | Only codes starting with this prefix. |
| `--run <str>` | Only records of this run. |
| `--records` | Show the raw records, newest last. |
| `--limit <int>` | With --records: the newest N (0: all). |
| `--json` | Machine-readable output. |

## baton discuss {#baton-discuss}

The owner discusses a request instead of answering it: the facts behind it, and a record that it was unclear.

Explained in the manual: [Answer questions and decide](user.answer-questions-and-decide#here-now).

| Argument or option | What it does |
|---|---|
| `request <str>` | Request id (from interactions, status or board). |
| `--words <str>` | What the owner said about it, verbatim. |
| `--question <str>` | Which of the request's questions they are discussing. |
| `--json` | Machine-readable output. |

## baton dispatch {#baton-dispatch}

Build the step's packet and hand it to the worker; returns once it has started (or, with --wait, finished).

Explained in the manual: [The commands an assistant uses](admin.director-commands#here-now).

| Argument or option | What it does |
|---|---|
| `run <str>` | Run id. |
| `step <str>` | Step path. |
| `--worker <str>` | Worker profile name. |
| `--wait` | Block until the worker finishes and its result is recorded. |
| `--json` | Machine-readable output. |

## baton disposition {#baton-disposition}

Record a finding's disposition; it takes effect at the next review of that finding.

Explained in the manual: [The commands an assistant uses](admin.director-commands#here-now).

| Argument or option | What it does |
|---|---|
| `run <str>` | Run id. |
| `step <str>` | Step path whose review recorded the finding. |
| `finding <str>` | Finding id (or `<gate>`:`<id>`). |
| `value <str>` | fixed \| rejected \| accepted-risk |
| `--evidence <str>` | fixed: commit or file:line; rejected: file:line or path::test; accepted-risk: the owner's decision id. |
| `--json` | Machine-readable output. |

## baton doctor {#baton-doctor}

Machine readiness: lockfile, profiles (env, executables, a no-op run each), uncovered steps. One line when healthy.

Explained in the manual: [When something is wrong](user.when-something-is-wrong#here-now).

| Argument or option | What it does |
|---|---|
| `--profile <str>` | Check only this worker profile. |
| `--no-run` | Skip the no-op round trips (no model calls). |
| `--json` | Machine-readable output. |

## baton documents {#baton-documents}

The project's documents: deliverables accepted steps published, and files the owner attested.

Explained in the manual: [The commands an assistant uses](admin.director-commands#here-now).

| Argument or option | What it does |
|---|---|
| `--json` | Machine-readable output. |

## baton eligible {#baton-eligible}

Workers that may do a step, in preference order, with every exclusion's reasons.

Explained in the manual: [The commands an assistant uses](admin.director-commands#here-now).

| Argument or option | What it does |
|---|---|
| `run <str>` | Run id. |
| `step <str>` | Step path. |
| `--json` | Machine-readable output. |

## baton establish-baseline {#baton-establish-baseline}

Apply the reviewed baseline: the owner's one adoption decision.

Explained in the manual: [Bring in an existing project](user.bring-an-existing-project#here-now).

| Argument or option | What it does |
|---|---|
| `adoption <str>` | The adoption run id. |
| `--note <str>` | The owner's decision, in their words (recorded verbatim). |
| `--json` | Machine-readable output. |

## baton explain {#baton-explain}

Process facts only: what is done, where the run is, what remains at this level and what other levels would change.

Explained in the manual: [The commands an assistant uses](admin.director-commands#here-now).

| Argument or option | What it does |
|---|---|
| `run <str>` | Run id. |
| `--json` | Machine-readable output. |

## baton feedback {#baton-feedback}

Record process feedback, a case; a skipped blocking gate or approval is surfaced to the owner at once.

Explained in the manual: [The commands an assistant uses](admin.director-commands#here-now).

| Argument or option | What it does |
|---|---|
| `kind <str>` | friction \| skipped_step \| waste \| confusing \| baton_problem |
| `text <str>` | What happened. |
| `--run <str>` | The run it concerns. |
| `--step <str>` | The step it concerns. |
| `--gate <str>` | skipped_step: the gate skipped (index or type). |
| `--informed-owner` | skipped_step: the owner was told at the time. |
| `--fix-in <str>` | Where the fix lives: local_wording \| local_preference \| local_settings \| recipe_shape \| upstream. |
| `--evidence <str>` | An event seq or attempt path that shows it (repeatable). |
| `--owner-words <str>` | What the owner said, verbatim. |
| `--director-harness <str>` | About the Director's behaviour: the Director's harness. |
| `--director-model <str>` | About the Director's behaviour: the Director's model. |
| `--clarified-before <str>` | confusing: the wording that confused the owner. |
| `--clarified-after <str>` | confusing: the rewording that got them unstuck. |
| `--owner-reply <str>` | confusing: the owner's answer to "Is that clearer?". |
| `--report <str>` | The repro bundle written for it (baton report). |
| `--json` | Machine-readable output. |

## baton frame {#baton-frame}

Frame a goal into pieces of work the owner chooses from: start the framing run, or show the one awaiting its decision.

Explained in the manual: [Start with a goal](user.start-with-a-goal#here-now).

| Argument or option | What it does |
|---|---|
| `--note <str>` | The owner's goal, in their own words (recorded verbatim). |
| `--list-as-accepted` | Go on with the project's list as last accepted, when the owner said so: without their unconfirmed edits or items still waiting to be written. |
| `--json` | Machine-readable output. |

## baton grant {#baton-grant}

The owner's choice about the job writing a bundle (owner-approved): resume, recover its edits, or revoke.

Explained in the manual: [The commands an assistant uses](admin.director-commands#here-now).

| Argument or option | What it does |
|---|---|
| `bundle <str>` | The bundle, by id or folder (see baton bundles). |
| `action <str>` | resume (the job keeps writing), recover (keep its edits aside) or revoke. |
| `--note <str>` | The owner's words, recorded verbatim. |
| `--stopped` | The owner confirms the writer has stopped (needed to revoke when Baton cannot tell). |
| `--json` | Machine-readable output. |

## baton guides {#baton-guides}

Guidance documents a quick run follows: shipped and the project's own.

Explained in the manual: [The commands an assistant uses](admin.director-commands#here-now).

| Argument or option | What it does |
|---|---|
| `--json` | Machine-readable output. |

### baton guides check {#baton-guides-check}

Gate helper: a file, or a step's submitted artifact, is a valid guide (front matter, the four sections, no vendor names).

Explained in the manual: [The commands an assistant uses](admin.director-commands#here-now).

| Argument or option | What it does |
|---|---|
| `file <path>` | A guide file to check. |
| `--artifact <str>` | In a script gate: check this artifact of the step being verified (BATON_RUN_ID, BATON_STEP_PATH). |
| `--json` | Machine-readable output. |

### baton guides copy {#baton-guides-copy}

Copy a shipped guide into the project's guides/ and record the owner's attestation of it (owner-approved).

Explained in the manual: [The commands an assistant uses](admin.director-commands#here-now).

| Argument or option | What it does |
|---|---|
| `guide_id <str>` | A shipped guide's id, as `baton guides` lists it. |
| `--note <str>` | The owner's words, recorded verbatim. |
| `--json` | Machine-readable output. |

## baton handover {#baton-handover}

Hand a bundle to another body of work (owner-approved): only its jobs write it from now on.

Explained in the manual: [The commands an assistant uses](admin.director-commands#here-now).

| Argument or option | What it does |
|---|---|
| `bundle <str>` | The bundle, by id or folder (see baton bundles). |
| `--to <str>` | The body of work that keeps it from now on. |
| `--note <str>` | The owner's words, recorded verbatim. |
| `--json` | Machine-readable output. |

## baton help {#baton-help}

The manual: list its topics, print one, or search it. Reads the manual that ships with this version.

Explained in the manual: [Using this manual](user.using-the-manual#here-now).

| Argument or option | What it does |
|---|---|
| `topic <str>` | A topic, like user.connect-an-account, or one section of it: user.connect-an-account#key-refused. |
| `--search <str>` | Find topics that mention these words. |
| `--json` | Machine-readable output. |

## baton ingest-revision {#baton-ingest-revision}

Accept an edited published file as a human revision.

Explained in the manual: [The commands an assistant uses](admin.director-commands#here-now).

| Argument or option | What it does |
|---|---|
| `run <str>` | Run id. |
| `step <str>` | Step path whose published artifact was edited. |
| `artifact <str>` | Artifact name. |
| `--note <str>` | The owner's decision, in their own words (recorded verbatim). |
| `--feed <str>` | revision_inputs (only human_revision.* inputs) \| dependents (also not-yet-started dependents' artifact inputs). |
| `--json` | Machine-readable output. |

## baton init {#baton-init}

Create .baton/ with defaults in a project (and the starter recipes, unless --bare). Existing files are kept.

Explained in the manual: [Getting started](user.getting-started#here-now).

| Argument or option | What it does |
|---|---|
| `path <path>` | Project root (default: current directory). |
| `--bare` | Vendor no starter recipes (fit-check is vendored by default). |
| `--json` | Machine-readable output. |

## baton interaction {#baton-interaction}

Show one open request in full (format baton-interaction/1), or one of its context items.

Explained in the manual: [Answer questions and decide](user.answer-questions-and-decide#here-now).

| Argument or option | What it does |
|---|---|
| `request <str>` | Request id (from interactions, status or board). |
| `--item <str>` | One context item's material, by its id in the request. |
| `--json` | Machine-readable output. |

## baton interactions {#baton-interactions}

List the open requests for the owner (every active run's, or one run's).

Explained in the manual: [Answer questions and decide](user.answer-questions-and-decide#here-now).

| Argument or option | What it does |
|---|---|
| `--run <str>` | Only this run's requests. |
| `--json` | Machine-readable output. |

## baton lease {#baton-lease}

Claim, release or take over a run's lease. Take over only with the owner's approval.

Explained in the manual: [The commands an assistant uses](admin.director-commands#here-now).

| Argument or option | What it does |
|---|---|
| `run <str>` | Run id. |
| `action <str>` | claim \| release \| take-over |
| `--reason <str>` | Why (required for take-over). |
| `--json` | Machine-readable output. |

## baton mcp {#baton-mcp}

Serve the Director API as MCP tools: over stdio (started by the harness), or over HTTP on loopback (started by the owner).

Explained in the manual: [Setting up an AI assistant (the Director)](admin.directors#here-now).

| Argument or option | What it does |
|---|---|
| `--http` | Serve streamable HTTP instead of stdio (needs a token in ~/.baton/mcp.yaml). |
| `--host <str>` | With --http: loopback address to bind. |
| `--port <int>` | With --http: port. |

## baton migrate {#baton-migrate}

Bring stored files in formats this runtime no longer reads directly to the current formats.

Explained in the manual: [Install, versions and upgrades](admin.install-and-versions#here-now).

| Argument or option | What it does |
|---|---|
| `--dry-run` | Show what would be migrated; change nothing. |
| `--json` | Machine-readable output. |

## baton obligations {#baton-obligations}

What a recipe version changes for the records each body of work keeps, hands on and reads (read-only).

Explained in the manual: [The commands an assistant uses](admin.director-commands#here-now).

| Argument or option | What it does |
|---|---|
| `recipe <str>` | The version to compare: id@version, or an id for its newest. |
| `--workstream <str>` | Compare for this body of work, against the version it uses now. |
| `--source <str>` | A recipe package not vendored yet, to see before vendoring it. |
| `--json` | Machine-readable output. |

## baton overview {#baton-overview}

The project's shape: the goal, its pieces and where each stands, what is decided, what is only proposed, and what is open.

Explained in the manual: [Check on your work](user.check-on-your-work#here-now).

| Argument or option | What it does |
|---|---|
| `piece <str>` | One piece of work: its name, its id, `<run>`/`<part>`, or the run it started. |
| `--full` | Everything, with the reasons. |
| `--json` | Machine-readable output. |

## baton permission {#baton-permission}

Check (and record) an action the Director takes outside the runtime: allow, ask (exit 4) or deny (exit 1).

Explained in the manual: [What Baton may do to your repository](user.what-baton-may-do#here-now).

| Argument or option | What it does |
|---|---|
| `action <str>` | tag \| merge \| deploy \| force_push |
| `--detail <str>` | What exactly will be done (recorded). |
| `--approved` | The owner approved this `ask` action (with --note). |
| `--note <str>` | With --approved: the owner's words, recorded verbatim. |
| `--json` | Machine-readable output. |

## baton plan {#baton-plan}

Validate a recipe and print its step and gate table: per level, or for a recipe with axes, what each rating adds.

Explained in the manual: [Recipes, vendoring and trust](admin.recipes-and-vendoring#here-now).

| Argument or option | What it does |
|---|---|
| `recipe <str>` | Recipe directory, or a vendored recipe (id or id@version). |
| `--level <str>` | Show only this complexity level. |
| `--rating <str>` | For a recipe with axes: one axis=value per axis; prints the table for that combination. |
| `--json` | Machine-readable output. |

## baton platform-fact {#baton-platform-fact}

Record a durable platform fact (.baton/platform/facts.md).

Explained in the manual: [The commands an assistant uses](admin.director-commands#here-now).

| Argument or option | What it does |
|---|---|
| `text <str>` | The fact, e.g. 'codex is under nvm v22 on the runtime host'. |
| `--source <str>` | Where it comes from. |
| `--json` | Machine-readable output. |

## baton platform-incident {#baton-platform-incident}

Platform incidents: opened automatically for platform and unknown failures; resolving readies the step once.

Explained in the manual: [The commands an assistant uses](admin.director-commands#here-now).

| Argument or option | What it does |
|---|---|
| `action <str>` | list \| show \| resolve |
| `incident <str>` | Incident id (show, resolve). |
| `--fix <str>` | With resolve: what was fixed. |
| `--json` | Machine-readable output. |

## baton policy {#baton-policy}

The project's policy: rating floors, governing recipes, release authority (permissions).

Explained in the manual: [Project settings](admin.project-settings#here-now).

| Argument or option | What it does |
|---|---|
| `--json` | Machine-readable output. |

### baton policy confirm {#baton-policy-confirm}

Record project.yaml's policy, edited by hand or never recorded, as the owner's decision.

Explained in the manual: [Project settings](admin.project-settings#here-now).

| Argument or option | What it does |
|---|---|
| `--note <str>` | The owner's words, recorded verbatim. |
| `--json` | Machine-readable output. |

### baton policy set {#baton-policy-set}

Change the policy with the owner's words; recorded, written to project.yaml and committed.

Explained in the manual: [Project settings](admin.project-settings#here-now).

| Argument or option | What it does |
|---|---|
| `--note <str>` | The owner's words, recorded verbatim. |
| `--floor <str>` | RECIPE.AXIS=VALUE (RECIPE may be *; a one-axis recipe's axis is level). |
| `--remove-floor <str>` | RECIPE.AXIS |
| `--governing <str>` | "KIND OF WORK=RECIPE" |
| `--remove-governing <str>` | KIND OF WORK |
| `--permission <str>` | ACTION=allow\|ask\|deny (push.docs-only, push.after-verified, push.other, tag, force-push, merge, deploy). |
| `--person-steps <str>` | Who does the steps for a person: owner, or the name of the person who will. |
| `--json` | Machine-readable output. |

## baton programs {#baton-programs}

Programs the vendored recipes ship: scripts run with no model.

Explained in the manual: [Recipes, vendoring and trust](admin.recipes-and-vendoring#here-now).

### baton programs check-answers {#baton-programs-check-answers}

Gate helper: every guided example's expected result cites the owner's answers, and only answers they confirmed (exit 0 when all do).

Explained in the manual: [Recipes, vendoring and trust](admin.recipes-and-vendoring#here-now).

| Argument or option | What it does |
|---|---|
| `--result` | In a script gate: check the result of the step being verified (BATON_RUN_ID, BATON_STEP_PATH). |
| `--json` | Machine-readable output. |

### baton programs examples {#baton-programs-examples}

Check each engineered program's examples: enough of them, one awkward, and the owner's files copied exactly (exit 0 when all pass).

Explained in the manual: [Recipes, vendoring and trust](admin.recipes-and-vendoring#here-now).

| Argument or option | What it does |
|---|---|
| `package <path>` | A recipe package folder (its recipe.yaml and programs/). |
| `--run <str>` | The run whose binding of 'examples' the owner's files are checked against (default: $BATON_RUN_ID). |
| `--program <str>` | Check only this program. |
| `--json` | Machine-readable output. |

### baton programs setup {#baton-programs-setup}

Build each vendored recipe's programs' environments now, instead of at their first use.

Explained in the manual: [Recipes, vendoring and trust](admin.recipes-and-vendoring#here-now).

| Argument or option | What it does |
|---|---|
| `--json` | Machine-readable output. |

### baton programs test {#baton-programs-test}

Run each of a recipe's programs on its worked examples and report any difference (exit 0 when all pass).

Explained in the manual: [Recipes, vendoring and trust](admin.recipes-and-vendoring#here-now).

| Argument or option | What it does |
|---|---|
| `package <path>` | A recipe package folder (its recipe.yaml and programs/). |
| `--require-examples` | A program with no examples fails. |
| `--program <str>` | Test only this program. |
| `--repeat <int range>` | Run each example this many times; the runs must give the same result. |
| `--allow-unbuilt` | An engineered program not built yet is listed and skipped, not failed. |
| `--json` | Machine-readable output. |

## baton promote-sme {#baton-promote-sme}

Bring an expert's answer into the work, with the owner's agreement.

Explained in the manual: [The commands an assistant uses](admin.director-commands#here-now).

| Argument or option | What it does |
|---|---|
| `consultation <str>` | Consultation id. |
| `target <str>` | decision \| fact \| lesson \| proposal \| revision |
| `--note <str>` | The owner's agreement, in their own words (recorded verbatim). |
| `--text <str>` | What to promote, if not the answer as given. |
| `--turn <int>` | Which turn's answer (default: the latest answered). |
| `--artifact <str>` | revision: the published artifact to revise, `<step_path>`.`<name>`. |
| `--from <str>` | revision: the expert's artifact to use as the content. |
| `--feed <str>` | revision: revision_inputs \| dependents. |
| `--json` | Machine-readable output. |

## baton push {#baton-push}

Push the current branch, if project.yaml permissions allow this kind of change (docs only, verified, other).

Explained in the manual: [What Baton may do to your repository](user.what-baton-may-do#here-now).

| Argument or option | What it does |
|---|---|
| `--approved` | The owner approved this `ask` action (with --note). |
| `--note <str>` | With --approved: the owner's words, recorded verbatim. |
| `--json` | Machine-readable output. |

## baton recipe {#baton-recipe}

Checks for a recipe being built.

Explained in the manual: [Recipes, vendoring and trust](admin.recipes-and-vendoring#here-now).

### baton recipe baselines {#baton-recipe-baselines}

Write the recipe's baselines.json: each step's medians over the completed runs of this recipe.

Explained in the manual: [Recipes, vendoring and trust](admin.recipes-and-vendoring#here-now).

| Argument or option | What it does |
|---|---|
| `package <path>` | The recipe folder to write baselines.json into. |
| `--project <Path>` | A project whose completed runs of this recipe to use (repeatable; default: this project). |
| `--json` | Machine-readable output. |

### baton recipe check {#baton-recipe-check}

Gate helper: no open ledger entry, every confirmed entry has the owner's words, no instance fact in the recipe, discovery recorded and handed on, and the handoff built as designed.

Explained in the manual: [Recipes, vendoring and trust](admin.recipes-and-vendoring#here-now).

| Argument or option | What it does |
|---|---|
| `package <path>` | The recipe folder to check. |
| `--ledger <path>` | The requirements ledger (JSON). |
| `--require-discovery` | The ledger file must carry `discovery` records. |
| `--require-handoff` | The ledger file must carry the design's `continuity` and `handoff`. |
| `--json` | Machine-readable output. |

### baton recipe check-guesses {#baton-recipe-check-guesses}

Gate helper: no choice that is the owner's is still a guess (no `decision` entry is `inferred`).

Explained in the manual: [Recipes, vendoring and trust](admin.recipes-and-vendoring#here-now).

| Argument or option | What it does |
|---|---|
| `ledger <path>` | A requirements ledger (JSON) to check. |
| `--result` | In a script gate: check the ledger in the result of the step being verified (BATON_RUN_ID, BATON_STEP_PATH). |
| `--json` | Machine-readable output. |

### baton recipe check-handoff {#baton-recipe-check-handoff}

Gate helper: a design's records name real stages and ledger entries, its optional records hang together, and its checks keep to the software limit.

Explained in the manual: [Recipes, vendoring and trust](admin.recipes-and-vendoring#here-now).

| Argument or option | What it does |
|---|---|
| `--result` | In a script gate: check the handoff in the result of the step being verified (BATON_RUN_ID, BATON_STEP_PATH). |
| `--json` | Machine-readable output. |

## baton recipes {#baton-recipes}

List vendored recipes.

Explained in the manual: [Recipes, vendoring and trust](admin.recipes-and-vendoring#here-now).

| Argument or option | What it does |
|---|---|
| `--json` | Machine-readable output. |

## baton record {#baton-record}

Print a step's record.

Explained in the manual: [The commands an assistant uses](admin.director-commands#here-now).

| Argument or option | What it does |
|---|---|
| `run <str>` | Run id. |
| `step <str>` | Step path. |
| `--json` | Machine-readable output. |

## baton recovery {#baton-recovery}

Dispose of recovered edits to a bundle (owner-approved): discard them, or restore them for the next job.

Explained in the manual: [The commands an assistant uses](admin.director-commands#here-now).

| Argument or option | What it does |
|---|---|
| `ref <str>` | Recovered edits, as `baton bundles` lists them (refs/baton/recovery/...). |
| `action <str>` | discard, or restore (put them back for the next job that writes the bundle). |
| `--note <str>` | The owner's words, recorded verbatim. |
| `--json` | Machine-readable output. |

## baton release-lease {#baton-release-lease}

Release a run's lease on a standing record, so another run can update it; the holder merges before it publishes.

Explained in the manual: [The commands an assistant uses](admin.director-commands#here-now).

| Argument or option | What it does |
|---|---|
| `run <str>` | The run that holds the lease. |
| `role <str>` | The standing record's role. |
| `--note <str>` | The owner's words: why the lease is released. |
| `--json` | Machine-readable output. |

## baton report {#baton-report}

Write a repro bundle for a Baton problem under .baton/reports/: a report to complete and the redacted evidence.

Explained in the manual: [The commands an assistant uses](admin.director-commands#here-now).

| Argument or option | What it does |
|---|---|
| `run <str>` | The run that hit the problem. |
| `step <str>` | The step it concerns. |
| `--case <int>` | The case (process feedback seq) it reports. |
| `--title <str>` | A short title for the report. |
| `--json` | Machine-readable output. |

## baton restart-review {#baton-restart-review}

Start a step's review over, when the owner asks: its next round is a full first review. Adds no round to a limit.

Explained in the manual: [The commands an assistant uses](admin.director-commands#here-now).

| Argument or option | What it does |
|---|---|
| `run <str>` | Run id. |
| `step <str>` | Step path of the reviewed step, or of the step that does the review. |
| `--cause <str>` | work_changed (the owner wants the work itself changed) \| process_fault (Baton or the recipe caused the trouble: what the review missed so far is not counted). |
| `--note <str>` | The owner's words, recorded verbatim. |
| `--json` | Machine-readable output. |

## baton resume {#baton-resume}

Verify a run, rebuild its cache, reconcile in-flight work and claim its lease.

Explained in the manual: [Long-running work and coming back](user.long-running-work#here-now).

| Argument or option | What it does |
|---|---|
| `run <str>` | Run id. |
| `--json` | Machine-readable output. |

## baton retriage {#baton-retriage}

Rerun triage; the new level or ratings apply, once the owner approves them, only to work not yet started.

Explained in the manual: [The commands an assistant uses](admin.director-commands#here-now).

| Argument or option | What it does |
|---|---|
| `run <str>` | Run id. |
| `--reason <str>` | Why the work's complexity should be assessed again (recorded, given to the worker). |
| `--axis <str>` | For a recipe with axes: an axis to reassess (repeatable); triage still rates every axis. |
| `--json` | Machine-readable output. |

## baton retry {#baton-retry}

Start a new attempt of a step whose previous attempt was not accepted.

Explained in the manual: [The commands an assistant uses](admin.director-commands#here-now).

| Argument or option | What it does |
|---|---|
| `run <str>` | Run id. |
| `step <str>` | Step path. |
| `--worker <str>` | Worker profile (default: the previous attempt's). |
| `--guidance <str>` | Additive guidance for the new attempt. |
| `--wait` | Block until the worker finishes and its result is recorded. |
| `--json` | Machine-readable output. |

## baton revise {#baton-revise}

Correct an earlier step of this run (owner-approved): new attempt, dependents become stale.

Explained in the manual: [The commands an assistant uses](admin.director-commands#here-now).

| Argument or option | What it does |
|---|---|
| `run <str>` | Run id. |
| `step <str>` | Step path of an accepted step to correct. |
| `--reason <str>` | Why the step is being revised (recorded, given to the worker). |
| `--json` | Machine-readable output. |

## baton sme {#baton-sme}

A consultation: its turns, the expert's answers and artifacts, and what it waits for.

Explained in the manual: [The commands an assistant uses](admin.director-commands#here-now).

| Argument or option | What it does |
|---|---|
| `consultation <str>` | Consultation id. |
| `--wait` | Block until the worker finishes and its result is recorded. |
| `--timeout <float>` | With --wait: seconds to wait at most. |
| `--json` | Machine-readable output. |

## baton sme-eligible {#baton-sme-eligible}

Profiles that may answer as this subject's expert, in order.

Explained in the manual: [The commands an assistant uses](admin.director-commands#here-now).

| Argument or option | What it does |
|---|---|
| `subject <str>` | project \| platform \| process \| spec |
| `--run <str>` | The run (its recipe may set the expert's requirements). |
| `--json` | Machine-readable output. |

## baton sme-followup {#baton-sme-followup}

The next turn of a consultation: earlier turns plus new refs, a question or attachments.

Explained in the manual: [The commands an assistant uses](admin.director-commands#here-now).

| Argument or option | What it does |
|---|---|
| `consultation <str>` | Consultation id. |
| `--question <str>` | A follow-up question. |
| `--ref <str>` | A reference the expert gets, by name (repeatable); see `baton sme-eligible`. |
| `--attach <str>` | A file the owner supplies, e.g. a person's reply (repeatable). |
| `--worker <str>` | Expert profile (default: the previous turn's). |
| `--wait` | Block until the worker finishes and its result is recorded. |
| `--timeout <float>` | With --wait: seconds to wait at most. |
| `--json` | Machine-readable output. |

## baton sme-handoff {#baton-sme-handoff}

Print a copy-and-paste prompt to continue the consultation with the expert directly (refused when that cannot work).

Explained in the manual: [The commands an assistant uses](admin.director-commands#here-now).

| Argument or option | What it does |
|---|---|
| `consultation <str>` | Consultation id. |
| `--json` | Machine-readable output. |

## baton start {#baton-start}

Start a run (a work item) and claim its lease.

Explained in the manual: [The commands an assistant uses](admin.director-commands#here-now).

| Argument or option | What it does |
|---|---|
| `recipe <str>` | Vendored recipe (id or id@version). |
| `--inputs <str>` | Run inputs: a JSON object, or @file.json. |
| `--title <str>` | Work item title (default: inputs.title). |
| `--from-plan <str>` | A part of a process plan (`<part>` or `<framing run>`/`<part>`), started as proposed. |
| `--bind <str>` | `<role>`=`<path>`: bind a project document to a role the recipe declares (repeat for each role, and for each document of a role that takes several). Needs --note. |
| `--note <str>` | With --bind, or --from-plan for a part that builds on project documents: the owner's confirmation, in their words (recorded verbatim). |
| `--workstream <str>` | The body of work it belongs to (see `workstreams`): its recipe, records, paths and bindings apply. Without one, the job gets one of its own. |
| `--list-as-accepted` | Start on the body of work's list as last accepted, when the owner said so: without their unconfirmed edit of an item this job takes on. |
| `--json` | Machine-readable output. |

## baton status {#baton-status}

Where a run is: ready and running steps, owner decisions owed, lease.

Explained in the manual: [Check on your work](user.check-on-your-work#here-now).

| Argument or option | What it does |
|---|---|
| `run <str>` | Run id. |
| `--json` | Machine-readable output. |

## baton submit {#baton-submit}

Hand in a manual or external worker's result: intake and gates run now.

Explained in the manual: [The commands an assistant uses](admin.director-commands#here-now).

| Argument or option | What it does |
|---|---|
| `run <str>` | Run id. |
| `step <str>` | Step path. |
| `--result <path>` | Result directory to copy in (default: the attempt's result/). |
| `--json` | Machine-readable output. |

## baton summary {#baton-summary}

Print the run summary.

Explained in the manual: [Check on your work](user.check-on-your-work#here-now).

| Argument or option | What it does |
|---|---|
| `run <str>` | Run id. |
| `--json` | Machine-readable output. |

## baton trace {#baton-trace}

Print the run's recent events, one line each.

Explained in the manual: [The commands an assistant uses](admin.director-commands#here-now).

| Argument or option | What it does |
|---|---|
| `run <str>` | Run id. |
| `--limit <int>` | Show the last N events (0: all). |
| `--json` | Machine-readable output. |

## baton ui {#baton-ui}

Open the local page: connect accounts and choose the models Baton may use, and, run in a project, answer its open requests. Stays on one address you can bookmark; running it again restarts it.

Explained in the manual: [Connect an API account](user.connect-an-account#here-now).

| Argument or option | What it does |
|---|---|
| `--no-open` | Do not open the browser; print the link. |
| `--port <int>` | A port on 127.0.0.1 (default: 47474, so the page can be bookmarked; 0 picks a free one). |
| `--idle-timeout <float>` | Seconds without a request before the page closes itself (default: none; a running page is only ever extended). |
| `--detach` | Start it in the background and print the link (what a Director does). |
| `--stop` | Close the setup page that is running (for one started with --detach). |
| `--request <str>` | Open this project's page for one open request (an id from interactions), to answer it there. |
| `--json` | Machine-readable output. |

## baton upgrade {#baton-upgrade}

Pin a runtime version in baton.lock and re-vendor the skills; nothing else changes.

Explained in the manual: [Install, versions and upgrades](admin.install-and-versions#here-now).

| Argument or option | What it does |
|---|---|
| `--to <str>` | Runtime version (default: the launcher's own). |
| `--json` | Machine-readable output. |

## baton vendor {#baton-vendor}

Vendor a recipe into .baton/recipes/ and pin it in baton.lock (changed or reused step ids, and new programs, need the owner: exit 4).

Explained in the manual: [Recipes, vendoring and trust](admin.recipes-and-vendoring#here-now).

| Argument or option | What it does |
|---|---|
| `recipe_dir <path>` | Recipe package directory, or the id of a recipe shipped with Baton (needs --note). |
| `--approved` | The owner approved the flagged step-id changes, programs and changes to records bodies of work rely on. |
| `--note <str>` | With --approved, or a shipped recipe's id: the owner's words, recorded verbatim. |
| `--json` | Machine-readable output. |

## baton wait {#baton-wait}

Block until dispatched work finishes and is recorded (for attached Directors).

Explained in the manual: [The commands an assistant uses](admin.director-commands#here-now).

| Argument or option | What it does |
|---|---|
| `run <str>` | Run id. |
| `--dispatch <str>` | Dispatch id (default: all running work of the run). |
| `--timeout <float>` | Give up after this many seconds (exit 1). |
| `--json` | Machine-readable output. |

## baton waits {#baton-waits}

Steps that wait for a condition, held with no process running.

Explained in the manual: [Waiting steps and scheduling their check](admin.scheduling-checks#here-now).

### baton waits check {#baton-waits-check}

Check each waiting step once and exit: a met condition is taken in now, an expired wait goes to the owner.

Explained in the manual: [Waiting steps and scheduling their check](admin.scheduling-checks#here-now).

| Argument or option | What it does |
|---|---|
| `--run <str>` | Check only this run's waiting steps (default: every run). |
| `--json` | Machine-readable output. |

### baton waits schedule {#baton-waits-schedule}

Show the scheduler entry that would run `waits check` regularly on this machine; install or remove it when asked.

Explained in the manual: [Waiting steps and scheduling their check](admin.scheduling-checks#here-now).

| Argument or option | What it does |
|---|---|
| `--install` | Install the entry shown (only when the owner asked for it). |
| `--remove` | Remove this project's entry. |
| `--json` | Machine-readable output. |

## baton waive {#baton-waive}

Waive one gate occurrence (owner decision): the failed one the step holds, else the next.

Explained in the manual: [The commands an assistant uses](admin.director-commands#here-now).

| Argument or option | What it does |
|---|---|
| `run <str>` | Run id. |
| `step <str>` | Step path. |
| `gate <str>` | Gate index, gate type (when the step has one), independence or protected. |
| `--reason <str>` | The owner's decision, recorded verbatim. |
| `--occurrence <int>` | A program verdict: the sequence of the held verdict the owner is making an exception to. |
| `--json` | Machine-readable output. |

## baton wake {#baton-wake}

Webhooks that wake a Director when work finishes.

Explained in the manual: [Setting up an AI assistant (the Director)](admin.directors#here-now).

### baton wake confirm {#baton-wake-confirm}

Prove the endpoint: the code of its latest test event, which reached you only through the wake.

Explained in the manual: [Setting up an AI assistant (the Director)](admin.directors#here-now).

| Argument or option | What it does |
|---|---|
| `name <str>` | The wake endpoint's name. |
| `code <str>` | The code the test event that woke you carried. |
| `--json` | Machine-readable output. |

### baton wake key {#baton-wake-key}

The owner gives a wake endpoint's key: kept on this computer, never shown, never an argument. Giving it approves the endpoint.

Explained in the manual: [Setting up an AI assistant (the Director)](admin.directors#here-now).

| Argument or option | What it does |
|---|---|
| `name <str>` | The wake endpoint's name, as `baton wake list` shows it. |
| `--key-stdin` | Read the key from standard input (otherwise it is asked for, hidden). |
| `--gui` | Ask in a system dialog box on this computer's screen instead; only the outcome is printed. |
| `--from <str>` | With --gui: where the owner copies the key from, in a few words, shown in the box. |
| `--json` | Machine-readable output. |

### baton wake list {#baton-wake-list}

Each wake endpoint on this machine: name, Director, host (never the full address), state and last call.

Explained in the manual: [Setting up an AI assistant (the Director)](admin.directors#here-now).

| Argument or option | What it does |
|---|---|
| `--json` | Machine-readable output. |

### baton wake register {#baton-wake-register}

Register the calling Director's wake endpoint (one per Director). Until the owner gives its key, the answer is needs_owner.

Explained in the manual: [Setting up an AI assistant (the Director)](admin.directors#here-now).

| Argument or option | What it does |
|---|---|
| `--url <str>` | The endpoint Baton POSTs to: https, or http to this computer's loopback address. |
| `--auth <str>` | bearer, or standard-webhooks (signed). |
| `--name <str>` | The endpoint's name (default: from your Director identity). |
| `--json` | Machine-readable output. |

### baton wake remove {#baton-wake-remove}

Delete a wake endpoint and its stored key.

Explained in the manual: [Setting up an AI assistant (the Director)](admin.directors#here-now).

| Argument or option | What it does |
|---|---|
| `name <str>` | The wake endpoint's name. |
| `--json` | Machine-readable output. |

### baton wake test {#baton-wake-test}

Send a test event carrying a one-time code. The endpoint counts only once the Director it woke confirms that code.

Explained in the manual: [Setting up an AI assistant (the Director)](admin.directors#here-now).

| Argument or option | What it does |
|---|---|
| `name <str>` | The wake endpoint's name. |
| `--json` | Machine-readable output. |

## baton workers {#baton-workers}

This machine's workers: what is found, declared and generated.

Explained in the manual: [Connect an API account](user.connect-an-account#here-now).

### baton workers assess {#baton-workers-assess}

Judge chosen models into your overlay (fetches the recipe for this version; ).

Explained in the manual: [Connect an API account](user.connect-an-account#here-now).

| Argument or option | What it does |
|---|---|
| `models <str>` | model_ids to judge (as `baton workers status` lists them). |
| `--profile <str>` | Your worker profile that does the research (web_access, file_write, structured_output, technical_reasoning). |
| `--timeout <float>` | Seconds to wait for the worker. |
| `--json` | Machine-readable output. |

### baton workers assessment {#baton-workers-assessment}

Show or change trial routing and shadow attempts on this machine (both off until you turn them on; ).

Explained in the manual: [Connect an API account](user.connect-an-account#here-now).

| Argument or option | What it does |
|---|---|
| `--trials` | Try steps below strong on a cheaper model first. |
| `--shadows` | Shadow strong steps with one candidate model. |
| `--daily-limit <float>` | US dollars a day trials and shadows may reserve; 0: free models only. |
| `--json` | Machine-readable output. |

### baton workers check {#baton-workers-check}

Check what models can do, once: short tasks graded by code, after an estimate of their cost.

Explained in the manual: [Connect an API account](user.connect-an-account#here-now).

| Argument or option | What it does |
|---|---|
| `profiles <str>` | Workers to check, as `baton workers status` lists them. |
| `--free` | Every free model. |
| `--provider <str>` | Every model of one provider or account. |
| `--all` | Every model Baton set up on this machine. |
| `--again` | Check models already checked under this check set. |
| `--yes` | Run without asking (the estimate is still shown). |
| `--json` | Machine-readable output. |

### baton workers check-overlay {#baton-workers-check-overlay}

Say why Baton would refuse an overlay file (the validator `workers assess` gives its worker; ).

Explained in the manual: [Connect an API account](user.connect-an-account#here-now).

| Argument or option | What it does |
|---|---|
| `file <path>` | An overlay file to validate. |
| `--json` | Machine-readable output. |

### baton workers connect {#baton-workers-connect}

Connect an API account: check the key, keep it in the keyring or an owner-only file, declare it and set up its models.
The key is never an argument; a bad replacement key leaves the working one in place.

Explained in the manual: [Connect an API account](user.connect-an-account#here-now).

| Argument or option | What it does |
|---|---|
| `provider <str>` | The provider, e.g. openrouter, openai, anthropic. |
| `--name <str>` | The account's name (default `<provider>`-main). An existing name replaces its key. |
| `--base-url <str>` | For an endpoint that speaks the OpenAI API. |
| `--key-stdin` | Read the key from standard input (otherwise it is asked for, hidden). |
| `--no-key` | A local endpoint that needs no key. |
| `--json` | Machine-readable output. |

### baton workers declare {#baton-workers-declare}

Add, change or remove a resource discovery cannot find, or say there is nothing more.
With --profile: reset a capability to likely, or declare it absent.
With --search: the web search service Baton's runner gives API models.

Explained in the manual: [Connect an API account](user.connect-an-account#here-now).

| Argument or option | What it does |
|---|---|
| `name <str>` | The resource's name, e.g. openrouter-main. |
| `--provider <str>` | Its provider, e.g. openrouter; `openai_compatible` for any endpoint that speaks the OpenAI API (needs --base-url). |
| `--credential <str>` | secret:`<name>` (never the key itself, ). |
| `--base-url <str>` | The endpoint of an `openai_compatible` resource (ends in /v1). |
| `--model <str>` | Limit to this model_id (repeatable). |
| `--capability <str>` | A machine-dependent capability it has here (repeatable). |
| `--note <str>` | A note kept with the resource. |
| `--remove` | Remove this resource. |
| `--nothing-more` | Record that there is nothing more to add (or undo that). |
| `--profile <str>` | Set capability states on this profile instead (with --likely / --absent). |
| `--likely <str>` | Reset this capability to likely, so it is tried again (repeatable). |
| `--absent <str>` | Declare this capability absent on the profile (repeatable). |
| `--search <str>` | Declare the machine's web search service for API models: a LiteLLM search provider, e.g. tavily, brave, exa_ai or searxng (with --credential, or --base-url for SearXNG; --remove to drop it). |
| `--json` | Machine-readable output. |

### baton workers disable {#baton-workers-disable}

Stop routing to a declared account's workers. Nothing is deleted; `enable` restores them (0113).

Explained in the manual: [Connect an API account](user.connect-an-account#here-now).

| Argument or option | What it does |
|---|---|
| `name <str>` | A declared resource, e.g. openrouter. |
| `--json` | Machine-readable output. |

### baton workers disconnect {#baton-workers-disconnect}

Remove an account. Its workers stay recorded, flagged as no longer offered, and routing stops using them.

Explained in the manual: [Connect an API account](user.connect-an-account#here-now).

| Argument or option | What it does |
|---|---|
| `name <str>` | The account's name, as `baton workers status` lists it. |
| `--forget-key` | Also delete the stored key (otherwise it is kept). |
| `--json` | Machine-readable output. |

### baton workers enable {#baton-workers-enable}

Route to a declared account's workers again.

Explained in the manual: [Connect an API account](user.connect-an-account#here-now).

| Argument or option | What it does |
|---|---|
| `name <str>` | A declared resource, e.g. openrouter. |
| `--json` | Machine-readable output. |

### baton workers prefs {#baton-workers-prefs}

Show or change this machine's routing preferences (~/.baton/preferences.yaml; a project's own file overrides it; ).

Explained in the manual: [Connect an API account](user.connect-an-account#here-now).

| Argument or option | What it does |
|---|---|
| `--exclude <str>` | Turn this worker off for routing on this machine (repeatable). |
| `--include <str>` | Turn it back on (repeatable). |
| `--cheapest-first` | Which to rank first among eligible workers. |
| `--prefer <str>` | CAPABILITY=worker1,worker2: preferred in that order; CAPABILITY= clears it (repeatable). |
| `--json` | Machine-readable output. |

### baton workers refresh {#baton-workers-refresh}

Fetch the model lists of the declared providers; `baton workers setup` then turns new models into workers.

Explained in the manual: [Connect an API account](user.connect-an-account#here-now).

| Argument or option | What it does |
|---|---|
| `--json` | Machine-readable output. |

### baton workers setup {#baton-workers-setup}

Generate profiles for what this machine has and the owner declared; new models appear only here.

Explained in the manual: [Connect an API account](user.connect-an-account#here-now).

| Argument or option | What it does |
|---|---|
| `--verify <str>` | Live-check this profile (repeatable; costs one small model call each). |
| `--verify-all` | Live-check every generated profile. |
| `--json` | Machine-readable output. |

### baton workers standing {#baton-workers-standing}

Promote or put back a model at a tier by hand. To turn one off, use `workers prefs --exclude`.

Explained in the manual: [Connect an API account](user.connect-an-account#here-now).

| Argument or option | What it does |
|---|---|
| `profile <str>` | The worker profile. |
| `--tier <str>` | The tier: basic, standard or strong. |
| `--promote` | Treat it as proven at this tier (clears a put back). |
| `--put-back` | Treat it as below this tier until promoted. |
| `--clear` | Let the evidence decide again. |
| `--json` | Machine-readable output. |

### baton workers status {#baton-workers-status}

What is discovered, declared and generated, and whether setup is complete. Changes nothing.

A coding assistant that is installed but that Baton cannot run yet is listed as not yet usable (`found_not_runnable` in the JSON).

Explained in the manual: [Connect an API account](user.connect-an-account#here-now).

| Argument or option | What it does |
|---|---|
| `--json` | Machine-readable output. |

## baton workstream {#baton-workstream}

Change a body of work the project names (a workstream), with the owner's words.

Explained in the manual: [Project settings](admin.project-settings#here-now).

### baton workstream confirm {#baton-workstream-confirm}

Record project.yaml's workstreams, edited by hand, as the owner's decision.

Explained in the manual: [Project settings](admin.project-settings#here-now).

| Argument or option | What it does |
|---|---|
| `--note <str>` | The owner's words, recorded verbatim. |
| `--approved` | The owner saw what a new recipe version changes for its records and accepts it. |
| `--json` | Machine-readable output. |

### baton workstream set {#baton-workstream-set}

Create or change a workstream with the owner's words; recorded, written to project.yaml and committed.

Explained in the manual: [Project settings](admin.project-settings#here-now).

| Argument or option | What it does |
|---|---|
| `workstream <str>` | The workstream's id, e.g. firmware. |
| `--note <str>` | The owner's words, recorded verbatim. |
| `--name <str>` | The owner's own name for this body of work. |
| `--recipe <str>` | RECIPE or RECIPE@VERSION (a vendored version). |
| `--record <str>` | An optional record to keep, from its next job. |
| `--no-record <str>` | An optional record to stop keeping. |
| `--bind <str>` | ROLE=PATH[,PATH...]: documents bound at each job's start. |
| `--bind-from <str>` | ROLE=WORKSTREAM.ROLE: another body of work's record. |
| `--unbind <str>` | ROLE: remove a standing binding. |
| `--path <str>` | KEY=VALUE: overlays paths.KEY for its jobs. |
| `--remove-path <str>` | KEY |
| `--remove` | Remove the workstream from the configuration. |
| `--from-run <str>` | RUN: name the work that run belongs to; its earlier jobs join the new workstream. |
| `--approved` | The owner saw what a new recipe version changes for its records and accepts it. |
| `--json` | Machine-readable output. |

## baton workstreams {#baton-workstreams}

List the project's bodies of work (workstreams), each with the owner's decision that last changed it.

Explained in the manual: [Project settings](admin.project-settings#here-now).

| Argument or option | What it does |
|---|---|
| `--json` | Machine-readable output. |
