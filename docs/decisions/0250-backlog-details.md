---
id: "0250"
title: "Backlog details: a taken item is derived from the active jobs, only a job's worker may propose items without the owner's words, plain names for the lists, an about column, and the recipe-builder part waits for @24"
status: accepted
date: 2026-12-25
source: 'Owner, 2026-12-25, answering change 2026-12-backlog''s five remaining open questions: "Draft them with all as suggested and put them into my local repo."'
sections: ["§5.7", "§5.9", "§8.6", "§13.1", "§13.3"]
---

# 0250. Backlog details: a taken item is derived from the active jobs, only a job's worker may propose items without the owner's words, plain names for the lists, an about column, and the recipe-builder part waits for @24

## Context

Decision [0249](0249-backlog-belongs-to-a-body-of-work.md) sets up the project list and the backlog of a body of work. Change [2026-12-backlog](../changes/2026-12-backlog.md) raised five questions about how they work.

## Decision

1. **Taken items are derived, not stored.** Which items a job has taken on is read from the active jobs when the list is shown. A stored mark would go stale when a job is abandoned, and would change the file while the owner may have it open.
2. **Who may add.** Between jobs, an item needs the owner's words. During a job, a worker may propose items it put off, marked with the job they came from, and the owner sees them before accepting the job.
3. **What the Director calls them.** "Your ideas list" for the project, and "the list for later" of a piece of work, by its name ("the app's list"), or the owner's own words. *Backlog* is the name in the design and the files.
4. **An optional `about` column** tells apart items that concern different parts of one body of work, such as several processes recipe-builder builds in one project.
5. **Timing.** Slices 1 to 4 of the change can be built now. The recipe-builder slices (5 and 6) wait until `recipe-builder@24` is accepted (change [2026-12-builder-successor](../changes/2026-12-builder-successor.md)), so its trial is not disturbed.
