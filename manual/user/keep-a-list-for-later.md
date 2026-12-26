---
id: user.keep-a-list-for-later
title: Keep a list for later
audience: owner
order: 45
summary: Give your assistant ideas and requirements as they come; they stay on one list you can open in a spreadsheet.
related: [user.start-with-a-goal, admin.director-commands]
---

## Here, now {#here-now}

Say "add this to the list", "remember that…" or "it must…", and your assistant records it in your own words. The first item creates the list, even in a brand-new project. You do not have to say whether it is an idea or a requirement, and nothing on the list starts by itself.

## What the list is for {#what-for}

It is the one place for anything you want kept: an idea for version two, something the result must do, a reminder to ask someone. You do not have to get everything right before you begin. Ideas can wait on the list until you are ready to turn them into work.

Your assistant may offer to keep a list when you bring several ideas at once or put something off. If you say no, it does not offer again. You can still ask for one at any time.

Baton never ranks the items, suggests an order, sets dates or reminds you. The order of the rows is yours.

## Add, close and correct items {#change}

- **Several at once.** Give your assistant a spreadsheet saved as CSV, or a text file with one idea on each line. Each is added as you wrote it.
- **Finished with one.** Say it is done, or that you are dropping it and why. It stays on the list, marked, so you can see what became of it.
- **It is a must.** Say so, and the item is marked as a requirement. Say it is not, and the mark goes.

Every item keeps its number (P1, P2 and so on) for good.

## Talk your ideas through {#talk-it-through}

When you pause, your assistant asks once: talk these through a bit first, or work out the pieces of work now? If you talk, it asks one question at a time, about what you said and what you may have left out. Stop whenever you like; what you confirmed stays on the list. You can ask for this at any time ("help me think this through").

Your assistant does not suggest features or answers in that conversation. The ideas stay yours. If you want advice, ask for it, and it brings in an expert.

It says back what it understood and adds only what you confirm. In the list's `source` column, `owner` means your own words, and `talk` means your assistant worded it and you said yes. More about something already on the list becomes an item of its own, with a comment naming the first.

## How it shapes the work {#into-work}

When you [start with a goal](user.start-with-a-goal#here-now), the helper that breaks it into pieces reads every open item. Your assistant then shows you each piece with the items behind it, the items no piece covers and why, and which ones the work will treat as musts. Correct any of that before you choose. The ones you confirm as musts are marked on the list.

Items stay open on the list until you say they are done or dropped. An item no piece covers simply stays there for later. The plan of pieces lists each piece's items too.

If you have changed the list without confirming it, your assistant asks first whether to use your changes.

## A list for one body of work {#own-list}

Work you come back to, such as a program you keep improving, can keep a more detailed list of its own. Whether it does is part of the process you approved for it. Your assistant puts an idea there when it is plainly about that work, on the project's list otherwise, and says which.

At the end of each job, the helper brings that list up to date. Before you accept the job, you see three things: what it marked as done, what it left open and why, and what it put off for later. None of it counts until you accept. If you turn the job down, the list stays as it was.

When that work starts a list of its own, your assistant asks once which items on the project's list belong to it, and moves the ones you name. The project's list keeps the item and says where it went. Something that must hold for several pieces of work can go to each of them and stay open on the project's list.

Its items are numbered B1, B2 and so on. It is a spreadsheet file too, and everything below applies to it.

## Choose what a job takes on {#choose}

Before a job starts in work that keeps its own list, your assistant shows you the open items and asks which this job should take on: some, all or none. It does not recommend any. An item one job has taken on is shown as taken, and no other job can take it. If that job is abandoned, the item is open again.

## Change your mind {#change-your-mind}

You can change an item at any time: its words, whether it is a must, or whether it still matters.

- **No job has it yet.** The change simply counts.
- **A job is working on it,** or was started from it. Your assistant tells you which job, and asks: use the change, or go on as it was. Only the parts of the job that depend on the item wait for your answer; the rest goes on. If you choose to use it, finished parts that relied on the item are done again.
- **A job already finished it.** Your assistant asks whether to reopen the item for later work or leave it done. The finished job stays finished. If other work builds on its result, you are asked about that work too.

## Open it in a spreadsheet {#spreadsheet}

The list is a file in your project, `docs/backlog/project.csv` unless your project's settings name another folder. Open it in Excel, LibreOffice or any other spreadsheet program, and save it as CSV again. Formatting and formulas are not kept in a CSV file.

You may reword items, change their status (`open`, `done` or `dropped`), add your own columns and sort the rows. To add an item, fill in `item` in a new row and leave `id` empty. Two things to know:

- **Your changes count once you confirm them.** Your assistant says what changed and asks once whether to use it.
- **A row you delete comes back, marked dropped,** so nothing disappears without a trace.

An item that starts with `=`, `+`, `-` or `@` is saved with an apostrophe in front, so the spreadsheet program does not take it for a formula.

## When the file is open or damaged {#waiting}

If the list cannot be written, for example because you have it open or a job is updating it, a new item is not lost. Your assistant tells you it is waiting, and it is added once the file is free: save the list, close it, and carry on, or accept the job. If you save the list with something Baton cannot use, such as the same number twice, your assistant tells you what is wrong in plain words.

## If you kept notes before {#old-notes}

Earlier versions kept a separate notes file, `docs/notes.md`. It stays exactly as it is. Your assistant offers once to bring the notes into the list, one item for each note, with their dates.

## From the command line {#command-line}

Your assistant does this for you. If you want to do it yourself:

```baton
baton backlog
baton backlog add "Take card payments"
baton backlog close P3 dropped --note "Too costly for now"
baton backlog accept --note "Yes, use my changes"
baton backlog move P1 P2 --to shop --note "Those are for the shop"
```
