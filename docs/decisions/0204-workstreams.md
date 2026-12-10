---
id: "0204"
title: "A workstream is the lasting identity of one body of work in a project; the Director speaks of it in the subject's own terms, a bundle's responsible workstream is its steward, and producer and consumer replace feeder"
status: accepted
date: 2026-12-09
source: 'Owner, 2026-12-08, in the discussion of docs/catchall/project-continuity-and-recipe-upgrades.md: "Workstream or worktrack is fine, but looking from the user perspective, Director needs to be free to use synomyms appropriate to the particular subject. So director could talk to user in terms of product, work package, software application, website, campaign, etc. Getting translated per project into "workstream" for the internal reference. And, I like producer and consumer for either side of the feeder concept." Owner, 2026-12-09, on the word for the responsible workstream (distinct from the owner, the person): "steward."'
sections: ["§2", "§5.1", "§13.8"]
---

# 0204. A workstream is the lasting identity of one body of work in a project; the Director speaks of it in the subject's own terms, a bundle's responsible workstream is its steward, and producer and consumer replace feeder

## Context

Owner testing of change [2026-12-builder-continuity](../changes/2026-12-builder-continuity.md) stopped at the profile's continuity question (terminal, feeder or continuing). *Feeder* reads as a producer, so it is ambiguous for a run that consumes, and whether work carries forward, consumes or produces combines in more ways than the labels express. The discussion that followed ([white paper](../catchall/project-continuity-and-recipe-upgrades.md), [response](../catchall/project-continuity-and-recipe-upgrades-response.md), [version 2](../catchall/project-continuity-and-recipe-upgrades-v2.md)) found that these are properties of how a project uses a recipe. That needs an identity Baton lacks: a recipe is too broad (firmware and a companion app can share one), a run too narrow (it lasts one job).

## Decision

1. **Workstream.** A workstream is the lasting identity of one body of work within a project, such as a device's firmware, its companion app, a book or a recurring event series. A recipe can serve several workstreams. Each run belongs to one workstream. The workstream holds the recipe version approved for it, the records it maintains, supplies and reads, and where those records live. A standalone job has an implicit workstream that nobody names or configures.
2. **Internal name only.** *Workstream* is the name in the design, the code and the records. The Director speaks of a workstream in the subject's own terms for the project (product, application, website, work package, campaign, series) and translates internally. The owner never has to learn the word.
3. **Steward.** A workstream responsible for a record, in particular the one workstream that may write a bundle (Decision [0207](0207-bundles.md)), is its **steward**. *Owner* stays the person.
4. **Producer and consumer** name the two sides of a handoff. *Feeder* is retired from new design and from what the owner reads. *Terminal* and *continuing* remain only as descriptions Baton derives (Decision [0205](0205-records-selected-per-workstream.md)).

The mechanics are change [2026-12-workstreams](../changes/2026-12-workstreams.md).
