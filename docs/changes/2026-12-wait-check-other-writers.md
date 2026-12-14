---
id: 2026-12-wait-check-other-writers
title: "A waiting step's check is not blamed for files that something else changed while it ran"
status: user-testing
level: standard
decisions: ["0165", "0219", "0220"]
touches: [design/runtime.md, design/workers.md]
manual: [user/waiting-for-something.md, admin/scheduling-checks.md, reference/diagnostics.md]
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

Approved by the owner, 2026-12-13 ("Yes. Build it."). The one open question is settled by Decision [0220](../decisions/0220-wait-check-sees-files-change.md).

### Shape

- **A check that sees a difference counts as a failed check.** Its result is thrown away, met or not, and it is counted in `.baton/cache/waits.json` with the failed checks, with the changed files as its reason. The step keeps waiting. A check that sees no difference and reports met or not met sets the count back to zero, as now.
- **One count, not two.** A check that fails once and sees files change twice has given no usable answer three times in a row, which is what the owner needs to hear.
- **The third in a row goes to the owner,** with what the third one found: `workspace_modified` and the files if it saw a difference, or the failure as now.
- **The first check, made when the step is dispatched, is treated the same:** the wait starts with the count at one, even if the check found its condition met. `wait_started` records the files (`changed`), so the step's record doesn't say the condition was not met. A first check that *fails* is an ordinary program failure, as now.
- **The price of a discarded "met"** is that the work goes on one check later. If the deadline passes first, the owner is asked as at any deadline, and *keep waiting* checks again at once.
- **What stays:** Baton doesn't undo the change to the files. Every other `read` or `none` step goes to the owner on the first difference. Something that writes during three checks in a row is still blamed on the check.

### Doc edits

- `design/runtime.md` §8.1, §8.2, §8.7, §8.8: a check that sees a difference is counted as a failed check; the third in a row escalates; `wait_started` may carry `changed`.
- `design/workers.md` §6.3: the rule for `read` and `none` steps names this exception.

### Manual edits

- `manual/user/waiting-for-something.md`: the sentence on checks that keep failing also covers a check during which files changed, and says it may have been someone else's work.
- `manual/admin/scheduling-checks.md`: what counts as a failed check.
- `manual/reference/diagnostics.md` (from `manual/reference-notes.yaml`): `waits.check_failed`.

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

### Slice 1: a check that sees files change is run again

- **Commit:** `2026-12-wait-check-other-writers: A check that sees files change is run again`
- **Summary:** a waiting step's check during which the project's files changed gives no usable answer, met or not. It is counted with the failed checks and the step keeps waiting; the third in a row goes to the owner, naming the files. The first check, at dispatch, starts the wait with the count at one, its answer removed so `submit` can't take it in. Messages say the files changed "by the check or by something else", since Baton can't tell.
- **Found on the way:** after a first check whose answer was thrown away, the step's record and `dispatch` would still have said the condition was not met. `wait_started` now records the files (`changed`) and both read it.
- **Tests:** `tests/test_waiting_steps.py`: one such check leaves the step waiting and the next takes the result in; the first check, met and not met; a check that writes every time reaches the owner at the third, and *try again* waits again; one count shared with ordinary failures.
- **Docs:** `runtime.md` §8.1, §8.2, §8.7, §8.8; `workers.md` §6.3. **Manual:** as listed above.
- **Accepted:** not yet; the owner has not tried it.
