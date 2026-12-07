---
id: "0199"
title: "A change doc whose slices are built and green, but which the owner has not yet tried, has status user-testing"
status: accepted
date: 2026-12-07
source: 'Owner, 2026-12-07, on change 2026-11-layered-questions: "I''m not going to test it just yet, but I do want that to be clear in the change register. New status? User testing"'
sections: []
---

# 0199. A change doc whose slices are built and green, but which the owner has not yet tried, has status user-testing

## Context

A change's statuses were proposed, accepted, in-progress, done and abandoned. When every slice of 2026-11-layered-questions was built and the full suite was green, the change was still `in-progress`, with only the register's note saying it waited for the owner to try it. The owner wants that state clear in the register itself.

## Decision

1. Change docs gain the status `user-testing`: every slice is built and the full suite is green, but the owner has not yet tried the change.
2. A change stays `user-testing` until the owner has tried it and accepts it; it is then finished as AGENTS.md sets out (`status: done`, the full suite green on the finish commit). Problems the owner finds are fixed while it stays `user-testing`, each in a commit noted in the change doc's Log.
3. In the register, `user-testing` rows come after `in-progress` and before `accepted`. A `user-testing` change names its manual edits, as an `in-progress` one does.
