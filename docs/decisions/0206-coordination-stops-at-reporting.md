---
id: "0206"
title: "Coordination between workstreams stops at reporting: a newer upstream version is shown, never propagated, and Baton has no project-wide triggers, routing or cascades"
status: accepted
date: 2026-12-08
source: 'Owner, 2026-12-08, white paper docs/catchall/project-continuity-and-recipe-upgrades.md ("Where coordination should stop": "Publishing version 4 alone should never start a run, replace the app''s input or cascade revisions through the project. That boundary keeps Baton out of the territory of IFTTT and n8n."), and on the assessment proposing it as its own decision record: "Concur.  Also, concur on the second half."'
sections: ["§1.3", "§8.6", "§10.4"]
---

# 0206. Coordination between workstreams stops at reporting: a newer upstream version is shown, never propagated, and Baton has no project-wide triggers, routing or cascades

## Context

Workstreams (Decision [0204](0204-workstreams.md)) let one body of work supply records another relies on, in either direction: firmware supplies a protocol to an app, app testing returns a compatibility report to firmware. Decision [0142](0142-project-documents-bound-by-role.md) already reports a newer version of a bound document without changing the run. As workstreams make producers and consumers explicit, there will be pressure to act on that report automatically. That is the line between a process tool and a workflow engine.

## Decision

1. **Report, never propagate.** When a producer accepts a newer version of a record another workstream consumes, Baton shows which version each consumer used and that a newer one exists. Publishing is sufficient reason to report.
2. **Every follow-up is a separate owner choice.** Starting a run, changing a binding or reopening accepted work is never caused by a publication. The owner may keep the old version, bind the new one and review affected work, or start a separate assessment. A project review may recommend an order (Decision [0150](0150-project-review-opt-in.md)); nothing starts unasked (§1.3).
3. **No workflow-engine features.** Project configuration records who maintains information and who relies on it. It has no triggers, cross-process routing, conditional execution or data transformation language. Work that converts one record into another is a recipe's work, with its own checks.
4. **Missing starting points are surfaced, not scheduled.** If two workstreams each need something that has never existed, the Director names the missing starting point for the owner.
