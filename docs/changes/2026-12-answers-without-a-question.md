---
id: 2026-12-answers-without-a-question
title: "The owner can give answers to a step that asked nothing, and they reach its next attempt and its review"
status: in-progress
level: standard
decisions: ["0181", "0184", "0186", "0194"]
touches: [design/director-interface.md, design/packets.md]
manual: [user/answer-questions-and-decide.md, reference/commands.md]
---

# The owner can give answers to a step that asked nothing, and they reach its next attempt and its review

## Request

### Problem

In the owner's recipe-builder run `r_20261119_ee96` (`recipe-builder@7`, baton-recipes, 2026-12-02), the owner answered seven choices and Baton had nowhere to put them. The issue report is `issues/2026-12-02-answers-to-guessed-choices-on-a-ready-step.md`.

- `shape/x5b12127/i4/design` passed with six guessed (`inferred`) decisions and no questions. The audit then raised F33 ("choices unconfirmed"), F35 and F40. The loop was below its round limit, so nothing was pending. `i5/design` was simply ready.
- Every route refused. `decide … retry --note` gave `decide.nothing_pending` (no iteration limit). `decide … answer --answers` needs open questions, and the design asked none. `retry|reject --answers` match only open questions. `dispatch` takes no answers. `accept-risk` records a risk, not an answer.
- With the owner's explicit one-time approval, the Director wrote the answers through Baton's internals as `human_decision {kind: answers}` on `i5/design` (d284). That event shape already works end to end: the i5 design packet listed the answers under "The owner's earlier answers", and the i5 audit's packet carried them as `answers_earlier` (Decision [0181](../decisions/0181-first-use-feedback-routing-and-answers.md), item 2). What's missing is a sanctioned way to record them.

Decision [0184](../decisions/0184-answers-outside-a-blocked-step.md) lets answers in at any decision that retries the work, but only for questions a step asked. A design that guesses leaves nothing to answer. Since Decision [0186](../decisions/0186-builder-asks-not-guesses.md), `recipe-builder@10` and later refuse guessed decisions, but smaller guesses still pass. Runs on older versions, and any recipe without such a gate, hit the same wall. More generally, a review's finding often asks for something only the owner can supply, and the owner should always be able to say it.

### Acceptance criteria

1. **A route for answers without a question.** `decide <run> <step> answer --answers <file> --note "<owner's words>"` records the owner's answers for a step that is ready, or waiting on its dependencies in the current round (Q1), whether or not it has open questions. One `human_decision {kind: answers, decision: recorded}` is written on the step (`attempt: null`), with a `decision_id`. It changes no step's state. MCP `decide` takes the same arguments.
2. **An answer carries its question.** An answer whose `id` matches none of the step's open questions must carry `ask`: the question the owner answered, in words the owner confirmed (Q2). It also carries `answer` and `owner_words`, as every answer does. An unmatched id without `ask` is refused (`decide.answer_needs_ask`), so a misspelt id never quietly becomes a free answer. Answers that match an open question are checked and recorded as today.
3. **Ref forms.** `<step>` may be the step path or, for a loop instance (`shape/x5b12127`), the instance path. An instance path means the step the current round runs next, from `repeat_from` on. A step whose attempt is in flight, or that has passed, is refused with the reason (`decide.answers_not_now`) (Q1).
4. **They reach the work.** The next packet of that step, and of every later round of it, lists the answers in `prior_feedback.answers_earlier`, each with its `ask`. So does the packet of any step that reviews it (as today for d284). `INSTRUCTIONS.md` shows the `ask` beside each answer.
5. **The Director knows the route.** The Director skill (and §13.3) says: when the owner answers something no question asked (for example, the choices a review flagged as unconfirmed), confirm the answers back, then record them with `decide <step> answer`, before dispatching the step. Never by any other means.
6. Tests show each criterion: engine tests for 1–3 (an `@7`-shaped run included), packet tests for 4, and a skill test for 5.

### Open questions

Answered by the owner on 2026-12-03, all as suggested ("All as suggested."; Decision [0194](../decisions/0194-answers-to-a-step-that-asked-nothing.md)): Q1, a step not yet started or a loop instance, never one in flight or passed; Q2, an answer to an unasked question carries its `ask`; Q3, guesses are not turned into questions; Q4, findings raise no decision.

## Design

`engine._decide_open_answers` (the `answer` decision) no longer requires open questions. It takes the open questions asked at `ref` (as today, possibly none) and splits the owner's answers in two. Answers whose `id` one of those questions asks are checked and recorded as today (`_check_open_answers`, one record per asking attempt, `open: true`). Every other answer is a free answer: it must carry a non-empty `ask` besides `id`, `answer` and `owner_words` (`decide.answer_needs_ask` names the ids without one, and lists the open question ids, so a misspelt id is caught). Ids must be unique.

