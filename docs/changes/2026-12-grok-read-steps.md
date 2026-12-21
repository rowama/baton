---
id: 2026-12-grok-read-steps
title: "Grok Build finishes reviews: read steps can run any command inside its sandbox, and a model at capacity is not the owner's problem"
status: done
level: standard
decisions: ["0114", "0239", "0243"]
touches: [design/workers.md, design/runtime.md, design/layouts.md]
manual: [admin/network-and-security.md, admin/accounts-and-costs.md, admin/files-and-paths.md]
---

# Grok Build finishes reviews: read steps can run any command inside its sandbox, and a model at capacity is not the owner's problem

## Request

### Problem

The owner's first real step on Grok Build, a review in run `r_20261215_e9b8` (`generate~review`), failed twice on 2026-12-21:

- **Attempt 6** ended after 3 turns with `Error: resource-exhausted: The model is currently at capacity due to high demand. Please try again in a f…`. Baton had no signal for it, so the step escalated and the owner had to decide.
- **Attempt 7** ran 33 good turns, then tried `git diff --no-index …; echo LEDGER_EXIT:$?`. Grok's headless mode ends the whole run at a call that needs approval, so the review was lost.

### Acceptance criteria

1. A Grok Build read step can run chained and arbitrary shell commands without the run ending.
2. Its commands cannot write outside the project, the temp folders and `~/.grok` (Linux, macOS), and `git push` and `git commit` are refused without ending the run.
3. Full approval is never lost to the sandbox flag: it is not passed on Windows. A machine that cannot apply the sandbox is reported as `platform` / `sandbox_unavailable`.
4. None and write steps keep their args.
5. xAI's capacity message is classified `platform` / `at_capacity`: the attempt is not counted, no incident opens, the worker is left out for 15 minutes, and the step is ready for the next eligible worker, or escalates when there is none.
6. `eligible` says a worker's model was at capacity, not that its quota is used up; a quota entry is kept beside it.

## Design

### Doc edits

- `design/workers.md` §6.3: Grok Build's read args and why; the `sandbox_unavailable` and `at_capacity` signals.
- `design/runtime.md` §8.8: `at_capacity`.
- `design/layouts.md` §4.4: what `quota.yaml` holds.

### Manual edits

- `manual/admin/network-and-security.md`: what a helper can do on a step that only reads, and which assistants are sandboxed there.
- `manual/admin/accounts-and-costs.md`, `manual/admin/files-and-paths.md`: a model at capacity is left out for 15 minutes.

### Decisions

- [0243](../decisions/0243-grok-read-steps-and-capacity.md) (new, accepted): both rules. It amends 0239, item 3, for Grok Build.

## Plan

### Read steps run any command, sandboxed

- **Outcome:** a review on Grok Build is not lost to a shell command.
- **Criteria:** 1 to 4
- **Effort:** S

### A model at capacity re-routes

- **Outcome:** a busy model costs the owner nothing.
- **Criteria:** 5 and 6
- **Effort:** S

## Log

### Read steps run any command, sandboxed

- **Commit:** 2026-12-grok-read-steps: Slice 1, read steps run any command, sandboxed
- **Summary:** The `grok_build` preset's read args are `--permission-mode bypassPermissions --sandbox workspace` and `--deny` rules for `git push` and `git commit`; no sandbox flag on Windows. New signal `sandbox_unavailable`, from the message in Grok's sandbox guide.
- **Checked on the real CLI** (`grok` 1.0.116, WSL, 2026-12-21, throwaway repositories): with these args a chained `git diff …; echo …:$?` ran; writes to the home folder and to a sibling folder on `/mnt/d` were refused; `echo hi; git push …` and `git status && git commit …` were refused and the run went on; the result file was written. With the old args, with `echo` allowed, and in `dontAsk` mode, the chained command ended the run.
- **Not checked:** Windows and macOS (from Grok's documentation), and a machine that cannot apply the sandbox.
- **Tests:** the args per mode; the new signal.
- **Review:** clean
- **Accepted:** yes (owner, 2026-12-21), after two real reviews on Grok Build passed in run `r_20261215_e9b8` (`generate~review` attempts 8 and 9)

### A model at capacity re-routes

- **Commit:** 2026-12-grok-read-steps: Slice 2, a model at capacity re-routes
- **Summary:** New signal `at_capacity`, from the error seen in `generate~review` attempt 6. `quota.py` keeps busy routes under their own key, `at_capacity`, for 15 minutes; `Project.profiles` attaches them and routing gives the reason. The engine's quota path (`_route_unavailable`) serves both. A capability check that meets a busy model waits and tries again, as for a rate limit.
- **Not covered:** the other CLIs' busy messages, since none has been seen.
- **Tests:** the message classified; the record and its expiry beside a quota entry; a dispatch that re-routes with the attempt not counted and no incident.
- **Review:** clean
- **Accepted:** yes (owner, 2026-12-21), after two real reviews on Grok Build passed in run `r_20261215_e9b8` (`generate~review` attempts 8 and 9)
