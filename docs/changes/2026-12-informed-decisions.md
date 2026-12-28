---
id: 2026-12-informed-decisions
title: "The owner is told what has been worked out before being asked about it, every decision comes with a short briefing that sets out the choices with their pros and cons, and the project's current shape is always one question away"
status: user-testing
level: major
decisions: ["0025", "0049", "0064", "0071", "0152", "0169", "0170", "0184", "0197", "0198", "0251", "0253", "0254"]
touches: [principles.md, design/packets.md, design/adoption-and-framing.md, design/runtime.md, design/director-interface.md, design/gates-and-reviews.md, design/persistence.md, design/recipes.md, design/layouts.md, design/testing.md]
manual: [user/answer-questions-and-decide.md, user/check-on-your-work.md, user/start-with-a-goal.md, user/how-you-want-to-be-told.md, admin/director-commands.md, reference/commands.md, recipes/baton-frame.md, recipe-sources/baton-frame.md, recipes/fit-check.md, recipe-sources/fit-check.md, recipes/project-review.md, recipe-sources/project-review.md, recipes/recipe-builder.md, recipe-sources/recipe-builder.md]
---

# The owner is told what has been worked out before being asked about it, every decision comes with a short briefing that sets out the choices with their pros and cons, and the project's current shape is always one question away

## Request

### Problem

The owner was asked a question about a determination nobody had told him Baton had made. He had to guess what the question was about, answered for two different cases, and then left Baton to ask someone else what was going on.

