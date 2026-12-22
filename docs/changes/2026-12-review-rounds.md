---
id: 2026-12-review-rounds
title: "Each review round has its own job: find everything, then justify anything new, then only confirm the fixes"
status: user-testing
level: major
decisions: ["0012", "0018", "0035", "0188", "0192", "0227", "0228", "0244"]
touches: [design/gates-and-reviews.md, design/packets.md, design/recipes.md, design/runtime.md, design/experts.md, design/director-interface.md, design/versioning.md]
manual: [user/when-something-is-wrong.md, user/answer-questions-and-decide.md, user/check-on-your-work.md, admin/director-commands.md]
---

# Each review round has its own job: find everything, then justify anything new, then only confirm the fixes

## Request

### Problem

Owner, 2026-12-21: reviewers "come up with something new on every try". A rule should dissuade finding issues for the sake of finding something. A second review may add a few issues, but should justify why they were not found before. A valid issue missed in the first round is a quality failure, and an improvement opportunity if it keeps happening. The third review should only check that all previous issues are resolved.

Today every round has the same job. The reviewer's packet (§7.1) lists the previous evaluation's findings and says "Give new findings new ids", so a late finding costs the reviewer nothing, needs no explanation, and blocks as a first-round one does (§9.2). Nothing counts it.

Evidence, from the three reviews in the owner's recipe projects that ran more than one round (`findings_recorded` events):

| Review | Findings in round 1 | New findings in each later round |
|---|---|---|
| Design audit, `r_20261119_ee96` | 19 | 5, 7, 5, 7, 3, 5 |
| Design audit, `r_20261215_e9b8` | 8 | 7, 0, 1, 0, 0 |
| Package review, `r_20261215_e9b8` | 26 | 2, 5 |

- 47 findings were new after round 1, and 45 of them blocked.
- Those read in full (the 15 in `r_20261215_e9b8`) are specific and argued, not filler. By their own text, several came from the revision (AUD-11, AUD-12 and AUD-14 are about text written to fix round 1) or from an answer not carried into it (AUD-09, AUD-10). Others look as if they could have been found earlier (AUD-13, AUD-15, AUD-16).
- AUD-16 was first reported in round 4: the design contradicted the owner's brief. A round that may only confirm fixes would have had to let it pass or have somewhere to put it.
- All three first rounds reported incomplete coverage (`partial`), mostly because material they needed was not in the packet or not built yet. Some late findings may be a packet's fault, not a reviewer's.

### Acceptance criteria

