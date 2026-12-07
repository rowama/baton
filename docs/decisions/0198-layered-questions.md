---
id: "0198"
title: "Layered questions: briefs, the detail setting, drafts and rollout"
status: accepted
date: 2026-12-06
source: 'Owner, 2026-12-06, answering change 2026-11-layered-questions''s open questions 1-10: "All as suggested."'
sections: ["§7", "§13.1", "§13.6", "§13.8", "§13.9", "§5.3"]
---

# 0198. Layered questions: briefs, the detail setting, drafts and rollout

## Context

The owner's direction (2026-11-23): every question the owner is asked has at least two levels of detail, a terse question and an executive summary, and the Director holds questions one at a time in the most interactive presentation its client allows (change [2026-11-layered-questions](../changes/2026-11-layered-questions.md)). Principle 6 (Decision [0197](0197-comfortable-for-non-experts.md)) makes the brief the way a question says what it is for. The change leaves ten questions open: which questions need a brief; what the Director does when one is missing; the default detail level; whether drafts live in the runtime; whether the local page is offered or opened; review findings; attempts already in flight; requests Baton builds itself; the shipped recipes' prompts; and the change's level.

## Decision

1. **Every question has a brief.** A worker's question carries a required `brief`: about 60 to 150 words of plain text in the owner's terms (short paragraphs, no headings) on what the answer decides, what each option means in practice with an example, what each costs, and which the worker recommends and why. Each option carries `means`. The result schema requires both, for `needed` and `helpful` questions alike.
2. **A missing brief is written by an expert.** When a worker's question has no brief, the request's hints mark its field `detail: null`, and the Director asks the expert who owns the material (`ask_sme project` for the subject, `ask_sme process` for Baton or the recipe) and relays the brief as theirs. It never writes one itself, and the step is not retried for it.
3. **Detail setting.** `communication.md` gains `questions: full | terse`: `full` (the brief shown with each question) is the conversational default, `terse` (the ask and the recommendation, the brief one word away) the operator default. The owner may switch mid-set; the Director follows it for the rest of the set and offers once to keep it.
4. **Drafts live in the runtime.** `answer <id> --draft` writes `.baton/runs/<run>/drafts/<request>.json` with the confirmed answers and the owner's words. It records no decision and no event. `interaction <id>` returns it. When a request is replaced, the draft carries over for each question whose id and `ask` are unchanged.
5. **The local page is offered, not opened.** With two or more questions, the Director offers the page once, in one line; it never opens it unasked.
6. **Review findings are out of scope.** A finding the owner decides on is not a worker's question; the process expert writes its brief under item 2. Revisit if findings reach the owner often.
7. **In-flight work is not failed.** The packet records the question format it asked for; intake requires `brief` and `means` only for packets that asked for them. An older packet's questions get `detail: null` (item 2). The protocol stays `baton-packet/1`.
8. **Requests Baton builds carry their own detail.** For escalations, gate approvals, iteration limits and other runtime-built requests, the message and each choice's `effect` and `next` count as the brief and the means: no `detail: null`, no expert call. The Director explains further from the manual (`help`).
9. **Shipped recipes.** `fit-check@6`, `quick-run@2` and `recipe-builder@13` point to the packet's question rules instead of restating the question shape; the previous versions are kept as test fixtures. `project-review` and `software-feature` are unchanged. `2026-12-builder-continuity` takes the next recipe-builder version.
10. **Level.** The change stays `standard`.

This amends Decision [0049](0049-communication-styles.md) (the styles gain the question setting) and Decision [0170](0170-interaction-requests-details.md) (a `detail` field hint, option meanings and the recommendation in hints, and drafts). Decision [0169](0169-interaction-requests.md)'s renderer neutrality stands: Baton supplies both levels and each renderer decides how to show them.
