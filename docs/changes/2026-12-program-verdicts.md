---
id: 2026-12-program-verdicts
title: "A program can give a binding verdict on work it checks"
status: user-testing
level: major
decisions: ["0025", "0026", "0036", "0156", "0180", "0229", "0232", "0234"]
touches: [principles.md, design/recipes.md, design/packets.md, design/runtime.md, design/gates-and-reviews.md, design/director-interface.md, design/versioning.md]
manual: [user/check-on-your-work.md, user/when-something-is-wrong.md, user/answer-questions-and-decide.md, user/explore-a-recipe.md]
---

# A program can give a binding verdict on work it checks

## Request

### Problem

In the recipe-builder@23 draft a program compares the finished package with the approved design. Suppose the design allows three rounds and the package allows six. The inspector can run successfully and return a well-formed report with `passed: false` and that mismatch. In a validation probe the draft's schema accepted precisely that report. The schema did its job. None of the draft's declared gates reads that verdict. The later reviewer is asked to examine only the rules the program could not check.

This was a test of the report contract while the program was still unbuilt. It establishes a missing guarantee. The [intake checks](../../src/baton/intake.py) validate the report and the [engine](../../src/baton/engine.py) evaluates the gates that were actually declared. A negative result must remain useful evidence for correcting the inspected work.

### Acceptance criteria

1. **Explicit meaning.** A recipe can designate a structured verdict on a program result as a blocking gate. Validate the declaration against the report schema and the work it checks. A similarly named field in ordinary output has no special effect. Refuse missing, ambiguous or incompatible references before use.
2. **Keep three answers.** Record execution, report validity and substantive verdict separately. Show each in status and the evidence for the decision. Run the cases below through real intake and gates. Check that the right work is blocked or retried and that the Director cannot advance it merely by reporting success.
3. **Bind evidence to work.** Keep the report, mismatch details, program identity, inputs and inspected version. Make them available to the correction target. A replay cannot count the same report twice. A changed version needs fresh evidence. A previous pass or exception cannot clear it.
4. **Block the right work.** A valid negative result stops downstream work that requires clearance even when every other script succeeds. Use a declared [correction route](2026-12-bounded-corrections.md) if available. Otherwise expose the failure for resolution. A successful rerun of an unrelated check, a partial review or an empty findings list cannot clear a known defect.
5. **Account for uncertainty.** Test a report with a confirmed mismatch and unresolved items at the same time. No downstream [acceptance](2026-12-record-acceptance.md) while a required item lacks a disposition. Test duplicate, missing, stale and unrelated review evidence. An exception must remain distinguishable from a clean result.
6. **Keep the subject test in the recipe.** Demonstrate both the limit comparison and a byte-for-byte comparison of declared unchanged files against a pinned version. The recipe supplies the comparison and the list of what must stay unchanged. Baton enforces the declared result. The runtime needs no knowledge of recipe-builder's file layout.
7. **Make the rule inspectable.** A package inspection can distinguish a declared blocking verdict from a report that is only collected. Show the effect in the explorer, owner explanation, CLI and MCP. Demonstrate compatibility with existing program steps, script gates, waiting checks and findings gates.

| Execution | Report | What the inspector found | Required effect |
|---|---|---|---|
| Failed or timed out | Untrusted or absent | Unknown | Handle the execution failure. Do not charge the writer a correction. |
| Succeeded | Missing, malformed or contradictory under the declared contract | Unknown | Hold clearance and identify the report problem. |
| Succeeded | Valid | Expected three rounds, found six | Keep the mismatch and block the package. Correct the package if that is the declared route. |
| Succeeded | Valid | No mismatch, some obligations unexamined | Identify the outstanding work. No claim of complete clearance. |
| Succeeded | Valid | All declared tests satisfied | Pass this gate. Other required gates still apply. |

### Boundaries

A gate evaluates what the program reports. It cannot prove that the program implements the right test. Examples, independent review and domain judgment still belong to recipe authors and owners. This proposal changes no live draft or vendored recipe.

### Owner decisions

The owner accepted the recommendations for Q5–Q6 in [0232](../decisions/0232-verdict-choices.md).

The owner also accepted the rules for correction order, defects found during review and pinned inputs in [0234](../decisions/0234-program-verdict-resolution.md).

## Design

### Declaration and validation

Put the gate on the program step that produces the report. For example, this fragment of an inspector step compares a submitted package with an approved limit. Field names below are proposed recipe syntax.

