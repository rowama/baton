---
id: 2026-12-bounded-corrections
title: "Baton enforces shared correction limits and grants exactly the extra rounds the owner approves"
status: in-progress
level: major
decisions: ["0025", "0026", "0034", "0036", "0169", "0180", "0188", "0192", "0227", "0228", "0231", "0235"]
touches: [principles.md, design/recipes.md, design/runtime.md, design/packets.md, design/gates-and-reviews.md, design/director-interface.md, design/versioning.md]
manual: [user/answer-questions-and-decide.md, user/when-something-is-wrong.md, user/check-on-your-work.md, user/explore-a-recipe.md]
---

# Baton enforces shared correction limits and grants exactly the extra rounds the owner approves

## Request

### Problem

In the recipe-builder@23 draft the package writer produces a record, so the writer has to be a top-level step under the [current loader](../../src/baton/recipe.py). The rule check, review of rules left unchecked and final package review need the finished programs. They share three rounds with the writer. Moving review earlier loses the evidence it must inspect. Adding a second writer just to fit a group leaves two possible sources for the finished work.

Today a blocking gate outside a loop generally retries its own step. A rejection at an approval can therefore repeat the approval. A separate revision can reopen an accepted top-level step but cannot directly reopen the design inside its completed group. [Attempt numbers](../../src/baton/state.py) include unrelated dispatches. None of these actions by itself expresses a shared correction limit.

Even the existing group path gives an imprecise choice. In run `r_20261215_e9b8` on recipe-builder@22, event 168 stopped the third design round. At event 171 the owner chose “Give it another round”. Events 172, 201 and 231 started rounds four, five and six. The [label](../../defaults/labels.yaml) describes one round and the [engine](../../src/baton/engine.py) renews the full allowance.

### Acceptance criteria

1. **Declare the correction.** A recipe can name the outcome that calls for correction, the permitted destination, the unit counted, the subject sharing the limit, the bound and the allowed decisions at exhaustion. Baton exposes the effective rule for inspection before a run. Refuse ambiguous references, impossible routes under the applicable ratings, unidentifiable subjects and unbounded correction cycles. No scripts over the event log or instructions to the Director are needed.
2. **Count rounds exactly.** With a limit of three, the first draft submitted for late review is round one. Checks of the same draft share that round. Three findings and two failing checks on that draft still use one round. A clean third round passes. A blocking third round holds before round four. A skipped review creates no extra round. Preserve the original writer and the reviews after program construction.
3. **Count other events separately.** Demonstrate a limit on failures of a named gate, three owner send-backs per subject and three rejected example cases per program. A single case redirected to a different source counts once against that program. A batch naming two programs charges the right subjects. Require structured identities and rejection outcomes even when one approval covers several programs. Neither a dispatch nor free text substitutes for a rejection.
4. **Return the evidence.** A valid finding, a negative [program verdict](2026-12-program-verdicts.md) or a rejected approval can lead back to the stage able to correct it. Demonstrate both a return to package writing and a return through the design group's entry. Include the prior work, findings, reasons and applicable owner guidance. Recheck affected work and invalidate obsolete approvals. Keep unrelated work and unchanged program instances. Refuse unsafe overlap with work in flight.
5. **Separate recovery.** Show that an interrupted worker, an explicit worker failure, a request for information, a malformed result and a substantive rejection produce distinct outcomes. A recovery attempt alone never spends a review round. Preserve escalation of explicit failures, existing retry protections and the independent limits on attempts. Exercise the second interruption after the permitted recovery.
6. **Enforce every route.** Replaying events, rebuilding the cache, switching Directors, concurrent replies or a duplicate completion cannot alter counts or grant another return. Check ordinary groups, explicit revisions, retry, dispatch and resume through the same core. A manual revision cannot quietly restart an exhausted correction cycle. If multiple limits apply, display each and satisfy all before proceeding.
7. **Ask precisely.** At a limit show what stopped, the subject, counted evidence, amount used and each permitted choice with its effect. An owner can authorize exactly one more round. Starting at three, fail round four and show that round five cannot start. Also test an explicit three-round extension, stopping, and a separate permitted waiver of a named check. Preserve the owner's words, quantity, scope and decision history. Neither kind of permission implies the other.
8. **Keep clients consistent.** Check the same result in the CLI, MCP, owner questions, status, run summary and recipe explorer. Show lifetime use and the current allowance unambiguously. Reproduce the @22 case and replay its historical grant without changing it. Preserve behavior for recipes without correction declarations except for the separately decided extension behavior.