1. **Round 1 finds everything.** The reviewer is told that this is the round for reporting every problem, that a clean result is a good result, and that a finding must say what goes wrong if it is not fixed.
2. **Round 2 justifies anything new.** Each new finding says where it came from: the revision (naming the earlier finding whose fix caused it), new information (naming the owner's answer), or missed (saying what in the earlier version already showed it). Baton refuses a review result with a new finding that lacks this, or that names a finding or answer that does not exist.
3. **Round 3 and later only confirm.** The reviewer checks every earlier finding of the review, not only the last round's, and whether the fixes broke anything. A missed finding is kept on record but does not send the work back.
4. **A late serious problem is never hidden.** The owner sees it before accepting the work.
5. **Every miss is counted.** Statistics count missed findings per review step and per reviewer, apart from findings the revision or new information caused. Repeated misses open an improvement case that carries the review's coverage notes, so a poor packet or rubric can be told from a poor reviewer.
6. **The owner can start a review over.** The next round is then a full first round. When the reason is a fault in Baton or the recipe, the review's misses so far are left out of the counts.
7. **Old records still read.** Runs recorded before this change replay to the same state.

### Owner decisions

The owner answered the five open questions on 2026-12-21: [0244](../decisions/0244-review-rounds.md). The owner approved the Request and Design on 2026-12-22.

## Design

### Where the rules live

In the runtime, for every review in every recipe: `review` gates and steps that return `baton:findings`. Recipes declare nothing. The round is the number of evaluations of the review's line (§9.2) since the review last started over, so it doesn't depend on a loop's or a correction rule's own count.

### What the reviewer is told and given

| Round | Told | Given in addition |
|---|---|---|
| 1 | Report every problem now; a clean result is a good result; each finding's `detail` says what goes wrong if it is not fixed | |
| 2 | Check each earlier finding; report a new one only with its origin | The version reviewed last time |
| 3 and later | Check each earlier finding and what its fix touched; do not look for new problems, but report a serious one you come across | The same, and every earlier finding of the line |

Today only recipe-builder's audit sees the version it reviewed before. Without that a reviewer cannot show that a problem was already there, so the packet adds the previously reviewed result (and, for work in the tree, the commit reviewed last time).

### A new finding's origin

`baton:findings` gains an optional `origin` on each finding. From round 2 it is required on any finding whose id the line has not seen:

| Origin | Evidence | Baton checks |
|---|---|---|
| `revision` | `caused_by`: the earlier finding whose fix caused it | The finding is on this line and was reported before |
| `new_information` | `answer`: the owner's answer | The answer was recorded after the previous round |
| `missed` | `shown_by`: where the previous version already showed it | It is not empty |

A result that fails a check is rejected with the reason, and the review is retried as today. Baton cannot check that a reviewer chose the origin honestly. The statistics show all three origins, so a reviewer that never admits a miss stands out.

### What blocks

| Finding | Round 2 | Round 3 and later |
|---|---|---|
| An earlier finding still there | Blocks | Blocks |
| New, `revision` or `new_information` | Blocks | Blocks |
| New, `missed` | Blocks | Recorded as *late*; does not send the work back |

"Blocks" always means at a severity the gate's `block_on` names. A late finding stays late in the rounds after it.

- **When something else blocks,** the work goes back anyway, so its late findings go with it.
- **Late and `critical`:** the step stops and asks the owner: allow one more round to fix it, or go on and accept the risk.
- **Late and `high`:** shown with the owner's next approval in the run. If no approval lies ahead, it is asked at once, as a critical one is.
- **Late and lower:** kept in the record and the run's summary.

### Counting misses

- Each `missed` finding, in any round and at any severity, is one hit on the review step and on the reviewer who had the previous version. `stats` shows the hits beside the other origins.
- A `missed_in_review` case opens at three blocking misses in one run, or at any in two runs of the same review step. A `high` or `critical` miss found in round 3 or later opens one by itself. "Blocking" here means at a `block_on` severity, whether or not the round let it block.
- The case carries the findings, their `shown_by`, and the coverage notes of the round that missed them.

### Starting a review over

The owner asks; the Director records it with the owner's words and one of two reasons:

- `work_changed`: the owner wants the work itself changed. Revising the reviewed step at the owner's request does this without a separate command.
- `process_fault`: Baton or the recipe caused the trouble. The review's misses so far in this run are left out of the counts and open no case.

The next evaluation is round 1. Starting over adds no rounds to a loop or correction limit; if the limit is used up, the owner is asked for the extra round in the same question.

### Doc edits

- `design/gates-and-reviews.md` §9.2: the job of each round, origins, what blocks, late findings, starting over.
- `design/packets.md` §7.1: what a reviewer is told and given in each round.
- `design/recipes.md` §5.4: a review's round is separate from a loop's or a correction rule's count.
- `design/runtime.md` §8.2: `round`, `origin` and `late` on `findings_recorded`; the event for starting over; the escalation for a late finding.
- `design/experts.md` §12.4: hits, and the `missed_in_review` detector.
- `design/director-interface.md` §13.8: how a late finding is put to the owner, and the command to start a review over.
- `design/versioning.md` §14.2: the fields are additive; evaluations without `round` are counted in order.

### Manual edits

- `manual/user/when-something-is-wrong.md`: what happens to a problem found late, and asking for a review to start over.
- `manual/user/answer-questions-and-decide.md`: the two choices for a problem found late.
- `manual/user/check-on-your-work.md`: how a late problem is shown.
- `manual/admin/director-commands.md`: the command to start a review over.

### Decisions

- [0244](../decisions/0244-review-rounds.md): the owner's answers.

## Plan

### Slice 1: a reviewer knows its round and accounts for what is new

- **Outcome:** each round's packet states its job and holds the version reviewed last time; from round 2 a new finding without a checkable origin is refused.
- **Criteria:**
  - The first round is told to report everything, and that a clean result is good (criterion 1).
  - A result with a new finding that lacks an origin, or names a finding or answer that does not exist, is rejected as the review's own attempt (criterion 2).
  - A reviewer in round 3 sees every earlier finding of the line (criterion 3, first half).
  - Evaluations recorded before this change count as rounds, and a packet from before is judged without the rule (criterion 7).
- **Effort:** M

### Slice 2: a problem missed until round 3 does not send the work back, and is never hidden

- **Outcome:** a late finding is recorded as late; the owner sees a serious one before accepting the work.
- **Criteria:**
  - From round 3 a `missed` finding does not block, whether the review stands alone, judges a loop or is named by a correction rule (criterion 3).
  - `critical` stops and asks; `high` is shown with the next approval, or asked at once when none lies ahead (criterion 4).
  - The owner can allow one more round for it, or accept the risk, in the CLI, MCP and interaction requests.
- **Effort:** L

### Slice 3: the owner can start a review over

- **Outcome:** a review begins again at round 1 when the owner asks, with a reason.
- **Criteria:**
  - Revising the reviewed step at the owner's request, or the command, makes the next evaluation round 1; a declared correction or an extra round does not (criterion 6).
  - Starting over leaves every limit as it was.
- **Effort:** M

### Slice 4: every miss is counted

- **Outcome:** statistics show misses per review step and reviewer, and repeated ones open an improvement case.
- **Criteria:**
  - `stats` counts each origin; a miss is charged to the reviewer of the round before it (criterion 5).
  - A `missed_in_review` case opens at three blocking misses in a run, at any in two runs of the same step, or at one `high` or `critical` miss from round 3 on, once each, with the coverage notes.
  - Misses before a `process_fault` restart are left out (criterion 6).
- **Effort:** M

## Log

### Slice 1: a reviewer knows its round and accounts for what is new

- **Commit:** `2026-12-review-rounds: Slice 1, a reviewer knows its round and accounts for what is new`
- **Summary:** `Finding` gains `origin`, `caused_by`, `answer` and `shown_by`; `reviews.py` counts a line's rounds, lists every finding it has reported and checks a new one's origin at intake; the packet tells each round its job and adds the version reviewed last time (`previous/reviewed/`), earlier rounds' findings and what the owner said since. `findings_recorded` records `round` and each new finding's origin. "New information" covers the owner's answers and any other decision with words, since a rejection note changes the work as an answer does. Tests: `tests/test_review_rounds.py`. Repaired in a commit of its own: the published `formats/baton-findings-1.schema.json` had not been regenerated (found by the full run; the quick gate's selection had skipped its check).
- **Review:** none yet
- **Accepted:** not yet

