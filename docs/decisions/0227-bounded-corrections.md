---
id: "0227"
title: "Baton enforces declared correction routes and limits across steps"
status: accepted
date: 2026-12-16
source: "Owner, 2026-12-16. The owner chose option 2, generalizing corrections and limits, in the review of the new recipe builder."
sections: ["§1.1", "§5.4", "§8.5", "§8.8", "§8.9", "§13.8"]
---

# 0227. Baton enforces declared correction routes and limits across steps

## Context

A writer, a rule check and two later reviews may share three rounds even though program construction comes between them. A step attempt counts dispatches. A group iteration covers only the group's own work. Neither measures every kind of correction a recipe needs.

See [the change proposal](../changes/2026-12-bounded-corrections.md).

## Decision

A recipe declares what counts, which work shares a limit, where corrections go and the choices when the limit is reached. Baton enforces those declarations within one run, including returns across steps. Existing groups remain useful for work that naturally repeats together.

Count the event the rule names. One review round can produce several findings. Owner returns on a subject, rejections of one program's examples and recovery from a crash are distinct from that review count. Baton derives the counts and active permissions from the durable run record, carries the reasons and prior work forward, and prevents unauthorized continuation through any interface.

The Director explains what happened and puts genuine choices to the owner. No Director-maintained counter, reconstruction from prose or discretionary enforcement is required. This applies [0025](0025-deterministic-machinery-human-conversation.md) to corrections.