### Boundaries

Corrections stay in one run. No project triggers, new scheduler, general expression language or automatic dispatch. A declared return makes eligible work available through the normal dispatch path. This change does not authorize arbitrary revision inside a group. A changed candidate must meet its [acceptance requirements](2026-12-record-acceptance.md) again.

### Owner decisions

The owner accepted the recommendations for Q1–Q4 in [0231](../decisions/0231-correction-choices.md).

The owner approved the design and all four boundary choices on 2026-12-16. [0235](../decisions/0235-correction-limit-boundaries.md).

## Design

### A package reviewed after construction

Keep the package writer at the top level. Program construction stays between the approved design and late review wherever the recipe requires it. Each applicable review identifies the writer submission it inspected through its pinned inputs. Several checks can report on that submission. They share one round, and the first blocking outcome holds the affected work.

This fragment illustrates the approved recipe syntax. The step names illustrate a package with one writer. A recipe author could inspect the rule before starting a run.

```yaml
corrections:
  - id: package_review
    subject: {step: write_package}
    count: review_round
    limit: 3
    routes:
      - when: {step: check_rules, gate: program_verdict, outcome: defect}
        to: [{step: write_package}]
      - when: {step: review_unchecked_rules, gate: findings, outcome: blocking}
        to: [{step: write_package}]
      - when: {step: review_package, gate: findings, outcome: blocking}
        to: [{step: write_package}]
    at_limit: [stop, {extend: [1, 3]}]
```

`subject.step` identifies one body of work in the run. Its submission identifies a particular version of that work. A per-program rule instead names the `foreach` group whose runtime-assigned item ID identifies the program (§5.8). Include the enclosing instance IDs in the subject key. Keep iteration, attempt, source choice, display title and content hash out of that key. A review that covers several items must carry their IDs in validated input. Reject a result or answer if its subject cannot be matched to the held submission.

The rule ID is unique in the recipe. Each source names a step and a gate by index or unique type, using the gate references from §9.3. Its outcome must match the gate type. A destination names an earlier top-level step or a group entry. For example, a rejection at design approval can declare `to: [{group_entry: design_loop}]`. When several destinations are offered, show the owner what each would repeat. Match the chosen group instance by subject or by the group's single-instance identity. A reference that leaves several instances indistinguishable is invalid.

Require positive integer limits and extension quantities. A rule can offer a held waiver only for a gate that permits one. For per-case rejection, the declaration binds the program and case selectors to required fields of the rows in a named input of the approval. For example, `subject: {group: programs}` and `rows: {input: examples, subject_id: program_id, case_id: id}` identify which of the approval's examples belongs to each live program. Reject missing or ambiguous selectors at load and verify actual IDs against the issued rows at answer time.

Validate the declaration with the recipe, then resolve it against the run's ratings, active records, bindings and conditional steps. For every configuration in which a source can block, require a reachable destination that can produce replacement work for that source. Diagnose the rule, source and incompatible condition at inspection time. A skipped review contributes no evidence. The forward dependencies still form a DAG. To check boundedness, include group repeats and declared returns in the graph and remove edges proved to consume a finite allowance on a subject preserved around the cycle. The remaining automatic edges must be acyclic. Reject a route that can skip its charging point, mint a fresh subject on every pass, or renew its own allowance. Only an explicit owner decision can add permission.

### What counts

Use the run record to identify the evidence for each unit. Keep the rule and subject on each charge. Several rules may cite the same evidence.

| Recipe unit | Evidence for one unit | Example |
|---|---|---|
| `review_round` | Admission of one valid writer submission to its first applicable late review. Key it by the writer's result occurrence. Reserve permission before releasing a writer for correction and consume it when the replacement enters review. | Three findings across two checks of draft 1 use one round. A clean third draft passes. A blocking third draft holds the writer before draft 4. |
| `gate_failure` | One completed, substantive failed evaluation of the named blocking gate on the held result. Use the evaluation event sequence. | A second notification of that failure adds zero. An inspector that cannot run supplies no verdict about the package. |
| `owner_send_back` | One confirmed rejection decision per affected subject. The response identifies the submission, affected subjects and permitted destination. | Rejecting three cases for one program in one answer is one send-back of that program. |
| `rejected_case` | One rejected row per decision, program and case ID. Offer case IDs from that program's pinned examples. | Rejecting A/a and B/b charges one to each program. Redirecting A/a to another example source in the same decision adds zero. |

