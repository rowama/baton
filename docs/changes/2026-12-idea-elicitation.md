---
id: 2026-12-idea-elicitation
title: "At the start of a project the Director can help the owner draw out their ideas and requirements, without supplying any, and framing checks the result for gaps"
status: proposed # ON HOLD: after slices 1 and 2 of 2026-12-backlog
level: standard
decisions: ["0025", "0184", "0197", "0198", "0249", "0250", "0251"]
touches: [principles.md, design/roles-and-topology.md, design/adoption-and-framing.md, design/director-interface.md, design/layouts.md, design/testing.md]
manual: [user/start-with-a-goal.md, user/keep-a-list-for-later.md, admin/director-commands.md, reference/commands.md]
---

# At the start of a project the Director can help the owner draw out their ideas and requirements, without supplying any, and framing checks the result for gaps

> **Proposed, 2026-12-25,** from the owner's discussion the same day (Decision [0251](../decisions/0251-director-draws-out-ideas.md)). Written against `344a00a`. It needs the project list and framing's use of it (change [2026-12-backlog](2026-12-backlog.md), slices 1 and 2). The three open questions, and the Request, await the owner.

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
2. When the owner pauses with items on the project list, and before framing, the Director offers once to talk them through. The owner can also ask at any time. A no is recorded, and it does not offer again.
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

Each with a suggested answer.

1. **How does the Director get the guide?** *Suggested:* a second file in its skill folder, `skills/baton-director/drawing-out-ideas.md`, copied into projects with the skill. `backlog_guide()` returns the same text for a Director that has only MCP. The manual is not the place: it is written for owners.
2. **How is an item worded by the Director marked?** *Suggested:* `source` is `talk` instead of `owner`. The owner's confirming words are in the decision record, not in the file, which stays readable.
3. **Is there a minimum model for this?** *Suggested:* no. Baton can't choose the Director's model or reliably know it. The guide is written for a modest one, Baton enforces the confirmation, and framing's check does not depend on the Director.

## Design

> Outline, on the suggested answers.

### The guide

`drawing-out-ideas.md`, short enough to load in the middle of a conversation:

| Part | What the Director does |
|---|---|
| **Capture** | Adds each thought as given. Says "got it" and little else. Does not sort, probe, summarize or steer toward the next stage |
| **Explore** | Offered after a pause: "Want to talk these through a bit? I'll ask a few questions, and you can stop whenever you like." Starts from what the owner said, and follows their lead before its own list |
| **Read back** | After each topic, not only at the end: "So: staff only, and it has to work without a signal. Right?" Adds the confirmed points |
| **Hand over** | "I can work out the pieces of work from this now, or we can keep going." |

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

- `backlog_add` gains `confirmed`: the owner's confirming words. `--source talk` without it is refused (`backlog.confirm_required`). The decision record carries both the item and those words.
- Detail about an item is a new item whose `about` names it (`P3`).
- The offer and the answer are `human_decision {kind: elicit, decision: accept | decline, note}` in the project log, so another Director does not offer again.

### Framing's check

The framing version current when this is built gets a successor (the first after `baton-frame@5`, which 2026-12-backlog adds). Its prompt asks for what the list leaves open, by the three kinds in criterion 9.

- **Needed to divide the work:** it returns `blocked` with the question, as it can today.
- **Everything else:** `open_questions` on its completed result (Decision [0184](../decisions/0184-answers-outside-a-blocked-step.md)), each naming the items it concerns. Nothing waits for them. The Director offers them with the breakdown, one at a time (Decision [0198](../decisions/0198-layered-questions.md)).
- An answer the owner gives is also offered for the list, since it is often a requirement.
- It reports gaps in what the owner wants. It does not propose features.

### Doc edits

- `principles.md` §2: the Director's row gains "helps the owner draw out ideas". No concept is added.
- `design/roles-and-topology.md` §3: the same, with the limit that it never supplies them.
- `design/adoption-and-framing.md` §11.6: the check, and `open_questions` on a breakdown.
- `design/director-interface.md` §13.1 (`backlog_guide`, `confirmed`), §13.3 (when to load the guide), §13.8 (elicitation, and what *Review* counts as a failure).
- `design/layouts.md`: the second file in the Director's skill folder.
- `design/testing.md` §17: elicitation in the conversation review.

### Manual edits

- `manual/user/start-with-a-goal.md`: starting from half-formed ideas, and what the Director will and won't do.
- `manual/user/keep-a-list-for-later.md`: what `talk` means in the list.
- `manual/admin/director-commands.md`, `manual/reference/commands.md`: the new call and option.

### Decisions

- [0251](../decisions/0251-director-draws-out-ideas.md) (new, accepted): the skill, its limits, and that it is the only one.
- The answers to the open questions become one further record.

## Plan

### 1. The guide and the record

- **Outcome:** a Director can hold the conversation, and nothing it worded reaches the list unconfirmed.
- **Criteria:** 1 to 8, 11, 12. Tests: an unconfirmed `talk` item is refused; an accepted or declined offer is not repeated; `init` and `upgrade` copy the guide; MCP returns the same text. Criteria 1, 3 and 4 are judged by conversation review, not by a test.
- **Effort:** M

### 2. Framing's check

- **Outcome:** the owner hears what the list leaves open, from a worker that was not in the conversation.
- **Criteria:** 9, 10. A list with a planted contradiction, a vague requirement and a missing dependency gets all three reported by a scripted worker, and the Director's requests show them. A live check tries the prompt with a real model.
- **Effort:** M

**User testing:** the owner starts a project from a few loose ideas with two different Directors, one of them on a modest model. For each: did it interrupt, did it put words in their mouth, and did framing find something the conversation missed?

## Log
