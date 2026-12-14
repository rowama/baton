---
id: "0223"
title: "Recipe explorer after the first trial: lines read along the arrow, output lines can be hidden, and lines, names and ratings explain themselves"
status: accepted
date: 2026-12-14
source: 'Owner, 2026-12-14, trying change 2026-12-recipe-explorer: "Change wording to ''output flows to''. Also, make the visibility of output flow lines optional with a subtle UI ... is it possible to make the diagram lines hoverable, showing a tooltip style popup describing the line ... We need a way to quickly understand what those are, so a hover tooltip with definition for example ... They need to be able to get an explaination of what software means in this context; that it applies to software for automated steps."'
sections: ["§5.5", "§5.7", "§13.9"]
---

# 0223. Recipe explorer after the first trial: lines read along the arrow, output lines can be hidden, and lines, names and ratings explain themselves

## Context

Trying the explorer, the owner found the key "reads the output of" at odds with its arrow, which points the other way; the output lines always on; words after "as" (profile, design, document) with nothing to say what they are; and the rating *Software* read as software the owner's process uses.

## Decision

1. **The key reads along the arrow:** "output flows to".
2. **Output lines can be hidden** with a small control in the key.
3. **Pointing at a line describes it,** above all what output it carries.
4. **A name a part gives what it reads explains itself** in a popup: what it stands for and what that holds.
5. **A rating explains what it means in this recipe.** For recipe-builder, *software* is software written to do steps of the process automatically.
