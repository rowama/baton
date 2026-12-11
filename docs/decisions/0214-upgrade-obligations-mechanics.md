---
id: "0214"
title: "Upgrade obligation mechanics: unstated reads read format 1, a same-format schema change needs no decision, unnamed runs count when they owe something, workstream set asks before adopting, an older format is decided by abandon or waive, and the recipe builder designs renames and formats"
status: proposed
date: 2026-12-10
source: 'Raised while writing the Design of change 2026-12-upgrade-obligations, 2026-12-10 (questions U1-U6), for the owner to decide with the Design.'
sections: ["§5.1", "§5.7", "§9", "§13.1", "§14.2"]
---

# 0214. Upgrade obligation mechanics: unstated reads read format 1, a same-format schema change needs no decision, unnamed runs count when they owe something, workstream set asks before adopting, an older format is decided by abandon or waive, and the recipe builder designs renames and formats

## Context

Decision [0213](0213-upgrade-obligations-details.md) settles the direction of change [2026-12-upgrade-obligations](../changes/2026-12-upgrade-obligations.md). Writing its Design raised six more questions, U1 to U6. The change doc lists each with its suggested answer and rationale.

## Decision

Proposed (the suggested answers, assumed until the owner decides):

- **U1.** An input role without `formats` reads its own output's format when it is a standing record, else `[1]`.
- **U2.** A schema change with the same `format` is shown as the author claiming compatibility and needs no decision.
- **U3.** At vendoring, the recipe's implicit workstreams count when they have an active run or an established standing record.
- **U4.** `workstream set` and `workstream confirm` that change a recipe version return `needs_owner` with the report when an obligation changes, and the change is made with `--approved`.
- **U5.** A run publishing an older format than the latest accepted fails the implicit `record_format` gate and escalates; the owner abandons the run or waives with their words.
- **U6.** The recipe builder (recipe-builder@18) designs renames and format changes when it revises a recipe, in this change.
