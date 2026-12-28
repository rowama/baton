---
id: user.how-you-want-to-be-told
title: How you want to be told things
audience: owner
order: 80
summary: Choose between a conversational assistant and a terse, step-by-step one.
related: [user.answer-questions-and-decide]
---

## Here, now {#here-now}

By default your assistant talks to you like a good project manager talks to a stakeholder: plain language, one topic at a time, best guesses for you to confirm, and short updates. If you would rather have a terse style, say so: "Give me the terse version." It is a setting in your project, so it stays.

## The two styles {#styles}

| | Conversational (the default) | Terse |
|---|---|---|
| Shape | Natural talk, a topic at a time | A short status, then a list of what you must do, then the one decision owed |
| Commands | Explained in words | Each command alone in its own block, ready to paste |
| Best for | Most owners | People who want the least reading |

## How much explanation comes with a question {#questions}

Every question can be shown at more than one depth (see [how questions come](user.answer-questions-and-decide#how-questions-come)). The setting is a line in the file below: `questions: full` shows what the question is about and the choices with their pros and cons (the conversational default); `questions: terse` gives only the short question and the recommendation (the terse default). In both, the full explanation comes when you say *more*.

If your project's file was made before this and asks for the full explanation beside every question, your assistant still gives you that. Change the wording there if you would rather have the shorter form.

You can switch in the middle of a set of questions: say "just the questions" or "give me the detail", and your assistant follows it for the rest of the set. It offers once to keep it for next time, and tells you the line to change.

## Changing it {#changing}

The style is the file `.baton/communication.md` in your project. Baton's terse alternative ships with it; ask your assistant to switch, or replace the file's contents with the terse one. Edit it further to suit you: it is yours, and your assistant follows it.
