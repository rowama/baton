---
id: 2026-11-layered-questions
title: "Every question the owner is asked has a short form and a full brief, and is held one at a time in the most interactive way the client allows"
status: user-testing
level: standard
decisions: ["0049", "0169", "0170", "0171", "0184", "0194", "0197", "0198", "0199"]
touches: [design/packets.md, design/workers.md, design/director-interface.md, design/recipes.md, design/testing.md]
manual: [user/answer-questions-and-decide.md, user/how-you-want-to-be-told.md, reference/commands.md, admin/recipes-and-vendoring.md, admin/director-commands.md]
---

# Every question the owner is asked has a short form and a full brief, and is held one at a time in the most interactive way the client allows

> **Proposed 2026-11-23. Refreshed 2026-12-06,** when the owner paused `2026-12-builder-continuity` to do this change first. Since it was written: Principle 6, *Comfortable for non-experts* (Decision [0197](../decisions/0197-comfortable-for-non-experts.md)), makes this change one of its main tools: a brief is how a question "says what it is for at that moment, in their terms". `2026-12-example-guidance` relies on it (its expert raises each ruling "as an owner decision with a short form and a full brief"). Answers now have more doors than a blocked step's `retry`: open questions with any retrying decision (Decision [0184](../decisions/0184-answers-outside-a-blocked-step.md)) and answers to a step that asked nothing (Decision [0194](../decisions/0194-answers-to-a-step-that-asked-nothing.md)); the criteria below cover all of them. Three shipped prompts restate today's question shape and must change with it (Slice 1). The open questions were refreshed, four of them new (7 to 10), and the owner answered all ten as suggested the same day (Decision 0198).

## Request

### Problem

In the owner's recipe-builder run in `D:\rob\projects\baton-recipes` (Grok Bot as Director, 2026-11-23), the design step returned seven questions for the owner. Four things went wrong. Each is a gap in Baton, not only in that Director: nothing in the worker protocol, the request format or the Director skill prevents any of them on another model or harness.

**Q-1. The questions were too terse to decide.** A worker's question is `{id, ask, why, best_guess?, options?: [{id, label}]}` (§7, `packet.py`, `worker_runner.py`). `why` is one line on what the answer changes *in the process*; an option is only a label. Nothing carries what each option means in the owner's world, with an example, what it costs, and why the worker recommends one. The owner had to ask what "reading past an early warning level" meant before he could answer.

**Q-2. The detail came as a wall, apart from the questions.** Asked for more, the Director wrote seven executive summaries in a row and then put the seven terse questions in one card below them. The owner had to read everything first, then match each card question back to its summary. Discussing any one question meant breaking out of the card, with the sense of derailing the sequence.

**Q-3. The Director wrote the briefs itself.** It went back to the design document and the review and wrote the summaries from them. That is the Director interpreting subject material, which the skill forbids ("Don't answer subject questions"; relay experts faithfully). The worker that asked has the context; the brief should come from it.

**Q-4. No way to move around, see progress, or stop part way.** The owner could not move freely between questions, show or hide detail per question, see how far along he was, or stop with some answered without losing them. A blocked step's `retry` refuses a missing `needed` answer unless `--partial` is given, and nothing keeps answers between turns except the Director's conversation.

The owner's direction (2026-11-23): Baton must force his opinionated question UX on any Director, whatever the model, harness or chat. Every question comes with at least two levels of detail, a terse question and an expounded executive summary. The client decides how they are shown, but the Director must use the most interactive presentation it has: in plain chat the owner has all the detail he needs without feeling the interview will get off track, for example a terse question with an "explain more" answer, or full detail by default with a "just the question" answer. Never a write-up of several summaries followed by a card of the matching questions. The ideal, not required: move freely between questions, hide or reveal detail at will, see progress, and submit without every question answered, failing gracefully.

### Acceptance criteria