```yaml
id: inspect
program: inspect-package
depends_on: [write, design]
inputs:
  - {name: candidate, from: steps.write.artifacts.package}
  - {name: specification, from: steps.design.output}
output_schema: schemas/inspection.json
gates:
  - type: program_verdict
    subject: candidate
    passed: passed
    defects: mismatches
    unresolved: questions
    resolve_with: owner
    waivable: false
```

A release step declares `depends_on: [inspect]`. A sibling that depends only on `design` stays runnable. The gate affects paths that depend on the inspector. It cannot retroactively hold a record already published by `write`. Use the record-acceptance proposal when publication itself needs clearance.

The subject names a required input of this step. Both the subject and comparison data must come from pinned packet inputs. For a file set or package, supply a captured version. Its source and hashes identify the inspected work. The correction destination comes from the recipe's correction route and can differ from the producer.

Each selected report field must be a required top-level property of the program's JSON output. The loader must be able to establish its type in every schema alternative. Reject a worker step, an optional or unknown subject, repeated selectors, an ambiguous schema, or an unresolved list without a designated resolver. Report the step, gate and offending reference at package inspection and load.

For `resolve_with: owner`, generate an itemized interaction. The reviewer alternative supplies `reviewer_requires`, a rubric and independence settings as for a review gate. A resolver declaration is meaningful only with an unresolved selector. An ordinary program may use any of these output names freely.

Require a boolean for the verdict. A recipe can omit the defect selector for a simple yes/no check. When selected, defects are an array of objects with a unique nonempty `id` and a description, plus any recipe-defined evidence such as file, expected value and actual value. A false verdict must then have at least one defect, and a true verdict must have none. The optional unresolved array uses the same minimum item shape and a disjoint set of IDs. Here `passed: true` means all *examined* items passed. The gate clears only after every required item has a recorded disposition. Any confirmed defect also needs correction or a permitted exception. This report contains both a mismatch and an unanswered question.

```json
{
  "passed": false,
  "mismatches": [{"id": "round-limit", "description": "Expected three rounds, found six"}],
  "questions": [{"id": "wording", "description": "Does the explanation match the approved wording?"}]
}
```

Changing only `passed` to true makes the report contradictory. Enforce these cross-field checks at intake even if the recipe schema accepts the JSON. Reject advisory mode on a declared binding verdict. A report-only inspector needs no gate.

### Intake and evidence

Today the runner emits a failed envelope both when the child exits unsuccessfully and when a successful child omits or corrupts its output. For verdict-enabled attempts the runner must carry its observed child outcome and report-read error separately through the supervisor to intake. The supervisor supplies timeout or launch failure. Derive these facts from the runtime-owned dispatch and runner, never from fields the inspected program writes, the wrapper's exit code alone, or error text. Verify the packet and attempt before trusting the evidence. An absent or unverifiable execution record leaves execution unknown.

| Evidence at intake | Recorded outcome | Action |
|---|---|---|
| Child failed, timed out or could not be verified | Execution failed, timed out or unknown. Report untrusted. Verdict unknown. | Use the applicable worker, timeout, platform or provenance path. Charge no writer correction. |
| Successful child, unusable report or invalid artifact provenance | Execution succeeded. Report missing, invalid or untrusted, with a diagnostic. Verdict unknown. | Hold the inspector. Recover under its applicable report or provenance handling. |
| Valid negative report | Execution succeeded. Report valid. Verdict failed. | Retain defects and unresolved items. Hold affected dependents and deliver evidence to the correction route or escalation. |
| Valid positive report with unanswered items | Execution succeeded. Report valid. Checked items passed. Clearance pending. | Open the designated resolution and hold dependents. |
| Valid positive report, all required items satisfied | Execution succeeded. Report valid. Verdict passed and clearance complete. | Continue the remaining gates. |

Store the report and artifacts in the run's content-addressed store. Under the run lock, record the gate index, full inspector step path including instance and iteration, attempt, packet hash, output hash, program and lock hashes, and the subject's source occurrence and version. The packet supplies the ordered inputs and their hashes. Retain the originating submission even on rejection. In the correction packet's existing prior feedback include the prior work, report reference, mismatches and open items. A writer must be able to open the evidence while ordinary dependents remain blocked.

### Clearance, review and correction

