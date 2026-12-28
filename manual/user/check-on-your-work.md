---
id: user.check-on-your-work
title: Check on your work
audience: owner
order: 60
summary: See where each piece of work stands and what is waiting for you.
related: [user.long-running-work, user.answer-questions-and-decide]
---

## Here, now {#here-now}

Ask your assistant "where are we?" Its answer comes from Baton's record of the work, not from memory, so it is accurate. If the record does not say, the assistant says so.

## The project at a glance {#overview}

Your assistant can tell you the shape of the project at the depth you want: a summary of at most 150 words, one piece of work, or everything with the reasons. Ask "what's the plan?", "tell me about the listing piece" or "give me all of it". It works from the first breakdown on, before you have chosen anything, and always says what you have decided and what is only proposed.

To look yourself, in the project's folder:

```baton
baton overview
baton overview "Listing"
baton overview --full
```

The summary gives the goal, its pieces and where each stands, what waits for you, what is decided, what is only proposed, and what is still open. A piece can be proposed, under way, waiting for you, finished, set aside, kept for later, or chosen but unable to start. "First look" means the work so far is a fit check, not the piece itself. When there is too much for the summary, it says how much it left out ("and 4 more").

When something new is worked out, or something you were told changes, your assistant tells you first thing in its next message.

## Everything in progress {#in-progress}

```baton
baton board
```

It lists every piece of work that is not finished: where it stands, what is running, what is waiting for you, and who is working on it now. `No active runs.` means nothing is in progress.

## What should we do next? {#whats-next}

