---
id: user.get-help-with-examples-and-tests
title: Get help with examples and tests
audience: owner
order: 55
summary: An expert who asks you only the decisions that are yours and turns your answers into examples you confirm.
related: [recipes.recipe-builder, user.answer-questions-and-decide, user.what-baton-may-do]
---

## Here, now {#here-now}

When a process needs examples or tests of what you mean (the examples a program is built to, or the tests a piece of software must pass), you do not have to write them, or know how they are written. A spec expert does the writing. You make the decisions only you can make: what the right result is in each case. Then you confirm, in your own words, that the examples say what you mean.

Ask for this whenever you are offered a choice of how examples will come: say you want to be guided.

## Being guided {#being-guided}

The expert works in three steps:

1. **It asks you the decisions.** Each one is a question about your work, not about tests: "A payment with no invoice number but the right amount: do we match it, or set it aside for you?" They come all at once, one at a time, each with a short explanation of what your answer decides and what the expert recommends (see [how questions come](user.answer-questions-and-decide#how-questions-come)). Where a format matters, it may ask you for one real file, such as a few lines of a bank export.
2. **It writes the examples from your answers.** Every expected result rests on one of your answers. A result that rests on a guess is refused by a check before you see it, and a reviewer from a different provider checks the examples against your answers.
3. **It walks you through each one.** "Given this payment and these invoices, your rule says the oldest invoice is paid first, so the result is this." You are asked: **Do these examples say what you mean?** Say yes in your own words, or say what is wrong, and it is put right.

Your words are kept with the examples, so anyone can see later that each one rests on a decision you made and a walk-through you confirmed.

## Where you meet it {#where-you-meet-it}

- **In the recipe builder**, for the programs it builds to examples. You choose for each example, not for all at once: some can be your own files, some guided, some drafted for you to confirm, and you can move one to another way when it does not come out right. See [the three ways to get examples](recipes.recipe-builder#engineered-programs), and [what examples are for, with one worked program](recipes.recipe-builder#choosing-examples).
- **In processes the recipe builder designs.** Wherever one part turns what you mean into examples or tests (acceptance criteria into tests, for example), that part works the same way. The walkthrough of the process lists those parts.
- **As an expert to ask.** At any time you can ask your assistant to consult the spec expert: "is this a good example?", "which awkward case matters?", "how small should this be?". Its answers are advice. They become part of the work only when you say so, like any expert's answer.

## What it never does {#what-it-never-does}

It never decides a result for you. A question only you can answer is asked, never guessed, and the examples are not used until you have confirmed them.
