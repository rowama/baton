---
id: 2026-12-bounded-corrections
title: "Baton enforces shared correction limits and grants exactly the extra rounds the owner approves"
status: proposed
level: major
decisions: ["0025", "0026", "0034", "0036", "0169", "0180", "0188", "0192", "0227", "0228", "0231"]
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

## Design

Proposed for the owner's review under [0231](../decisions/0231-correction-choices.md).

**One rule, several sources.** Extend the existing group and gate machinery. A recipe declares a bounded correction with a stable name, a counted outcome, a subject, the checks and return destinations it covers, a positive limit and available owner choices. Resolve those references against the applicable plan. Reject cycles with an unbounded route or a reset that can repeat indefinitely. Keep the dependency graph for forward work. A correction reopens earlier work within that graph. It cannot introduce steps or start another run.

**A concrete example.** The package rule covers the rule check, the review of unresolved rules and the final package review when applicable. All three inspect the same identified draft. Entering review for the first time starts round one. A qualifying correction followed by resubmission starts the next round, even if the writer returns identical bytes. A repeated delivery of an existing result, a crash, or another finding on the same submission does not. Intermediate builds have their own checks. Record the blocking evidence before making the writer eligible again.

**Independent counts.** For a gate limit, count distinct completed outcomes of the named kind. For an owner rejection, bind the decision to the affected subject and, where applicable, case. Use stable program identities across source changes and revisions. Replacing a source as part of the same rejection adds no second charge. Keep the owner's total for the run. A recipe can grant fresh review rounds for new confirmed guidance only when that effect and quantity are explicit. Preserve all earlier counts in the record.

**Return and resume.** Use the existing revision and iteration paths to carry the prior work and reasons, reopen a group at its declared entry and invalidate dependent evidence. A single authorized route can proceed automatically. Otherwise present the permitted alternatives or request necessary permission. Wait for in-flight work to settle. A recipe may separately allow one safe restart after a confirmed crash or timeout without a result. Require evidence the worker stopped and repetition is safe. An explicit failure or uncertain effect goes directly to the owner.

**One enforcement point.** Under the run lock, check the proposed transition against the pinned rules and recorded grants before making work eligible. Recheck at dispatch so stale clients cannot bypass the hold. Associate each charge and grant with its triggering event. Resume interrupted transitions from the log without charging twice. Rebuild status and owner choices from the same facts. Disallow an extension on the wrong subject, a consumed decision or a superseded request.

**Existing loops.** A new unqualified retry at a group limit grants one round. Show the exact grant and resulting ceiling in the interaction, including when proposing a larger extension. Preserve the meaning of historical full allowances on replay. If an outstanding offer changes meaning, replace the question before accepting a reply. Separate controls for stopping, simplifying through a declared return, extending and accepting a permitted risk keep their distinct effects.

### Doc edits

- `principles.md` §2 and `design/recipes.md` §5.3–§5.4 describe bounded corrections, their validation and how they coexist with groups.
- `design/runtime.md` §8.1, §8.2, §8.5 and §8.8–§8.10 cover counting, recovery, return destinations, revision and enforcement. `design/packets.md` §7.1 covers prior work and reasons.
- `design/gates-and-reviews.md` §9.1 and §9.3 separate a failed check from a grant to continue. `design/director-interface.md` §13.1, §13.8 and §13.9 cover inspection and exact choices. `design/versioning.md` §14.2 covers replay and migration.

### Manual edits

Explain how many rounds remain, what failed, what will be repeated and exactly what each choice authorizes in the decision, troubleshooting, status and recipe explorer topics.

### Decisions

[0227](../decisions/0227-bounded-corrections.md) and [0228](../decisions/0228-exact-extensions.md) settle the direction. Retain the group judge, waiver, recovery and previous-work rules. Address the limit on ad hoc revision in [0034](../decisions/0034-revise-in-groups-deferred.md) explicitly. [0231](../decisions/0231-correction-choices.md) records the owner’s answers.

## Plan

Define implementation slices after the owner approves the Request and Design.

## Log

2026-12-16. Proposed after reviewing the recipe-builder@23 draft and Baton at `08c4640`. The owner accepted Q1–Q4. Request and Design remain proposed. No implementation or change to the active run.