### Slice 2: a problem missed until round 3 does not send the work back, and is never hidden

- **Commit:** `2026-12-review-rounds: Slice 2, a problem missed until round 3 is late and never hidden`
- **Summary:** a `missed` finding from round 3 on has the status `late` and does not block. A serious one escalates the step (`late_finding`: `fix` or `accept`) or is shown once with the next approval (`late_findings`). `fix` fails the gate through its ordinary route and grants the round or attempt itself when a limit is used up, so the owner is not asked twice. An approval that may yet be skipped is not counted as ahead. Built beyond the design as approved: when something else sends the work back, its late findings go with it. Tests: `tests/test_review_rounds.py` (standalone review, loop at its limit, correction rule, both ways a `high` one reaches the owner, the request's table).
- **Review:** none yet
- **Accepted:** not yet

### Slice 3: the owner can start a review over

- **Commit:** `2026-12-review-rounds: Slice 3, the owner can start a review over`
- **Summary:** `restart-review` (`restart_review` over MCP) and an owner-approved `revise` record `review_restarted`; the next evaluation is round 1, told to judge the work afresh, while earlier findings and accepted risks stay known. A `revise` also starts over the reviews of what depends on the revised step, since that work changes with it. The command is refused while the review runs. The extra round at a used-up limit stays its own decision, which the Director asks for together with starting over. Tests: `tests/test_review_rounds.py`.
- **Review:** none yet
- **Accepted:** not yet

### Slice 4: every miss is counted

- **Commit:** `2026-12-review-rounds: Slice 4, every miss is counted`
- **Summary:** `reviews.misses` lists what each run's reviews missed and charges it to the reviewer of the round before; `stats.reviews` gains `origins` and `missed`; the `missed_in_review` detector opens a case on a pattern (three blocking misses in a run, or any in two runs) or on a serious late one, once per trigger, review and run, with the coverage notes. Read from the decision: "any in two runs" counts misses at a severity the gate blocks on, since a trivial one is no pattern worth a case; two runs are compared within one recipe version. A `process_fault` restart clears the counts from then on and does not remove a case already open. Tests: `tests/test_review_rounds.py`.
- **Review:** none yet
- **Accepted:** not yet
