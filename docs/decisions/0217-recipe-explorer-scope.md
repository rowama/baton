---
id: "0217"
title: "Recipe explorer scope for local copies, GitHub access and customizable detail"
status: accepted
date: 2026-12-13
source: "Owner, 2026-12-13, selected “Catalog and current project”, “Public and accessible private repos” and “After trying the default map”."
sections: ["§13.9"]
---

# 0217. Recipe explorer scope for local copies, GitHub access and customizable detail

## Context

The owner chose a map and both Open sources in [0216](0216-recipe-explorer-process-map.md). The [change proposal](../changes/2026-12-recipe-explorer.md) also needs to specify which copies are available and when the owner can change the detail levels.

## Decision

1. **Local copies.** List the catalog and the current project's vendored copies, labeled by source and version. That lets the owner inspect the exact recipe the project uses, even when the shipped version has moved on.
2. **GitHub access.** Support public repositories and private ones the owner's existing local GitHub sign-in can already read. This covers draft recipes kept in private repositories. The page should ask only for the repository or package link, with access handled on the local machine.
3. **Personal detail levels.** Ship the default map first. Take up personal field placement after the owner tries those defaults. Seeing which fields the owner repeatedly opens gives a concrete basis for the defaults and controls.
