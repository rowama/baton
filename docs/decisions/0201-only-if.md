---
id: "0201"
title: "A step or group may run only if an owner-answered output holds: one reference, no expressions"
status: accepted
date: 2026-12-07
source: 'Owner, 2026-12-07, choosing among three ways to keep the guided examples step from running when nothing is guided (change 2026-12-example-guidance, Slice 2): "The narrow only_if will work."'
sections: ["§1.4", "§5.1", "§5.3", "§5.5", "§8.9"]
---

# 0201. A step or group may run only if an owner-answered output holds: one reference, no expressions

## Context

Decision [0200](0200-example-guidance.md) item 2 made the guided path a step of its own, `guided_examples`. As designed, it runs at every `software: engineered` rating. When the owner chooses no guided program at `example_plan`, it would still make a model call that does nothing, review nothing, and ask the owner to confirm an empty walk-through. A recipe could switch a step on or off only by the ratings the owner confirms (`applies_to`) or by a fact at the run's start (`when_unbound`, Decision [0196](0196-handoff-contract-details.md)).

Three ways were put to the owner: (A) a `foreach` group with zero or one instance, plus a rule that `independence` naming a group covers every worker in it; (B) keep the step, and move the walk-through approval to the existing examples gate; (C) a narrow, named condition. When asked, the owner also wanted to know why Baton had kept away from conditional steps. No decision record rejects them. The avoidance came from §1.4 item 10 (variation comes only from complexity levels, sub-process expansion and expert consultation), the small runtime (§1.1 principle 3) and the concept budget, and from three reasons that were never written down:

- the owner approves the shape of a run up front, through its ratings;
- an AI worker's output must never switch off the review or approval that checks it;
- a single condition invites AND, NOT and comparisons, until the recipe format becomes a programming language.

Decision [0147](0147-tailoring-axes-details.md) item 4 ("AND only if a real recipe needs it") set the bar. This change is such a need. Option A would have hidden a condition inside `foreach`.

## Decision

1. **`only_if`.** A step or group may declare `only_if: steps.<id>.output[.<path>]`, one reference to an ancestor's output. There are no expressions, no AND and no NOT. The node runs when the value is *truthy*: `true`, a non-zero number, or a non-empty string, list or object. Otherwise it is skipped, recorded as `step_skipped {cause: only_if, only_if: <ref>}`, and a skipped node satisfies its dependents, as any skipped node does (§5.5).
2. **Only an owner-answered source.** The referenced step must be a person's step (it requires `human_judgment`) or the triage step, whose ratings the owner confirms. The loader refuses any other source (`only_if.source_not_owner`), so an AI worker's output can never switch a step off. The triage step itself cannot carry `only_if`.
3. **When it is decided.** It is decided when the node's dependencies are met, as `applies_to` and `when_unbound` are, and all three must hold. A skipped source counts as not truthy.
4. **Revision.** Revising the source step unskips every node it skipped by `only_if`, so the condition is decided again once the source passes. A node that already ran becomes stale like any other dependent (§8.9), and the owner may confirm it unchanged.
5. **No new concept.** It is a step and group key in `baton-recipe/1`, additive. §1.4 item 10's list of what may vary a process gains "an owner's answer, through `only_if`".
6. **`independence` never names a group.** The loader refuses it (`independence.names_group`). Routing found no worker for a group, so such a rule silently constrained nothing.
7. **Decision 0200 item 2 stands.** `guided_examples` is one step, with `only_if: steps.example_plan.output.guided`. `example_plan` lists there the programs the owner chose to be guided for, and an empty list skips the step.

Amended 2026-12-23 by change 2026-12-builder-successor: item 4 left open what happens to a node that ran when the owner's new answer no longer calls for it. Item 1 settles it: it is skipped, once the source passes. Before, it was offered to be run again. The owner may confirm it unchanged only while the answer still calls for it.