A batch approval uses the existing interaction with a structured response, for example `[{program: A, case: a, outcome: reject}, {program: B, case: b, outcome: approve}]`, plus the owner's confirmed words. Generate the expected rows from the held work and validate the whole answer before recording it. Require each requested row exactly once. Refuse missing, duplicate, foreign or superseded IDs. Persist the answer as one decision. A later rejection of the resubmitted case has a new decision identity. Neither a comment nor the number of worker attempts supplies a charge.

Record a submission's producer path, result event sequence and hashes. Identical bytes submitted after an authorized correction start a new round. A repeated completion for the original attempt keeps its original identity. If all late reviews are skipped, no round starts. A new review or Director picking up an existing submission finds its recorded round. Preserve lifetime use across revisions, alternate sources and re-triage.

Record every observed rejection even when the requested work is held. Three permitted send-backs authorize three returns. A fourth objection remains visible with its return pending. A third failed check or third rejected case reaches an evidence threshold and holds immediately. If one batch takes the rejected-case count from two to four, display four observed, threshold three. Apply any later grant to the recorded scope and amount and check the resulting threshold before releasing work. Siblings that can be corrected independently stay eligible.

### Reopening work and carrying evidence

1. Verify the source result and record the blocking finding, verdict or rejection against the current submission. Keep a judge's valid result and failed condition under Decision 0026. When the same occurrence qualifies for a group repeat and a correction, resolve the destination once and check both limits. Conflicting destinations require an explicit choice among permitted routes.
2. Derive the affected steps from the destination, its dependency closure and the actual input versions used. Hold stale checks, approvals and consumers immediately. Let in-flight work settle before changing its inputs, reopening a writer or issuing a replacement packet. Retain late evidence against the submission it inspected. Re-evaluate the hold under the lock when that work ends. Independent branches remain dispatchable.
3. Route to the original writer through revision bookkeeping, or reopen the identified completed group instance in a new iteration at its declared entry. Preserve the earlier iterations as evidence. A normal judge repeat still starts at `repeat_from`. An arbitrary `revise` of an inner step remains refused under Decision 0034. Re-expand a changed program list using echoed item IDs. Reuse a kept program instance only when its content and other required input versions still match.
4. Build the destination packet from stored work and evidence. Extend `prior_feedback` with the triggering check or decision, its source sequence, the rejected version, applicable findings or report artifacts, gate reasons and confirmed owner guidance. Materialize the previous output and artifacts by hash so a writer can amend them. A returning designer gets the previous design and the late package evidence. Reviewers receive the replacement and their prior findings under the existing review rules.
5. A changed submission reopens each applicable check and approval that certified its predecessor. The generic stale-step confirmation cannot certify a replacement that needs a fresh check. A recipe using deferred record acceptance must provide clearance for that same submission at handoff. The companion changes define verdict production and deferred publication. A findings gate and a human gate can exercise the correction path on their own.

### Durable authorization

Use the existing program-verdict integration for both machine and resolver findings. Match the current `verdict_recorded` sequence and, for a resolver-confirmed defect, its `verdict_resolved` sequence. Reuse the packet builder's inspection evidence for the exact held version, including when the destination is a design group instead of the inspected writer. A valid positive verdict with unanswered items goes to its resolver. Once an authorized correction replaces the candidate, close the old inspector hold and ready a fresh inspection when the replacement arrives. Otherwise the inspector would still be waiting for a separate retry decision about the superseded result.

Use one event-derived view in the engine for refresh, intake, group iteration, revision, retry, resume and dispatch. Before a mutating call advances work, take the run lock, finish any interrupted transition and resolve the current subject, submission, blocking evidence, available returns and all applicable limits. A queued dispatch must pass this check again when it starts. An ad hoc revision still needs the owner's reason and approval. If it would start another limited round, enforce the same ceiling.

