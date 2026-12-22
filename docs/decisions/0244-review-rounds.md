---
id: "0244"
title: "Review rounds: the first finds everything, the second justifies anything new, later ones only confirm; every miss is a quality hit"
status: accepted
date: 2026-12-21
source: 'Owner, 2026-12-21: "1-concur, but if it was simply missed in an earlier review it becomes a hit for quality so it can be tracked for process improvement. 2-concur. 3-concur. 4-concur except for 1 above. 5-concur. These are really only for steady-state runs, meaning that baton or the recipe didn''t cause issues. I expect the bugs to be worked out over time, and these rules will be fine. Until then I can always ask to restart a''la #5"'
sections: ["§7.1", "§9.2", "§12.4"]
---

# 0244. Review rounds: the first finds everything, the second justifies anything new, later ones only confirm; every miss is a quality hit

## Context

Reviewers reported something new in almost every round, and nothing asked why or counted it. The evidence and the five questions put to the owner are in [2026-12-review-rounds](../changes/2026-12-review-rounds.md).

## Decision

1. **A problem missed until round 3 or later** does not send the work back by itself. A `high` one is shown at the owner's next approval; a `critical` one stops and asks at once. The owner may allow one more round. A problem that was simply missed in an earlier review is always recorded as a quality hit, for process improvement.
2. **Damage done by a fix** may block in any round, when the finding names the earlier finding whose fix caused it.
3. **No fixed number** of new findings in round 2. A missed finding blocks there only if it is justified and at a blocking severity.
4. **Improvement cases.** Every miss is tracked (item 1), with no threshold. A case opens at three blocking misses in one run, or at any in two runs of the same review step. Misses do not yet affect which model is chosen.
5. **Starting over at round 1** happens only when the owner asks for it. Extra rounds the owner allows stay confirm-only.
6. **Steady state.** The rules are meant for runs where neither Baton nor the recipe caused the trouble. Where one did, the owner asks for the review to start over.
