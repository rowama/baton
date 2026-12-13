---
id: 2026-12-wait-check-other-writers
title: "A waiting step's check is not blamed for files that something else changed while it ran"
status: proposed
level: standard
decisions: ["0165", "0219"]
touches: [design/runtime.md, design/workers.md]
manual: [user/waiting-for-something.md]
---

# A waiting step's check is not blamed for files that something else changed while it ran

## Request

### Problem

Baton compares the project's files before and after every `read` or `none` step, and a difference stops the step for the owner (`workspace_modified`, §6.3, §9.1). A waiting step's check is held to the same rule each time it runs (`Api._run_check`, §8.7). The comparison can't tell who made the change. A step that only reads does not wait for the workspace lock (§8.9), so a check can run while another run's worker, or the owner, is writing files. The check is then blamed and its wait ends in an escalation.

For an ordinary step this is one short window. A scheduled check opens that window again every few minutes for weeks, and the report a wait is for may itself be saved in it. Found while preparing [2026-12-builder-waiting-stages](2026-12-builder-waiting-stages.md) and reproduced on 2026-12-13: a file written by something else while `waits check` ran a three-second check escalated the step, with "backtest may not change the working tree, but it changed: notes.txt" (Decision [0219](../decisions/0219-builder-waiting-stages-details.md), item 8).

### Acceptance criteria

1. A file changed by something else while a waiting step's check runs does not end the wait.
2. A check that itself changes the project's files is still caught.
3. What the owner reads about a waiting part stays true.

### Open questions

1. **How is a change told apart from the check's own?** *Suggested:* a check that sees a difference keeps nothing from that run and is simply run again at the next check; only a check that sees one several times in a row goes to the owner, as three failed checks do. *Rationale:* Baton can't see who wrote a file, but a check that writes does so every time, and other writers rarely line up with several checks. The cost is that a check that does write may do so a few times before it is caught.

## Design

After the owner's answer.

## Plan

One slice, set out once the open question is answered.

## Log
