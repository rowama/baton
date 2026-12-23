---
id: "0245"
title: "Building recipes is a body of work of its own, one per project, set up when the builder is added"
status: accepted
date: 2026-12-22
source: 'Owner, 2026-12-22, answering question 1 of change 2026-12-builder-successor: "It makes sense that building a recipe should be it''s own body of work."'
sections: ["§5.7", "§8.6", "§8.9", "§13.8"]
---

# 0245. Building recipes is a body of work of its own, one per project, set up when the builder is added

## Context

`recipe-builder@24` keeps a project's accepted drafts (`recipes/drafts/`) as a bundle, so that a new build can start from the previous accepted version and be compared with it. A bundle's steward is a named body of work ([0212](0212-bundle-mechanics.md) B2), so `start recipe-builder` without one is refused.

Earlier versions needed none. The builder dates from 2026-11-09, a month before workstreams and bundles (2026-12-09 and 10). Its drafts stayed plain files that no record tracked, and later versions learned to design such records for other processes without using one themselves.

## Decision

1. Each project that builds recipes has one named body of work for it. The Director sets it up as part of the confirmation that adds the builder, in the owner's terms, and starts every later build there. The owner is not asked a separate question.
2. No new mechanism: this uses `workstream set` and `start --workstream` as they are.
3. The bundle's one-writer rule ([0210](0210-bundles-details.md) Q3) applies within one project only. Two builds there can be understood, researched and designed at the same time; the second waits when it is about to write its draft, until the first is finished or abandoned. Builds in different projects never wait for each other, so an owner who gives each recipe its own repository never meets this.
