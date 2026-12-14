---
id: 2026-12-wait-check-other-writers
title: "A waiting step's check is not blamed for files that something else changed while it ran"
status: proposed
level: standard
decisions: ["0165", "0219", "0220"]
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

## Design

The owner's answer to the one open question is Decision [0220](../decisions/0220-wait-check-sees-files-change.md).

### Shape

- **A check that sees a difference counts as a failed check.** Its result is thrown away, met or not, and it is counted in `.baton/cache/waits.json` with the failed checks, with the changed files as its reason. The step keeps waiting. A check that sees no difference and reports met or not met sets the count back to zero, as now.
- **One count, not two.** A check that fails once and sees files change twice has given no usable answer three times in a row, which is what the owner needs to hear.
- **The third in a row goes to the owner,** with what the third one found: `workspace_modified` and the files if it saw a difference, or the failure as now.
- **The first check, made when the step is dispatched, is treated the same:** the wait starts with the count at one, even if the check found its condition met.
- **The price of a discarded "met"** is that the work goes on one check later. If the deadline passes first, the owner is asked as at any deadline, and *keep waiting* checks again at once.
- **What stays:** Baton doesn't undo the change to the files. Every other `read` or `none` step goes to the owner on the first difference. Something that writes during three checks in a row is still blamed on the check.

### Doc edits

- `design/runtime.md` §8.7: a check that sees a difference is counted as a failed check; the third in a row escalates.
- `design/workers.md` §6.3: the rule for `read` and `none` steps names this exception.

### Manual edits

- `manual/user/waiting-for-something.md`: the sentence on checks that keep failing also covers a check during which files changed, and says it may have been someone else's work.

### Decisions

- [0165](../decisions/0165-waiting-steps-details.md) (accepted), item 2: three failed checks in a row go to the owner.
- [0219](../decisions/0219-builder-waiting-stages-details.md) (accepted), item 8: this is a change of its own.
- [0220](../decisions/0220-wait-check-sees-files-change.md) (new): run it again, and ask after three in a row.

## Plan

### Slice 1: a check that sees files change is run again

- **Outcome:** someone else's save during a check no longer ends a wait, and a check that writes is still caught.
- **Criteria:** a file changed by something else during one check leaves the step waiting, and the next check takes the result in (1); the same at the first check, on dispatch (1); a check that writes every time reaches the owner at the third, with the files named (2); the manual (3).
- **Effort:** S

## Log