Free answers need a step that can still take them (`_free_answer_target`). A loop instance path (`groups.locate_instance`) means the first step of the instance's current iteration that has not passed, in recipe order, from `repeat_from` on in a later round. A step path must be in its instance's current iteration (`View.live_reason(path, dispatch=False)` is `None`) and be `blocked_on_deps` or `ready`. Anything else is refused with `decide.answers_not_now`, which gives the state and, for a passed step, points to `revise`. Everything is checked before anything is recorded. The free answers are then written as one `human_decision {kind: answers, decision: recorded, attempt: null, answers, note, decision_id}` on the target step: the shape d284 proved `answers_earlier` already carries to the step's later attempts, its later rounds and its reviewers. `packet.answers_earlier` keeps `attempt: null` entries for the step's own next attempt as well (today it skips only the previous attempt's answers, which are `prior_feedback.answers`). `render_instructions` shows each answer's `ask`, and says "given before your attempt" where `attempt` is `null` rather than "attempt None". The outcome is `recorded`, with the decision ids and the step the free answers went to. CLI and MCP pass the arguments through unchanged. Only their help text changes.

### Doc edits

- `design/director-interface.md` §13.1, the `decide` row: `answer` without open questions, free answers with `ask`, the ref forms and the refusals. §13.3, the skill: record answers to what no question asked with `decide <step> answer`, after confirm-back, before dispatch. §13.8: free answers are confirmed back like any other, with the question in the owner's terms.
- `design/packets.md` §7.1: an `answers_earlier` answer may carry `ask`, and an entry's `attempt` may be `null` (given before the step's attempt).

### Manual edits

- `manual/user/answer-questions-and-decide.md`, "Choices made on a best guess": you can answer even when nothing asked you (for example, when the check says your choices are unconfirmed), and your answer reaches the next round and its check.
- `manual/reference/commands.md` (generated): the `decide` help for `answer`.

### Decisions

- [0194](../decisions/0194-answers-to-a-step-that-asked-nothing.md) (new, accepted): which steps, the answer's shape, no guesses turned into questions, no decision raised by findings.
- [0184](../decisions/0184-answers-outside-a-blocked-step.md) (existing): extended from asked questions to any answer the owner gives a step.
- [0181](../decisions/0181-first-use-feedback-routing-and-answers.md) item 2 (existing): `answers_earlier` is the carrier.
- [0186](../decisions/0186-builder-asks-not-guesses.md) (existing): why guesses are not turned into questions.

## Plan

### Slice 1: answers to a step that asked nothing

- **Outcome:** `decide <run> <step|instance> answer --answers <file> --note` records the owner's answers for a step that asked nothing, and they reach its next attempt, its later rounds and its review.
- **Criteria:**
  - An `@7`-shaped loop below its limit, its next design ready, no open questions: free answers with `ask` are recorded on that step (`attempt: null`). The next design packet and the audit's packet list them with their `ask`.
  - An instance path resolves to the round's next step.
  - A free answer without `ask` is refused with the open question ids listed, and nothing is recorded. A mix of open-question answers and free answers records both.
  - A step in flight, a passed step and a step outside the current round are refused (`decide.answers_not_now`), and nothing is recorded.
- **Effort:** M

### Slice 2: the Director knows the route, and the owner can read about it

- **Outcome:** the skill and §13.3 say how to record answers to what no question asked. The manual tells the owner they can.
- **Criteria:**
  - A skill test checks the rule in the shipped skill (and §13.3 matches it).
  - The manual topic and the generated command reference are current (`tests/test_manual.py`).
- **Effort:** S

## Log

### Slices 1 and 2: answers to a step that asked nothing, the Director's route and the manual

- **Commit:** 2026-12-answers-without-a-question: Slices 1 and 2, answers to a step that asked nothing, the Director's route and the manual
- **Summary:** The two planned slices are one commit, because both edit the same part of §13.1–§13.3 and the CLI help. `engine._decide_open_answers` splits the owner's answers. Those an open question at `ref` asks (the step, or for an instance its steps) are checked and recorded as before. Every other answer is free: `_check_free_answers` requires `{id, ask, answer, owner_words}`, unique ids, and `ask` (`decide.answer_needs_ask`, which lists the open questions). `_free_answer_target` resolves a loop instance to the first step of its current round that has not passed, and requires a step in the current round that is `blocked_on_deps` or `ready` (`decide.answers_not_now`, which points a passed step to `revise`). Everything is checked before anything is recorded. Free answers are one `human_decision {kind: answers, decision: recorded, attempt: null}` on that step, which `answers_earlier` already carries to its next attempt, its later rounds and its reviews. `INSTRUCTIONS.md` shows each answer's `ask` and says "given before its attempt" instead of "attempt None". CLI and MCP `decide` help updated; `manual/reference/commands.md` regenerated. Skill (`skills/baton-director/SKILL.md`, mirrored in §13.3): when the owner answers something no question asked, confirm back, record with `decide … answer`, before dispatch, never any other way. Manual: `user/answer-questions-and-decide.md` "Choices made on a best guess". Design: §13.1 (`decide` row), §13.3, §13.8, §7.1 (`answers_earlier`). Tests: `tests/test_answers_without_a_question.py` (the r_20261119_ee96 shape: free answers by step and by instance reach the next design, its audit and round 3; refused without `ask`, without `owner_words` and with a duplicate id, recording nothing; open-question answers and free answers in one call; a step in flight, a passed step and a step outside the round refused; a step waiting on its dependencies takes them; the skill names the route). `tests/test_open_questions.py`: two expectations changed by design. An unmatched id is now `decide.answer_needs_ask`, and a passed step that asked nothing is `decide.answers_not_now`, not `decide.nothing_pending`.
- **Review:** self-review, clean.
