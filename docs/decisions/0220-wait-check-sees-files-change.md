---
id: "0220"
title: "A waiting step's check that sees the project's files change is run again at the next check, and goes to the owner only after three in a row"
status: accepted
date: 2026-12-13
source: 'Owner, 2026-12-13, on the open question of change 2026-12-wait-check-other-writers: "I concur with the answers on your two questions."'
sections: ["§6.3", "§8.7"]
---

# 0220. A waiting step's check that sees the project's files change is run again at the next check, and goes to the owner only after three in a row

## Context

Baton compares the project's files before and after every `read` or `none` step, and a difference goes to the owner at once (`workspace_modified`, §6.3). It can't tell who made the change. A waiting step's check runs again and again, for weeks, while the owner and other runs write files, so sooner or later it is blamed for someone else's work and its wait ends. Change [2026-12-wait-check-other-writers](../changes/2026-12-wait-check-other-writers.md) asked how to tell such a change apart from the check's own.

## Decision

A check that sees a difference keeps nothing from that run and is run again at the next check. Only a check that sees one several times in a row goes to the owner, as three failed checks do (Decision [0165](0165-waiting-steps-details.md), item 2).

A check that writes does so every time, and other writers rarely line up with several checks in a row. The cost, accepted: a check that does write may do so a few times before it is caught. Other `read` and `none` steps keep the rule as it is.
