---
id: recipes.recipe-builder
title: Recipe builder
audience: owner
order: 40
summary: Describe a process you do, and get a checked, ready-to-use process you approve.
related:
- recipes.fit-check
- user.start-with-a-goal
anchor_aliases:
  engineered-tools: engineered-programs
generated: true
---

## Here, now {#here-now}

Use **recipe builder** when you do something repeatedly, or a process you care about, and want Baton to follow it: onboarding a client, launching a product, planting a garden, closing the books. You describe the work in your own words; Baton asks what it needs, looks up how the work is usually done, designs the process, has it independently checked, and shows you a plain-language walkthrough. You decide whether to use it.

Not every part of your work deserves a full process. When you need one document good enough to start on, such as a lean business plan or a procedure for the shop, recipe builder recommends a **quick run** instead: it chooses or writes a guide for that document, you approve the guide, and a [quick run](recipes.quick-run#here-now) writes the document. See [a full process or a quick run](#full-or-quick).

You never need to know how Baton describes processes. Talk about your work. The process it makes can be for work that will be done elsewhere, such as a workflow in another tool, a diagram, or a set of procedures and templates; where it will run is not a reason to refuse it. It builds a Baton process for making that work, not an export for another tool. If you want work run rather than a process made for it, it says so and asks, instead of changing the request.

## What you will be asked {#what-you-are-asked}

- To describe the process: a title and what you want, in your words, and any process you already have in mind. If you already have it written down, give it the documents too: see [what you already have written down](#your-documents).
- Once, to confirm what it understood (the goal, how far the process should reach and how you will know it worked) and approve two things it judged, each with its reason: how much to build (a quick run, or a small, standard or large process), and whether it may write small programs for the process. A program does rule-like work (a calculation, a conversion, matching one list against another) the same way every time, at no cost each time it runs; it has to be written and checked first, and looked after if the work changes. The limit is none, small programs, or programs built to examples you supply (for work with exceptions or real data formats, such as matching a bank export to invoices). A program is one step of your process, run every time the process runs; its examples are what goes into that step and what should come out, not samples of the whole process's work. You set this limit; Baton recommends one.
- If how the work could be done changes what the process must contain, to choose after it has compared the ways: see [choosing how it will be done](#implementation-choices).
- For larger processes, or when it may write programs, after the design has been checked: **Is this the process you want?** It shows you what it took from your documents and your words, and where the design carries each one. Saying no sends it back with your note. When there are programs to build to examples, you also plan here where each one's examples will come from.
- When it builds programs to your examples, after the process is drafted: for your examples, and then **Build the programs to these examples?** See [programs built to your examples](#engineered-programs).
- At the end, after reading the walkthrough: **Use this process?** If you want something changed, you say whether it is the process itself, how it is written or only the explanation, so that only the work that has to change is done again. The first time in a project, you are also asked whether to keep this draft as the first version.

Each of these is one conversation, even where Baton records your answer in several places. You can send work back three times at each of them; after that Baton asks whether to go on.
- On a quick run instead, after that first question: **Use this guide?** Nothing else is built.

It works out what it can and says what it assumed, so you confirm rather than start from a blank page. It will not promote its own guess to something you said: it records only what you confirmed. When it designs the process and meets a choice that is yours, such as when a release waits for you, it stops and asks you, with its recommendation, before it designs around it; it is not allowed to go on with a guess. Smaller guesses, such as an assumption about how the work is done today, do not stop it: it goes on and asks you to confirm them, and you answer when you can (see [choices made on a best guess](user.answer-questions-and-decide#best-guesses)). What you already said, in your description or in documents you gave it, is not a guess: it records your own words and where you said them, and the checker looks them up there, so you are not asked to confirm what you already told it.

## What you already have written down {#your-documents}

If you already do this work and have it written down (a procedures manual, a checklist, an earlier kit, notes of what went wrong last time), give those documents to recipe builder when you start, instead of pasting them into your description. Your assistant attaches them to the run; you are shown each one and asked to confirm it before the work starts.

Recipe builder reads them as evidence of how you work: the steps, people, checks and lessons you already have. It keeps what works, and the design it shows you says what it kept from them, what it changed and why. It does not treat them as a specification it must copy, unless you say so ("follow our manual exactly"). Where a document and what you said disagree, what you said now counts, and it tells you about the difference.

## A full process or a quick run {#full-or-quick}

After checking whether a process you already have covers the work, recipe builder recommends one of two things, with what each costs and gives:

- **A full process:** it looks up how the work is usually done where that matters, designs the process, has it checked by a second helper, and builds it. When the check finds problems, the next round fixes them in the same design rather than starting again, so what was already settled stays settled. It takes longer, and you get a process you can use for every job like this one.
- **A quick run:** one document good enough to use, written in a few minutes by a helper following a guide, and judged by you alone. It suits a plan, a brief or a procedure you need once or rarely, where nothing is costly, irreversible or regulated.

You choose; your first answer settles it. On a quick run, it adopts one of the guides that come with Baton, adapts one to your kind of work, or writes a new one, and shows it to you: **Use this guide?** The guide is kept in your project's `guides/` folder, and your assistant then offers the quick run that uses it. If one of Baton's guides already fits as it is, your assistant can copy it for you without recipe builder at all (`baton guides copy`).

A project that is still using an earlier version of recipe builder keeps it, and asks its questions as before. This page describes version 26. Versions before 26 did not tell you what the design had settled before asking about it. Versions before 25 do not design a list for later. Versions before 24 asked for all the examples in one step, did not compare a new draft with the last one you approved, and kept the list of requirements beside the drafts. Version 15 also asked, beside the first approval, whether the work is used once, feeds other work or carries on; later versions design the records instead. Versions before 17 do not design sets of files kept together. Versions before 18 do not keep track of renamed records or of a record whose meaning changed. Versions before 19 do not say why a part needs a person. Versions before 20 do not design parts that wait on their own.

## Work that carries on, and records it can keep {#continuity}

Recipe builder does not ask whether your work is used once, is what other work starts from, or carries on from one job to the next, because the same process can be all three: an event brief written for one evening, or kept up for a monthly series. Instead, the design lists the **records** the process can keep, and whoever uses it chooses which to keep.

To find them, it thinks about the kind of work, not just this job: what a later job could need to inherit (a garden log, the decisions made, how a product is built), what other work might need from this (a plan, a list, a specification), and what this work needs from elsewhere (a study, a brief). Each record is either one the work can't do without, which every job keeps, or optional. For an optional one, the design says whether it is kept by default, and why someone would want it ("so next season starts from what grew where"). That is only a recommendation: your assistant suggests it when the record first matters, and nothing is kept until you agree. You can start keeping a record later, when one-time work becomes work you keep up.

The design shows you the records in a short section of their own, one line each: what it holds, why you might want it, and whether it is kept by default. You review them with the rest of the design. You are asked about a record only when there is a real choice to make, such as a default it cannot judge from what you told it.

For each record, the design also says, in plain words, which part of the work keeps it up to date and how it is kept true. A record that later work relies on without checking again gets more than a check of its shape: someone independent compares it with the work, or a program checks it. That check belongs to the record alone, so not keeping the record never switches off a check the rest of the work needs. It comes before you accept the job, while the work is fresh. The design also says what happens when two jobs run at once and both would change the same record (one waits, the second merges its change in, or each only adds to the end), and how a record is first set up on a project that doesn't have one yet, in proportion to the job. Where one of those choices is not obvious, it is yours, and you are asked with what each option means for that record. Work done only for an optional record is a part of its own, so work that doesn't keep the record doesn't pay for it.

Some records are a whole set of files approved together rather than one document: a manuscript's chapters, an app's source, a folder of drawings. The design marks such a record as a set kept together (see [sets of files kept together](admin.recipes-and-vendoring#bundles)): one job at a time writes it, each approved version is the whole folder at once, and other work reads an approved version, or one named file of it, while the next is written. A single document is never made one.

The process it builds does what the design says, and Baton checks that it does: each job updates each record it keeps, or says why it left it alone, and work that doesn't keep a record skips what is done only for it. The walkthrough tells you which records the process can keep, which are kept unless you say otherwise and why, and what each job leaves for the next.

When recipe builder revises a process you already use, it keeps each record's name and meaning unless there is a reason to change them, and the design says which it renamed or changed, and why. A renamed record keeps its history, and other work that reads it carries on; a record whose meaning changed is marked, so that each body of work that keeps it decides before moving to the new version (see [what a new version changes for your bodies of work](admin.recipes-and-vendoring#version-obligations)).

When you split a large idea into separate processes, the plan it keeps names each thing one part hands to another, so when you later build the other part, the two connect without you having to link them.

### A list for later {#list-for-later}

People put things off: "later", "version two", "not this time". For every process, the design says whether the work can keep [a list of its own](user.keep-a-list-for-later#own-list) for them, and why. It can when a later job starts from what this one leaves, such as a garden kept year after year or a program you keep improving. It does not when each job stands alone, such as a party or a one-off report: what you put off there goes on the project's list instead.

You approve this with the rest of the design. When the process can keep a list, your assistant suggests keeping it when that work is set up, and you can say no. You choose what each job takes from it, and you see what a job changed on it before you accept the job. The process never ranks the list, sets dates or starts work from it.

### What you put off while a process is made {#put-off}

Recipe builder keeps such a list itself, one for all the processes you build in this project. When you say "later" to something, or choose **Leave it for later** where a question offers it, it goes on the list, with the process it is about. What you decide against does not. You see what was added when you are asked **Use this process?**, and it counts once you say yes.

The next time you build or revise a process, your assistant shows you what is open and asks which of it this build should take on. An item it finishes is marked done; one it could not do stays open, with the reason. A quick run does not update the list: tell your assistant when it settled something on it.

If your project had recipe builder before version 25, it keeps no list until you ask for one: "Keep a list of what we put off when we build processes."

## Choosing how it will be done {#implementation-choices}

You may know what you want without knowing how it could be done: which software, framework, standard or set of procedures and training would do it. You do not need to name any. When a choice like that is open and matters, Baton looks into it and tells you what it found: a short list of plausible ways (including doing it by hand or building something custom, where that is sensible), what each would need, where the information came from and when it was read, what it left out and why, what is uncertain, and its recommendation. A recommendation is only that; nothing is decided until you say so, in your own words.

When it happens depends on the choice:

- **Early, while the process is being made.** If the answer changes what the process must contain (a printed guide and a mobile app need different things made and checked), Baton settles it with you before designing those parts. This work then gets the larger size, so the research step runs.
- **Inside the finished process.** If one process fits every way (each job picks its own tool, say), the process itself includes a stage that compares the options for that job, a point where you decide, and the stages that use your decision, before any work that depends on it.
- **Not at all.** If you already said how it must be done, or the work is plain, it does not compare anything.

For an early choice, research pauses with its comparison and questions for you. It does not need a finished decision to ask. Your assistant confirms your answer and retries research with your words; only then does the decision go into the design. A recommendation never counts as your answer.

If you name a product or a method, Baton asks whether it is a must, a preference or only an example. A must is not argued with, though it will tell you if what it finds contradicts it. Baton does not recommend one product over others as a rule, and it does not build exports for other tools or operate them. If it cannot reach current sources, it says so and asks rather than answering from memory.

## Who does each part {#who-does-each-part}

The design gives each part of the process to the simplest kind of doer that can do it: a small program for rule-like work (adding up, converting, matching), an automatic check, a person, or an AI helper for reading, writing and judging. Programs come first because they give the same result every time, cost nothing each time they run and need no AI service. A part that reads something open-ended and also applies rules (a client's email and a price list) is split in two: first someone reads it, then a program or a check applies the rules.

The design document shows you, in plain words:

- each small program: what it does, what it may touch, and worked examples ("two lines of 1 and 2 make a total of 3") you can judge before anything is built;
- each part an AI helper does that a program could do, what you give up (the same result every time, no cost each run) and what a program would have cost, and why it was not used;
- for each part a person does, why it needs a person (below);
- the parts where letting your own AI assistant act for you would be risky, such as a payment that cannot be taken back.

A part goes to a person for one of four reasons:

- **Someone has to be there.** It is hands-on work, such as packing boxes or planting a bed.
- **Someone has to operate something:** a machine, a device, or a website or program Baton can't use itself, such as running a 3D print or filing a form on the council's site. The design names what it is and, if you said, how it is reached.
- **It is yours to say.** It needs your approval, your judgment or something only you know, you chose to do it yourself, or it means speaking for you, such as phoning a supplier.
- **It must be a particular person,** by law or because of what the act is, such as signing a contract. Letting an assistant do one of these is always marked risky.

The reason is there so you can check it: if a part is given to you and you don't see why, say so when you are asked about the design. You are not given a check only because an AI helper did the work; a helper from a different provider does that.

If you said no programs, and the design finds parts a program could do, you are told once, with the parts named, and can raise the limit or keep it.

### Parts that wait for something {#parts-that-wait}

Much real work is waiting: for an approval, a delivery, a signed contract, a date. When you allowed small programs, recipe builder designs such a part as one that **waits** on its own: a small check looks now and then, and the work goes on once the thing has happened. Nobody has to notice. When your process mostly waits, recipe builder recommends small programs for that reason. Without programs, a person watches for it instead, and recipe builder tells you once that raising the limit would change that.

For each wait, the design says in plain words:

- **what it waits for.** It is the answer, whichever way it goes: a refusal ends the wait as an approval does. If the work then goes different ways, the next part is your decision;
- **how it will learn that it happened:** a date you gave is reached; or someone writes a short agreed file in your project (you, your assistant or an app), in a place you give for each job; or, where you allowed programs that need real engineering, a program looks at a web page or service you named;
- **how long it waits,** and what happens if time runs out. You are always asked then. Where the work can do without it, going on without it is one of your choices.

A process may write you a task list or a schedule, but it does not manage it: it sends no reminders and tracks no due dates. Use whatever you like for that. The process waits only for the few things it needs before it can go on.

How a waiting part behaves once the work is running is in [work that waits for something](user.waiting-for-something).

## Programs built to your examples {#engineered-programs}

Some work needs more than a small program: reading a real export from another system, matching records by rules that have exceptions, or a package that has to be installed. If you allowed it, the design describes such a program in full before anything is built: what it does, what goes in and what comes out, what it may touch, every package it needs and why, and why it is still one program and not a software project of its own. Anything bigger is left as a separate project you may start later, and that part of the process is done another way meanwhile.

The program is one step of your process: every time the process runs, that step is done by the program. It is built to **your examples** of that step: real files that go in, and the result you expect from each. Before you are asked for any, Baton tells you what each program does during a run, in one line of what goes in and what comes out, and what makes a good example: small, real, and showing one rule each. You see that line already when you approve the design, and you plan there how many examples come from each of the three ways below. If you said earlier that you would need help with the examples, Baton remembers it here. You will be asked for at least three per program, one of them a case you find awkward. Baton makes a folder for each example in your project, under `examples/`, and says what goes in it; you put your files there and confirm they are yours. Your files are copied exactly, and a check proves they were not changed.

What examples are for, and one program's examples worked in full, are in [what the examples are for](#choosing-examples). There are three ways to get them, and you can mix them, even within one program. Your own files come in first; then you settle, for each example, which way it comes, and may change the plan:

- **Supply** your own files.
- **Be guided.** An expert asks you only the decisions that are yours to make, about what the right result is in each case. It asks them all at once, each with a short explanation, and writes the examples from your answers. Then you go through each one ("given this, your rule says that, so the result is this") and say in your own words that it is right: **Do these examples say what you mean?** You need no knowledge of how examples or tests are written, and every result rests on an answer you gave. A process the recipe builder designs works the same way wherever one of its parts turns what you mean into examples or tests: the walkthrough lists those parts.
- **Have them drafted.** Baton drafts examples, may ask you a question first, and you approve each one before anything is built. Three good examples are the minimum, and drafted ones make it more likely that the program differs from what you expect.

You then see every example once more, with where it came from: **Build the programs to these examples?** If one is wrong, say so: the expert or the drafter corrects it, you replace your own file, or it is done another way. The others stay as they are. After that, a helper writes each program, it is run on every example (twice, so it must give the same result each time), and a reviewer from a different provider checks it against its description. A program that does not pass is tried again, at most three times. Then you decide: try again with a note, do that part another way (for example by an AI helper, or by you), with what that gives up said plainly, or stop. When you choose another way, the design is changed and comes back to you to approve. Before you approve the finished process, you see for each program which of your examples it passed, what it needs installed and what it may touch.

## What the examples are for, and how to choose them {#choosing-examples}

A program is one step of the process being built. Every time the process runs, that step is done by the program: something goes in, and something comes out. Its examples say, for a few real cases, what goes in and exactly what should come out. They do three jobs:

- **They are its specification.** The program is built to make every example come out right, by a helper who never wrote the examples, so the helper is not grading its own work.
- **They are its check.** The program is run on every example before you see it, twice, and it must give the same result each time.
- **They stay with it.** They ship with the process, and the program is run on them again whenever it is changed.

They test that one program only, not the whole process. So an example is small: one case of that step, showing one rule, not a sample of a whole run.

**A worked program.** Say your process matches each month's bank export to your open invoices, and one step is a program, *match payments*: your bank export and your invoice list go in, and a list of which payment paid which invoice comes out, with anything unmatched set aside for you. Its examples could be three folders:

- `examples/match_payments/exact/`: one payment of 120.00 and one invoice of 120.00 with its number in the payment's reference. The expected result: they match. This shows the ordinary rule.
- `examples/match_payments/no-reference/`: a payment of 80.00 with no invoice number, and one open invoice of 80.00. The expected result: it is set aside for you, not matched on the amount alone. This shows a rule that is yours to make.
- `examples/match_payments/split/`: one payment of 300.00 that pays two invoices, of 100.00 and 200.00. This is the **awkward** one: a case that makes you stop and think, where a reasonable person could get it wrong. The expected result says what you decided: both invoices are paid, and if the payment is short, the oldest is paid first.

Each folder holds the files that go in (the bank export and the invoice list, cut down to those few lines) and the result you expect. Three good examples, one of them awkward, are the minimum. More are welcome where your rules have more exceptions.

**Choosing a way.** Supply them when you have real files and know the right results. Be guided when you know your work but not how to write examples: you answer the decisions, such as "does a payment with no reference match on the amount alone?", and the expert writes the examples and walks you through each one (see [get help with examples and tests](user.get-help-with-examples-and-tests)). Have them drafted only when the program's rules are simple and you can check a drafted result at a glance.

## What it produces {#what-it-produces}

- When your idea is several processes, a **plan** of the parts and what each hands to the next (`recipes/plans/`).
- The **process** itself as a draft in your project (`recipes/drafts/`), checked automatically for mistakes and compared, part by part, with the design you approved. Nothing else uses it until you accept it. For a larger process, or one with programs, an independent reviewer also checks that each part's instructions ask only for what that part is allowed to hand back, so no helper is asked for something it can't deliver.
- The **requirements** it was built from, each with your words or its source (`recipes/ledgers/`).
- When an accepted draft is there already, the new one starts from it, and you are told in plain words **what changed** and why.
- A **walkthrough** in plain language, so you can judge the process without reading it. It lists each small program in the process (what it does, what it needs installed, what it may touch) and each part an AI helper does that a program could have done, with the trade, says why each part a person does needs a person, and lists what the process waits for, how it will know, and how long it waits.
- When you allowed programs, the **programs** themselves, each with its worked examples. Each is run on its examples before you see the result, and an independent reviewer checks it does only what the design says.

On a quick run, it produces only a **guide** in your project (`guides/`), which a quick run then follows.

### Two processes at once {#two-at-once}

Everything recipe builder makes in a project is kept together, in one body of work your assistant sets up when it adds recipe builder. You can have two processes under way there: both can be talked through, researched and designed at the same time. They take turns at writing: the second waits when it is about to write its draft, until the first is finished or set aside, and your assistant then goes on with it. Processes built in different projects never wait for each other.

It never adds the process to your project's set on its own. After you approve it, your assistant asks before making it available.

## What it needs {#what-it-needs}

- Helpers that can reason and write, and, for the larger sizes, a helper that can **search the web** to learn how the work is usually done and which ways of doing it exist. If none can, you are told plainly before it starts, and the fix is to log in to a coding assistant such as Claude Code or Codex.
- A different company's model for the independent check of the design.

## The parts {#parts}

| Part | When | You are asked |
|---|---|---|
| Understand the request: fit, scope, parts, ratings and what to research | always | nothing |
| Owner confirms goal, scope, success measure and both ratings together | always | Are the ratings right?; Is this what you want built? Saying no sends it back with your note. |
| Write the plan of the work's parts | always, and only if your answer at “owner confirms goal, scope, success measure and both ratings together” calls for it | nothing |
| Adopt, adapt or write the quick guide | when approach is quick | nothing |
| Use this guide? | when approach is quick | Use this guide? |
| Research usual practice and the options for choices that change the process | when approach is standard or complex | nothing |
| Design and audit the process | when approach is simple or standard or complex, or software is simple or engineered | nothing |
| ↳ Design the stages, records and plain account, with rules as fields | when approach is simple or standard or complex, or software is simple or engineered | nothing |
| ↳ Independent design audit | when approach is simple or standard or complex, or software is simple or engineered | nothing |
| Owner approves the design, the obligation trace and how examples are provided | when approach is standard or complex, or software is simple or engineered | Is this the process you want? Saying no sends it back with your note. |
| Write the draft package | when approach is simple or standard or complex, or software is simple or engineered | nothing |
| Owner supplies examples (programs with cases planned from supply) | when software is engineered, and only if your answer at “owner approves the design, the obligation trace and how examples are provided” calls for it | nothing |
| Owner settles where each program's examples come from | when software is engineered, and only if your answer at “owner approves the design, the obligation trace and how examples are provided” calls for it | nothing |
| Check the routing: every program on the build list, three slots or more, one awkward, one source each | when software is engineered, and only if your answer at “owner approves the design, the obligation trace and how examples are provided” calls for it | nothing |
| Guide the owner through examples (case slots given to guide) | when software is engineered, and only if your answer at “owner settles where each program's examples come from” calls for it | Do these examples say what you mean? |
| Draft examples for the owner to approve (case slots given to draft) | when software is engineered, and only if your answer at “owner settles where each program's examples come from” calls for it | Do these examples say what you mean? |
| Place every example into its program's folders | when software is engineered, and only if your answer at “owner approves the design, the obligation trace and how examples are provided” calls for it | nothing |
| Check the placed examples of each program on the build list | when software is engineered, and only if your answer at “owner approves the design, the obligation trace and how examples are provided” calls for it | nothing |
| Owner approves the examples, part 1: their own (supplied) cases | when software is engineered, and only if your answer at “owner approves the design, the obligation trace and how examples are provided” calls for it | Your own cases: do they stand? Say no only to correct one of your own files. |
| Owner approves the examples, part 2: the guided cases | when software is engineered, and only if your answer at “owner settles where each program's examples come from” calls for it | The guided cases: do they stand? Say no only to have the same expert correct one. |
| Owner approves the examples, part 3: the drafted cases | when software is engineered, and only if your answer at “owner settles where each program's examples come from” calls for it | The drafted cases: do they stand? Say no only to have one drafted again. |
| Owner approves each program's example set | when software is engineered, and only if your answer at “owner approves the design, the obligation trace and how examples are provided” calls for it | Build the programs to these examples? Say no to take a case from another source. |
| Build the programs on the build list, then test them together | when software is engineered | nothing |
| ↳ Build each program to its examples | when software is engineered, and only if your answer at “owner approves the design, the obligation trace and how examples are provided” calls for it | nothing |
| ↳ Build one engineered program to its approved examples | when software is engineered | nothing |
| ↳ Independent program review | when software is engineered | nothing |
| ↳ Test every built program together and report it | when software is engineered, and only if your answer at “owner approves the design, the obligation trace and how examples are provided” calls for it | nothing |
| Final package checks: plan every rating combination, the exact ledger, every program's examples twice | when approach is simple or standard or complex, or software is simple or engineered | nothing |
| Rule check: the package against the approved design | when approach is simple or standard or complex, or software is simple or engineered | nothing |
| Independent check of every rule the rule check could not read | when approach is simple or standard or complex, or software is simple or engineered | nothing |
| Independent package review, including the owner's documents | when approach is complex, or software is simple or engineered | nothing |
| Write the plain walkthrough of the finished package | when approach is simple or standard or complex, or software is simple or engineered | nothing |
| Bring the list for later up to date | when approach is simple or standard or complex, or software is simple or engineered | nothing |
| Owner accepts the draft package | when approach is simple or standard or complex, or software is simple or engineered | This is the first draft this project keeps. Keep this build's folder as its first version?; Is the process itself right? Saying no sends the design back with your note.; Is it written the way you want? Saying no sends the draft back with your note.; Use this process? If only its explanation needs changing, say no and it is rewritten with your note. |

The work is rated on **approach** (quick, simple, standard, complex), **software** (none, simple, engineered). The first part rates each, with its reason, and you confirm the ratings unless every one is at its lowest (for approach, its lowest too).

It can build on documents your project already has. Before the work that needs one starts, you are shown the document proposed and asked to confirm it.

| Document | Needed | How many |
|---|---|---|
| The owner's examples for the programs to be built: for each one, the files it is given and the result expected, one folder per example under examples/ in the project | if you have one | one or more |
| Documents of how the owner works now, such as a procedures manual, a checklist or an earlier process, for the builder to learn from | if you have one | one or more |
| An earlier plan that split the same work into parts, with what each part hands to the next by name | if you have one | one |
| What was put off while processes were built here, for later builds: one line for each idea or requirement, with the process it is about | if you have one | one |
| The accepted drafts of processes built in this project, one folder per build, the latest accepted one being the previous version of the process being built | if you have one | one |

## Example {#example}

> **Note:** You say: "We onboard new clients every month; I want the same steps each time." The assistant describes back what it heard and you confirm. It researches typical onboarding, designs the process, and has it checked. You read the walkthrough ("collect the contract, set up their account, schedule the kickoff...") and choose **Use this process?**.

> **Note:** You say: "I want a planting plan for my beds; maybe an app?" Baton compares a printed guide with an app, notes what each would need and that app prices change, and recommends the guide. You answer: "A printed guide, yes." The process it designs then lays out and proofreads a guide, with no app stages. If you had said "whichever tool each customer's site already uses", the finished process would instead compare the options on each job, ask you to choose, and then use your choice.

## If it goes wrong {#if-it-goes-wrong}

- **It cannot find current information:** it tells you what it could not check and asks, instead of treating its memory as research. The fix is a helper that can search the web (see above).

- **You do not recognise the design:** say so at **Is this the process you want?**; it is reworked with your note, up to three rounds.
- **It asks something you cannot answer:** say that; it is not a test. See [if a question confuses you](user.answer-questions-and-decide#confusing).