Persist the authorized destination and affected subjects together, with the pinned rule IDs, cause sequence, units reserved or spent, any owner decision, and the submission it replaces. One durable event authorizes a return. Link its subsequent ready, stale and iteration events to it. Resume can finish missing effects by that reference. While any effect is pending, hold dispatch of affected work. Keep a single reservation for the open return to a subject and submission, including when two checks report concurrently. A recovery reuses that reservation. A stopped or superseded return closes the reservation without charging an unsubmitted draft. Rebuild the view from events after deleting the cache or taking over the lease.

For owner actions, bind the request ID to the held occurrence, subjects, counted evidence, permitted destinations, available choices and quantities. Validate the ID and quantity under the lock for CLI and MCP actions, including direct `decide` or `waive` on these holds. An old reference alone cannot distinguish two offers at the same path. Return the current request when the answer is stale. Persist the confirmed words, quantity, scope, previous ceiling and resulting ceiling with the decision so replay never has to infer its effect from a label. Multiple limits are conjunctive. Granting permission on one leaves each other hold visible and enforceable.

### Recovery

| Observation | Engine action |
|---|---|
| Confirmed crash or timeout, no delivered result | An opted-in step can become ready for one safe restart. Require evidence the worker has stopped, a safe-to-repeat operation and any fix required by the platform incident. A missing heartbeat or unknown external effect requires owner review. |
| Valid result with `status: failed` | Escalate immediately with the worker's explanation under Decision 0180. |
| Valid `blocked` result | Present the worker's questions. Deliver the confirmed answers with the retry. |
| Malformed envelope, invalid schema or failed provenance | Reject the result through existing intake. Apply the attempt limit and the repeated-failure circuit breaker where eligible. |
| Valid blocking finding, adverse verdict or rejected approval | Keep the substantive evidence and evaluate the declared return. A failed inspector or an unanswered question alone cannot charge the writer. |

Only the last row can trigger a substantive correction. Recovery and attempt limits apply independently of the review allowance. Establish repeat safety from the operation's declared effects and runtime evidence. A read-only project checkout by itself says nothing about an external submission. When the engine cannot establish safety, retain the evidence for the owner. A safe restart makes work eligible for normal dispatch.

The restart allowance follows the original work occurrence and pinned input versions across recovery attempts. Store its origin and the consumed restart in the log. A change of worker, attempt number, packet deadline or Director cannot create a second restart.

### Exact extensions and old runs

For an ordinary group, derive lifetime rounds from its iteration starts. The initial ceiling is `max_iterations`. Today a historical `iteration_started` after a retry records `budget_base`. Its ceiling was that base plus the pinned group's `max_iterations`. In the @22 example, event 171 approved a retry after three rounds and event 172 recorded base three. Replay therefore permits rounds four through six. If an old log ends between that decision and its iteration start, complete the recorded old decision under the same historical rule.

New group-limit decisions record an exact grant. With three rounds used, display “One more round allows round 4. If it still needs changes, we’ll ask again before round 5.” An explicit three-round extension sets the ceiling to six. Show lifetime use, current ceiling, outstanding reservations and remaining allowance in the same units. An owner who stops leaves the affected work unresolved under the existing abandonment rules. Simplifying the work uses a declared return and any required permission. A permitted waiver names the held gate occurrence, adverse evidence and owner reason under §9.3. Human approval still needs the owner's decision. A waiver adds zero rounds and an extension clears zero checks.

An existing loop gets the new one-round offer at its next undecided hold. Include the explicit effect in the request identity. Reject an answer to the earlier offer and show the replacement, even if its button has the same label. Preserve old decisions and in-flight packets. Older recipe loaders reject the unknown declaration. Prevent older engines from writing a log with exact grants they would misinterpret as a full renewal, including a run of a recipe with no new fields. Use the event format's readable-version check (§14.2) for the first new grant or correction fact, with an upcast that preserves legacy grant semantics. No historical event needs rewriting.

Fresh guidance may grant a review allowance only where the recipe declares a quantity and the owner confirms the effect. Show the effect before confirmation, for example “You have used 2 rounds and have 1 left. Giving new instructions starts an allowance of 3, for up to 5 rounds in total.” Record the confirmed guidance once. Preserve the separate send-back count and all earlier decisions.

