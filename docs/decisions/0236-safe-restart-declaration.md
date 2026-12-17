---
id: "0236"
title: "How a recipe allows one safe restart, and which interruptions qualify"
status: accepted
date: 2026-12-17
source: 'Owner, 2026-12-17, answering three questions put during slice 6 of 2026-12-bounded-corrections: chose the recommended option for each ("restart: once", "Exit/timeout, clean tree", "No, not counted").'
sections: ["§5.4", "§8.8"]
---

# 0236. How a recipe allows one safe restart, and which interruptions qualify

## Context

Decision [0231](0231-correction-choices.md) Q4 lets a recipe permit one restart after a confirmed crash or timeout with no result, once the worker has stopped and repeating is safe. Decision [0235](0235-correction-limit-boundaries.md), item 4, attaches that restart to the interrupted occurrence and its pinned inputs. Neither said how a recipe declares it, which recorded interruptions qualify, or whether the restart spends one of the step's attempts.

## Decision

1. **Declaration.** A step allows it with `restart: once`. This is the author's assurance that running the step again from the same packet is safe. No other value is accepted.
2. **What qualifies.** The supervisor saw the worker stop without a `result.json`: it exited, or Baton stopped it at its time limit. The working tree is unchanged. The failure is one a restart can help with: no reason Baton can name (`unknown`), a killed worker (`killed`, `out_of_memory`), or a timeout. Platform failures that need a fix (a missing executable, auth, sandbox, network, disk) and configuration problems keep their incident or owner path. So do a dead supervisor (what the worker did is unknown), a changed working tree, and every delivered result (an explicit failure, blocked questions, a malformed result or a valid rejection).
3. **Attempts.** The restart does not spend one of the step's attempts. It is recovery, not a failed try at the work, so the attempt limit, the restart allowance and the correction limits stay independent.

The occurrence is the step path, the hashes of its pinned packet inputs and the revisions of the step: a revision (a declared correction's included) asks for new work, which may be restarted once on its own. A second interruption of the same occurrence escalates to the owner (`interrupted_again`), timeouts included.
