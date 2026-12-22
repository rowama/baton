---
id: 2026-12-one-full-run
title: "Never more than one full test-suite run at a time, and only a change's last slice must have one"
status: done
level: minor
decisions: ["0092", "0237"]
touches: [design/testing.md]
manual: "none: builder test tooling (tools/testrun.py, AGENTS.md); owners and administrators never see it"
---

# Never more than one full test-suite run at a time, and only a change's last slice must have one

## Request

### Problem

Agents started a background full-suite run (`tools/testrun.py start`) after every slice commit, as AGENTS.md and Decision 0092 asked, even while an earlier run was still going. The owner's machine (WSL, 15 GB) runs out of memory when full runs overlap. On 2026-12-16 three overlapping runs gave spurious red results. On 2026-12-17 they crashed the machine in the middle of a session. `start` refused only a second run of the *same* commit, so nothing stopped runs of different commits from overlapping. The owner asked for a standing rule (2026-12-17): check that no full run is going before starting one; for every slice but the last, skip the full run if it can't be run; only the last slice must have one; and never more than one run at a time.

### Acceptance criteria

- `tools/testrun.py start` refuses to start a run while any run in the ledger is still going, names that run, and exits 3; nothing is launched.
- A run whose process has died (`lost`) or that has finished does not block a new run.
- Two `start` calls cannot race past the check: a lock held between the check and the new run's record holds the second off; a stale lock (left by a `start` that died) does not block forever.
- `--force` never starts a second run beside one that is going; this commit's own run that is going is returned, not doubled.
- AGENTS.md and design §17.1 state the rule: one full run at a time, checked before starting; optional for slices other than the last, skipped when one is going; required for the last slice and the finish commit.

## Design

### Doc edits

- `design/testing.md` §17.1: the background full run is required only for a change's last slice and its finish commit; a new bullet *One full run at a time* gives the rule and how `start` enforces it.
- `AGENTS.md` *Every session* step 5 and *Doing a change*: check that no full run is going first; the per-slice run is optional and skipped when one is going; the last slice's run is required. *Finishing a change*: start the finish run once no other run is going.
- `docs/README.md`: decision 0237 in the decision list.

### Manual edits

- none: builder test tooling; owners and administrators never see it.

### Decisions

- 0237 (new, accepted): at most one full-suite run at a time; only the last slice of a change must have one. It amends 0092's per-slice background run.

## Plan

### Refuse a second full run, and relax the per-slice run

- **Outcome:** `start` never launches a full run beside one that is going, and AGENTS.md and §17.1 carry the owner's rule.
- **Criteria:**
  - every acceptance criterion above, demonstrated by `tests/test_testrun.py`
- **Effort:** S

## Log

### Refuse a second full run, and relax the per-slice run

- **Commit:** 2026-12-one-full-run: refuse a second full run, and relax the per-slice run
- **Summary:** `tools/testrun.py`: `running()` lists the ledger's runs still going; `start` takes a lock file (`start.lock` in the ledger, stale after 120 s) around its check and the new run's record, raises `RunGoing` while any run is going (or on `--force` beside this commit's own run), and returns this commit's own run that is going, or its green record, as before. The `start` command prints why it did not start and exits 3. Tests (`tests/test_testrun.py`, quick, with the launch faked): refused beside another commit's run with nothing launched; this commit's own run returned, and refused when forced; a lost run does not block and the lock is released; a held lock refuses until it is stale; the command's message and exit code. The runner's existing slow tests still pass.
- **Review:** clean
- **Accepted:** yes, 2026-12-22, the owner: "I have seen these in action and find them acceptable at this point"; full suite green on 4f3fc70 (3189 passed, 10 skipped) before the owner's trial
