---
id: "0218"
title: "Time management stays outside Baton: a process may produce a task list or a schedule, but a person, an app or an agent manages it and reports back where the process agreed"
status: accepted
date: 2026-12-13
source: 'Owner, 2026-12-13, answering change 2026-12-builder-waiting-stages'' question 1: "Accept all as suggested."'
sections: ["§1.3", "§5.7"]
---

# 0218. Time management stays outside Baton: a process may produce a task list or a schedule, but a person, an app or an agent manages it and reports back where the process agreed

## Context

Many processes are mostly waiting: a move, a home project, a purchase. Once recipe-builder can design stages that wait (change [2026-12-builder-waiting-stages](../changes/2026-12-builder-waiting-stages.md)), it could also be asked to make Baton remind people, track due dates or show a task view. §1.3 already says Baton is not a general scheduler and has no backlog or idea management as a feature, and Decision [0063](0063-backlog-and-notes-are-deliverables.md) lets a process write a backlog as a deliverable. Neither says who manages the tasks in a list or schedule a process makes.

## Decision

1. A process may produce a task list or a schedule as a deliverable.
2. Baton does not manage it: no reminders, no due dates, no task view. A person, a separate program or an agent does.
3. Whoever manages it reports back to the process only where the process's design agreed it, on the milestones the process needs.
4. The process reacts to the state it is told about or can read. It starts nothing on a clock (§1.3).
