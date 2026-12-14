---
id: "0224"
title: "Recipe builder writes what each rating means into every recipe that rates its work"
status: accepted
date: 2026-12-14
source: 'Owner, 2026-12-14, change 2026-12-recipe-explorer, answering "Should recipe-builder also write rating definitions into every recipe it creates? I recommend it.": "Yes".'
sections: ["§5.7"]
---

# 0224. Recipe builder writes what each rating means into every recipe that rates its work

## Context

The explorer shows what a rating means from the recipe's own text ([0223](0223-recipe-explorer-explains-itself.md)). Recipe-builder described its own ratings from version 21, but nothing told it to describe those of the recipes it makes, so each new one would raise the same question.

## Decision

When a recipe it writes rates its work, recipe-builder also writes what is rated and what each value means, in the owner's terms. A recipe that rates nothing is not given ratings for this.