### Inspection and acceptance evidence

The CLI and MCP plan and the recipe explorer show the same loaded rule, counted unit, subject, conditional checks, return destinations, base limit and allowed choices. At run time, the owner interaction, status and summary use the same event-derived view. For a held fourth draft after a one-round extension, show “All 4 package reviews have been used. The rule check still found a mismatch.” Link to the exact evidence and show what would run again for each offered choice. The summary also retains the earlier three-round limit and who granted round four.

Use a fixture with one package writer, intervening program construction, a later conditional review and a separate unaffected program. Drive it through the normal engine entry points. Check both return destinations, the clean and blocked third draft, two findings checks of one draft, identical replacement bytes, skipped review, every row of the recovery table and a second interruption. Add a two-program approval with mixed dispositions and a source switch. Exercise simultaneous replies, duplicate completions, a queued dispatch, stale confirmation, ad hoc revision at exhaustion and restart after each durable authorization boundary. Compare replay and cache rebuild with the live view and the owner-visible outputs. Use a minimal legacy event fixture reproducing @22 events 168, 171, 172, 201 and 231 alongside the new one- and three-round decisions.

### Doc edits

- `principles.md` §2 and `design/recipes.md` §5.3–§5.4 describe bounded corrections, their validation and how they coexist with groups.
- `design/runtime.md` §8.1, §8.2, §8.5 and §8.8–§8.10 cover counting, recovery, return destinations, revision and enforcement. `design/packets.md` §7.1 covers prior work and reasons.
- `design/gates-and-reviews.md` §9.1 and §9.3 separate a failed check from a grant to continue. `design/director-interface.md` §13.1, §13.8 and §13.9 cover inspection and exact choices. `design/versioning.md` §14.2 covers replay and migration.

### Manual edits

- `user/answer-questions-and-decide.md` shows the effect of one extra round, a larger grant, fresh guidance, a scoped waiver and stopping.
- `user/when-something-is-wrong.md` distinguishes a worker needing recovery from a valid review that sends work back, with the evidence each recipient sees.
- `user/check-on-your-work.md` shows lifetime use, remaining allowance and the subjects or checks holding the next action.
- `user/explore-a-recipe.md` shows how to find what a rule counts, where a correction goes and which choices the owner will have.

### Decisions

[0227](../decisions/0227-bounded-corrections.md) and [0228](../decisions/0228-exact-extensions.md) settle the direction. Retain the group judge, waiver, recovery and previous-work rules. Address the limit on ad hoc revision in [0034](../decisions/0034-revise-in-groups-deferred.md) explicitly. [0231](../decisions/0231-correction-choices.md) records the owner’s answers.

## Plan

Each slice includes its tests and the design and manual edits for the behavior it delivers.

| Slice | Outcome and acceptance evidence | Effort |
|---|---|---|
| 1. Exact extensions for existing groups | At the third failed round, a grant of one holds before round five. Exercise a grant of three, a stale reply, stopping and replay of the historical @22 grant, including an interruption between decision and iteration start (criteria 6–8). | M |
| 2. Declare and inspect correction rules | The loader, plan and explorer resolve the rule to its counted unit, subject, checks, destinations and owner choices. Test conditional and ambiguous references, missing identities and a cycle that escapes its limit (criteria 1 and 8). | M |
| 3. Return a reviewed draft to its writer | Record one round per submission and reserve the next before releasing the original writer. Keep the prior draft and adverse evidence in the packet. Exercise multiple findings, identical replacement bytes, skipped checks, verdicts and clean or blocked third drafts (criteria 2, 4 and 6). | L |
| 4. Reopen a design group | A declared return re-enters the right instance, rechecks its dependents and invalidates approvals for superseded work. Prove unchanged programs stay usable, in-flight work settles safely and an ordinary group repeat cannot release a second return (criteria 4 and 6). | L |
| 5. Enforce per-subject limits and decisions | Exercise a named gate failure, owner send-backs and rejected cases in a two-program answer. Test independent and shared work, alternate sources, concurrent replies, fresh guidance, exact grants and a permitted waiver with other limits still active (criteria 3, 6 and 7). | L |
| 6. Recover an interrupted attempt | Allow one safe restart for the same work and pinned inputs. Exercise a second interruption, explicit failure, blocked questions, malformed results and substantive rejection. Confirm the attempt and correction budgets independently (criterion 5). | M |
| 7. Verify all entry points and owner views | Exercise direct and queued dispatch, retry, revision and resume against an exhausted rule. Rebuild the cache, switch Directors and replay interrupted transitions. Compare evidence, lifetime use, remaining allowance and choices across CLI, MCP, status, summary, questions and explorer (criteria 6–8). | M |