**Evidence (2026-12-27, the owner's resale project, framing run `r_20261227_1779`, `baton-frame@6`).** Framing had worked out a breakdown: five pieces, each a custom software build, one of them listing items for sale. The Director then said:

> The breakdown of your resale system is ready (5 pieces). Before we look at the pieces and choose what to start first, Baton flagged 5 open questions

The first question was which selling sites to work with. The owner did not know that listing was a piece of its own, or that every piece was to be custom software. He answered with an if/then: if listing is a separate process, start with eBay; if it is steps inside a larger one, it must take any site by configuration. The owner, the same day:

- "The lack of information had me speculating about the scope of the question."
- "In my mind, the fact that I had to come to you and discuss this is a failure."

What followed made it worse:

- The Director recorded both halves of the if/then as one answer (eBay, *and* pluggable), when the condition had already settled which half applied.
- It recorded the owner's words as "yes", the reply to its own restatement. What he actually wrote is not in the run.
- It did not record the confusion, though its skill says to.

Layered questions (`2026-11-layered-questions`) did work as built: the question came alone, with its brief. The brief explained the question. Nothing explained the situation the question came from.

### Checked against the code (2026-12-27, `4897a26`)

- **The skill puts the questions first.** *Per run*, item 2: "first offer its open questions", and only then "confirm the goal, tell the owner what choosing each part would lead to". The Director followed its instructions.
- **The request carries no situation.** `interactions.build_open_questions` sets `context: []` and a fixed message, so no client, in chat or on the page, can show what the questions are about.
- **An option has no pros and cons.** It has `label` and `means` (§7.2). Tradeoffs are somewhere in the brief's prose, or missing.
- **A question can't say how far it reaches.** Nothing marks an answer as "the first version only" or "hard to change later", or names the pieces it affects.
- **Framing asks what later work will find out.** The listing piece already says to find out first what each site allows. Its prompt says to leave out what the work itself will settle, and the question was asked anyway.
- **An answer can be recorded and go unused.** `frame.select` does not look at answers given since the breakdown was made. The pieces start from text written before them, and started work never sees the list (Decision [0253](../decisions/0253-idea-elicitation-details.md)).
- **`owner_words` accepts a bare "yes"** for an answer the owner worded freely.
- **There is no view of the project's shape.** `board` lists active runs. The process plan is written only after the owner chooses. `project.summary` is an input for a step, not something an owner can ask for.
- **The rules that should have caught this exist as prose.** The skill has *Ambiguity*, *Completeness* and *Fit* checks, and the rule to record confusion. It is 62 KB. Another paragraph is not the fix.

### Principle

The owner's direction (2026-12-27), proposed as an addition to Principle 6:

> **The owner is never asked to decide in the dark.** Before a question, the owner is told what has been worked out that it rests on. With it come the choices, each with its pros and cons. The owner can see the current shape of the project at any time, starting from a short summary and going as deep as they wish. What a worker works out is a proposal until the owner decides.

### What it should look like

The same moment, after this change. The owner first hears:

> **Where we are.** I've worked out a proposed breakdown. Nothing is decided or started.
> Five pieces: item records, phone capture, listing, shipping, accounting. Each would be custom software, built once.
> Listing is its own piece. It fills in drafts for you to publish, and can be extended to more sites later.
> Want more on any piece, or shall we take the open questions?

Then:

> **Question 1 of 5: which sites should listing cover first?**
> *About:* the listing piece only. *Decides:* the first version. *Changing it later:* easy, as added work.
>
> | Choice | Pros | Cons |
> |---|---|---|
> | eBay only *(recommended)* | Usable soonest; the one you described in detail | Other sites by hand for now |
> | eBay and Marketplace | Less typing if you sell on both | Longer; what Marketplace allows is not known yet |
>
> *Why eBay first:* … Say *more* for the full picture, or answer in your own words.

This keeps the original question so the two can be compared. Under criterion 9 it would usually not be asked here at all: the listing piece researches what each site allows, so the overview would show it as "to be settled by the listing piece".

### Acceptance criteria

**Told before asked**

1. **Determinations are data.** A worker's completed result can list `determinations`: what it worked out that shapes the project or a later question. Each has `what` and `why` in the owner's terms, the pieces it is `about`, and `change_later` (`easy`, `costly` or `hard`, with a few words). Framing must return them, including how many pieces there are, what each would produce, and that a piece stands alone.
2. **The situation travels with the request.** Every request that rests on a worker's output carries a `briefing`, built by the runtime from the record: `where` (one line), `worked_out` (the determinations it rests on), and `standing` (what the owner has decided and what is only proposed). The Director never writes it.
3. **Order.** A result's briefing is presented before its first question. For framing: the summary of the breakdown, then the questions, then the choice of pieces. The page shows the same order.
4. **Proposed is never worded as decided.** Baton marks each determination `proposed` until an owner decision covers it, and every briefing and view says which it is.

**The choice**

5. **Choices with pros and cons.** Each option of a question has `pros` and `cons`, short phrases, with at least one of each. The recommendation says why. A best guess with no other option says what the owner would give up by taking it. The owner can always answer in their own words.
6. **Reach.** Each question says what it is `about` (the pieces, by their labels), what it `decides` (the first version, or a lasting choice) and how hard it is to change later.
7. **Small first.** What is shown first is a briefing of at most 60 words, the question, and its choices, with each pro or con at most 15 words. The present brief becomes the next level (*more*), and the worker's full output the one after. Baton enforces the lengths.
8. **Recipe gates too.** A human gate's request shows a short summary of what is being approved (`summary` in the step's result) and what was worked out along the way. It no longer offers only the whole document.
9. **Questions wait for their answer's source.** A question that a proposed piece will research is listed as "to be settled by <piece>", with the reason, and is not asked. It appears in the project's shape and in that piece's starting text.

**The shape of the project**

10. **One view, three depths.** `baton overview` (MCP: `overview`) gives an executive summary of at most 150 words: the goal, the approach chosen, the pieces and where each stands, what the owner has decided, what is only proposed, what is open, and what is waiting for them. `overview <piece>` gives one piece. `--full` gives everything, with the reasons. It is built from the record with no model, and it works from the first breakdown on, before anything is chosen.
11. **The owner hears when the shape changes.** When a result adds or changes a determination, the Director's next message opens with that change, in one to three sentences.
12. **Each piece says what it produces:** software (built once), a document, a decision, or a process that can be run again. The choice of pieces shows it.

**The answer**

13. **An answer is used, or the owner says to go on without it.** Choosing pieces is refused while there are answers newer than the breakdown (`frame.answers_unused`). The two ways on are to redo the breakdown with them, or to go on without them on the owner's word (`--without-answers`).
14. **The owner's own words are kept.** When an answer is not one of the options, `owner_words` holds what the owner said, and the reply to the read-back goes in `confirmed`. Baton refuses an answer of that kind whose `owner_words` is only a yes.
15. **Discussing a question has a call.** `discuss <request> --words "<the owner's words>"` returns what the Director needs: the briefing, the determinations with their reasons, the full brief, and which expert to ask for what the record doesn't say. The same call records the confusion, so recording it no longer depends on the Director remembering.
16. **An if/then is resolved before it is recorded.** `discuss` returns the determinations a condition would turn on. The skill's rule is to say which case holds, and why, and to record only that branch once the owner confirms it.

