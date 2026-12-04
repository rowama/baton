---
id: "0194"
title: "The owner's answers to a step that asked nothing: a step not yet started or a loop instance takes them; each carries its question; guesses are not turned into questions, and findings raise no decision"
status: accepted
date: 2026-12-03
source: 'Owner, 2026-12-03, answering change 2026-12-answers-without-a-question''s open questions Q1-Q4: "All as suggested."'
sections: ["§13.1", "§13.8", "§7.1"]
---

# 0194. The owner's answers to a step that asked nothing: a step not yet started or a loop instance takes them; each carries its question; guesses are not turned into questions, and findings raise no decision

## Context

Decision [0184](0184-answers-outside-a-blocked-step.md) lets the owner's answers in at any decision that retries the work, but only for questions a step asked. Change [2026-12-answers-without-a-question](../changes/2026-12-answers-without-a-question.md) raises four questions, listed there as Q1 to Q4 with suggested answers.

## Decision

- **Q1. Which steps.** `decide <run> <ref> answer` records answers for a step whose current attempt has not started (ready, or waiting on dependencies or a binding), or for a loop instance, meaning the step its current round runs next. A step in flight or passed is refused; a passed step's route is `revise` (§8.9).
- **Q2. The answer's shape.** An answer whose id matches none of the step's open questions carries `ask` (the question, in words the owner confirmed), with `id`, `answer` and `owner_words`. Without `ask` it is refused, so a misspelt id never becomes a free answer.
- **Q3. Guesses.** Baton does not turn a passed result's guessed decisions into open questions; recipes that need that refuse guesses with a gate (Decision [0186](0186-builder-asks-not-guesses.md)).
- **Q4. Findings.** A review finding that only the owner can settle raises no pending decision for now; the Director relays it, and the owner answers through this route.
