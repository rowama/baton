---
id: "0221"
title: "Recipe builder's profile recommends small programs when a process mostly waits, as it does for rule-like work"
status: accepted
date: 2026-12-13
source: 'Owner, 2026-12-13, on whether profile should recommend software: simple when a process mostly waits: "I concur with the answers on your two questions."'
sections: ["§5.7"]
---

# 0221. Recipe builder's profile recommends small programs when a process mostly waits, as it does for rule-like work

## Context

A waiting stage needs a small program as its check (Decision [0219](0219-builder-waiting-stages-details.md), item 1), so recipe builder designs one only when the owner allows programs. `profile` recommends that ceiling, and Decision [0162](0162-builder-step-design-details.md), item 7, has it recommend `simple` for rule-like work (calculating, converting, matching, recording) and otherwise `none`. A process that mostly waits could be recommended `none`, and every wait would become a person's job to notice.

## Decision

`profile` recommends `software: simple` when the idea shows rule-like work **or when the process mostly waits for things outside it**, and otherwise `none`. This extends Decision 0162, item 7. The reason says what the process waits for. The owner still approves either way. Waiting alone is no reason to recommend `engineered`, which asks more of the owner.
