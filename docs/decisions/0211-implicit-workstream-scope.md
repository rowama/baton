---
id: "0211"
title: "Which runs share an implicit workstream: each run has its own, except that unnamed runs of a recipe with intrinsic standing records share one per recipe"
status: accepted
date: 2026-12-10
source: 'Raised while planning change 2026-12-workstreams, 2026-12-09. Owner, 2026-12-10: "Accept 0211."'
sections: ["§8.6", "§10.4"]
---

# 0211. Which runs share an implicit workstream: each run has its own, except that unnamed runs of a recipe with intrinsic standing records share one per recipe

## Context

Decision [0208](0208-workstreams-details.md) Q2 gives a run started without a workstream an implicit workstream "of its own". Q3 says an existing project's runs on a recipe that declares today's `continuity` and `project_outputs` "belong to one workstream", and that an existing standing record never silently becomes inactive. Change [2026-12-workstreams](../changes/2026-12-workstreams.md) criterion 7 refuses two workstreams that resolve the same standing record path.

The two rules meet when a recipe has an intrinsic (not optional) standing record, such as every continuing recipe written before this change. If each unnamed run has a workstream of its own, the second run is a new workstream that resolves the first run's standing path: either it is refused (criterion 7), and continuing recipes stop working until the owner names a workstream, or it is allowed, and "separate histories" has an exception.

## Decision

Accepted as suggested:

- An unnamed run on a recipe whose intrinsic records include a standing one belongs to that recipe's one implicit workstream (id `~<recipe id>`), shared by every unnamed run of the recipe. This keeps today's behavior for continuing recipes and is Q3's "one workstream".
- Any other unnamed run has an implicit workstream of its own (id `~<run id>`), as Q2 says. With no active standing record it has no history to share.
- Naming one (`workstream set --from-run`) turns its implicit workstream into a named one: the runs it held are attributed to the new name, and later unnamed runs start a new implicit one.
- An implicit workstream is never shown to the owner by its id; the Director speaks of the work by its title until it is named.

*Rationale:* the alternative ways out are worse. Refusing would break every continuing recipe in an existing project until someone names a workstream (friction with no decision behind it, Principle 1). Allowing two implicit workstreams to share a path quietly weakens criterion 7. Sharing per recipe only where an intrinsic standing record already forces one history changes nothing the owner can see.
