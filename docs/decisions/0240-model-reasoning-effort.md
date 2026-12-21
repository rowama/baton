---
id: "0240"
title: "The recipe step chooses its model's reasoning effort, in a change of its own; until then Antigravity runs at high"
status: accepted
date: 2026-12-20
source: 'change 2026-12-harness-landscape (owner, 2026-12-20: "Isn''t effort level a recipe step parameter/decision?"; and "I concur" to the suggestion)'
sections: ["§5.2", "§6.3"]
---

# 0240. The recipe step chooses its model's reasoning effort, in a change of its own; until then Antigravity runs at high

## Context

A step's `effort` (S, M, L) sets only its time limit (§8.7; Decision [0009](0009-effort-bands.md)). Nothing in Baton sets how hard a model thinks: Claude Code and Codex run at their own defaults. Antigravity forces the question, because each of its model names includes an effort (`gemini-4-hydrogen-low` to `-xhigh`).

The owner expects this to be the recipe step's choice.

Building it affects every adapter, the recipe format, recipe builder and model tiers, which rest on scores measured at a given effort.

## Decision

1. The recipe step chooses how hard its model thinks, at a model-neutral level that each adapter maps to its CLI or API.
2. It is built as its own change, `2026-12-reasoning-effort`, which settles the key's name, its levels and what an undeclared step gets.
3. Until then, Antigravity profiles use the `-high` model names. The other workers keep their own defaults.
