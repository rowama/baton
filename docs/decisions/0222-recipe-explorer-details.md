---
id: "0222"
title: "Recipe explorer details: wording from the recipe's own titles and rules, a damaged recipe is shown with its problems, GitHub copies last as long as the page, and no new command"
status: accepted
date: 2026-12-14
source: 'Owner, 2026-12-14, answering change 2026-12-recipe-explorer''s five open questions: "Accept all suggestions".'
sections: ["§13.9"]
---

# 0222. Recipe explorer details: wording from the recipe's own titles and rules, a damaged recipe is shown with its problems, GitHub copies last as long as the page, and no new command

## Context

The owner chose the process map ([0216](0216-recipe-explorer-process-map.md)) and its scope ([0217](0217-recipe-explorer-scope.md)). Checking the [change](../changes/2026-12-recipe-explorer.md) against the code raised five questions, each put to the owner with a suggested answer. Recipe steps carry a title and rules but no plain-language description, and the loader returns nothing for a recipe with a single missing file.

## Decision

1. **Wording comes from the recipe's titles and declarations,** through fixed sentences in Baton. It is the same for every recipe and cannot say something the recipe does not. If the owner's trial shows titles are not enough, an optional one-line summary on a step is a follow-up change.
2. **A recipe Baton would refuse to run is still shown** when its steps can be read and their links make sense, with a notice naming each problem. When they cannot, nothing opens and the page says why.
3. **Tests use the frozen recipe-builder version 19;** the owner's trial uses the shipped version.
4. **A GitHub copy is kept only while the page runs,** in a private temporary folder. The map's address names the commit, so a bookmark fetches the same one again.
5. **No new command.** `baton plan <folder>` already prints a local recipe's steps and gates, and the explorer changes nothing.
