---
id: user.start-with-a-goal
title: Start with a goal
audience: owner
order: 40
summary: Tell your assistant what you want to achieve and choose which pieces to start on.
related: [user.keep-a-list-for-later, user.answer-questions-and-decide, user.bring-an-existing-project, recipes.quick-run]
---

## Here, now {#here-now}

When what you have is a goal rather than a task, say it in your own words: "I want to start a pure-water vending business." Your assistant offers to break it into pieces of work. You will see the pieces and choose which to start on now. The rest stay in a plan for later.

## What happens {#what-happens}

1. Your assistant confirms the goal with you, in your words.
2. A helper breaks the goal into pieces of work. For each piece it suggests a process to follow (one of the processes that ship with Baton, or a quick check of whether the idea suits Baton at all).
3. Your assistant tells you what was worked out: how many pieces, why they are divided that way, and what each would produce (software, a document, a decision, a process you can run again, or something set up or arranged). It is all a proposal.
4. If something is still open, it asks you about it, one question at a time.
5. You choose which pieces to include. Choosing **That's not quite it** has the breakdown redone with what you said.
6. If one of your answers changes what was worked out, you are asked whether to have the breakdown redone with it, or to go on without it. The plan lists any answer you went on without. Answers you have started but not sent (on the page, say) have to be sent or removed before you choose, so none is lost.
7. Each chosen piece begins. The pieces you left out remain in your plan.

A piece that cannot start yet, because its details do not fit the process or it would write to a place the project has not set up, is reported to you as a gap. It is never started anyway.

If your project has a [list of ideas and requirements](user.keep-a-list-for-later#into-work), the breakdown accounts for every open item: you see which piece covers it, or why none does.

The helper may also point out what is still open, such as two wishes that conflict or a requirement too vague to act on. Answer before you choose the pieces if you can, because work that has started does not see later answers. A question that one of the pieces can look up for itself is not asked: you are told which piece will settle it. You may also [leave them open](recipes.baton-frame#what-you-are-asked).

Not ready to say what the goal is? Give your assistant ideas and requirements as they come; it can [keep them on a list](user.keep-a-list-for-later#here-now) until you are. If your ideas are still half formed, it can [talk them through with you](user.keep-a-list-for-later#talk-it-through) first: it asks, and the ideas stay yours. If you already know what you want, skip that and go straight to the pieces of work.

## What you keep {#what-you-keep}

The breakdown is kept in the project as a plan you can read, in the folder your project's settings name for plans (`docs` unless you changed it). The file is there as soon as the breakdown is ready, headed **Proposed: nothing here is decided or started**, and is kept up to date until you choose. While it is proposed, no other work can build on it. If you set the goal aside, the file says so.

Once you choose, it is a document like any other: edit it, commit it, share it. If you edit it before you choose, your version is left alone, and you are asked what to do with it when you choose. For a shorter view at any time, ask for [the project at a glance](user.check-on-your-work#overview).

## Later pieces build on earlier ones {#build-on}

What one piece of work settles, later pieces can use. Once your business plan is done and approved, for example, the marketing work can start from it instead of asking you everything again. When a piece of work could use a document your project already has, your assistant proposes it and asks you to confirm before the work starts: "For the marketing work I'll use your business plan, the version you approved last week. Right?" The work uses exactly the version you confirmed, and the record says which one.

Some processes run again and again on the same work, such as one job after another on the same product. Such a process keeps records that each run updates, for example how the product's code is laid out. A run starts from the latest approved version of its own records without asking you, and its record says so ("carried forward"). The first time a record doesn't exist yet, that run sets it up: it may do extra work for that, and ask you to check the new record. You can still point a run at a different document, as for any other.

When one project holds several such bodies of work, for example the firmware for a device and the app that talks to it, each keeps its own records and its own history. Your assistant uses your names for them and asks which one a job belongs to; once a job's records would be useful to later jobs, it offers to give the work a name. A job keeps the settings it started with: a change you make to a body of work applies from its next job.

When another process makes what a piece of work could start from, such as a product brief from your business planning for the next software job, your assistant mentions it as a suggestion: which document, and which process or body of work wrote it. Nothing is used until you say yes. Once you say a body of work always reads another's record ("the app reads the protocol from the firmware"), each of its jobs starts from the latest approved version without asking again.

A document can also be one you wrote yourself, such as a plan or a set of policies. Tell your assistant it is settled and it records that you vouch for it, with your words, so later work can use it. See [confirming a document](user.answer-questions-and-decide#documents).

## How much care a piece gets {#how-much-care}

Not every piece of a goal deserves a full process. For a piece that needs one document good enough to start on, such as a lean business plan for the stand or a procedure for opening it each morning, a [quick run](recipes.quick-run#here-now) is often enough: a helper follows a guide for that kind of document and you approve the result. For a piece with money, rules, several people or things that cannot be undone, a full process is worth its extra time: it is researched, designed, checked by a second helper and can be used again.

You decide, piece by piece. When a piece needs a process built for it, [recipe builder](recipes.recipe-builder#full-or-quick) recommends one or the other with its reasons. The first time, your assistant asks you once to add recipe builder to the project: it says that the drafts of your processes are kept together in one place there, and that three small checking programs come with it. After your yes, the next thing you are asked is about your work. When one of the guides that come with Baton already fits, your assistant can offer the quick run straight away. Either way, what a quick run produces is one of your project's documents, so later pieces, quick or thorough, can build on it.

## What to do next {#whats-next}

When you have chosen several pieces, your assistant offers a [project review](recipes.project-review#here-now): a short look at where the project stands that recommends which pieces to start next, why, and in what order. Say yes or no; it is never run unless you ask. You can ask for one at any time ("what should we do next?").

A review's plan reads like the breakdown's, with more in it: each recommendation's reasons, its place in the suggested order and what it waits on. The order is advice: a piece starts only when you choose it. The breakdown's own plan never suggests an order.

## From the command line {#command-line}

Your assistant does this for you. If you want to do it yourself:

```baton
baton frame --note "I want to start a pure-water vending business"
```