**Proof**

17. **The skill does not grow.** `skills/baton-director/SKILL.md` ends this change no larger than it began (62,134 bytes today, or that change's limit if `2026-12-director-skill-breakout` is built first). Rules that the runtime now holds are removed from it.
18. **This conversation is the test.** The resale case, with fictional details, becomes a fixture. Offline tests check that each request on the way carries the briefing, reach, pros and cons. A live review runs it with two Directors, one on a modest model. A reader who sees only the owner's side must be able to say, at each question: what has been worked out, whether it is decided, which piece the question is about, and what each choice costs. The review also lists every rule that was in the skill and was not followed, with its place in the file, as evidence for or against the skill being too long (`2026-12-director-skill-breakout`).

### Out of scope

- Checking that a Director really said what the briefing says. Baton supplies the content and order. Whether the Director relays it is judged on transcripts (§13.8, *Review*), and the page shows it regardless.
- Which approach to take, such as an existing product or custom software: `2026-12-existing-tools-first`. It uses this change's form for the choices.
- A new chat client or owner interface (Decision [0121](../decisions/0121-optional-ui-is-a-client.md)).
- Ranking the pieces, or suggesting an order (Decision [0069](../decisions/0069-process-plan-lists-not-schedules.md)).

### Open questions

**Questions 1 to 9: answered, all as suggested** (owner, 2026-12-27: "Ok.  let's just go ahead and stick with the informed-decisions change."). Recorded in Decision [0254](../decisions/0254-informed-decisions.md).

1. **What the owner sees first.** *Suggested:* the short form of criterion 7, with today's brief of 60 to 150 words one word away. This changes Decision [0198](../decisions/0198-layered-questions.md) (item 3), where `questions: full` shows the whole brief. *Rationale:* briefing plus table plus brief is too much to read for every question. *Alternative:* `full` keeps showing the brief below the choices.
2. **Who writes determinations.** *Suggested:* the worker that made them, required of framing, fit check, project review and recipe builder's design, optional elsewhere. *Alternative:* every step of every recipe. That adds writing to steps no owner question depends on.
3. **Whether a briefing repeats what the owner already knows.** *Suggested:* after the first question of a set, only `about`, `decides` and `change_later` are shown, unless something new was worked out. The briefing stays available on *more*.
4. **What the view is called.** *Suggested:* `overview`. The owner only ever asks "where are we?" or "what's the plan?". It is a view and adds no concept (§2).
5. **Whether the overview is also a file.** *Suggested:* yes. The process plan's file is written as soon as there is a breakdown, headed *Proposed*, and kept current. *Rationale:* an owner can open it without asking. *Alternative:* only on request, with the plan written at the choice as now.
6. **How strict Baton is about unused answers** (criterion 13). *Suggested:* refuse, with the owner's word to go on. *Alternative:* warn. A warning relies on the Director passing it on.
7. **How Baton tells a bare yes** (criterion 14). *Suggested:* for an answer that matches no option and no best guess, refuse `owner_words` of three words or fewer unless the Director passes `--short`, for an owner who really did answer in a word or two ("eBay only"). Wording and language make anything cleverer unreliable.
8. **The options' limits.** *Suggested:* one to three pros and one to three cons for each option. A con may be "none found", which is itself information.
9. **Work already in flight.** *Suggested:* as in 0198, item 7. The packet records the question format it asked for, older packets are not refused, and their requests say that no briefing was given.

**Questions 10 to 13: answered, all as suggested** (owner, 2026-12-27: "Approved, all as suggested"). Found while writing Design, by checking the criteria against the code.

10. **Whether accepting the recommendation counts as an unused answer** (criterion 13). As written, any answer newer than the breakdown stops the choice of pieces, even "yes, as you recommended". *Suggested:* it doesn't count. The breakdown was already built on the recommendation, so only an answer that differs from it has gone unused. *Alternative:* every answer counts. The owner would then have to redo the breakdown, or say to go on without it, after agreeing with it.
11. **What a piece can produce** (criterion 12). The four kinds have no place for work that ends in something done in the world: a permit granted, a machine bought and installed, an account opened. A goal such as the water vending business is mostly that. *Suggested:* add a fifth, *something set up or arranged*. *Alternative:* keep four, and call such a piece a document or a decision, which would mislead.
12. **When a proposal becomes decided** (criterion 4). *Suggested:* by three acts only. Choosing pieces decides what was worked out about those pieces and about the whole goal. Approving a step decides what the approval showed. Answering a question decides what that question says it settles; an answer that differs from the recommendation marks it *you decided otherwise*. Everything else stays proposed, however long ago it was shown. *Alternative:* only an answer about that very point decides it. That is stricter, but nearly everything would read "proposed" for the life of the project.
13. **How hard the length limits are** (criterion 7). A refused result means the whole step is done again. For framing that is several minutes, paid for again, and three refusals stop the step. *Suggested:* the worker is told the limit (15 words for a pro or con), and Baton refuses only a text more than half as long again (over 22). *Alternative:* refuse at the limit exactly, and redo a breakdown over one word.

## Design

Approved by the owner, 2026-12-27, with the Request.

### What a result carries

Two optional fields on the result envelope (§7.2), beside `questions_for_human`, so any step of any recipe can use them, and a `blocked` result too:

```json
"summary": "Five pieces: item records, phone capture, listing, shipping, accounting. Each would be custom software, built once. …",
"determinations": [
  {"id": "listing-separate", "what": "Listing is a piece of its own", "why": "It changes when a site changes; the rest doesn't",
   "about": ["listing"], "change_later": {"how": "costly", "why": "The pieces would be divided again"}}
]
```

- `summary`: at most 45 words. With Baton's own `where` line it makes the briefing of at most 60.
- `determinations`: at most 12. `what` is at most 25 words, `why` at most 40. An empty `about` means the whole goal or job. On a completed proposing step (§5.1) each entry of `about` is a part's id, checked by Baton and shown by its label. Elsewhere it is a few words in the owner's terms.
- **Who must give them.** A step may declare `determinations: required` (a new optional step key, §5.1). `summary` is asked of such a step and of every step with a human gate. The packet manifest records what was asked, and intake refuses a completed result without it. A program or a person doing the step is not asked; their gate shows what it does today.

A question gains three required fields and an optional one:

| Field | Holds | Shown as |
|---|---|---|
| `about` | as for a determination | *About:* the listing piece only |
| `decides` | `first_version` or `lasting` | *Decides:* the first version |
| `change_later` | `{how: easy, costly or hard, why}` | *Changing it later:* easy, as added work |
| `settles?` | ids of determinations in the same result | nothing; it drives the status (below) |

- An option gains `pros` and `cons`: one to three each, at most 15 words each. "None found" is a valid con.
- With options, `best_guess` must be the label of one of them (a multi-select question's guess is exempt), so Baton can tell which choice is recommended and whether the owner took it.
- `why_recommended` (at most 30 words) goes with a `best_guess`. Without options, `gives_up` (at most 30 words) says what taking the guess would cost.
- `brief` and `means` stay as they are.

The manifest's `questions` becomes `informed`. Intake applies the new rules only to a packet that says so; `layered` packets keep their rules. A runtime upgrade in the middle of an attempt fails nothing.

### Proposed or decided

One function, `briefing.standing`, derives the status of each determination from the record. Nothing is stored on the determination.

| Status | When |
|---|---|
| `proposed` | no owner decision covers it |
| `decided` | the owner chose every piece it is about (or any piece, for one about the whole goal), approved a gate that showed it, or answered a question that `settles` it as recommended |
| `decided_otherwise` | the owner's answer to that question differs from the recommendation, and no newer result has replaced it |

An approval records what it showed, as `shown [{step_path, attempt, id}]` on its `human_decision`: the determinations of the step and of the steps before it that were still proposed. A redone result replaces the step's earlier determinations, as its questions do.

### The briefing on a request

A new module, `briefing.py`, builds it from the record. Every request that rests on a worker's output has one: a step's open questions, a blocked step, a human gate, the choice of pieces.

```json
"briefing": {"where": "I've worked out a proposed breakdown. Nothing is decided or started.",
             "summary": "Five pieces: …",
             "worked_out": [{"id", "what", "why", "about": ["Listing"], "change_later", "status"}],
             "standing": {"decided": […], "proposed": […]}}
```

- `where` is a fixed sentence for each kind of request, in `defaults/labels.yaml`, at most 15 words.
- `summary` falls back to the first determinations when the step gave none.
- `briefing: null` means none was given (work from before this change, a program). The Director says so and asks the expert for one, as for a missing brief.
- The briefing belongs to the request, not to each question. A set of questions therefore shows it once, and each question shows only its reach. If a redone step changes the determinations, that is a new request with a new briefing.
- A question's reach, its options' `pros` and `cons`, and `why_recommended` go in `hints.fields.<id>`, beside `detail`. Decision 0169 stands: this is data, and each client draws it.

**Order.** The choice of pieces lists its step's unanswered questions as `first: [request ids]`. The local page puts them above it, with the briefing on top, and `frame`'s `next` text says the same: the summary, then the questions, then the choice. Leaving a question open is still allowed.

**Detail setting.** `questions: full` now shows the reach, the choices with pros and cons and the reason for the recommendation, with the brief on *more*. `terse` is unchanged. Both default files are reworded. A project's own `communication.md` belongs to its owner and is not edited; one that asks for the full explanation still gets it.

### Framing, version 7

- The step declares `determinations: required`. The prompt asks for at least: how many pieces and why, what each would produce, and which pieces stand alone.
- Each part gains `produces`: `software`, `document`, `decision`, `repeatable_process` or `arrangement` (question 11). It is shown in the choice of pieces and in the plan, by a label from `labels.yaml`.
- Each part gains `will_settle [{ask, why}]`: questions its own work will research. The prompt says to put a question there, and not in `questions_for_human`, when that piece can find the answer.
- **Baton checks**, as it does the owner's list (`gate_failed {gate: proposals}`): each `will_settle.ask` appears word for word in that part's proposal (its idea or an input), since that is all the started work sees; and none is also asked of the owner.
- `formats/baton-proposals-1.schema.json` takes the two fields as optional, so other proposing steps may use them.
- `@1` to `@6` are unchanged, and runs started on them keep them.

### The overview

`overview(piece?, full?)` (`baton overview [<piece>] [--full]`; MCP: `overview`). Read-only, project-wide, built by `overview.py` with no model.

- **Summary,** at most 150 words: the newest goal, then what was worked out about the whole of it, the pieces with where each stands, what is decided and proposed, what is open, and what waits for the owner. When it would run over, Baton shortens by rule: the last pieces become "and 4 more", never a cut sentence. Older goals with unfinished pieces, and work started without framing, get a line each.
- **One piece,** by its label, its id, `<run>/<part>`, or the run it started: what it produces, what was worked out about it, what it will settle itself, its questions and answers, and its run's position.
- **`--full`:** everything, with the reasons.
- **Where a piece stands:** `proposed`, `chosen, could not start`, `under way`, `waiting for you`, `finished`, `set aside`, `for later`. All derived from the runs.
- It returns `text` and the same content as data. Before any breakdown it says that nothing has been worked out yet, and what is on the list.

**News.** `status`, `board`, `wait` and `submit` carry `news [{what, was?, about}]`: determinations added or changed since the owner's last recorded decision in the project. The Director opens its next message with them. This is derived, so it can repeat across sessions, and it is never lost.

**The plan's file.** The process plan is written when the breakdown is accepted by its checks, headed *Proposed: nothing here is decided or started*.

- It is recorded as `process_plan_proposed {path, sha256}`, not as a published artifact. So it is not a project document until the owner chooses, and no later work can be bound to it.
- A redone breakdown rewrites it. Abandoning the framing run rewrites the heading to *Set aside*. The owner's choice publishes the plan as today, silently over Baton's own untouched text.
- If the file is not free or was edited, the proposed plan is not written and `status` says so. It never becomes a question; the choice handles a conflict as today.
- Framing only. A project review keeps publishing at the choice.

### Answers

- **Unused answers** (question 10). `select` is refused with `frame.answers_unused` when an answer to the breakdown's questions is newer than it and differs from the recommendation. The message names each question and both ways on: `reject --note` to redo it, or `select … --without-answers`. The second is recorded as `without_answers [ids]` on the decision, and the plan lists those answers under *Not used in this breakdown*. The request offers it as a yes/no field, only when it applies, so the page can do the same.
- **The owner's words.** An answer may carry `confirmed`, the reply to the read-back. For an answer that is neither an option nor the recommendation, `owner_words` of three words or fewer is refused (`answers.words_too_short`) unless `short: true` (`--short`). This holds at every door that takes answers: `decide`, `answer` and `answer --draft`. On the page the owner types the answer themselves, so what they typed is their words.
- **`discuss(request, words, question?)`** (`baton discuss <request> --words "…" [--question <id>]`; MCP: `discuss`) returns the briefing, the determinations about the same pieces with their reasons, the question in full, `turns_on` (the determinations with their status, for an if/then), and `ask`: `project` for the subject, `process` for how Baton works. It records `process_feedback {kind: confusing}` with the request, the question as Baton gave it and the owner's words, masked for secrets as feedback is. It changes nothing in the run, and the request keeps its id.

### Gates and the other recipes

- A human gate's request shows `summary` and the determinations of the steps before it, above the documents.
- `fit-check`, `project-review` and `recipe-builder`'s design declare `determinations: required`, each as its next version. The replaced versions are kept as test fixtures.

### The skill

*Per run* item 2, *Answering requests*, *Holding questions* and *Before you ask the owner anything* shrink to what the runtime doesn't hold: open with `news`; the briefing before the question; use `discuss` when the owner discusses; settle an if/then before recording it. A test holds the file to 62,134 bytes from slice 1 on, so no slice can borrow from a later one.

### Doc edits

- `principles.md` §1.1: the addition to Principle 6. §2: a note that the overview, a determination and a briefing add no concept.
- `design/packets.md` §7.1 (the manifest's `questions: informed`, `determinations`, `summary`), §7.2: the new fields and limits.
- `design/adoption-and-framing.md` §11.6: `baton-frame@7`; the order; `frame.answers_unused`; the plan written when proposed.
- `design/runtime.md` §8.2 (`summary` and `determinations` on `result_submitted`; `shown`, `without_answers` and `confirmed` on `human_decision`; `process_plan_proposed`), §8.10 (intake).
- `design/director-interface.md` §13.1 (`briefing`, `first`, `news`, `overview`, `discuss`, the new options), §13.3 (the skill), §13.6 (the detail setting), §13.8 (told before asked; what *Review* counts as a failure), §13.9 (the page).
- `design/gates-and-reviews.md` §9: what an approval shows and covers.
- `design/persistence.md` §10.4: the proposed plan's file.
- `design/recipes.md` §5.1 (`determinations: required`), §5.7: the shipped recipes that return them.
- `design/layouts.md`: `builtin/baton-frame-7/`, the new modules and the fixture.
- `design/testing.md` §17: the briefing review.

### Manual edits

- `manual/user/answer-questions-and-decide.md`: what comes with each question, and how to get more.
- `manual/user/check-on-your-work.md`: the overview and its depths.
- `manual/user/start-with-a-goal.md`: the breakdown comes first, then the questions; the plan's file while it is proposed.
- `manual/user/how-you-want-to-be-told.md`: the detail setting.
- `manual/admin/director-commands.md`, `manual/reference/commands.md`: `overview`, `discuss` and the new options.
- `manual/recipes/baton-frame.md`, `manual/recipe-sources/baton-frame.md`: version 7.
- `manual/recipes/` and `manual/recipe-sources/` for `fit-check`, `project-review` and `recipe-builder`: their next versions (slice 5).

### Decisions

- [0254](../decisions/0254-informed-decisions.md) (new, accepted): the owner's direction of 2026-12-27 and the answers to the open questions. It amends 0198 (item 3, and what a question and an option carry), 0253 (item 5: the breakdown is presented before its questions, and answers may not go unused) and 0064 (the plan is written when proposed, not only at the choice).

## Plan

Slices 1 and 2 are what `2026-12-existing-tools-first` needs. Slices 1 to 4 are what the owner needs before restarting the resale project.

### 1. The situation and the choices travel with the question

- **Outcome:** any step's question shows its reach and its choices with pros and cons, and what was worked out when the step says so, in chat and on the page.
- **Criteria:** 1 (the format, and the step key), 2, 4, 5, 6, 7.
- **Tests:** the limits at intake, for new and older packets; the status table, one case for each row; a request with and without a briefing; the page's fields; the skill's size. Existing test workers that ask questions are brought to the new format.
- **Effort:** L

### 2. Told before asked

- **Outcome:** the owner hears the breakdown before its first question. Questions a piece will settle are left to it, and each piece says what it produces.
- **Criteria:** 1 (required of framing), 3, 9, 12. `baton-frame@7`; `@1` to `@6` unchanged. The resale fixture's offline half (18).
- **Effort:** M

### 3. The overview

- **Outcome:** "where are we?" gets the project's shape at the depth the owner wants, from the first breakdown on.
- **Criteria:** 10, 11, and the proposed plan's file (question 5).
- **Tests:** 150 words held with twelve pieces; the plan's file when proposed, redone, set aside, chosen, and edited by the owner; not bindable while proposed.
- **Effort:** M

### 4. Answers are kept and used

- **Outcome:** an answer can't go unused in silence, the owner's words are kept, and discussing a question gives the Director the facts and records the confusion.
- **Criteria:** 13, 14, 15, 16.
- **Effort:** M

### 5. Gates, the other shipped recipes, and the skill

- **Outcome:** approvals come with a short summary, and the skill is no larger than before.
- **Criteria:** 8, 17, 18 (the live review).
- **Effort:** M

**User testing:** the owner restarts the resale project and never has to ask, in Baton or elsewhere, what a question is about.

## Log

### 2026-12-27: Slice 1, the situation and the choices travel with the question

- **Result envelope:** `summary` and `determinations`, recorded on `result_submitted`. A step may declare `determinations: required`; a person doing it is not asked, and a program step can't declare it.
- **Questions:** `about`, `decides`, `change_later`, `why_recommended`, `gives_up`, `settles`; options have `pros` and `cons`. The packet's `questions` is now `informed`. A `layered` packet is held only to its own rules.
- **Added while building:** a `best_guess` that gives an option's id, or its label in other capitals, is read as the label. Refusing it would repeat a whole step over something whose meaning is plain.
- **`briefing.py`** builds a request's `briefing` and derives `proposed`, `decided` or `decided_otherwise`. An approval records `shown`.
- **The page** opens with where things stand, and shows each question's reach, pros and cons, and why one choice is recommended. Its question view has not been looked at in a browser.
- **The skill** is 62,098 bytes (limit 62,134).
- Not in this slice: framing doesn't have to give determinations yet (slice 2), and a step with a human gate isn't required to give a `summary` yet (slice 5).
- **Tests:** `tests/test_informed_decisions.py`, plus the page's pure parts and the program-step rule. Existing test workers that ask questions use the new format through `runkit.informed`; the golden packet text was regenerated.

- **Repair:** the full run of `052fa9b` was red on `test_continuity::test_records_golden`, a pinned step record that holds the packet's hash. The new result rules change that hash. The golden was regenerated; only the hashes differ.

### 2026-12-27: Slice 2, told before asked

- **`baton-frame@7`** must say what it worked out. Each piece has `produces`, and may have `will_settle`. `@1` to `@6` are unchanged.
- **Checks:** a question a piece will settle must be in its proposal word for word (capitals and spacing aside), and must not also be asked of the owner. They run for any step that proposes runs, since the shared format takes both fields.
- **Order:** the choice of pieces lists its open questions as `first`; `frame`'s `next` and the page say the same.
- **The fixture** is `tests/fixtures/resale/framing.json`, with fictional details. `tests/test_framing_told_first.py` walks its requests.
- Version 7's prompt has not been run with a real model yet.

### 2026-12-27: Slice 3, the overview

- **`overview`** (CLI and MCP) gives a summary, one piece, or everything. The 150 words are held by leaving out whole entries, from the least important line first. A goal too long to show is given by its first sentence.
- **Where a piece stands:** as designed, plus `first_look`. A finished fit check is told as "first look finished", because the piece itself is not finished.
- **`news`** also comes with every call that changes a run. A run that was abandoned has none.
- **The plan's file** is written while proposed, from `baton-frame@7` on. It has a section on what was worked out, which the published plan keeps. An answer to an open question rewrites it.
- **Added while building:** `attest` refuses a proposed plan. Otherwise vouching for the file would have made it a document that work could be bound to.
- Each write of the proposed plan is its own checkpoint commit, so Baton's file is never left uncommitted.
- **Tests:** `tests/test_overview.py`.

### 2026-12-27: Slice 4, answers are kept and used

- **Unused answers:** `frame.answers_unused`, `--without-answers`, the yes/no field on the request, and *Not used in this breakdown* in the plan. This holds for any step that proposes runs, and for runs already open on earlier versions.
- **The owner's words:** `answers.words_too_short`, `--short` and `confirmed`, at `decide`, `answer` and `answer --draft`, and for answers to questions nobody asked. Outside the conversation, an answer in the owner's own terms is recorded as its own words.
- **`discuss`** also gives what the breakdown said about the piece a run came from.
- **Repaired from 2026-12-backlog, Slice 2:** the choice request's `requirements` field was nested inside `items`, so corrected musts could only be given with `decide --requirements`, not with `answer` or on the page. It is now a field of its own.
- **Tests:** `tests/test_answers_kept.py`.

### 2026-12-27: Slice 5, gates, the other shipped recipes, and the skill

- **Approvals:** the packet of a step with a human gate asks for `summary`, and intake refuses a completed result without it. A person or a program doing the step isn't asked. The request already opened with the briefing (slice 1), so every approval of a worker's result now has one.
- **`fit-check@8`, `project-review@3`, `recipe-builder@26`** declare `determinations: required` on `assess`, `recommend` and `design`, and their prompts say what to give. `project-review`'s prompt also asks what each piece would leave behind. Versions 7, 2 and 25 are fixtures.
- `recipe-builder-v25` leaves out one folder: its conformance check's tests, identical to version 24's, which run from there (two test files of one name cannot be collected together).
- **The skill** is held to 62,134 bytes by a test.
- **Tests:** `tests/test_approvals_told.py`; `tests/test_live_informed_decisions.py` (opt-in).

#### The live review (criterion 18)

Two Directors held the conversation with the fixture's breakdown, scripted helpers and a scripted owner; a reader then saw only the owner's side.

- **Opus: met.** The reader could say what was worked out, whether it was decided, which piece and what each choice costs at every question but the first, which the scripted owner then asks about. The "if" was settled before it was recorded, the owner's words and their yes were kept apart, and the unused answer was put to them with both ways on.
- **Haiku: partly met** (the third conversation; the first two were spoiled by the script, or led to the repairs below). The reader found 5 of 8 questions clear. Unclear: the site question as first put; the approval of the first looks; adding recipe builder, which was named without saying what it is. `test_live_informed_decisions.py` fails for Haiku at `discuss`.
- **What Baton enforces held for both** in the last conversations: answers recorded, the unused answer stopping the choice, `without_answers` on the decision.

Repaired from what Haiku did:

- It offered the pieces before the questions, having read only `status`. `status`, `board` and `interactions` now carry `first`, and the first two `before_choosing`.
- It kept the answers as a draft, then recorded the choice, and the answers were lost without a word. The choice is now refused (`frame.answers_not_recorded`).

Skill rules Haiku did not follow in its last conversation, with their line in `skills/baton-director/SKILL.md` (evidence for `2026-12-director-skill-breakout`):

- 32: the `briefing` first, then the open questions one at a time. It listed all three together with the breakdown, and never opened the request.
- 105: one question at a time, with its place ("3 of 7").
- 108: the owner's reply to the read-back in `confirmed`. It wrote its own restatement into `owner_words` as if the owner had said it. Baton can't tell.
- 124: `discuss` when the owner questions a request. It answered from what it had already read, correctly but unrecorded, although `before_choosing` says so too.

Opus followed all of these. So a rule in the skill alone is not enough for a modest model; a rule Baton enforces is.

### 2026-12-27: Built, waiting for the owner

- All five slices are built. The full suite is green on `7fac6f8` (3688 passed, 21 skipped).
- Not checked: the question view on the page has not been looked at in a browser, and `baton-frame@7`'s breakdown has not been run with a real model (the live review used the fixture's).
- **To try:** restart the resale project.
