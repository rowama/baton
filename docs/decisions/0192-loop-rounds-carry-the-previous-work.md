---
id: "0192"
title: "In a review loop, a step that runs again receives its own previous round's accepted result, automatically, and amends it"
status: accepted
date: 2026-12-03
source: 'Owner, 2026-12-03, on the recipe-builder run r_20261119_ee96 (issue 2026-12-03-design-rounds-do-not-receive-the-previous-design): "Go ahead with your recommended change compositions and approach for automatic output feed."'
sections: ["§5.2", "§7.1", "§8.5"]
---

# 0192. In a review loop, a step that runs again receives its own previous round's accepted result, automatically, and amends it

## Context

A `repeat_until` group passes the previous round's findings forward (`group.previous_iteration.findings`, §5.2) but not the work they are about. In run `r_20261119_ee96` (`recipe-builder@7`), round 5 of the shape loop's design step received the audit's findings but not the design they named. It rebuilt the design from scratch. The audit then reopened four settled findings and raised seven new ones in parts the previous round had not been faulted on.

The fix could be a recipe input (each recipe opts in) or built into Baton. A recipe input reaches only runs on a new recipe version: the run that found the bug is pinned to `@7`. A revision (§8.9) already hands a step its previous accepted result and tells it to change only what the reason calls for, so a step that runs again in a loop is the same case.

## Decision

- Built into Baton, not opted into per recipe: when a `repeat_until` group starts a later round, a step that runs again in it receives its own accepted result from the previous round in its packet, with the instruction to start from it and change only what the open findings, gate reasons and the owner's answers call for.
- It applies to runs already in progress at their next packet build, whatever recipe version they are on.
- The details (which steps, the packet layout, how a reviewer may see it) are in decision [0193](0193-loop-rounds-details.md).