Ask your assistant. It answers from the record, and when you would like a recommendation it offers a [project review](recipes.project-review#here-now): a short look at the whole project that suggests which pieces of work to start next, with reasons. You choose what starts, if anything.

## One piece of work {#one-piece}

```baton
baton status <run>
baton summary <run>
```

`status` shows where one piece of work is, what is ready, what is running and what is waiting for you. `summary` shows the finished work in order, and how the work was sized: its size, or each of its ratings with the reason for it. For work that goes round in a loop, both show the rounds used against the rounds allowed, counting every round since the work began, and how many more you allowed: "round 4 of 4 (3 allowed, 1 more granted)". The summary also keeps each time you [allowed more rounds](user.answer-questions-and-decide#another-round), with your words, and each time a check sent work back for correction, with its count ("sent `write_package` back for correction (blocking; package_review: 2 of 3)"). When a check is holding the work at its limit, `status` lists it as waiting for you, with each limit's use and what is left: for example "Owner decision owed on review_package: write_package would go back to write_package, but write_package: 3 review rounds used of 3 allowed". The request itself shows the same counts as a table. Both need the piece of work named (your assistant knows it; `baton board` lists them).

## What a check found {#check-results}

Some processes include a program that checks work, for example a package against its approved design, or files that must stay exactly as they were. For each check, `status` and your assistant show three separate answers:

- **Did it run?** If it crashed or ran out of time, nothing is known about the work yet.
- **Is its report usable?** A missing or self-contradicting report says nothing about the work either.
- **What did it find?** Passed, a problem in the work, or items it couldn't decide.

Then whether the work is cleared to go on: completely, still waiting on items for someone to decide, or held. For example: "The check ran and found: Expected 3 rounds, found 6. The work needs correction." Each answer belongs to one version of the work. When the work changes, its checks run again, and a pass on the old version doesn't count. If two checks look at the same work, each must pass on its own.

An exception you made shows beside the result. The result itself stays a failure, so it's always clear the work went ahead by your decision, not because the check passed. What to do when a check holds the work is in [a check stopped the work](user.when-something-is-wrong#check-stopped-work).

## What "waiting on you" means {#waiting-on-you}

A piece of work waits on you when it reached a point that is yours to decide or answer. Nothing else moves it forward. When you're asked to approve something, a serious problem that a review found late is listed with it, so you know before you decide ([a problem found late](user.when-something-is-wrong#found-late)). See [answering questions and deciding](user.answer-questions-and-decide#here-now).

## The record of what happened {#the-record}

For each piece of work, Baton keeps a readable record in the project: what each part did, what was checked and by what, and who decided what. Ask your assistant to explain how something came about; it reads the record to answer.

## Documents the work uses {#documents}

When a piece of work builds on a document your project already has, such as a business plan an earlier piece produced or a policy you vouched for, its record says which document and which version it used. To see every such document in your project, with when it was approved and whether it was changed since:

```baton
baton documents
```

A process that runs again and again on the same work keeps standing records, such as notes on how your product is built. Each run either updates each record or says it needs no change and why; a run doesn't finish until it has done one or the other. The run's summary lists them under *Handed on*. When a step says a record is unchanged, its check shows you that too, under "Records left unchanged", so you can disagree before you approve. Baton checks only that each record was handed on; whether its content is right is up to the process's own checks, and to you.

When two pieces of work run at once and both update the same standing record, neither update is lost. If another run updated the record after this one started, this run's step is not accepted yet: it is asked to merge its changes into the newer version, and checked again. You see this in its record as a merge, not as a question for you, and the extra try doesn't count against the step's limit. Some processes keep a record as a log that only grows; there, a step that rewrites what was already there is sent back. Others update a record one run at a time: a second run waits before the step that would update it, and `baton status` shows what it waits for and since when (`waiting_on_lease`). If the run holding the record is stuck, you can let the waiting one go first (`baton release-lease <run> <role> --note "<why>"`); the held run then merges before it updates the record.

For each record that a process keeps up to date, `baton documents` also shows which piece of work last updated it, how many since then left it unchanged, any update waiting to be merged, and which piece of work is updating it now with how long others have waited. Many runs in a row that leave a record unchanged can be a sign it is no longer being kept up; ask your assistant about it. `baton check` warns about an update waiting to be merged, and about work that has waited for another.

If a document changes after a piece of work started using it, for example you edit the plan or a later piece produces a new version, nothing changes for the work under way. It keeps using the version you confirmed, and `baton status` and `baton board` tell you a newer one exists. Whether to switch to it is your choice; see [changing your mind about a document](user.answer-questions-and-decide#documents). When one body of work reads another's record, for example the app reading the protocol the firmware keeps, each new job of the app starts from the firmware's latest approved version; a newer version that appears while a job is under way is shown beside the one that job uses, and nothing switches on its own.

### Drafts still being checked {#drafts}

`baton status <run>` shows each set of records a piece of work hands on only once it's checked: which checks the current draft still needs, which version other work uses meanwhile, and whether your approval is needed. For example: "The new draft passed its checks. Other jobs still use: manuscript version 1; notes version 1. Approving this draft at approve makes the manuscript and notes available together." The same words appear when you're asked to approve, in `baton explain`, and in the work's summary.

Some processes hold what they make back until it has been checked, and often until you approve it. While such a draft is being written or checked, every other piece of work keeps using the version you last accepted, even if it names the draft's file directly; its record says a newer draft is being checked. The draft can't be vouched for as it stands (`baton attest` refuses it), and nothing else may publish over it. Once the draft is accepted, the next piece of work to start uses it; work already under way keeps the version it started with and is told a newer one exists.

## Sets of files kept together {#bundles}

Some work keeps many files that only make sense together, such as a book's outline and chapters, or an app's source. Baton keeps such a set as one *bundle*: one body of work writes it, and each version it approves is the whole set exactly as it was then. Changes elsewhere in your project don't count as a change to it.

```baton
baton bundles
```

shows each set, which body of work keeps it, how many versions it has, and whether its folder still matches the approved version.

Other work can read a bundle: all of it, or one file of it, at an approved version. An editor reading chapter two against the outline gets both exactly as they were approved together, even while the next draft is being written. If a newer version is approved meanwhile, `baton status` says so beside the one in use, and nothing switches on its own. Your assistant binds it with your say-so (`baton bind <run> <role> <bundle>[@<version>] --note "<your words>"`).

Only the body of work that keeps a bundle changes it, one piece of work at a time. Work from anywhere else that changes those files by mistake is stopped and shown to you, and its changes are kept aside where you can look at them (`refs/baton/recovery/...`), so the files go back to how they were. No file inside a bundle is published or vouched for on its own; it's approved with the rest of the set.

You can hand a bundle from one body of work to another, for example from the concept work to the writing once the outline is settled: your assistant confirms it with you and records your words (`baton handover`). From then on only the new body of work changes it; the previous one can still read it.

If the job writing a bundle stops partway (a program crashed, a laptop closed), your assistant tells you what it can see: who was writing, when they were last active, and which files changed. You choose: let it carry on, keep a copy of its edits to look at, or stop it and free the files for the next job. Nothing is stopped until you say, and nothing is lost: the edits are kept aside until you discard them or put them back. Work that was stopped can't be approved afterwards.

If someone edits a bundle's files directly, outside any piece of work, the next work that writes waits for you: keep the edits as the set's next approved version, or set them aside. Your assistant asks you in your own terms.

Approved versions are kept in your repository under `refs/baton/`. Baton never pushes them; to read them on another machine, push them once in a while (`git push origin 'refs/baton/*:refs/baton/*'`). `baton doctor` says when your remote is missing any.

## Bodies of work {#bodies-of-work}

When your project has named bodies of work, such as the firmware and the app, `baton status` and `baton board` show which one each piece of work belongs to, by your name for it. `baton workstreams` describes each one from what it actually keeps: the records it keeps up to date from job to job, what it hands on and to whom, and what it works from and where that comes from. For example: "the firmware keeps the architecture as built and the device protocol up to date from job to job; hands on the device protocol to the app". A body of work that keeps nothing and hands nothing on is described as done job by job. Nobody declares these descriptions; they follow from the records you chose to keep. `baton documents` lists the bodies of work too, and says which one produced each document.

```baton
baton workstreams
```