Hold the inspector in verification while a designated reviewer or owner resolves items. A reviewer uses the existing review dispatch and independence rules. The owner uses the existing structured decision interaction. Supply the report, inspected version and outstanding IDs to the resolver directly, since a normal downstream step dependent on the inspector cannot run yet.

Require one explicit conclusion and supporting evidence for each requested ID. For example, the resolver can return `{id: wording, outcome: satisfied, evidence: …}` for the outstanding item. The runtime attaches the dispatch or decision identity. Preserve adverse conclusions as well as satisfactory ones. A reviewer-confirmed defect blocks clearance under the same correction and waiver rules as a program-confirmed defect, including when the original report said all examined items passed. Bind the response to the held occurrence and subject version. Validate the entire set before applying it. An empty findings list, a duplicate ID, a missing ID, an unrequested ID or evidence for another version leaves the hold in place. Preserve the original machine verdict alongside the resolution.

When a valid report contains both a confirmed defect and unanswered items, keep both lists on the original report and start correction before requesting review. Inspect the replacement and review its outstanding items. If the owner elects a permitted exception for the original version, resolve its outstanding items before releasing it.

A valid negative is a completed inspection. Bypass the generic gate-failure path that retries the inspector. Use the declared bounded correction route once, or present the held result for resolution if no route exists. For a loop judge, preserve the failed condition and evidence under Decision 0026 and use one return and one charge. A judge return consumes the correction for that occurrence.

Independent branches remain eligible. Consumers requiring clearance depend on the inspector's successful verification. For a dependency that provides clearance, require the inspector and its gate to be active whenever the consumer is active. Refuse an incompatible or unverifiable combination of tailoring conditions at load. At runtime a skipped or expired check supplies no clearance to that consumer. Record acceptance, where configured by its companion change, must check clearance for the same candidate immediately before handoff.

Key evaluation, resolver response, waiver and correction to the held occurrence. Under the run lock, replay completes any outstanding transition exactly once. Recheck the occurrence on dispatch, on an owner answer and before clearance is consumed. A replacement submission initially has no clearance, even if its path or bytes match a previous submission. Keep the previous evidence in history. Re-running an unrelated check, reporting the writer's success or editing a status projection has no effect on this gate.

Waivers default to disabled. A permitted owner waiver cites the held inspection and the adverse program or review evidence and records the owner's reason using the existing waiver decision and event. Require the expected occurrence in the action so a delayed answer cannot waive a newer failure at the same gate. Record the IDs covered and the reviewed evidence available at decision time. A later adverse disposition lies outside that decision. The waiver covers confirmed defects on that result only. Unanswered items still require individual dispositions and remaining gates still run. The record and its dependents show the adverse result and the exception together. A missing report, an advance waiver or a grant of extra rounds cannot supply clearance.

### Inspection and acceptance evidence

Package inspection and the explorer derive the subject, verdict fields, resolver, waiver permission and blocking effect from the loaded gate. Show the same rule in the CLI and MCP plan. Run status, explain and the pending owner interaction derive execution, report validity, verdict, remaining obligations and any exception from the same recorded occurrence. For example, “The check ran and found six rounds where the approved design allows three. The package needs correction.” For a missing report, “The check ran but produced no report. The package is waiting for a usable check.”

Exercise the five intake cases above through program dispatch, intake and the gate engine. Use a test recipe with two independent checks. One compares a candidate's six rounds with the approved three. The other reads the recipe-supplied list of unchanged files and compares their bytes with pinned originals, including a missing file and a one-byte change. Assert the exact report and versions delivered to the writer, and that a pass from one inspector cannot clear the other. Assert that a mixed report starts correction before review, a reviewer-confirmed defect blocks an otherwise passing report, and a live workspace path cannot stand in for a pinned candidate or comparison input. Include incomplete and mismatched responses, a reasoned waiver, stale owner answers, a replacement candidate and replay after interruption. Verify readiness and dispatch for the held consumer, resolver and unrelated work, plus the status and inspection views.

Keep existing recipe and packet readers on their current format where the change is additive. The strict gate discriminator lets an older runtime reject a recipe using the new type at load. Pinned runs without the gate continue with their original intake, findings, script, judge and waiver semantics. On waiting checks, `met: false` is a wait observation and supplies no report. Only a final `met: true` result can enter verdict evaluation. Test these cases and keep the demonstration in fixtures, outside the active recipe-builder draft.

### Doc edits

