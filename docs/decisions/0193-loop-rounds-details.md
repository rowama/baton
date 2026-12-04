---
id: "0193"
title: "Loop rounds: every step that runs again, except reviewers, gets its previous round; other steps may ask for it by reference; recipe-builder's audit gets the designer's evidence and checks quoted `stated` entries"
status: accepted
date: 2026-12-03
source: 'Owner, 2026-12-03, answering change 2026-12-loop-rounds-carry-their-work''s open questions Q1-Q4: "All as suggested."'
sections: ["§5.2", "§7.1", "§8.5", "§5.7"]
---

# 0193. Loop rounds: every step that runs again, except reviewers, gets its previous round; other steps may ask for it by reference; recipe-builder's audit gets the designer's evidence and checks quoted `stated` entries

## Context

Decision [0192](0192-loop-rounds-carry-the-previous-work.md) settles that a step that runs again in a review loop receives its previous round's result automatically. Change [2026-12-loop-rounds-carry-their-work](../changes/2026-12-loop-rounds-carry-their-work.md) raises four questions, listed there as Q1 to Q4 with suggested answers.

## Decision

- **Q1. Which steps.** Every step that runs again in a later round of a `repeat_until` instance, except reviewers (a step whose output is `baton:findings`, or a review step), receives its own accepted result from the previous round. A reviewer already has its earlier findings as `prior_findings`.
- **Q2. A reference.** `group.previous_iteration.steps.<id>.output[.<path>]` and `group.previous_iteration.steps.<id>.artifacts.<name>` resolve inside a `repeat_until` group to that step's accepted result in the previous iteration. They are `not_applicable` in iteration 1 and when the step has no accepted result there.
- **Q3. The audit gets the evidence.** In recipe-builder 12 the audit receives the designer's evidence (`profile`, `research`, `context`) and the previous round's design.
- **Q4. `stated`.** recipe-builder 12's ledger has the status `stated`: the owner said it in an input the step was given, with `source {input, quote}`. The audit checks the quote against that input and treats a matching entry as the owner's word. `check-guesses` passes a `stated` decision as it passes a `confirmed` one.
