---
id: "0200"
title: "Example guidance: a spec-by-example kit copied into recipes, a guided step that asks the owner's rulings, and a spec expert subject"
status: accepted
date: 2026-12-07
source: 'Owner, 2026-12-07, answering change 2026-12-example-guidance''s open questions 1-10 (9 from the change doc, 10 raised while checking them against the design): "Accept all".'
sections: ["§2", "§5.3", "§5.4", "§5.7", "§5.9", "§12.1", "§13.3"]
---

# 0200. Example guidance: a spec-by-example kit copied into recipes, a guided step that asks the owner's rulings, and a spec expert subject

## Context

In the owner's first engineered-rated recipe-builder run (`r_20261205_c5e1`), they did not see what a program's examples were for. They read "examples" as samples of the whole process's work, and they had no help writing them. They asked for an option where a strong AI guides them to examples they can sign off with confidence, and for that help to be available at the Baton level, not only in recipe builder (change [2026-12-example-guidance](../changes/2026-12-example-guidance.md)). Principle 6 (Decision [0197](0197-comfortable-for-non-experts.md)) requires it. The change left nine questions open. Checking them against the design changed two suggested answers (3 and 4: the rulings can use the layered questions and the answers between rounds that already exist) and raised a tenth: `independence` names one step, and `implement` already names `examples`.

## Decision

> **Wording amended 2026-12-07, at the owner's direction:** "rulings" was internal jargon the manual never defined. The built words are the owner's: the expert asks the owner's **decisions**, an example records the **answers** it rests on (`rests_on`, not `rulings`), the result lists `questions_asked`, and the gate helper is `baton programs check-answers --result`. The decisions below are unchanged; read "ruling" as "the owner's answer to a decision only they can make".

1. **The role is a kit copied into recipes.** Baton ships a spec-by-example kit with the runtime: a prompt, a short guide, a result schema and a review rubric, with a manifest of their hashes. Recipe builder copies it into any recipe that needs it, where it is versioned and hashed like the recipe's other files, and a later builder run can refresh the copy. There is no runtime step kind and no import mechanism.
2. **The guided work is its own step.** In recipe builder, `guided_examples` runs before `examples` for the programs the owner chose guided for. `examples` keeps its job (place the files, write no code) and copies the guided examples the way it copies the owner's.
3. **Rulings and walk-through use the existing machinery.** The guided step's first attempt returns `blocked` with the rulings as layered questions (Decision [0198](0198-layered-questions.md)). The owner's confirmed answers return with their ids (`prior_feedback.answers`). The next attempt writes the examples, each expected result citing the ids of the answers it follows from, and a walk-through per example ("given this, your rule says that"). A human gate shows the walk-through. Approving it records the owner's confirmation in their own words. Rejecting it with a note sends the step back. The change doc no longer refers to a richer interaction proposal, because none is on record.
4. **One guided session covers every guided program.** The rulings come in one batch, grouped by program.
5. **Decision [0164](0164-builder-engineered-tools-details.md) item 2 gains a third path.** For each program the owner chooses to supply examples, to be guided, or to have examples drafted. The three are presented evenly. Guided carries no warning and counts toward the minimum of three. The minimum of three and the awkward case are unchanged. Drafted keeps its warning.
6. **The `spec` subject.** `ask_sme spec` may read what the `project` subject may read, plus `recipe` / `recipe:<id>@<version>`. Its `sme_defaults` ask for a strong reasoning model, with no workspace write. Its answers are advice, as every subject's are (§12.2).
7. **No new concept.** The kit is a recipe's prompt, schema and rubric. `source: guided` is a field value. §2's SME row names the subject: project, platform, process or spec.
8. **The manual's worked example** is matching a bank export to invoices.
9. **Sequencing.** The owner restarts the software-recipe run once the guided path and the kit's placement in designed recipes have landed. The `spec` subject and the manual can follow.
10. **`independence` may name several steps.** `independence.from_step` also takes a list, each step under the same rules as today (the step itself or an ancestor; inside a group, one in the same group or a top-level ancestor). The worker must meet the level against each named step. `implement` names both `examples` and `guided_examples`.