- `principles.md` §2 and `design/recipes.md` §5.3 and §5.9 cover the gate and declaration checks. `design/packets.md` §7.1 and §7.2 cover correction packets, runner evidence and report provenance.
- `design/runtime.md` §8.2, §8.5, §8.8 and §8.10 record clearance and distinguish execution or report failures from adverse verdicts. `design/gates-and-reviews.md` §9.1–§9.3 covers clearance and exceptions.
- `design/director-interface.md` §13.1, §13.8 and §13.9 cover visible reasons and effective checks. `design/versioning.md` §14.2 covers compatibility.

### Manual edits

- `user/check-on-your-work.md` shows execution, report validity and clearance for one inspected version.
- `user/when-something-is-wrong.md` explains who can fix a broken inspector, a malformed report or a confirmed defect in the work.
- `user/answer-questions-and-decide.md` shows how to resolve named items and what the recorded reason for an exception covers.
- `user/explore-a-recipe.md` shows where to find the subject and blocking effect of a declared verdict.

### Decisions

[0229](../decisions/0229-program-verdicts.md) settles the binding verdict. Preserve the distinction between worker failure under [0180](../decisions/0180-worker-failures-escalate.md) and a gate failure. Reconcile any exception with [0036](../decisions/0036-waivers.md). [0232](../decisions/0232-verdict-choices.md) records the owner’s answers.

## Plan

The owner approved the Request and Design on 2026-12-16. This change is built before [bounded corrections](2026-12-bounded-corrections.md) and [record acceptance](2026-12-record-acceptance.md). Until a recipe can declare a correction route, a valid negative verdict is held and escalated for resolution. The owner's existing `revise` reopens the producer with the evidence. The companion changes later add declared routes and the clearance check at handoff.

1. **Declare the gate.** `program_verdict` gate type in the models and loader: program steps only; subject a required pinned input; selectors required top-level report properties with a determinable type; no advisory; unresolved requires a resolver; resolver settings only with an unresolved selector. The plan, explorer, CLI and MCP show the subject and blocking effect. §2, §5.3, §5.9, §14.2; manual `user/explore-a-recipe.md`.
2. **Three answers at intake.** The runner and supervisor carry the child outcome and report-read error separately. Intake records execution, report validity and verdict, and enforces the cross-field checks. Test the five intake cases. §7.2, §8.8.
3. **Hold and evidence.** A valid negative bypasses the inspector retry, keeps the report bound to the inspected version, holds dependents and escalates when no route exists. A judge follows Decision 0026. A replacement version has no clearance. Replay is exactly-once. §8.2, §8.5, §8.10, §9.1.
4. **Evidence to the correction target.** A reopened producer's `prior_feedback` carries the report, mismatches and open items. §7.1; manual `user/when-something-is-wrong.md`.
5. **Resolve open items.** Itemized owner interaction or reviewer dispatch. Whole-set validation of dispositions. A reviewer-confirmed defect blocks. A mixed report starts correction first (Decision 0234). §9.1; manual `user/answer-questions-and-decide.md`.
6. **Exceptions.** Waiver only with `waivable: true`, bound to the held occurrence, covering named IDs. Stale answers are refused. §9.3.
7. **Status, explain and acceptance.** Status, explain and owner interactions show the three answers. End-to-end fixture with the round-limit and unchanged-files inspectors. Compatibility with script, findings and waiting-check gates. §13.1, §13.8, §13.9; manual `user/check-on-your-work.md`.

## Log

2026-12-16. Proposed after reviewing the recipe-builder@23 draft and Baton at `08c4640`. The owner accepted Q5–Q6. Request and Design remain proposed. No implementation or change to the active run.

2026-12-16. Expanded the proposed design with a recipe declaration, runner and intake outcomes, version-bound evidence, resolution and replay rules, and acceptance cases. Three choices were submitted for owner review.

2026-12-16. The owner concurred with all three recommendations in Decision 0234. Incorporated the rules for mixed reports, reviewer-confirmed defects and pinned inputs. Request and Design await approval.

2026-12-16. The owner approved the Request and Design and the seven-slice plan. Status in-progress.

