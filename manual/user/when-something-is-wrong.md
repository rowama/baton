---
id: user.when-something-is-wrong
title: When something is wrong
audience: owner
order: 100
summary: What the common messages mean and what to do about each.
related: [user.connect-an-account, user.long-running-work]
---

## Here, now {#here-now}

Run the health check:

```baton
baton doctor
```

It prints a single line when everything is healthy. Otherwise it lists each **PROBLEM** (nothing will work until it is fixed) and **WARNING** (it will work, but you should know), with the fix. The common ones are below.

## No helper on this computer is ready {#no-helper-ready}

> **Note:** `no worker on this machine is ready yet: set them up with baton workers setup`

Baton has no helper it can give work to. Connect a subscription or an account: see [getting started](user.getting-started#connect). Or ask your assistant to walk you through it.

## A key is refused {#key-refused}

See [what a refusal means](user.connect-an-account#key-refused).

## Your assistant is sandboxed {#sandboxed}

Some assistants (Codex, in its default mode) run commands in a sandbox that stops Baton reaching its files or the internet. Baton notices and stops before anything half-works. The best fix is to connect Baton to the assistant as a tool, so it runs outside the sandbox:

```sh
codex mcp add baton -- baton mcp
```

Then add one line under the `[mcp_servers.baton]` section the command wrote, in `~/.codex/config.toml`:

```toml
default_tools_approval_mode = "approve"
```

and restart Codex. The other choices are to approve each Baton command when asked (frequent prompts) or to turn the sandbox off (which lets it change anything on your computer).

## Another assistant has the work {#another-assistant}

Only one assistant changes a piece of work at a time. If another holds it, you are told who and until when. Taking it over needs your approval. See [long-running work](user.long-running-work#one-at-a-time).

## No notice when work finishes {#no-wake}

> **Note:** `no completion hook would wake a Director when work needs the owner`

Your assistant may end its turn while work runs, and nothing would bring it back. It will tell you this before starting work. It is a warning, not a failure: stay in the conversation, or come back and ask where things stand. To set up an automatic wake-up, see the admin guide.

## A problem in Baton, not in your work {#baton-problem}

Sometimes the work stops because of something in Baton itself: a process's instructions that contradict each other, or an answer you gave that didn't reach the next step. Your assistant tells you in one line ("This looks like a Baton problem, not yours. I've written it up. I can hold this, or try something else. Which?"). Either choice is fine. Holding keeps everything as it is until a fix arrives; the other way round is something Baton already offers, such as giving the step to a different helper.

The write-up stays on your computer, in `.baton/reports/`, with the evidence and your secrets taken out. Nothing is sent anywhere.

## A step stopped after the same problem twice {#same-problem-twice}

When a step fails the same way on two tries in a row, Baton stops trying: a third try would fail the same way and only cost more. Your assistant tells you what went wrong and what it has cost so far, and offers a choice: hold it, try again with a note about what to do differently, give it to a different helper, or, if the check itself is wrong, let it through.

## A step was interrupted {#interrupted}

Sometimes a helper stops partway: it crashes, runs out of memory or runs out of time, and leaves no result. Where the process says the step is safe to repeat, Baton starts it again once on its own, from the same starting point, and that doesn't count as one of its tries. If the same work is interrupted a second time, Baton stops and your assistant asks you what to do. Baton never restarts on its own when the helper changed files before it stopped, when it can't tell whether the helper stopped, or when the problem needs fixing first (a missing program, a login or a sandbox): those come to you or to the platform fix as before. An interruption is never counted as a round of corrections.

## A check stopped the work {#check-stopped-work}

Some processes come with a program that checks work against what you approved, such as a package against its design. When the check stops the work, your assistant tells you which of three things happened, because each has a different fix:

- **The check itself broke.** It crashed, ran out of time, or there's no record that it ran. That says nothing about the work. The program is the problem: try the check again, or hold the work until the check is fixed. Nobody is asked to redo the work.
- **The check ran but its report is unusable.** It's missing, or it contradicts itself, for example passing the work while listing a problem. That still says nothing about the work. Baton holds the work until a check gives a usable report.
- **The check found a problem in the work.** For example: "The check ran and found six rounds where the approved design allows three. The package needs correction." The work stays held, and nothing that depends on it runs. Work that doesn't depend on the check carries on. To fix it, you send the work back to whoever wrote it. Your assistant asks you why, and the writer gets the check's full report with every problem it found. When the corrected work comes back, ask for the check to run again. Baton never treats an earlier pass as covering the new version.

Some processes say ahead of time where such work goes back and how often: for example, "the package goes back to whoever wrote it, up to three rounds of review". Then nobody needs to ask you: the work goes back on its own, and the writer gets the previous version to amend, with what every check found and what you said. Work that doesn't depend on it carries on. Where the process says so, a late review can send the work further back, for example to the design: the design gets another round, starting from the previous design with what the review found. Then everything built on that design is done again, and you're asked to approve the new design, not the old one. Parts that didn't change, such as a program built from an unchanged description, are kept. Two checks finding problems in the same version cost one round, not two. If the check broke or its report is unusable, nothing goes back and no round is used: that is a problem with the check, not with the work. When the rounds are used up, the work stops and [you decide](user.answer-questions-and-decide#another-round) whether to allow more. `baton plan` and the recipe map show each process's rules (see [reading a recipe](user.explore-a-recipe#map)).

A check that found a problem can't be waved through unless the process allows it. Where it does, you can make an exception: tell your assistant to let the work go ahead as it is, and why. Your reason is recorded word for word. The exception covers only that one result and the problems it lists. If the work changes and the check finds a problem again, you're asked again. You can't make an exception before the check has run, or when its report is missing or unusable, because then nothing is known about the work. Items the check left for a decision still need your answer (see [items a check couldn't decide](user.answer-questions-and-decide#check-items)).

## A problem was found late {#found-late}

Work that is reviewed more than once isn't searched from scratch every time, or it would never be finished. The first review looks for everything. The second checks the fixes, and must justify anything new it raises. From the third on, a review only confirms that earlier problems are fixed and that no fix broke something else.

Now and then a later review still comes across something serious that was there all along. It doesn't send the work round again by itself, and it isn't hidden from you:

- If it's critical, the work stops and your assistant asks you: **Fix it first** gives the work one more round, and **Go on as it is** records the problem as a risk you accepted.
- If it's serious but not critical, you see it with the next thing you're asked to approve. To have it fixed, turn that down and say what to fix. If nothing is left for you to approve, you're asked at once.
- Anything smaller is kept in the record of the work.

You can ask for a review to start over at any time, so that its next round looks for everything again. Do that when you want the work itself changed, or when Baton or the process caused the trouble, for example because the reviewer wasn't given what it needed. Say which it is: in the second case, what the review missed isn't counted against it. Starting over doesn't add rounds. If they're used up, your assistant asks about another round at the same time.

## Approved work isn't handed on {#approved-not-handed-on}

Work you approved is handed on as one set, all of it or none. If something stops that, the job stays open and `baton status` says why. Usually the work changed after it was checked, or another job handed on a newer version first: the work is checked and put to you again. If a file is where the approved version belongs, you're asked to put that file back as it was, or to replace it with the approved version (**Replace it with the approved version**); keeping both is not offered, because other work would then get something you didn't approve.

If you turn a draft down, the work goes back to be redone, as the process sets out, and nothing is handed on. If you stop the job (`baton abandon`), the draft is saved and its files are put back to the version you last accepted, unless someone handed on a newer version meanwhile or the work may still be writing them; then they're left as they are and Baton tells you why. `baton documents` lists saved drafts; to pick one up again, or to drop it:

```baton
baton recovery draft:<run>/<role> restore --note "<why>"
baton recovery draft:<run>/<role> discard --note "<why>"
```

Restoring puts the draft back in place as work for the next job to check again; it isn't approved by being restored. When two jobs update the same record and one is handed on first, the other merges its changes into the newer version and is checked again before it's handed on, so neither update is lost.

If Baton stopped part way through, for example because the computer went off, the next command finishes the hand-over. Nothing is handed on twice, nobody is asked again, and a file someone changed since is never written over.

## Still stuck {#still-stuck}

Ask your assistant: it can read Baton's record of what happened. Or search the manual: [using the manual](user.using-the-manual#here-now).
