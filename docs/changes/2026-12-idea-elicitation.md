---
id: 2026-12-idea-elicitation
title: "At the start of a project the Director can help the owner draw out their ideas and requirements, without supplying any, and framing checks the result for gaps"
status: user-testing
level: standard
decisions: ["0025", "0184", "0197", "0198", "0249", "0250", "0251", "0253"]
touches: [principles.md, design/roles-and-topology.md, design/runtime.md, design/persistence.md, design/adoption-and-framing.md, design/director-interface.md, design/layouts.md, design/testing.md]
manual: [user/start-with-a-goal.md, user/keep-a-list-for-later.md, admin/director-commands.md, reference/commands.md, anchors.yaml, recipes/baton-frame.md, recipe-sources/baton-frame.md]
---

# At the start of a project the Director can help the owner draw out their ideas and requirements, without supplying any, and framing checks the result for gaps

> **Accepted, 2026-12-26.** Proposed 2026-12-25 from the owner's discussion that day (Decision [0251](../decisions/0251-director-draws-out-ideas.md)); the questions are settled in Decision [0253](../decisions/0253-idea-elicitation-details.md).

## Request

### Problem

Change 2026-12-backlog gives a project's first ideas a place to go. It does not help an owner whose ideas are half formed, or who has not noticed what they left unsaid.

- **Nobody helps at that point.** The Director's skill has the owner state a goal and offers to frame it. Fit check and framing infer what they can and ask only what they cannot (Decision 0029). That is right for judging and dividing work, but it does not bring out what the owner has not said.
- **Workers can't hold that conversation.** A worker asks by stopping with a set of questions. Each round is a new dispatch.
- **What is missed surfaces late,** as a question in the middle of a job or as rework.

Two risks come with the remedy:

- **The Director's ideas could pass for the owner's.** It talks with the owner and records what they say, so a suggestion could enter the record as a requirement nobody asked for.
- **Quality will vary.** Baton chooses workers by capability, but the Director is whatever the owner's harness runs.

### Acceptance criteria

**The conversation**

1. While the owner is giving ideas, the Director records them and asks nothing about them.
2. When the owner pauses with items on the project list, and before framing, the Director makes one offer with two choices: talk them through first, or work out the pieces of work now. The answer is recorded, and it does not offer again; choosing the pieces is a no to talking. The owner can ask to talk at any time.
3. Exploring goes one question at a time, in the owner's terms. After about five questions, the Director asks whether to go on. The owner can stop at any point and loses nothing already confirmed.
4. The Director's questions contain no suggested feature, solution or answer. When the owner asks for suggestions or a subject answer, it goes to an expert, as today.
5. An owner who knows what they want can go straight to framing. Nothing in this change is a required step.
6. It never happens inside a job. The questions a job asks stay its recipe's.

**The record**

7. What the owner says goes on the list in their words. An item the Director worded is added only with the owner's confirmation, and the list shows that it was worded by the Director and confirmed. Baton refuses one without the confirmation.
8. The wording of an existing item is never changed. Detail that comes out about an item is a new item that names it.

**The independent check**

9. Framing reports what the list leaves open: a contradiction between items, a requirement too vague to act on, or something the goal depends on that no item mentions. Each names the items concerned and says why it matters.
10. Framing stops and asks only when it cannot divide the work without the answer. Everything else comes with the breakdown, and the owner may leave it open.

**Reach**

11. The guidance loads only when used. The Director's main skill grows by a few lines.
12. A Director that reaches Baton only through MCP can read it too.

### Out of scope

- Brainstorming: proposing ideas to the owner. A recipe could do that with a worker.
- Researching a market, competitors or a technology. That is a worker's or an expert's job.
- Eliciting a process. Recipe-builder's own intake does that.
- Detailed requirements for one body of work. Its recipe asks for them.
- Keeping a transcript. The list is the record.

### Open questions

None. The three asked here, and three more from checking the design against the built list, are settled in Decision [0253](../decisions/0253-idea-elicitation-details.md).

## Design

