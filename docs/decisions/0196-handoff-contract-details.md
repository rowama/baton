---
id: "0196"
title: "Handoff contract details: a continuing recipe reads its own standing records without asking, reconcile is the default, a coding step's commit can update a record, a skipped producer counts as unchanged, and feeder roles are only proposed"
status: accepted
date: 2026-12-06
source: 'Owner, 2026-12-06, answering change 2026-12-handoff-contract''s open questions Q1-Q11: "All as suggested."'
sections: ["§5.1", "§5.2", "§5.3", "§5.5", "§8.6", "§8.7", "§8.9", "§10.4", "§11.5", "§11.6"]
---

# 0196. Handoff contract details: a continuing recipe reads its own standing records without asking, reconcile is the default, a coding step's commit can update a record, a skipped producer counts as unchanged, and feeder roles are only proposed

## Context

Decision [0195](0195-continuity-and-handoff.md) names terminal, feeder and continuing processes, and gives Baton the job of enforcing the shape of what a run hands to the next. Change [2026-12-handoff-contract](../changes/2026-12-handoff-contract.md) designs the mechanics and raises eleven questions, listed there as Q1 to Q11 with suggested answers. Q8 to Q11 came from reading the proposal against the design: publishing covers only returned artifacts (§10.4), ratings can skip steps (§5.5), 0195 item 6 leaves open how a feeder's role reaches a consumer, and a `serialize` lease needs a way out.

## Decision

- **Q1. Auto-binding.** At start, each standing role of a continuing recipe is bound to the role's latest accepted version without asking. It is recorded as `project_input_bound` with `bound_by: continuity` and no `decision_id`. The owner may rebind as today (§8.9). This amends Decision [0142](0142-project-documents-bound-by-role.md) for a recipe's own standing roles only.
- **Q2. `when_unbound` and `applies_to`.** When a step, group or gate declares both, both must hold. `applies_to` stays OR within itself (§5.5).
- **Q3. Declaring unchanged.** The producing step's worker declares `unchanged {role, reason}` in its result. A recipe that wants this checked puts a gate on it. Whether the declaration is true is the recipe's concern (0195, item 3).
- **Q4. Default concurrency.** `reconcile`. `serialize` and `append` are opt-in.
- **Q5. Feeder outputs.** A feeder declares `project_outputs` too, but its roles are standing only when it says `standing: true`. The silent update, the no-lost-update hold, the close check and the concurrency strategies apply only to standing roles.
- **Q6. Adoption.** For now, adoption only lists a continuing recipe's missing standing records under the baseline's `gaps`, and attests a file the owner points to as a role's first version. Crosswalks that map a prior process's files onto roles come later.
- **Q7. Format.** The new keys are additive in `baton-recipe/1`. A recipe without them loads and hashes as before.
- **Q8. A record written by a workspace step.** A `project_outputs` entry may name `from: steps.<id>.workspace: <path>`. When that step is accepted and its commit changed the file at the role's fixed path, Baton records the committed bytes as the role's next version: `artifact_published {source: workspace, commit_sha}`, a project document version like any other. The silent-update rule, the no-lost-update hold, the close check and the strategies apply unchanged. For this source, `append` and the hold are checked against the committed file.
- **Q9. A skipped producer.** When the step that produces a standing role is skipped (§5.5), Baton records `output_unchanged {role, reason: skipped, step}` by itself. It counts and is shown like any other unchanged declaration. Recipe-builder warns when a standing role's only producer can be skipped (change [2026-12-builder-continuity](../changes/2026-12-builder-continuity.md)).
- **Q10. Feeder to consumer.** *Amended by [0208](0208-workstreams-details.md) Q5: a binding the owner configures on a workstream binds the producer's latest version at each run's start.* A feeder's output role with the same name as a consumer's input role is only a hint. Framing, `next` and the Director propose the feeder's latest version, and the owner confirms the binding as today (0142). Only a continuing recipe's own standing roles bind without asking (Q1).
- **Q11. Role leases.** A `serialize` lease is released when its run completes, is abandoned or fails. The owner may release it with their words (`release-lease <run> <role> --note`, recorded as `human_decision {kind: release_lease}` and `role_lease_released`). A run whose lease was released reconciles before it publishes, as under `reconcile`. `status` and `board` show how long each queued run has waited.
