---
id: 2026-12-builder-person-needs
title: "Recipe builder says why each stage a person does needs a person: hands-on work, operating a machine or outside software, the owner's authority, or a particular person"
status: user-testing
level: standard
decisions: ["0161", "0162", "0174", "0215"]
touches: [design/recipes.md]
manual: [recipe-sources/recipe-builder.md, recipes/recipe-builder.md]
---

# Recipe builder says why each stage a person does needs a person: hands-on work, operating a machine or outside software, the owner's authority, or a particular person

## Request

### Problem

`recipe-builder@18` gives a stage to a person by one rule, pattern 10's third doer: "A person when the work is in the physical world, needs authority, or is the owner's judgment." The design records that a person does the stage (`done_by: person`) and whether delegating it is risky (`delegation`), but not which of these reasons applies. The runtime does the same: `human_judgment` means "a person: manual verification, acceptance, physical-world work" (§5.6).

Those reasons lead to different futures, and a recipe that does not record them can't tell them apart later:

- **Hands-on work** (packing boxes, planting a bed) needs someone there. An AI can never do it.
- **Operating equipment** (running a 3D print, reading a meter) needs a person today, but a machine could later be driven by software, once Baton can bind external software (Decision [0162](../decisions/0162-builder-step-design-details.md), item 2).
- **The owner's authority or judgment** (approving a design, accepting a result, choosing between options) could pass to the owner's AI delegate, under the owner's waiver (Decision [0161](../decisions/0161-ai-delegates.md)).
- **A particular person** (signing a contract, a licensed professional's sign-off) must stay with that person whatever is delegated.

The owner's longer-term direction is that well-matured recipes can be promoted to run under agents with little oversight (`docs/catchall/vision-agent-run-operations.md`, a vision note, not a requirement). That promotion depends on knowing which person stages an agent could ever take. Recording the reason costs one field when the design is made and the owner is engaged. Reconstructing it later means reviewing every recipe again.

A related point: pattern 2 already says a check is "another worker, or an automatic check," so the builder does not default to a person for independence. Nothing yet says so for the person case. A delegate never counts as a person for review independence (0161, item 5), so a recipe that gives a check to a person only to make it independent could never be run by an agent.

### Acceptance criteria

1. **Every stage a person does says why.** A stage with `done_by: person` gives `person {needs, reason}`: `needs` is one of `physical` (hands-on work in the physical world), `operation` (a person operates a machine, a device or outside software), `authority` (the owner's say, knowledge or choice, or speaking for them) or `identity` (it must be a particular person, by law or by the nature of the act), and `reason` says why in the owner's words. The schema requires it.
2. **Delegation follows the reason.** A `physical` or `operation` stage carries no `delegation` mark, unless it also holds an owner decision, because an AI delegate cannot do the work (2026-11-ai-delegates, open question 3). An `identity` stage is marked `risky: true`. An `authority` stage carries its mark as today.
3. **What is operated is recorded for later.** An `operation` stage names the machine, device or software (`operates.name`), and when the owner knows how it is reached (a printer's web page, a device's app), a discovery records it and the stage names that record (`operates.discovery_id`), so a later device-binding change can find the stages it could take over.
4. **A person checks only when the check needs a person.** Pattern 2 says so: a check goes to a person only when its reason is `physical`, `operation` or `identity`, or when the owner's judgment is what the check establishes (`acceptance.kind: judgment` with `needs: authority`), never only to be independent of an AI worker.
5. **The owner sees it.** The design document says, for each stage a person does, why it needs a person, in the owner's terms. The walkthrough carries it, and the package review checks that it arrived.
6. **Readiness audits it.** A new readiness check: each person's stage has its reason, the reason fits the work, an `operation` stage names what is operated, and no person's stage exists only to make a check independent.
7. **Runs pinned to an earlier version keep it.** `recipe-builder@19`; `@18` frozen as a fixture.
8. **Nothing changes in the runtime or the recipe format.** The reason stays in the design, its document and the walkthrough, as the delegation mark did at first. `human_judgment` keeps its meaning.

### Open questions

None. The five raised here and two found while checking the Request against the design schema (common person's work that fitted no reason; nothing linking a stage to how its equipment is reached) were answered by the owner on 2026-12-13: Decision [0215](../decisions/0215-builder-person-needs-details.md). The second reason, first proposed as `equipment`, is `operation`.

## Design

### Doc edits

- `design/recipes.md` §5.7: a paragraph *Why a person (recipe-builder@19)*, after *Step effects*: the `person {needs, reason, operates?}` field and its four values, the delegation rules (criteria 2 and 3), the independence rule in pattern 2, the new readiness check, the walkthrough and package review row, and `@18` frozen in `tests/fixtures/recipes/recipe-builder-v18`. The §5.7 table's `design` row names the field.

### Manual edits

- `manual/recipe-sources/recipe-builder.md`: in the design's description, that each stage a person does says why it needs a person, and what the four reasons mean for the owner; `@19`.
- `manual/recipes/recipe-builder.md`: rebuilt (`tools/build_manual.py`).

### Decisions

- [0161](../decisions/0161-ai-delegates.md) (accepted): delegation marks, and a delegate never being a person for independence.
- [0162](../decisions/0162-builder-step-design-details.md) (accepted): stage traits, and existing software not yet a doer (item 2).
- [0174](../decisions/0174-first-use-feedback-people.md) (accepted): built-in profiles for people and `human_judgment`.
- [0215](../decisions/0215-builder-person-needs-details.md) (new): the four reasons, what follows from each, and where the reason is kept.

## Plan

One slice. The version moves to `@19`, with `@18` frozen as a fixture.

### Slice 1: why a person, designed and audited

- **Outcome:** every stage a person does says why it needs a person; the delegation mark, the record of what is operated and the independence rule follow from that; the owner sees it in the design document and the walkthrough.
- **Criteria:**
  - `recipe-builder@19`; `@18` kept under `tests/fixtures/recipes/recipe-builder-v18` and still loads.
  - 1: `design_out` gains `person {needs: physical | operation | authority | identity, reason, operates?}`, required when `done_by` is `person` and refused otherwise.
  - 2: the schema requires `delegation` for a `person` stage only when `needs` is `authority` or `identity`, or the stage has an `owner_decision`; `identity` requires `delegation.risky: true`.
  - 3: `operates {name, discovery_id?}` is required for `operation` and refused otherwise; the design prompt says to record how it is reached as a `discovery` when the owner has said.
  - 4: `static/patterns.md` pattern 2 gains the independence sentence; pattern 10's third doer lists the four reasons.
  - 5: the design prompt asks for `person` on each stage a person does and puts its reason in the design document; the generate prompt's walkthrough says why each person's stage needs a person; `package_review_rubric.md` gains a row for a reason missing from the walkthrough.
  - 6: `static/readiness.md` check 40.
  - 8: no loader, format or runtime change; `human_judgment` unchanged.
  - Manual: `recipe-sources/recipe-builder.md`; `recipes/recipe-builder.md` rebuilt.
- **Docs:** `design/recipes.md` §5.7.
- **Effort:** M

## Log

### Slice 1: why a person, designed and audited

- **Commit:** `2026-12-builder-person-needs: Slice 1, why a person, designed and audited`
- **Summary:** recipe-builder@19. `design_out` stages gain `person {needs, reason, operates?}`, required for a person's stage and refused for any other; `operates {name, discovery_id?}` is required for `operation` only. `delegation` is required for `authority`, `identity` and any owner decision, refused for `physical` and `operation` without one, and must be risky for `identity`. `static/patterns.md` pattern 2 says a person is never used only for independence, and pattern 10 gives the four reasons with examples. Readiness check 27 is reworded to the new rule and check 40 is new; the design, audit and generate prompts and the package review rubric carry the reason to the owner. `@18` is frozen in `tests/fixtures/recipes/recipe-builder-v18`. No loader, format or runtime change.
- **Not checked by code:** that `operates.discovery_id` names a record in the design. Check 40 asks the audit to look; a mechanical check can come with the change that uses the link.
- **Tests:** `tests/test_builder_person_needs.py` (the version and fixture, each schema rule, the discovery record the prompt asks for, the wording in the patterns, prompts and rubrics). The builder's scripted runs carry the field; the pinned `@4` and `@6` runs keep the older stage shape. Version assertions name `@19`.
- **Docs:** §5.7; Decision 0215. **Manual:** `recipe-sources/recipe-builder.md`, `recipes/recipe-builder.md` (rebuilt).
- **Accepted:** not yet; the owner has not tried it.
