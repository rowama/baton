---
id: "0247"
title: "A deferred record whose whole job is skipped is recorded as unchanged; the fault is fixed with the new recipe builder"
status: accepted
date: 2026-12-22
source: 'Owner, 2026-12-22, answering question 3 of change 2026-12-builder-successor: "concur."'
sections: ["§8.2", "§8.7", "§10.4"]
---

# 0247. A deferred record whose whole job is skipped is recorded as unchanged; the fault is fixed with the new recipe builder

## Context

[0238](0238-record-acceptance-details.md), item 3, says a wholly skipped job follows [0196](0196-handoff-contract-details.md), where a skipped producer counts as unchanged (Q9). The runtime doesn't do this for a record with `accept`: `acceptance.accept_due` acts only when the accepting step passed. A run whose ratings skip that step and the producers stays `active` with nothing to do. `recipe-builder@24` meets it on its quick path.

## Decision

1. When a set's accepting step and every producer in the set are skipped, the runtime records `output_unchanged {reason: skipped}` for each member, and the run can complete. A set with a producer that ran is judged as before.
2. The fix is the first slice of change 2026-12-builder-successor, not a change of its own. The Log of 2026-12-record-acceptance, still in `user-testing`, points to it.