### The guide

`defaults/drawing-out-ideas.md`, shipped with the runtime and short enough to load in the middle of a conversation. `backlog talk yes` returns it, in the CLI and over MCP alike. Capture comes before any offer, so its rule is in the Director's main skill; the guide holds the rest.

| Part | Where | What the Director does |
|---|---|---|
| **Capture** | skill | Adds each thought as given. Says "got it" and little else. Does not sort, probe, summarize or steer toward the next stage |
| **Offer** | skill | Once, after a pause: "Want to talk these through a bit first, or shall I work out the pieces of work now?" |
| **Explore** | guide | Starts from what the owner said, and follows their lead before its own list. One question at a time; after about five, asks whether to go on |
| **Read back** | guide | After each topic, not only at the end: "So: staff only, and it has to work without a signal. Right?" Adds the confirmed points |
| **Hand over** | guide | "I can work out the pieces of work from this now, or we can keep going." |

**What to ask about.** Areas to notice, never a questionnaire to complete:

- who it is for, and what they do today instead
- what would make it a success, and how the owner would know
- what it must always do, and must never do
- what could go wrong, and what happens then
- limits: money, time, place, skills, rules to follow
- what is deliberately not part of it
- what the owner is unsure of. "I don't know yet" is an answer, and goes on the list as one

**How to ask.** Open, short, one thing at a time, in the owner's words. Paired examples show the line:

| Ask | Don't |
|---|---|
| "What happens if the site loses power?" | "You'll want a backup generator, right?" |
| "Who would use this on a normal day?" | "Should there be admin and user roles?" |
| "You said fast. Fast compared to what?" | "Under two seconds is standard. OK?" |

### The record

