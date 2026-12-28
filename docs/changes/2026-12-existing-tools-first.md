---
id: 2026-12-existing-tools-first
title: "Baton looks for existing products and services before proposing custom software, and the owner chooses the approach from a researched comparison"
status: proposed
level: major
decisions: ["0106", "0140", "0141", "0149", "0152", "0154", "0162", "0168", "0197", "0198"]
touches: [principles.md, design/recipes.md, design/adoption-and-framing.md, design/director-interface.md, design/layouts.md, design/testing.md]
manual: [user/start-with-a-goal.md, user/answer-questions-and-decide.md, recipes/fit-check.md, recipe-sources/fit-check.md, recipes/baton-frame.md, recipe-sources/baton-frame.md, recipes/software-feature.md, recipe-sources/software-feature.md, admin/recipes-and-vendoring.md, admin/web-access.md, admin/director-commands.md]
---

# Baton looks for existing products and services before proposing custom software, and the owner chooses the approach from a researched comparison

## Request

### Problem

Baton turned a goal into five custom software builds without asking whether anything needed building.

**Evidence (2026-12-27, the owner's resale project, framing run `r_20261227_1779`, `baton-frame@6`).** The goal was a low-friction resale system: item records, photos and research, listing, shipping, accounting. The owner's list named existing software (shipping software, accounting software, a spreadsheet) and said he was not sure how far the selling sites could be automated. Framing proposed `software-feature` for all five pieces. Products for resellers exist that advertise inventory, listing drafts across several sites, and cost and profit tracking. Nobody looked, and the owner was not told there was a choice.

The framing worker saw the gap and reported it as friction:

> None of the listed recipes covers finding out whether something is possible before building it

The owner, the same day: "I need baton to lean toward using existing tools rather than building software. Building custom software should be last resort or else clearly superior." And: "owner sees alternatives for build software, use Vendoo, etc. along with pros and cons. Owner chooses."

### Checked against the code (2026-12-27, `4897a26`)

- **Framing has nowhere to put the question.** A piece proposes a listed recipe or a fit check. The only shipped recipe for making a system is `software-feature`, so a piece that could be bought looks like one to build.
- **Fit check doesn't ask it either.** It judges whether *Baton* suits the work. An existing tool is mentioned only as an alternative when it does not. For this project it answered `fits`.
- **`software-feature` starts from a feature request.** By then, building is settled. Its design step asks for one alternative *design*.
- **Recipe builder does ask, but only about processes.** Its research compares existing products with custom work when that choice shapes the process (Decision [0141](../decisions/0141-implementation-discovery-timing.md)). Existing software is still "not yet a doer" (Decision [0162](../decisions/0162-builder-step-design-details.md), item 2).
- **External software as a step** is the second change planned in Decision [0154](../decisions/0154-tool-steps.md) (item 6). It has no change doc.
- **No principle says it.** `principles.md` does not mention reuse before building in what Baton proposes to an owner.

### Principle

Proposed as Principle 7:

> **Use what exists before building.** For each thing a project needs, consider in this order: what the owner already has; an existing product or service as it comes; existing ones combined, with small connecting pieces; custom software. Custom software is proposed when nothing existing meets a must, or when it is clearly better once the cost of building and looking after it is counted. The reason is written down with its evidence. The owner chooses.

It is a lean, not a ban. The order decides what is looked at and who has to make a case, never the answer.

### What the owner should see

An illustration with invented names and figures:

> **How should we do this?** I compared four ways against your 24 notes. Nothing is decided.
>
> | | Covers | Pros | Cons | Cost | Your effort |
> |---|---|---|---|---|---|
> | **Product A** *(recommended to try first)* | 16 of 24, 3 unknown | Works this week; listings and profit in one place | Can't split a box's cost across its items; monthly fee | $30 a month | An afternoon to set up |
> | **Product A and a spreadsheet** | 20 of 24, 2 unknown | Adds box costs and storage places | Two places to keep in step | $30 a month | A day, then a little each week |
> | **Custom software** | 22 of 24, 2 unknown | Fits how you work | Weeks before you can use it; you look after it | AI use and your time | Highest |
> | **As you do now** | 6 of 24 | No change | The sorting you called too tedious | None | As today |
>
> **What decides it:** whether Product A saves drafts in your eBay account. Its site doesn't say. A free trial would show it.
> You can choose one, mix them, try one first, or ask for more on any of them.

### Acceptance criteria

**Choosing the approach**

1. **A small shipped recipe, `choose-approach`.** It takes a goal or one piece of it, with the owner's notes, and ends with the approach the owner chose. Its steps:
   - *needs:* what the result must do, drawn from the owner's words and list, and what it costs them to leave each out;
   - *research:* what exists now, from current sources, on the web;
   - *check:* a second worker checks the claims against the sources;
   - *choose:* the owner decides;
   - *record:* the approach document is written.
2. **What is compared.** At least: the best existing products or services found, a combination where one is plausible, custom software, and going on as now. A category is left out only with a reason. What the owner already has or named is always looked at.
3. **The same facts for each option:** what it covers, need by need (`yes`, `partly`, `no`, `unknown`); pros and cons; cost to start and to keep; the owner's effort to start and each week; who looks after it; how to get the data out again; what could go wrong. For custom software: the time until it is usable, and its upkeep.
4. **Honest evidence.** Each claim names its source, the date it was read, and whether it is the vendor's own or independent. What could not be confirmed is `unknown`, and is never counted as covered. A price or limit that was not read from a source is not given.
5. **Musts show first.** An option that fails something the owner marked as a must says so at the top. It is not hidden or dropped.
6. **Custom has to earn it.** A recommendation of custom software names the must that nothing existing meets, or says why custom is clearly better with upkeep counted. The check step fails a recommendation that does neither. The same check fails a recommended product whose musts are `no`, or are `unknown` with no trial proposed.
7. **The owner chooses.** The comparison is shown in the short form of `2026-12-informed-decisions`: a summary, the table, the recommendation and why, and what would change it. The owner can choose one, mix, ask for more on one, send it back with what is missing, or decide to try one first.
8. **Try first.** Choosing a trial gives the owner a short checklist aimed at the unknowns that matter. The work waits, held as state with nothing running, until they report back, and then asks again with what was learned.

**Before the work is divided**

9. **The approach comes before the breakdown.** When a goal could be met by existing software and no approach has been settled, framing proposes one piece, *decide how to do this*, with what would follow, and does not divide the rest yet. One product can cover several pieces, so dividing first would hide it.
10. **A software piece names its reason.** A recipe can declare that it builds software (`software-feature` does). Baton refuses a breakdown in which such a piece names neither an accepted approach document nor the owner's own words settling it (`gate_failed {gate: proposals}`).
11. **The breakdown follows the approach.** Framing is given the content of the accepted approach. A product the owner chose leads to pieces for setting it up, moving data in and learning it, and never to a rebuild of it. If what remains is too small for Baton, framing says so.
12. **The owner can skip it.** "I want to build this myself" settles it, in their words. Baton doesn't ask again, and doesn't argue.
13. **No nagging.** A fix or feature for software the project already has does not trigger it.

**Elsewhere**

14. **Fit check** says, when the work it assessed would build a system and no approach is settled, that choosing one comes first.
15. **Inside a custom build,** `software-feature`'s design looks for existing libraries and services before designing its own, and says why for each large thing it writes itself. The new `software` recipe (`2026-11-software-recipe`) is built elsewhere. This is passed to it as a requirement.
16. **It works without web access, honestly.** When no helper on the machine can search the web, the owner hears that before the work starts, with the fix. Baton does not compare products from a model's memory.

**Proof**

17. **Four fixtures:** a goal a product meets; one where a product and a small piece of glue meet it; one where nothing meets a must; and one where the owner says to build. Scripted workers give the expected result for each. A live run on the resale goal finds existing products, marks what it could not confirm, and does not propose five builds.

### Out of scope

- **Baton operating the product itself.** That is the external-software change of Decision 0154, to be written next. Until then a person operates it, or a helper with web access as far as today's rules allow.
- Buying, signing up or entering payment details. The owner does those.
- A directory of products kept by Baton. It would go stale, so research is done when it is needed.
- Recipe builder's own discovery, beyond the same order of preference (question 6).

### Open questions

Each has a suggested answer. The owner decides them before Design is approved.

1. **When framing puts the approach first.** *Suggested:* whenever a piece would build software and nothing has settled the approach. Baton can check that rule. *Alternative:* the worker judges whether a product is likely to exist. That judgment is what failed.
2. **One approach for the whole goal, or one for each piece.** *Suggested:* the whole goal first, and a piece later only if its approach is still open. *Rationale:* products cut across pieces.
3. **How much research.** *Suggested:* a rating the owner confirms: `quick` (a few options, one worker, no separate check) or `careful` (as in criterion 1). `quick` is for cheap choices that are easy to undo.
4. **How many options to show.** *Suggested:* three to five. Others found are listed in the document with the reason each was left out.
5. **Whether to recommend.** *Suggested:* yes, always with why and what would change it. "Try A first" is a valid recommendation. *Alternative:* none, only the comparison. The owner has asked for recommendations on every other question.
6. **Recipe builder.** *Suggested:* a small follow-up, not this change. Its order becomes existing software, then a program, then an AI worker, once the external-software change lets existing software do a stage. Until then its design already records the finding.
7. **Whether this recipe is core.** *Suggested:* yes, beside fit check and recipe builder, since framing depends on it. This matters to `2026-12-recipe-catalog`.
8. **What "custom" includes.** *Suggested:* anything someone must look after as software. Setting up a product, a spreadsheet with formulas, or an automation in a tool the owner already uses is not custom. A script that connects two products is *glue*: allowed in a combination, with its upkeep stated.
9. **When a choice goes stale.** *Suggested:* the approach document records when its sources were read. If software work based on it starts more than 90 days later, the Director mentions the date once.

## Design

*To be written once the open questions are answered.* Expected edits:

### Doc edits

- `principles.md` §1.1: Principle 7. §2: a note that an approach is a project document and adds no concept.
- `design/recipes.md` §5.1 and §5.3: how a recipe declares that it builds software, and its check. §5.7: `choose-approach`; the new versions of `fit-check` and `software-feature`.
- `design/adoption-and-framing.md` §11.6: the next `baton-frame` version: the approach's content as an input, the approach first, a software piece's reason, and the check on it.
- `design/director-interface.md` §13.3: offering the choice, and web access advice before it starts. §13.8: the comparison as a request.
- `design/layouts.md`: the recipe, its fixtures and where approach documents go.
- `design/testing.md` §17: the four fixtures and the live run.

### Manual edits

- `manual/user/start-with-a-goal.md`: choosing how before dividing the work, and how to skip it.
- `manual/user/answer-questions-and-decide.md`: reading a comparison, and trying one first.
- `manual/recipes/` and `manual/recipe-sources/`: a topic for `choose-approach` in each; `fit-check`, `baton-frame` and `software-feature` updated.
- `manual/admin/recipes-and-vendoring.md`, `manual/admin/web-access.md`, `manual/admin/director-commands.md`: the new recipe and what it needs.

### Decisions

- A new decision record, numbered when Design is approved: the owner's direction of 2026-12-27 (existing first; custom as a last resort or clearly superior; the owner chooses from alternatives with pros and cons) and the answers to the open questions.
- Unchanged: 0149 (one software recipe), 0155 (a program before an AI worker, *inside* a recipe), 0162 item 2 until the external-software change.

## Plan

*Draft; settled when Design is approved.* Needs slices 1 and 2 of `2026-12-informed-decisions`, which define how choices, pros and cons are carried and shown. Slices 1 and 2 here are what the owner needs before restarting the resale project.

### 1. Choosing an approach

- **Outcome:** an owner can start `choose-approach` with a goal, compare real options, choose or try one, and get an approach document.
- **Criteria:** 1 to 8, 16.
- **Effort:** L

### 2. Framing puts it first

- **Outcome:** a goal that existing software might meet is not divided into builds until the owner has chosen how to do it.
- **Criteria:** 9 to 13. Earlier `baton-frame` versions unchanged.
- **Effort:** M

### 3. Fit check and the software recipe

- **Outcome:** the same lean wherever software work can start.
- **Criteria:** 14, 15, 17.
- **Effort:** S

**User testing:** the owner restarts the resale project. He sees existing products beside custom software, with pros and cons, before any breakdown, and chooses.

## Log

None yet.
