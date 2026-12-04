---
id: 2026-12-answers-without-a-question
title: "The owner can give answers to a step that asked nothing, and they reach its next attempt and its review"
status: proposed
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

The owner's answers become decision [0194](../decisions/0194-answers-to-a-step-that-asked-nothing.md).

- **Q1. Which steps may take such answers?** Suggested: a step not yet started in its current attempt (ready, or waiting on dependencies or a binding), and a loop instance (meaning its next step). Refuse a step in flight or passed. Rationale: answers to a step in flight would miss the packet it is working from. For a passed step, the honest route is `revise` (§8.9), which then takes the answers with it.
- **Q2. What must a free answer carry?** Suggested: `ask` (the question as the owner confirmed it), as well as `id`, `answer` and `owner_words`. Rationale: an answer without its question means nothing to the next worker or its reviewer. Requiring `ask` also stops a misspelt id from being recorded as a new answer. The alternative, a `--free` flag with no `ask`, is less to type but leaves the worker guessing what "yes, 1.2.1" answers.
- **Q3. Should Baton also turn a passed design's guessed decisions into open questions?** Suggested: no. Rationale: since 0186, `recipe-builder@10` and later already refuse guessed decisions, and this change gives the owner a door whatever a recipe does. Turning guesses into questions automatically would make Baton read one recipe's ledger format.
- **Q4. Should a review finding that only the owner can settle raise a pending decision?** Suggested: no, not now. Rationale: whether a finding is the owner's to settle is the reviewer's judgement, and the findings format has no field for it. The Director already relays such findings, and the owner can now answer them (criterion 1). Revisit if Directors keep missing them.

## Design

Draft, to be finished after Q1–Q4.

In `engine.decide`, the `answer` branch goes to `_decide_open_answers`. That path today refuses a step with no open questions. It will now split the answers into those that match the step's open questions (checked and recorded as today) and free answers (each needs `ask`). The step must pass the Q1 check, via `log.state().step(ref)`. A loop instance path resolves to `groups.iterated_ids`' first step of the current frame that has not passed. Free answers are written as one `human_decision {kind: answers, decision: recorded, attempt: null}`, the shape d284 proved `answers_earlier` already carries. `render_instructions` shows `ask` when an answer has it.

### Doc edits

- `design/director-interface.md` §13.1 (`decide` row: `answer` without open questions, free answers, the ref forms). §13.3 (the skill's rule). §13.8 (free answers are confirmed back like any other).
- `design/packets.md` §7.1: an `answers_earlier` entry may carry `ask`.

### Manual edits

- `manual/user/answer-questions-and-decide.md`, "Choices made on a best guess": you can give your answer even when nothing asked you, and it reaches the next round and its review.
- `manual/reference/commands.md` (generated): `decide … answer` help.

### Decisions

- [0194](../decisions/0194-answers-to-a-step-that-asked-nothing.md) (new, proposed): Q1–Q4.
- [0184](../decisions/0184-answers-outside-a-blocked-step.md) (existing): extended from asked questions to any answer the owner gives a step.
- [0181](../decisions/0181-first-use-feedback-routing-and-answers.md) item 2 (existing): `answers_earlier` is the carrier.
- [0186](../decisions/0186-builder-asks-not-guesses.md) (existing): why Q3 is suggested no.

## Plan

To be written after Q1–Q4. Expected: one slice for the route and packets (criteria 1–4), one for the Director skill and the manual (5).

## Log