## Log

2026-12-16. Proposed after reviewing the recipe-builder@23 draft and Baton at `08c4640`. The owner accepted Q1–Q4. Request and Design remain proposed. No implementation or change to the active run.

2026-12-16. Expanded the proposed design with recipe syntax, counting evidence, return destinations, packet contents, interruption and replay rules, historical group extensions, and acceptance cases. Decision 0235 records four recommendations for owner review.

2026-12-16. The owner approved the design and accepted all four recommendations in Decision 0235. Recorded the implementation slices and marked the change accepted.

2026-12-16. Slice 1, exact extensions for existing groups. An instance's lifetime ceiling is derived from its `iteration_started` events: new ones record `ceiling`; older ones are read as `budget_base` plus the pinned `max_iterations`, so the @22 grant (events 171, 172) replays rounds four to six. At the limit the owner's choices are `retry` (exactly one more round), `extend` with `rounds` (2 to `max_iterations`; CLI `decide --rounds`, MCP `rounds`, the request's `extend` schema) and `abandon`; each option's effect states its numbers, so a changed offer is a new request and an answer to the old id is `interaction.stale`. A grant records `grant`, `used`, `ceiling_before` and `ceiling_after` with the owner's words. A call that ends between the decision and the next round is finished from the recorded decision on the next refresh, under the rule it was recorded under. Event logs moved to `baton-events/2` (upcaster from 1 changes no data), so a runtime that reads only version 1 refuses a log with exact grants instead of reading them as a full renewal: the design asks for the readable-version check, and a whole-family bump is the mechanism §14.2 provides. Status, the run summary and checkpoint messages show rounds used against the ceiling and each grant. Modules: `groups.py`, `engine.py`, `interactions.py`, `labels.py`, `docs.py`, `versions.py`, `cli.py`, `mcp_server.py`, `defaults/labels.yaml`. Design: §5.4 (`recipes.md`), §8.2 and §8.5 (`runtime.md`), §13.1 (`director-interface.md`), §14.2 (`versioning.md`). Manual: `user/answer-questions-and-decide.md` (new section *Another round*), `user/check-on-your-work.md`, `reference/commands.md` (generated). Tests: `tests/test_bounded_corrections.py` (one round, three rounds, bounds, a one-round group, stopping, request identity, the @22 replay, interrupted legacy and exact grants, the event format, and the CLI answer with a stale offer); `test_groups.py`, `test_versioning.py`, `test_store.py` and the fit-check golden updated to the new behavior and format.

2026-12-16. Slice 2, declare and inspect correction rules. `corrections:` is a top-level recipe field (`models.Correction` and its parts; the published recipe schema regenerated), checked by the new `corrections.py` after the steps are indexed: unknown or ambiguous references, outcomes a gate cannot report, advisory sources, units a source cannot produce, destinations inside a group or not earlier than the source, a `foreach` entry that leaves instances indistinguishable, subjects without item ids, rows naming no input, a rating or owner's answer that leaves a source without a destination or a review round without its writer, a return that never charges its round, a per-item return that rebuilds the item list, and malformed or unpermitted choices. `corrections.describe` resolves each rule for `plan` (CLI text and JSON, MCP) and the explorer, which adds a *When work goes back* list (`explore.py`, `ui/explore.js`) and still shows a damaged rule with its problem. Design: `principles.md` §2, `recipes.md` §5.4, `director-interface.md` §13.1. Manual: `user/explore-a-recipe.md`. Tests: `tests/test_bounded_corrections.py` (the resolved rule in plan and explorer, 24 refused declarations, format bounds, a recipe without rules, a damaged rule in the explorer).

2026-12-16. Slice 3, return a reviewed draft to its writer. When a top-level step's gate reports an outcome a rule names (blocking findings, a failed program verdict or a resolver-confirmed defect, a rejected approval, a failed script), `engine._correct` records it against the subject's current submission instead of retrying the check: `correction_authorized` (one per subject and submission; a second check on the same draft adds `correction_evidence` and no round) or, when a rule's limit is used, `correction_held` and a `correction_limit` decision for the owner. The source escalates (`correction_pending`, owing the owner nothing) and `refresh` applies the return once nothing affected is in flight: the source's result kept as a failed check, the writer reopened through the revision path (`_reopen`, factored out of `revise`), dependents and sources stale, `correction_applied`. Dispatch of affected work waits meanwhile (`dispatch.correction_pending`). A review round is a writer submission that one of the rule's checks inspected (the submission accepted when the check was dispatched, once it handed in a result), so retries, recoveries and skipped checks add nothing and identical bytes after a return are a new round. The writer's packet carries `revision.corrections` with every cause, its findings, counts and the owner's words, beside the existing `inspections`. At the limit the owner can allow exactly one more, a declared larger quantity, or stop; a grant names its rule and subject, and another exhausted rule is asked next. An ad hoc revision of a held subject is refused (`revise.correction_limit`), and a check of a replaced submission cannot be confirmed unchanged (`decide.needs_fresh_check`). This slice handles step subjects returning to one top-level step; group entries and a choice among destinations come with slices 4 and 5. Modules: `corrections.py`, `engine.py`, `packet.py`, `interactions.py`, `docs.py`, `cli.py`, `models.py` (four events), `defaults/labels.yaml`, the director skill. Design: §8.2, §8.5, §8.9 (`runtime.md`), §7.1 (`packets.md`), §9.1 (`gates-and-reviews.md`), §13.1, §13.3, §13.8 (`director-interface.md`). Manual: `user/when-something-is-wrong.md`, `user/answer-questions-and-decide.md`, `user/check-on-your-work.md`. Tests: `tests/test_bounded_corrections.py` (the return with its evidence and unrelated work kept, two checks of one draft, the clean and blocked third draft with one more round, stop and an ad hoc revision refused, identical bytes, a skipped review, a retried review attempt, late evidence from work in flight, a recipe without rules, replay with a rebuilt cache and another Director, and a failed program verdict through the real inspector).

2026-12-17. Slice 4, reopen a design group. A destination `{group_entry: <group>}` naming a top-level group with one instance is now carried out: once nothing affected is in flight and the subject is still on the replaced submission, `engine._reenter` starts one more round of the instance at its first step (`iteration_started` with `correction` and `entry: true`), stales the work that depended on the group, and leaves a `foreach` group whose source runs again to re-expansion (`_stale_dependents`, now shared with `_reopen`): a kept item keeps its accepted instance unless a step in it reads the changed work directly. Steps before `repeat_from` keep their `i1` paths and are revised in place (the first readied with the evidence, the rest stale), which keeps every round's paths unchanged without a per-round base. Reopening needs one of the instance's rounds as well as the rule's permission: `_correction_limits` adds `group:<group>` to the counts, a used-up group holds the check, and the owner's grant there is recorded with `group` and counted by `View.ceiling` (offered with the round-limit labels, `correction_rounds`). The reopened round's packets carry `previous_round.corrections` and `previous_round.inspections`, and `INSTRUCTIONS.md` now lists what each check found, for revisions too. A stale approval or check of the replaced work cannot be confirmed unchanged. A source inside a group returning to its own entry (the same occurrence ending a judge round) is not carried out at run time yet; it keeps the ordinary group repeat (slice 5). Modules: `engine.py`, `groups.py`, `packet.py`, `defaults/labels.yaml`. Design: §8.2, §8.5 (`runtime.md`), §7.1 (`packets.md`), §13.8 (`director-interface.md`). Manual: `user/answer-questions-and-decide.md`, `user/when-something-is-wrong.md`. Tests: `tests/test_bounded_corrections.py` (the late review reopening the design with the evidence, unchanged programs kept and built once, an ordinary repeat inside the reopened group releasing nothing, the superseded approval refused and approved afresh, steps before `repeat_from` revised in place, a group out of rounds holding and one more round granted, and work in flight settling first).
