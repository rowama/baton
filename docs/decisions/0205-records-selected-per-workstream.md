---
id: "0205"
title: "A recipe offers the records it can keep, supply or read; each workstream selects which are active; continuity is derived, not declared; and work done only for a record is conditioned on it"
status: accepted
date: 2026-12-09
source: 'Owner, 2026-12-08, on the assessment of docs/catchall/project-continuity-and-recipe-upgrades.md: on conditioning work on a record, "for: <role> seems like a good solution"; on switching continuity on late through adoption, "concur"; on deriving continuity from active records, "If i understand correctly, this is a good direction"; on amending Decision 0195 and the proposed sequence, "Concur.  Also, concur on the second half." Owner, 2026-12-09, on the review of version 2: record-specific checks are separate gates, "concur".'
sections: ["§5.1", "§5.3", "§5.5", "§5.7", "§8.6"]
---

# 0205. A recipe offers the records it can keep, supply or read; each workstream selects which are active; continuity is derived, not declared; and work done only for a record is conditioned on it

## Context

Decision [0195](0195-continuity-and-handoff.md) item 1 makes continuity a characterization of a process: the recipe declares `terminal`, `feeder` or `continuing`, and recipe-builder asks the owner for it while building the recipe. A continuing recipe used for a one-time job still owes its standing records, and a recipe cannot express "maintains its decisions, consumes a specification, supplies a protocol" for one project and "consumes the protocol, keeps nothing" for another. Three independent questions describe a use precisely: what must the next job inherit, what does this job need from elsewhere, and what must it supply for other work.

## Decision

1. **Amends 0195 item 1.** Continuity is a property of a workstream's use of a recipe (Decision [0204](0204-workstreams.md)), not of the recipe. The rest of 0195 and Decision [0196](0196-handoff-contract-details.md) stand: Baton enforces a handoff's shape, the recipe enforces its truth, the concurrency strategies, living documents at fixed paths.
2. **Recipes offer records.** A recipe declares each record it can maintain, consume or supply, with its meaning, producer, checks, concurrency and how it is first established. Recipe-builder still designs all of this at design time. A record may be **intrinsic** (always required, such as the study an assessment assesses) or **optional**, with a default the Director can recommend.
3. **Workstreams select them.** Each workstream activates the optional records that apply to it. An **inactive** record is owed by no one and costs nothing. A **missing** active record must be established, waited for or explained. Once active, an optional record is as binding as an intrinsic one.
4. **Continuity is derived.** A workstream is *continuing* when it has an active standing record, a *producer* when it has an active output others may bind, a *consumer* when it binds an input. These are descriptions Baton shows, not settings anyone declares. A promised output is an obligation even before its first consumer binds it. Repetition alone implies no continuity.
5. **Work done only for a record is conditioned on it** (`for: <role>`, spelling settled in design). The condition attaches to the part that depends on the record, never to shared work: a review of behavior is not switched off with the architecture record. A record-specific truth check is a separate gate conditioned on the record; one reviewer can still answer both.
6. **Independent switches.** Records are activated independently, with declared dependencies (`requires:`) where one cannot exist without another. Each record brings everything it needs. There are no named presets of records.
7. **Switching on late is cheap.** When one-time work becomes maintained work, an existing accepted deliverable is adopted as a standing record's first version (0196, Q6). New workstreams start with optional records inactive.

The mechanics are change [2026-12-workstreams](../changes/2026-12-workstreams.md); recipe-builder's part is change [2026-12-builder-workstreams](../changes/2026-12-builder-workstreams.md).
