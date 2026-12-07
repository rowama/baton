---
id: user.bring-an-existing-project
title: Bring in an existing project
audience: owner
order: 45
summary: Let Baton read what already exists in a project and agree, in one decision, where things stand.
related: [user.start-with-a-goal, user.answer-questions-and-decide]
---

## Here, now {#here-now}

If your project already has work in it, ask your assistant to bring it into Baton. A helper reads the project, read-only, and works out which of a process's outputs already exist and in what state. You are then asked **one** question: is the summary an accurate picture? When you say yes, the project's existing work is the starting point, and Baton carries on from there.

## What you decide {#what-you-decide}

You are shown a baseline: how the project is set up, the size of each piece of work in progress, the work counted as already done, and anything proposed to be set aside. A size that your project's rules raised is marked as raised, and cannot be set lower than the rule. If it is accurate, choose **That's an accurate picture**. If something is wrong, say what, and it is redone.

Reading changes none of your files. Baton records what it found under `.baton`, and the baseline takes effect only when you say it is accurate.

If the process keeps records that every piece of work updates, such as notes on how your product is built, the baseline lists each one your project doesn't have yet, "to be established by the first run". If you already keep such a record, put it where the baseline says and tell your assistant it is the one; when you accept the baseline, Baton records that you vouch for it, and the work starts from it instead of writing a new one.

## Which process to follow {#which-process}

Adoption needs a process (a recipe) to read your project against. If you do not know which one, ask your assistant to bring the project in anyway. It checks the project, then either picks a process Baton already has, has a new one made for you with your agreement, or stops, with no work adopted, if Baton is not a good fit (the fit check says so with **not recommended**). A project that makes a process which will run elsewhere is still eligible; only a poor fit for the work itself stops it. If the verdict offers making something as a separate project, nothing starts until you choose it. None of your own files are changed until you accept the baseline.

## From the command line {#command-line}

```baton
baton adopt
baton adopt software-feature
baton establish-baseline --help
```

`baton adopt` on its own starts nothing: it lists the steps for finding or making a process. Replace `software-feature` with the process you want to follow. `--scope docs/` limits the reading to one folder.