- **The offer.** `backlog_talk(answer, note)` records `human_decision {kind: elicit, decision: accept | decline, note, decision_id}` in the project log. `backlog` shows the latest as `talk` (`yes` or `no`), so another Director does not offer again. It may be called again when the owner asks.
- **What the Director worded.** `backlog_add` gains `source: talk` and `confirmed`, the owner's confirming words. Either without the other is refused (`backlog.confirm_required`, `backlog.confirm_without_talk`), and neither goes with `from_file`. The decision record carries the item and those words (`confirmed {id: words}`).
- **A detail.** `backlog_add` gains `detail_of`: an item of the same list. The new item's comment is `More on P3: <the item's words>`, shortened when long.
- **An item that waits** for the file (`backlog_held`) keeps its source, its comment and the confirming words, and is written with them.
- An item moved to a body of work's list gets `source` `project P3` there, as today; the project's list still shows `talk`.

### Framing's check

`baton-frame@6` follows `@5`, with the same output schema. Its prompt asks for what the owner's words and list leave open, by the three kinds in criterion 9.

- **Needed to divide the work:** it returns `blocked` with the question, as it can today.
- **Everything else:** `questions_for_human` on its completed result, which are open questions (Decision [0184](../decisions/0184-answers-outside-a-blocked-step.md)). Each quotes the items it concerns and says why it matters. Nothing waits for them.
- **With `unplaced`:** an item left out because it is vague or in conflict is still listed there with why; the question is how the owner can settle it.
- The Director offers them with the breakdown, before the owner chooses, one at a time (Decision [0198](../decisions/0198-layered-questions.md)). An answer goes on the list in the owner's words. When it matters to the work, `reject --answers` has the breakdown redone with it.
- It reports gaps in what the owner wants. It does not propose features.

### Doc edits

- `principles.md` §2: the Director's row gains "helps the owner draw out ideas". No concept is added.
- `design/roles-and-topology.md` §3: the same, with the limit that it never supplies them.
- `design/adoption-and-framing.md` §11.6: the check, and `open_questions` on a breakdown.
- `design/director-interface.md` §13.1 (`backlog_talk`, `source`, `confirmed`, `detail_of`), §13.3 (capture, the offer, the read-back), §13.8 (elicitation, and what *Review* counts as a failure).
- `design/runtime.md` §8.2 and `design/persistence.md` §10.4: the events, `source` `talk`, and a detail's comment.
- `design/layouts.md`: the guide and `baton-frame-6`.
- `design/testing.md` §17: elicitation in the conversation review.

### Manual edits

- `manual/user/start-with-a-goal.md`: starting from half-formed ideas, and what the Director will and won't do.
- `manual/user/keep-a-list-for-later.md`: what `talk` means in the list.
- `manual/admin/director-commands.md`, `manual/reference/commands.md`: the new call and options.
- `manual/recipes/baton-frame.md`, `manual/recipe-sources/baton-frame.md`: the check.

### Decisions

- [0251](../decisions/0251-director-draws-out-ideas.md) (new, accepted): the skill, its limits, and that it is the only one.
- [0253](../decisions/0253-idea-elicitation-details.md) (new, accepted): the answers to the open questions.

## Plan

### 1. The guide and the record

- **Outcome:** a Director can hold the conversation, and nothing it worded reaches the list unconfirmed.
- **Criteria:** 1 to 8, 11, 12. Tests: an unconfirmed `talk` item is refused; an accepted or declined offer is not repeated; the CLI and MCP return the same guide. Criteria 1, 3 and 4 are judged by conversation review, not by a test.
- **Effort:** M

### 2. Framing's check

- **Outcome:** the owner hears what the list leaves open, from a worker that was not in the conversation.
- **Criteria:** 9, 10. A list with a planted contradiction, a vague requirement and a missing dependency gets all three reported by a scripted worker, and the Director's requests show them. A live check tries the prompt with a real model.
- **Effort:** M

**User testing:** the owner starts a project from a few loose ideas with two different Directors, one of them on a modest model. For each: did it interrupt, did it put words in their mouth, and did framing find something the conversation missed?

## Log

### Slice 1: the guide and the record (2026-12-26)

`defaults/drawing-out-ideas.md` (the guide); `backlog.py`, with thin calls in the engine, CLI and MCP (`backlog_talk`; `source`, `confirmed` and `detail_of` on `backlog_add`); the skill's capture, offer and own-wording rules, mirrored in §13.3. Tests: the last four in `tests/test_backlog.py`.

**Settled while building:**

- **An addition that waits lost its source before.** Every held item was written as the owner's. It now keeps its source, its comment and the owner's yes.
- **While the file can't be used, `--detail-of` looks the item up as last accepted,** so a wrong id is refused at once and never waits.
- **`--confirmed` without `--source talk` is refused,** so a forgotten `--source` can't record the Director's wording as the owner's.
- **The views show an item's source, never the confirming words,** which stay in the record.

Criteria 1, 3 and 4 are judged by conversation review (§13.8 *Review* now lists what counts as a failure), not by a test.

### Slice 2: framing's check (2026-12-26)

`builtin/baton-frame-6/` is started by `frame`; `@1` to `@5` are untouched and their open runs finish as before (golden records). The questions are the open questions Baton already has (Decision 0184), so the runtime needed no new call. Tests: the last three in `tests/test_frame_ideas.py`.

**Settled while building:**

- **The plan keeps what was left open.** A finished framing run takes no more answers and offers no more questions, so one the owner skipped would have vanished. The process plan now ends with *Left open*: each question still unanswered at the choice, with why it matters.
- **An answer given before the choice reaches the next breakdown** through the packet, as any answer does; the list framing reads stays the one it started with.
- **The prompt asks for a `best_guess` or options only when the owner's own words point to them,** so a question does not become a suggestion.

**Live check** (`tests/test_live_framing_gaps.py`, `BATON_LIVE=1`, Claude): four items for a coffee stand, with a planted contradiction (cash only, and card), a vague must ("fast") and a missing dependency (a spot at the fair). It asked about all three, each quoting the owner's words, proposed nothing, and returned the breakdown. One model, one run.

### Ready for the owner to try (2026-12-26)

Both slices are built and the full suite is green on `0d6c580`. Not tested: the conversation itself, with any Director. See *User testing* under the Plan.