1. **Two levels in the data.** Every question a worker returns (`questions_for_human`, blocked or completed) carries `ask` (one line) and `brief`: an executive summary in the owner's terms of what the answer decides, what each option means in practice with a concrete example, what each costs or gives up, and which the worker recommends and why. Each option carries `means` (one or two sentences: what choosing it leads to). A result whose question lacks `brief` fails the result schema, as a missing `why` does now.
2. **The request carries both.** An interaction request built from questions (a blocked step's `retry`, open questions, the optional fields of a `retry` or `reject`) gives each field the `ask` as `title`, `why` as `description`, and, in `hints.fields.<id>`, the brief as `detail`, each option's `means`, and the recommended option. A recipe's hints file may give `detail` for a person step's fields too. Renderers that do not know the hint still give a valid answer.
3. **Held one at a time, detail beside its question.** The Director never shows a set of briefs apart from their questions, and never puts several questions in one card when it cannot attach each question's own detail to it. Each question is shown with its position ("3 of 7") and with its brief, or with its brief one word or one tap away, per the owner's detail setting (5).
4. **The most interactive presentation available.** The Director uses, in this order of preference: the client's native question widget, one question per card or tab, with each option's `means` as its description and the brief as the question's detail or preview, plus the answers *Explain more*, *Skip for now* and *Back*; otherwise plain chat, one question per message, with the position, the ask, the brief (or "say *more* for the full picture"), numbered options with their `means`, the recommendation, and what the owner can reply (a number, *more*, *skip*, *back*, *list*, *done*). When there are two or more questions and the local page can open, it offers the page once, in one line, as the place to move freely between them; the owner may stay in chat.
5. **Detail on the owner's terms.** `communication.md` says whether questions start with the brief shown (`full`, the conversational default) or with the ask and the recommendation only (`terse`, the operator default). The owner can switch mid-set ("just the questions", "give me the detail"); the Director follows it for the rest of the set and offers once to keep it in `communication.md`.
6. **A side discussion keeps the place.** When the owner discusses a question, the Director handles it as now (routing subject questions to an expert), then returns with "Back to question 4 of 7", keeping every answer given so far.
7. **Stopping part way fails gracefully.** When the owner says *done* with questions unanswered, the Director confirms back what was answered and lists what is left. Open questions: records the answered ones (a partial set is already allowed). A blocked step: keeps the answered ones as a draft (8), says plainly that the work stays paused on the rest, and offers the worker's recommendations for them, recorded only on the owner's yes. Nothing answered is lost; no guess is recorded as the owner's.
8. **Drafts last.** `answer <id> --draft` keeps confirmed answers on an open request without deciding it, with the owner's words. `interaction <id>` returns the draft; a Director picking the conversation up later, or the local page, starts from it. When a request changes (a new id), the draft carries over for every question whose id and text are unchanged.
9. **The Director never writes a brief.** When a question has no brief (a result from before this change, a Director-raised decision), the Director asks the expert who owns the material for one (`ask_sme project` for the subject, `ask_sme process` for how Baton or the recipe works) and relays it as theirs; it never writes one from the work's documents itself.
10. **The local page holds a question set the ideal way.** A request built from questions shows every question in a list with answered marks and "n of m answered"; the owner moves freely between them; each shows its ask, its options with their `means`, the recommendation marked, and a *Details* toggle for the brief. The draft is saved as the owner goes, so closing the page loses nothing. Confirm with questions unanswered says which, and offers to keep the answers as a draft or, where allowed, record them and leave the rest open.
11. **Checked.** The live test's transcript review (§17) counts as failures: briefs shown apart from their questions, a question shown with no detail reachable, several questions in one card without their own detail, and a lost answer. The Director skill's *Before you ask* list gains **Depth**: can the owner get the whole picture of this question without leaving it?
12. **Manual and design are current.**

### Open questions

Answered by the owner on 2026-12-06, all as suggested ("All as suggested."; Decision [0198](../decisions/0198-layered-questions.md)). The questions and their rationale are kept below for the record.

1. **Brief on every question, or only `needed`?** *Suggested:* every question, required by the result schema, with guidance of about 60 to 150 words in plain text (short paragraphs, no headings). *Rationale:* `helpful` questions are where the owner most needs the stakes to decide whether to bother; a schema rule holds on any model, where guidance alone does not.
2. **A worker's question with no brief: what does the Director do?** *Suggested:* as criterion 9, the expert who owns the material writes it; the runtime marks such a field `detail: null` in its hints so the Director knows it is missing rather than empty. *Rationale:* sending it back to the worker costs a retry of the whole step; an expert consultation is cheaper and keeps the Director out of the subject.
3. **Default detail level.** *Suggested:* `full` for the conversational style, `terse` for the operator style (criterion 5). *Rationale:* matches what each style already promises; one line in each default file.
4. **Drafts in the runtime (criterion 8), or only in the conversation?** *Suggested:* in the runtime: `answer --draft` writes `.baton/runs/<run>/drafts/<request>.json`, records no decision and no event, and carries over by question id and unchanged `ask`. *Rationale:* a Director's conversation can end or change harness mid-set (as happened when Codex gave way to Grok Bot); the local page needs it to be forgiving.
5. **The local page: offer, or open automatically?** *Suggested:* offer in one line when there are two or more questions (criterion 4); never open it unasked. *Rationale:* it is the richest view, but leaving the chat is the owner's call.
6. **Review findings shown to the owner.** A finding the owner must decide on (`accept-risk`), or one only they can settle (now answered through Decision 0194's door), is not a worker's question. *Suggested:* out of scope for the schema; criterion 9 covers it (the process expert writes the brief). Revisit if findings reach the owner often. *Rationale:* findings have their own schema and reviewers; adding briefs there is a separate change.
7. **Attempts already dispatched when the change lands.** A packet built before the upgrade asked for questions without briefs; its result would fail a schema that now requires them. *Suggested:* the packet records which question format it asked for, and intake requires `brief` and `means` only for packets that asked for them. An older result's questions get `detail: null` and question 2's path. The protocol stays `baton-packet/1`. *Rationale:* evolve by trial (Principle 4): an upgrade must not fail work already in flight, and bumping the protocol would touch every adapter for one optional-then-required field.
8. **Requests Baton itself builds** (an escalation, a gate's approval, an iteration limit). Their choices already carry `effect` and `next`, and their message says what is asked. *Suggested:* these count as their brief and means; they get no `detail: null` and no expert call. Where the Director needs more, it explains from the manual (`help`), as it does today. Criterion 9 applies to worker questions without a brief and to questions the Director raises about the subject. *Rationale:* asking the process expert for a brief on every Baton-built request would add a consultation to routine decisions (Principle 2) for text Baton already ships.
9. **Shipped recipes.** `fit-check`, `quick-run` and `recipe-builder` prompts spell out today's question shape (`{id, ask, why, best_guess?, options?: [{id, label}], ...}`), which would contradict the packet instructions. *Suggested:* new versions of those three (`fit-check@6`, `quick-run@2`, `recipe-builder@13`), each prompt pointing to the packet's question rules instead of restating them; the old versions kept as test fixtures. `project-review` and `software-feature` only mention `questions_for_human` and need nothing. `2026-12-builder-continuity` then takes the next builder version. *Rationale:* one place states the format, so later changes to it touch no recipe; recipe-builder's `design` is where the incident happened, so it should get the change first.
10. **Level.** *Suggested:* stays `standard`: the owner's direction already fixes the Request, and the design follows it closely, so a separate Request-and-Design approval adds a round trip for little. *Alternative:* `major`, if the owner wants to approve the Design before the Plan, since it changes the worker protocol for every recipe.

## Design

### Doc edits

- `design/packets.md` and `design/workers.md` (worker result): a question gains required `brief`; an option gains `means`; the packet instructions say what a brief holds and that it is in the owner's terms. The packet records the question format it asked for, and intake holds a result to `brief` and `means` only when its packet asked (0198 item 7); the protocol stays `baton-packet/1`.
- `design/director-interface.md` §13.1 (requests): questions map to `title`, `description` and `hints.fields.<id>.{detail, options, recommended}`, with `detail: null` for a worker question that has no brief; requests Baton builds itself carry their detail in the message and each choice's `effect` and `next` (0198 item 8); `answer --draft` and the draft in `interaction`.
- `design/director-interface.md` §13.6: both styles gain the question rules (one at a time, position, detail beside its question, never a wall of briefs then a card) and the `questions: full | terse` setting.
- `design/director-interface.md` §13.8: the conversation layer's question flow (criteria 3, 4, 6, 7, 9), and drafts under the confirm-back seam (a draft is confirmed answers not yet decided).
- `design/director-interface.md` §13.9: the page's question-set view (criterion 10).
- `design/recipes.md` (interaction hints): `detail` joins `help` and `label` as a field hint.
- `design/testing.md` §17: the transcript checks of criterion 11.
- Shipped recipes (0198 item 9): `fit-check@6`, `quick-run@2` and `recipe-builder@13` refer to the packet's question rules instead of restating the shape; `fit-check@5`, `quick-run@1` and `recipe-builder@12` become test fixtures. Their `manual/recipe-sources/` pages are regenerated if the build changes them.

### Manual edits

- `manual/user/answer-questions-and-decide.md`: how questions come (short and full), what to reply (*more*, *skip*, *back*, *list*, *done*), stopping part way, the page's question view.
- `manual/user/how-you-want-to-be-told.md`: the `full` / `terse` setting and switching mid-set.
- `manual/reference/commands.md`: `answer --draft`.
- `manual/admin/recipes-and-vendoring.md`: a recipe's hints file may give a field `detail` (Slice 1).
- `manual/admin/director-commands.md`: the answer file shows a question's fuller explanation, its options' meanings and the recommendation (Slice 1).

### Decisions

- [0198](../decisions/0198-layered-questions.md) records the owner's answers to the open questions. It amends 0049 (communication styles gain the question setting) and 0170 (a new field hint, and drafts); 0169's renderer neutrality stands: Baton supplies both levels, each renderer decides how to show them.

## Plan

### Slice 1: two levels in the data

- **Outcome:** workers return briefs and option meanings, and requests carry them.
- **Criteria:**
  - A result whose question has no `brief` fails the schema (test).
  - `questions_schema` puts the brief, the options' `means` and the recommended option in `hints.fields` (test).
  - The packet instructions (both the file packet and the API worker's prompt) ask for briefs in the owner's terms; a packet built before the change is not held to them (open question 7, test).
  - New versions of `fit-check`, `quick-run` and `recipe-builder` point to the packet's question rules instead of restating them (open question 9); the old versions are kept as fixtures.
- **Effort:** S

### Slice 2: the Director holds questions the owner's way

- **Outcome:** the skill, §13.6, §13.8 and both communication defaults carry criteria 3 to 7, 9 and 11.
- **Criteria:**
  - The skill's *Answering requests* and *Before you ask* sections say it; the default files carry the detail setting.
  - The live test's transcript review checks for the patterns of criterion 11.
- **Effort:** S

### Slice 3: drafts

- **Outcome:** `answer --draft` keeps answers across conversations and changes of request.
- **Criteria:**
  - A draft is returned by `interaction`, records no decision, and carries over by unchanged question id (tests).
- **Effort:** M

### Slice 4: the page's question view

- **Outcome:** criterion 10 in the local page.
- **Criteria:**
  - Free movement, detail toggle, progress, autosaved draft, and Confirm with gaps (UI tests).
- **Effort:** M

## Log

### Slice 1: two levels in the data

- **Commit:** `2026-11-layered-questions: Slice 1, two levels in the data`
- **Summary:** A question gains `brief` and an option `means` (`models.py`; `layered_problems`). Every packet with instructions carries `questions: layered` in its manifest and says in its result rules what a brief holds (`packet.py`, `QUESTION_RULES`); intake refuses a question without a brief, or an option without `means`, only for such a packet, so attempts dispatched before keep working (`intake.py`; Decision 0198, item 7). The API runner's prompts and reply schema require both (`worker_runner.py`). Requests built from questions (a blocked step's `retry`, open questions, the open-question fields of a `retry` or `reject`) carry `hints.fields.<id>.{detail, options, recommended}`, `detail: null` when a worker gave no brief; requests Baton builds get none (`interactions.py`, `question_hints`, `merge_hints`); a recipe's hints file may give `detail`; the answer file shows the brief, the meanings and the recommendation. `fit-check@6`, `quick-run@2` and `recipe-builder@13` point to the result rules instead of restating the question shape; `fit-check@5`, `quick-run@1` and `recipe-builder@12` are frozen as fixtures. Design: §7.1, §7.2 (`packets.md`), §6.3 (`workers.md`), §13.1 (`director-interface.md`), §5.3 and §5.7 (`recipes.md`). Manual: `admin/recipes-and-vendoring.md` (the `detail` hint), `admin/director-commands.md` (the answer file). Tests: `tests/test_layered_questions.py` (manifest and instructions, intake refusal and acceptance, an older packet's questions, request hints and `detail: null`, Baton-built requests, the `detail` hint, the answer file, the API runner, the three recipes and their fixtures); existing suites' sample questions carry briefs, references moved to the new versions, goldens regenerated; bare-string questions are refused by a layered packet (`test_conversation.py`).
- **Review:** clean
- **Accepted:** pending: the owner sees it in Slice 2's conversation
- **Repair:** the full suite on the slice commit was red in two tests. `test_conversation.py::test_blocked_step_lists_structured_questions_and_labelled_options` still expected an option without its `means`; fixed in `2026-11-layered-questions: repair Slice 1, a test expects option meanings`. `test_harness_tools.py::test_absent_on_every_profile_escalates_at_once` passed alone three times: it ran while the quick gate loaded the machine, a timing flake not caused by this slice.

### Slice 2: the Director holds questions the owner's way

- **Commit:** `2026-11-layered-questions: Slice 2, the Director holds questions the owner's way`
- **Summary:** The Director skill (and its text in §13.3) gains *Holding questions*: one at a time with its place, the brief beside it or one word away per `questions:`, the client's native widget or one question per chat message with *more*, *skip*, *back*, *list*, *done*, the page offered once, side discussions that keep the place, stopping part way without losing answers or recording guesses, and `detail: null` sent to the expert who owns the material; *Answering requests* points to the hints, and *Before you ask* gains **Depth**. Both communication defaults carry a `questions:` line (`full`, `terse`) and the rules; §13.6 says so, and §13.8 gains *Questions held one at a time* and the review's question failures; §17 lists them; the live test's scripted questions carry briefs and its docstring the checks. Keeping a mid-set switch is done by telling the owner the line to change: the skill's hard rule keeps the Director out of `.baton/`, so it never edits `communication.md` itself. Manual: `user/answer-questions-and-decide.md` (*How questions come*: the two forms, the replies, side discussions, stopping part way), `user/how-you-want-to-be-told.md` (*How much explanation comes with a question*), anchors added. Tests: `tests/test_layered_questions.py` (the skill's rules and **Depth**, the defaults' settings); the skill-equals-design test covers the copy.
- **Review:** clean
- **Accepted:** pending: the owner's next conversation with questions
- **Repair:** the full suite on the slice commit was red in `test_conversation.py::test_communication_defaults`, which pins the operator style byte for byte; it now pins everything but the Questions section Decision 0198 adds (`2026-11-layered-questions: repair Slice 2, the operator style pin allows its Questions section`).

### Slice 3: drafts

- **Commit:** `2026-11-layered-questions: Slice 3, drafts`
- **Summary:** `answer <id> --draft` (MCP `answer(..., draft)`, `--clear <field>`) keeps the owner's confirmed values on an open request without deciding it, in `.baton/runs/<run>/drafts/<request>.json`, merged, checked with nothing required, with the owner's words; no decision, no event (`engine.Api.draft`; `interactions.save_draft`). `interaction <id>` returns `draft`; a changed request (same ref, new id) carries over the newest draft's values whose field keeps the same title (`carried_from`). An answer takes the answered fields out of the ref's drafts and removes empty ones, so only what is still unanswered carries over (`clear_drafts`). The interaction format gains `draft` (`formats/baton-interaction-1.schema.json`). Skill and §13.3: keep each confirmed answer as a draft, start from one; §13.1 (drafts), §13.8 (drafts on the owner's side of the confirm-back seam; stopping part way). Manual: `reference/commands.md` (regenerated: `--draft`, `--clear`), `admin/director-commands.md` (the draft row), `user/answer-questions-and-decide.md` (nothing answered is lost). Tests: `tests/test_layered_questions.py` (a draft needs the owner's words, merges, is returned, records no event, refuses a value that does not fit, clears a field; carries over to a changed open-questions request and leaves with the answer; carry-over needs the same question; the skill's draft rules).
- **Review:** clean
- **Accepted:** pending: the owner's next conversation with questions

### Slice 4: the page's question view

- **Commit:** `2026-11-layered-questions: Slice 4, the page's question view`
- **Summary:** `ui/requests.js` shows a choice whose fields are all workers' questions (every field hinted with `detail`) as a question set: a list with answered marks and "n of m answered", one question at a time reached in any order, its ask, why, a *Details* toggle with the brief (or a line for `detail: null`), options with their meanings and the recommendation marked, the owner's own words as an alternative; it starts from `draft`, never preselects a guess, and saves each change through the new route `POST /api/p/<name>/interactions/<id>/draft` (`ui.py`, `_draft`: `answer --draft` with `via: local_page`). *Review* lists open questions and offers to answer them, keep the answers, or, where allowed, record what is answered (`partial` for a blocked step). Pure helpers `questionSet` and `progress`; styles in `ui/app.css`. Design: §13.9 (*A set of questions*). Manual: `user/answer-questions-and-decide.md` (*Answering on a page*). Tests: `tests/test_ui_requests_js.py` (a question set's asks, briefs, meanings and recommendation; fields that are not questions; progress), `tests/test_ui_requests.py` (the draft route saves, clears, refuses other fields, records nothing; the confirm records the partial answer and the draft leaves).
- **Review:** clean. Not yet looked at in a browser by the owner.
- **Accepted:** pending: the owner tries the page

### User testing

- **2026-12-07:** all four slices built and the full suite green on `5f2dfac`. Status set to `user-testing` (Decision [0199](../decisions/0199-user-testing-status.md)) until the owner has tried a question set in conversation and the page's question view, which has not yet been seen in a browser.
