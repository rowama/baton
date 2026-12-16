---
id: "0231"
title: "Which returns, resets, extensions and recovery attempts Baton may authorize"
status: accepted
date: 2026-12-16
source: "Owner, 2026-12-16, “Agree with all nine”, approving the recommendations for questions 1 through 4."
sections: ["§5.4", "§8.5", "§8.8", "§8.9", "§13.8"]
---

# 0231. Which returns, resets, extensions and recovery attempts Baton may authorize

## Context

A normal correction, a new instruction and an interrupted attempt can all lead to the same step running again. The owner needs predictable limits without having to approve every routine return.

See [the change proposal](../changes/2026-12-bounded-corrections.md).

## Decision

**Q1. When can a return proceed without asking?** Allow an ordinary return to a single earlier step or group entry declared by the recipe. Ask when the destination is ambiguous or repeating the work needs permission. Keep ad hoc revision owner-approved. Routine corrections can proceed like existing review rounds. Judgment, irreversible actions and new authority stay with the owner.

**Q2. When do counts reset?** Keep each subject's count for the run across revisions. Allow a new review allowance for fresh owner guidance only where the recipe declares that effect and the owner sees it. Preserve the separate owner send-back count. Otherwise changing the draft or switching the source of examples can erase the very limit meant to bound the work.

**Q3. What should an unqualified retry at a group limit grant?** Grant one additional round for a new decision, including on existing loops. Show the exact number for larger grants. Preserve previously recorded grants and reject a stale answer to a changed offer. Old recipes already use the singular wording. Reinterpreting past decisions would make replay disagree with work already done.

**Q4. When can Baton restart a worker on its own?** Let a recipe permit one restart after a confirmed crash or timeout with no result, only once the worker has stopped and repetition is safe. Escalate explicit failure and any doubt about side effects. Keep existing platform recovery safeguards. A lost response can follow a successful external action. Repeating it could duplicate a payment or submission.