2026-12-16. Slice 1, declare the gate. `ProgramVerdictGate` in `models.py` and the published recipe schema (regenerated from the models). `recipe.py` checks it at load: program steps only; not advisory; `workspace: none`, so a verdict covers only pinned packet inputs (Decision 0234, item 3); the subject a required input from produced or given work; selectors distinct top-level names that the report schema requires, with established types, in every `oneOf`/`anyOf` alternative; list items requiring string `id` and `description`; `resolve_with` exactly when `unresolved` is selected, with reviewer settings only for a reviewer. The plan (CLI and MCP) notes the subject and blocking effect; the explorer shows what the verdict covers, blocks and allows. Until slice 3 the engine escalates at this gate instead of evaluating it, so it never passes silently. Fixture `tests/fixtures/recipes/verdict-demo`; tests in `tests/test_program_verdicts.py`. Docs: principles §2, recipes §5.3 and §5.9, versioning §14.2; manual `user/explore-a-recipe.md`.

2026-12-16. Slice 2, three answers at intake. The program runner writes `execution.json` (`baton-program-run/1`) after the program ends: its exit code, anything left running, and whether the report could be read. New `verdicts.py`: `execution_of` trusts a run only with the supervisor's record of the runner (`worker_exit`) and a runner record for this attempt's packet; `report_problems` enforces the cross-field contract; `assess` gives execution, report, verdict and clearance. `engine.submit` records `verdict_recorded` (new event type) for each applicable gate, with the subject's pinned version, packet, program and output hashes; `finish_child` records one for a timed-out or orphaned attempt. A clean run with an unusable report is rejected as a report problem (retried or escalated), not a worker failure; a completed result without a trusted run record is rejected. A program attempt reconciled after its supervisor died therefore has unknown execution and goes the rejected-result way. Tests: quick rules in `tests/test_program_verdicts.py`; the five intake cases and a contradictory report through real dispatch in `tests/test_program_verdict_runs.py` (slow). Docs: packets §7.2, runtime §8.2, §8.8, §8.10.

2026-12-16. Slice 3, hold and evidence. `engine._verdict_gate` reads the attempt's own `verdict_recorded`: complete clearance passes; a failed verdict records `gate_failed {verdict_seq, verdict, clearance}` and, with no correction route yet, escalates `verdict_failed` (defects and open items listed) without retrying the inspector; a judge's failed verdict ends its iteration under Decision 0026; open items escalate `verdict_open_items` until slice 5 adds their resolution; a missing record escalates `verdict_missing`. `groups.View.deps_met` treats a skipped inspector as unmet (`gives_clearance`). The loader refuses an inspector wait with `on_expire: skip`, the same condition key on step and gate, and a dependent that could run when the verdict does not apply (`gate.verdict_clearance_conditions`). Waiving the gate is still refused (slice 6). Tests: load refusals and the skipped-inspector rule (quick); end to end, a failed verdict holds `release` while `notes` runs, a waiver is refused, the owner revises the writer and retries the check, the replacement is inspected afresh with both records kept; open items hold. Docs: recipes §5.9, runtime §8.1, §8.5, §8.10, gates §9.1.

2026-12-16. Slice 4, evidence to the correction target. `packet.held_inspections`: when a step is revised, its packet's `prior_feedback.revision.inspections` lists each check holding the previous version (valid report, not cleared, recorded since that version was accepted), with defects, open items and the verdict's sequence, and the report itself under `previous/checks/`. `INSTRUCTIONS.md` lists the defects to correct and the open items still to be settled. Tests (slow): the replacement flow checks the writer's manifest, report file and instructions while `release` stays held; a mixed report sends both lists. Docs: packets §7.1. Manual: `user/when-something-is-wrong.md` (new section *A check stopped the work*: a broken check, an unusable report, a problem in the work).

