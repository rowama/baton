---
id: "0208"
title: "Workstream details: configuration in project.yaml by owner decision, implicit workstreams named only when useful, existing records stay active, activation applies from the next run, standing bindings across workstreams, for: combines by AND, and the delivery order"
status: accepted
date: 2026-12-09
source: 'Owner, 2026-12-09, answering change 2026-12-workstreams'' open questions Q1-Q7 (and those of 2026-12-builder-workstreams and 2026-12-bundles in the same batch): "Accept all as suggested." Owner, 2026-12-09, on the Request and Design (including a workstream pinning an optional recipe version, `default` as a recommendation only, and the rubric-content check moved to recipe-builder''s audit): "I accept both, however only record the approvals."'
sections: ["§4.3", "§5.1", "§5.5", "§8.6", "§11.6", "§13.1", "§13.7"]
---

# 0208. Workstream details: configuration in project.yaml by owner decision, implicit workstreams named only when useful, existing records stay active, activation applies from the next run, standing bindings across workstreams, for: combines by AND, and the delivery order

## Context

Decisions [0204](0204-workstreams.md) and [0205](0205-records-selected-per-workstream.md) introduce workstreams and per-workstream selection of a recipe's records. Change [2026-12-workstreams](../changes/2026-12-workstreams.md) raised seven questions about the mechanics, listed there with suggested answers.

## Decision

- **Q1. Configuration.** A `workstreams:` block in `project.yaml`, changed only through a recorded owner decision and pinned at run start, as project policy is (Decision [0143](0143-project-policy.md)).
- **Q2. Implicit workstreams.** A run started without a workstream has an implicit one of its own. When the owner first wants a later job to inherit from it, or other work to consume from it, the Director proposes a name in the subject's terms and the workstream is recorded.
- **Q3. Migration.** Today's `continuity` and `project_outputs` keep loading. Records a recipe declares without saying they are optional are always active, so an existing standing record never silently becomes inactive. An existing project's runs on such a recipe belong to one workstream.
- **Q4. Activation timing.** The Director recommends activating a record when it first matters; the owner confirms; the change applies from the workstream's next run. Within a run only late binding of an input remains (§8.6).
- **Q5. Standing bindings.** A workstream may bind an input role to another workstream's output role. Confirmed once by the owner, it binds that output's latest accepted version at each run's start (`bound_by: workstream`); the owner can still rebind. A newer version mid-run is only reported (Decision [0206](0206-coordination-stops-at-reporting.md)). This amends Decision [0196](0196-handoff-contract-details.md) Q10 for configured bindings.
- **Q6. `for:`.** `for: [roles]` on a step, group or gate applies when any listed record is active. With `applies_to`, `when_unbound` or `only_if`, all must hold.
- **Q7. Delivery order.** 2026-12-workstreams, then 2026-12-builder-workstreams, then 2026-12-bundles, then 2026-12-upgrade-obligations, then 2026-12-bundle-breakout when a project needs it.

The owner also approved change 2026-12-workstreams's Request and Design as written (2026-12-09).
