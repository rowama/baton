---
id: "0248"
title: "The new recipe builder: its own script checks the reasoning level, its trial counts for the changes it really uses, and answers already on record are a separate proposal"
status: accepted
date: 2026-12-22
source: 'Owner, 2026-12-22, answering questions 4 to 6 of change 2026-12-builder-successor: "accept 0248 as suggested."'
sections: ["§5.7", "§5.9"]
---

# 0248. The new recipe builder: its own script checks the reasoning level, its trial counts for the changes it really uses, and answers already on record are a separate proposal

## Context

Change [2026-12-builder-successor](../changes/2026-12-builder-successor.md) raised six questions. The first three are [0245](0245-builder-body-of-work.md), [0246](0246-builder-ledger-location.md) and [0247](0247-skipped-deferred-records.md). These are the other three:

1. `recipe-builder@23` leaves checking a generated step's reasoning level to the package review, which many builds skip. The alternative to a script was the `conformance_check` program, which would reopen the contract and the 11 examples the owner approved.
2. 2026-12-builder-person-needs, 2026-12-builder-waiting-stages, 2026-12-builder-workstreams and 2026-12-example-guidance each wait for the owner to try them on an older version that `@24` replaces.
3. On 2026-12-19 (run `r_20261215_e9b8`) the owner kept the one-line confirmation of drafted examples for now, and asked to note a Baton update that accepts answers already on record. No change doc holds it.

## Decision

1. The builder's own `package_checks.py` checks it: a package whose AI step asks for a level other than the design's is refused. `conformance_check`, its contract and its examples stay as approved.
2. The owner's trial of `@24` also stands as the trial of whichever of those four changes it really uses. One it doesn't use stays in `user-testing`. The owner still accepts each.
3. Accepting answers already on record is a separate proposal, still to be written. It is not a condition of this change.