2026-12-16. Slice 5, resolve open items. A passing verdict with open items holds the inspector in verification instead of escalating. `resolve_with: owner`: `human_gate_opened {type: program_verdict, verdict_seq, items}`, a `verdict_items` pending decision and interaction request (choice `resolve`, one field per item), answered by `decide … resolve --answers {verdict, items}` or `answer`. `resolve_with: reviewer`: a runtime-made `<step>~settle` step (`reviews._settle_node`, path pattern extended in `state.py`) with the gate's reviewer settings, the inspector's inputs, the report and `open_items.json`; it returns the new runtime schema `baton:resolutions` (`formats/baton-resolutions-1.schema.json`), checked at intake against the held verdict. `verdicts.check_resolutions` checks the whole set: one conclusion with evidence per open item, nothing missing, repeated or unrequested, and the answer must name the held verdict (`decide.stale` otherwise). `engine._apply_resolutions` records `verdict_resolved` (new event type) beside the kept machine verdict: all satisfied passes the gate; a confirmed defect fails it as a program-found defect (Decision 0234, item 2), escalating `verdict_failed` with `confirmed_by`, and `held_inspections` hands it to the writer. A mixed report already escalates the defect first (slice 3). New label kind `verdict_items` in `defaults/labels.yaml`; the CLI help for `decide` names `resolve`. Tests: quick set checks and the settle step; end to end, the owner settles two items after stale, partial, empty and repeated answers are refused, the owner and a reviewer each confirm a defect that blocks a passing report and reaches the writer, a reviewer's answer for another verdict is rejected, and the owner settles through the interaction request. Docs: gates §9.1, runtime §8.2. Manual: `user/answer-questions-and-decide.md` (*Items a check couldn't decide*), `reference/commands.md` regenerated. Repair (full run of `28070f8` red): slice 3's `test_a_clean_verdict_clears_and_open_items_hold` still expected open items to escalate; it now asserts they wait on the resolver (`human_gate_opened`, clearance pending, release held).

2026-12-16. Full-suite runs for slices 2–4 (`2aa6ab5`, `286f859`, `d098f1c`) went red with 1, 16 and 24 failures, scattered across unrelated areas, while three runs overlapped on the machine (memory exhausted). Every failed test passed when rerun alone, except `test_manual_gen` reference drift caused by slice 5's `decide` help, fixed in slice 5. From here on, full runs are started one at a time (owner, 2026-12-16).

2026-12-16. Slice 6, exceptions. A `program_verdict` gate is waivable only with `waivable: true` (`reviews.resolve_gate`; otherwise `waive.not_waivable`). `engine._waive_verdict`: an exception covers one held result, named by `waive … --occurrence <verdict_seq>` (CLI, MCP and Api gain `occurrence`): refused without it (`waive.occurrence_required`), for another verdict than the one held (`waive.stale`), and before the inspector ran or when its report was unusable (`waive.not_held`; never in advance). `gate_waived` records `verdict_seq`, `resolution_seq?` and `covers`, the defect ids known on that result; the machine verdict is kept. Items still open go to the resolver (`_open_resolution` now takes the remaining items; the `~settle` step and its packet use the items it was readied with); when they are all satisfied, `gate_passed` records `verdict: failed, waived, covers`. A waived result is not sent to the writer as evidence (`held_inspections`). Tests: the waivable flag (quick); end to end, refusals in advance, without and with a stale occurrence, an exception that releases dependents while the verdict stays failed, no exception for a missing report, and an exception whose open item the owner then settles. Docs: gates §9.3, runtime §8.2 (`gate_waived`), packets §7.1, director-interface §13.1 (`waive` signature). Manual: `user/when-something-is-wrong.md` (*A check stopped the work*), `reference/commands.md` regenerated.

2026-12-16. Slice 7, status, explain and acceptance. `verdicts.checks(events, step)` derives each verdict gate's latest occurrence from `verdict_recorded`, `verdict_resolved` and `gate_waived` alone: the three answers, clearance as it now stands, defects (with resolver-confirmed ones), items still open, who settled what, any exception, and a `text` sentence. `status` carries it as `checks` on each inspector (and lists a `~settle` step with `review_of`); `explain` gives a line per check and returns `checks`; a `verdict_*` escalation and a `verdict_items` decision carry `check`, which the interaction request shows as a *What the check found* table (the page renders it as any table context item). `verdicts` is now imported at the top of `engine.py`. The Director skill gains *A check's verdict* (also in director-interface §13.3). New fixture `verdict-pair`: a second inspector, `compare_files`, whose program folder (pinned in the program's hash) holds the list of files that must stay unchanged and their originals, compared byte for byte. Tests end to end: with the rounds right but one file missing and one changed by one byte, the round check passes and the comparison holds the release; status, explain, the escalation and the request show both checks' answers; the writer gets only the comparison's report; after the replacement the round check's pass is stale, and the release is ready only after both checks pass on the new version. A waiting inspector records no verdict while its condition is not met and exactly one when it is. Compatibility with existing program steps, script, findings and judge gates rests on their own tests in the full suite. Docs: director-interface §13.1, §13.3, §13.8, §13.9; runtime §8.10. Manual: `user/check-on-your-work.md` (*What a check found*).

2026-12-16. All seven slices built; the full suite is green on `cfab246` (slice 7). Status `user-testing` until the owner has tried the change (Decision 0199).

