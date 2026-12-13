---
id: "0216"
title: "The recipe explorer uses a process map and opens recipes from the local Baton catalog or GitHub"
status: accepted
date: 2026-12-13
source: 'Owner, 2026-12-13, choosing the process map mockup and requesting Open from the local Baton catalog or a GitHub repository.'
sections: ["§13.9"]
---

# 0216. The recipe explorer uses a process map and opens recipes from the local Baton catalog or GitHub

## Context

The owner tried a process map, an expandable outline and a scenario comparison using recipe-builder v19. The process map felt the most comfortable and intuitive. An explorer also needs a way to choose the recipe before reading it.

## Decision

The proposed Recipes tab opens onto a process map. An owner can expand a group, inspect one step down to its exact details, and roll back up to the overview. **Open recipe** offers both the local Baton catalog and a GitHub repository. [The change proposal](../changes/2026-12-recipe-explorer.md) carries the design and acceptance criteria.
