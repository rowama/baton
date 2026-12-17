---
id: "0237"
title: "At most one full-suite run at a time; only the last slice of a change must have one"
status: accepted
date: 2026-12-17
source: 'Owner, 2026-12-17: "Before running full suite, make sure it''s not already running. Also, an adjusted rule for all but the final slice: if you can''t run the full suite for a slice skip it, otherwise only the final slice must have the full suite run, but in no occasion do more than one run of the full suite at a time."'
sections: ["§17.1"]
---

# 0237. At most one full-suite run at a time; only the last slice of a change must have one

## Context

Decision [0092](0092-two-tier-test-gate.md) started a background full run after every slice commit. On the owner's machine (WSL, 15 GB) agents started these runs while earlier ones were still going. On 2026-12-16 three overlapping runs ran out of memory and produced spurious red results. On 2026-12-17 overlapping runs crashed the machine. `tools/testrun.py start` refused only a second run of the same commit, so nothing stopped overlapping runs of different commits.

## Decision

1. **Never more than one full-suite run at a time**, however it is started: a background run (`tools/testrun.py start`) or the suite run by hand (`pytest -n auto`). Before starting one, check that none is going: `tools/testrun.py status` shows no `RUNNING` record and no other full `pytest` run is going.
2. **The runner enforces it for background runs.** `tools/testrun.py start` refuses, and exits 3, while any run in the ledger is still going (a run whose process has died is `lost` and does not block). A short lock file in the ledger holds a second `start` off between the check and the new run's record. `--force` never starts a run beside one that is going.
3. **Slices other than the last: the full run is optional.** If one can be started (none is going), start it after the slice commit as before. If one is going, skip it for that slice: don't queue it or wait for it. The quick gate still gates every slice commit.
4. **The last slice and the finish commit still need a green full run** of their exact SHA (0092, AGENTS.md *Finishing a change*), started once any earlier run has ended.
5. A red result from a run that overlapped another run is suspect: rerun the failing tests alone before fixing anything.

This amends the per-slice background run of 0092. The rest of 0092 stands.
