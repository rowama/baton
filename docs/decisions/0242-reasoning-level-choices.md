---
id: "0242"
title: "A step's reasoning level is low, medium, high or max; a step that names none gets medium; an owner's retry may ask for more thinking"
status: accepted
date: 2026-12-20
source: 'change 2026-12-reasoning-effort (owner, 2026-12-20: concurred with the suggestions, except "3. medium" and "7. a retry decision that makes it to owner (e.g., at limit asking for one more try) should offer the choice to try harder")'
sections: ["§5.2", "§6.3", "§8.4", "§8.5", "§13.8"]
---

# 0242. A step's reasoning level is low, medium, high or max; a step that names none gets medium; an owner's retry may ask for more thinking

## Context

Decision [0240](0240-model-reasoning-effort.md) lets a recipe step choose how hard its model thinks. Seven questions about how remained.

## Decision

1. **The key is `reasoning`.** `effort` keeps its meaning, the time limit ([0009](0009-effort-bands.md)).
2. **The levels are `low`, `medium`, `high` and `max`.** `max` is the highest ordinary level the model offers. Codex's `ultra` and `persistent` are not used.
3. **A step that names no level gets `medium`**, on every machine and every kind of worker, whatever the CLI's own default or settings.
4. **A level does not change a model's tier.** Validation warns when a step asks for tier `strong` with reasoning `low`. The track record keeps the level each attempt ran at, as evidence for a later decision.
5. **No machine-wide cap.** A level set in an owner-written worker profile overrides the recipe's.
6. **The Director does not change the level.** It may tell the owner which level a step uses.
7. **When a decision to try again reaches the owner, it offers trying harder** as well as trying again as before: an escalated step, a group at its round limit, or work at a correction limit. Automatic retries keep the step's level.
