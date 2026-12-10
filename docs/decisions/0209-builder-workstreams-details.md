---
id: "0209"
title: "Builder workstream details: records are designed and approved in design, builder-continuity is superseded once this lands, and the software recipe's records become optional"
status: accepted
date: 2026-12-09
source: 'Owner, 2026-12-09, answering change 2026-12-builder-workstreams'' open questions Q1-Q3 in one batch with 2026-12-workstreams and 2026-12-bundles: "Accept all as suggested." Owner, 2026-12-09, on the Request and Design (including a workstream pinning an optional recipe version, `default` as a recommendation only, and the rubric-content check moved to recipe-builder''s audit): "I accept both, however only record the approvals."'
sections: ["§5.7"]
---

# 0209. Builder workstream details: records are designed and approved in design, builder-continuity is superseded once this lands, and the software recipe's records become optional

## Context

Change [2026-12-builder-workstreams](../changes/2026-12-builder-workstreams.md) replaces the profile's continuity classification (Decision [0203](0203-builder-continuity-details.md) Q1) with records the recipe offers (Decision [0205](0205-records-selected-per-workstream.md)). It raised three questions.

## Decision

- **Q1. Where records are discovered.** `profile` notes signs that work may carry forward or be exchanged, as a reason, not a question. `design` designs the records and their defaults, and the owner reviews them in `design`'s approval, with a short brief per record. *Amends 0203 Q1:* continuity is no longer asked at profile.
- **Q2. Builder-continuity.** Change [2026-12-builder-continuity](../changes/2026-12-builder-continuity.md) stays on hold until this change is accepted, then becomes `abandoned`, superseded by this change, which carries forward its design and generation of records.
- **Q3. The software recipe.** Once this change and 2026-12-workstreams are done, the software recipe's architecture and decisions records become optional, active by default for maintained work, through a follow-up builder run or a reviewed edit logged in change 2026-11-software-recipe.

The owner also approved change 2026-12-builder-workstreams's Request and Design as written (2026-12-09).
