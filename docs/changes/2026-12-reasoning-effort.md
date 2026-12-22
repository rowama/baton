---
id: 2026-12-reasoning-effort
title: "A recipe step says how hard its worker should think, and Baton asks every kind of worker for it"
status: done
level: major
decisions: ["0009", "0085", "0090", "0110", "0178", "0227", "0239", "0240", "0242"]
touches: [principles.md, design/recipes.md, design/workers.md, design/runtime.md, design/director-interface.md, design/adoption-and-framing.md, design/layouts.md]
manual: [user/choose-models.md, admin/accounts-and-costs.md, admin/machine-settings.md, admin/director-commands.md, user/answer-questions-and-decide.md, reference/commands.md]
---

# A recipe step says how hard its worker should think, and Baton asks every kind of worker for it

## Request

### Problem

Most current models can think more or less before they answer. More thinking usually gives better results on hard work, takes longer, and uses more of a plan or budget. The owner expects a recipe step to choose the level (Decision [0240](../decisions/0240-model-reasoning-effort.md)). Today nothing in Baton chooses it:

1. **A step cannot ask for it.** A step's `effort` (S, M, L) sets only its time limit (§8.7; Decision [0009](../decisions/0009-effort-bands.md)). A step that designs an architecture and one that reformats a list get the same thinking from the same worker.
2. **It depends on the machine.** Each CLI uses its own default or the owner's personal settings. On the owner's machine `~/.codex/config.toml` sets `medium`, while most Codex models default to `low`. The same recipe therefore thinks harder on one machine than on another, and the run's record does not show it.
3. **Tiers assume more thinking than steps get.** A model's tier often rests on a published score measured at a named level (0178). Every Claude Code and Codex model tiered from such a score was scored at "Max": `gpt-6.1-terra` is `strong` on a score of 51 at Max, one point above the threshold. Baton then runs it at whatever the CLI defaults to.
4. **Antigravity forces a choice.** Its model names include a level (`gemini-4-hydrogen-low` to `-xhigh`). Change [2026-12-harness-landscape](2026-12-harness-landscape.md) uses `-high` until this change is built.

**What each kind of worker accepts** (checked 2026-12-20 on the owner's machine, from help text and local model lists; no model was called):

| Worker | How the level is passed | Levels |
|---|---|---|
| Claude Code 2.1.353 | `--effort <level>` | low, medium, high, xhigh, max |
| Codex 0.179.0 | `-c model_reasoning_effort=<level>`. Its help calls `-c` deprecated but shows no other flag on `exec` | low to max; some models add `ultra`, one adds `persistent` |
| Grok Build 1.0.116 | `--effort <level>` | per model: `grok-4.7` and `grok-4.6` offer xhigh, `grok-4.5` stops at high; all default to high |
| Antigravity 1.6.1 | the model name; there is also an `--effort` flag | low, medium, high, xhigh in the names |
| API models, LiteLLM 1.108.3 | `reasoning_effort` | per model; LiteLLM's model map says whether a model supports reasoning and some of its levels |

### Acceptance criteria

1. **A recipe can ask for a level.** `requires` takes an optional `reasoning: low | medium | high | max`. It works wherever `requires` does: steps, reviewers (`reviewer_requires`) and experts (`sme`). It names no vendor or model. The loader refuses any other value.
2. **Every adapter passes it on.** Claude Code, Codex, Grok Build, Antigravity and the API runner each turn the level into their own flag, setting or model name. The mapping, and the levels each model offers, are researched data in the known-workers file, like tool flags (0085, 0090), not adapter code.
3. **It never makes a worker ineligible.** A model without the level asked for gets its nearest lower one, or its lowest if there is none. A model with no such control runs as it does today. Routing order is unchanged.
4. **A step that names no level gets `medium`** (0242), on every kind of worker, whatever the CLI's own default or settings.
5. **The record shows it.** `dispatched` records the level asked for (or `default`), the level passed, and why they differ. `eligible` shows the level each worker would get. The track record's outcomes carry the level passed.
6. **The owner's own setting wins.** A level set in an owner-written worker profile overrides the recipe's, and the record says so.
7. **Shipped recipes declare it.** Every AI step of the shipped recipes has a level, chosen for that step's work, with new recipe versions. Recipe builder chooses one for each AI step it designs and says why in the design the owner reviews.
8. **The owner can ask for more thinking.** When a decision to try again reaches the owner (an escalated step, a group at its round limit, work at a correction limit), the choices include trying again and thinking harder. It says that this takes longer and uses more of the plan or budget. Only the owner's recorded decision raises a level: neither the Director nor an automatic retry can.
9. **It works for real.** On the owner's machine, one small step at `low` and at `high` on each logged-in CLI passes, and the record shows the level each was given.

### Owner's answers

The owner settled the seven open questions on 2026-12-20: Decision [0242](../decisions/0242-reasoning-level-choices.md).

## Design

*Request and Design approved by the owner, 2026-12-20.*

### What `medium` by default changes

No existing recipe names a level, so every AI step moves to `medium` when this change is installed, including the next step of a run already under way:

- Most Codex models think more than their own default (`low`). The owner's Codex setting is already `medium`.
- Grok Build and Antigravity steps think less than before (both `high`).
- The shipped recipes name their levels in this same change, so they do not rest on the default. Recipes the owner built do, until they are revised.

Shadow attempts and trials use the step's level. Capability checks use `medium`. Login checks and no-op checks pass no level.

### Trying harder

- **What rises.** The level goes up one step from the one last used (`medium` to `high`). For an escalated step, that step. For a group or a correction limit, the steps that redo the work, not the checks that judge it. *Rationale:* a stricter judge finds more to object to, which makes the work less likely to settle.
- **How long.** For the tries this decision allows. After that the step's own level returns.
- **When it is offered.** Only when an eligible worker can go higher, and only when more thinking could help: not when the step stopped for lack of a worker, a platform or setup problem, or running out of time.
- **Against a profile's setting.** The owner's choice here wins over a level in their profile, for these tries, because it is the more recent and specific instruction.
- **How it is recorded.** `human_decision` gains `reasoning: harder`, and the attempts it covers name that decision. It is given as `--harder` with `decide` or `answer` (`retry` and `extend`), and as an option of the interaction request, so the setup page and the Director offer it alike.
- **Rejecting work at an approval is not included.** There the owner says what to change; nothing has failed.

### Doc edits

- `principles.md` §2: a sentence saying the level adds no concept; it is one more thing a step may require.
- `design/recipes.md` §5.2 and §5.6: `requires.reasoning`, its levels and default, how it differs from `effort` and from tier, and the validation warning.
- `design/workers.md` §6.3: how each adapter passes the level; the API runner's `reasoning_effort`, sent only to a model that supports it.
- `design/workers.md` §6.4: the known-workers data gains each provider's way of passing a level and each route's levels; the validator and the researcher's prompt cover both. The track record's outcomes carry the level.
- `design/runtime.md` §8.2 and §8.4: `dispatched`, `eligible` and `human_decision`; the level never affects eligibility or order.
- `design/runtime.md` §8.5: trying harder at a limit.
- `design/director-interface.md` §13.1 and §13.8: `--harder`, when the choice is offered, and how the Director words it.

### Manual edits

- `manual/user/choose-models.md`: what the level is, that the process chooses it, and what it means for speed and cost.
- `manual/user/answer-questions-and-decide.md`: the choice to try again and think harder.
- `manual/admin/accounts-and-costs.md`: higher levels use a plan or budget faster.
- `manual/admin/machine-settings.md`: setting a level in a worker profile.
- `manual/admin/director-commands.md`, `manual/reference/commands.md`: `--harder`.
- `manual/recipes/`: regenerated for the new recipe versions, if their pages change.

### Decisions

- [0240](../decisions/0240-model-reasoning-effort.md): the recipe step chooses the level, in this change.
- [0242](../decisions/0242-reasoning-level-choices.md): the name, the levels, the default, and trying harder.
- Relies on: 0009 (effort bands stay time limits), 0085 and 0090 (CLI flags are researched data), 0110 and 0178 (what tiers rest on), 0227 (correction limits), 0239 (the Grok Build and Antigravity presets).

## Plan

Starts after 2026-12-harness-landscape, which adds two of the four CLI adapters.

### A step can ask, and the record shows it

- **Outcome:** `requires.reasoning` loads, validates, and is recorded; Claude Code and Codex receive it.
- **Criteria:**
  - The key works on steps, reviewers and experts, and bad values are refused (criterion 1).
  - The data holds each route's levels, and nearest-level mapping is tested (criteria 2, 3).
  - A step without the key is passed `medium`, even when the CLI's own settings say otherwise (criterion 4).
  - `dispatched` and `eligible` show it; an owner's profile setting wins (criteria 5, 6).
- **Effort:** L

### Every other worker receives it

- **Outcome:** Grok Build, Antigravity and API models receive the level.
- **Criteria:**
  - Antigravity's level chooses the model name, and its model keeps one profile and one identity.
  - An API model that LiteLLM does not mark as supporting reasoning is sent nothing (criteria 2, 3).
  - The track record's outcomes carry the level (criterion 5).
- **Effort:** M

### The owner can ask for more thinking

- **Outcome:** An owner's decision to try again offers trying harder, and the next tries run one level higher.
- **Criteria:**
  - Tested for an escalated step, a round limit and a correction limit: the work's level rises, the judges' does not, and it returns afterwards (criterion 8).
  - Not offered at the top level, or when the cause is a missing worker, a platform or setup problem, or a timeout.
  - An automatic retry and a Director's `retry` never raise the level.
- **Effort:** M

### Recipes use it

- **Outcome:** Shipped recipes declare a level per AI step, and recipe builder chooses one.
- **Criteria:**
  - New recipe versions, with the reason for each level in the Log (criterion 7).
  - The validation warning for tier `strong` with reasoning `low` (0242).
  - The manual edits land.
  - The owner check passes (criterion 9). It makes a few small model calls on each logged-in plan.
- **Effort:** M

## Log

### A step can ask, and the record shows it

- **Commit:** 2026-12-reasoning-effort: Slice 1, a step asks for a reasoning level
- **Summary:** `requires.reasoning` loads on steps, reviewers and experts. `reasoning.py` picks the level (the owner's profile, else the step, else `medium`; the nearest lower one a model offers) and `known-workers.yaml` says how Claude Code and Codex are told (`reasoning` blocks) and which levels a route has. Steps, reviews, expert turns, trial and shadow attempts and capability checks pass it; login checks, no-op checks and the gate preflight do not. `dispatched`, `sme_requested`, `shadow_dispatched`, `eligible`, `sme-eligible` and the attempt's record show it.
- **Differences from the plan:**
  - A profile whose own `args.<mode>` already set the level is passed nothing more, and the record says so.
  - A CLI that refuses the level's flag no longer costs the attempt's tools their capability state: the refusal says nothing about them.
  - The research prompt covers the new data here, with the format, not in a later slice.
- **Tests:** the key and its bad values; nearest level; the owner's profile and args; the data validator; both CLIs' real arguments; a dispatch, an expert turn, `eligible` and a refused flag through the fake CLIs.
- **Review:** self-review, clean.

### Every other worker receives it

- **Commit:** 2026-12-reasoning-effort: Slice 2, every kind of worker receives the level
- **Summary:** Grok Build takes `--effort`, with `xhigh` as `max` on `grok-4.7`. Antigravity's level picks the model name (`by: model`), and its profile and identity stay one. API models get LiteLLM's `reasoning_effort` for the levels its shipped model map marks. The track record's outcomes carry the level passed.
- **Differences from the plan:**
  - The levels are known only for the Antigravity models the owner's account lists (Hydrogen and Helium). The other four run under their `-high` name, and the record says no level was passed.
  - Grok's default-model profile stops at `high`: which model it runs is Grok's choice, and `grok-4.5` has no `xhigh`.
  - Many OpenRouter names are missing from LiteLLM's map, so a model is also looked up by its identity and without the intermediary's prefix. One still not found is sent nothing.
  - A profile with a `base_url` of its own is sent nothing, because the map describes another service.
  - In a tool loop, Anthropic's thinking blocks and DeepSeek's reasoning text now go back with the next call; the runner used to drop them.
- **Tests:** each CLI's arguments; Antigravity's four names; the levels read from the map; what an unmarked model is sent; LiteLLM accepting every level Baton would send to every shipped API route; a dispatch through the real runner, with its track record.
- **Review:** self-review, clean. No API model was called.

### The owner can ask for more thinking

- **Commit:** 2026-12-reasoning-effort: Slice 3, the owner can ask for more thinking
- **Summary:** A choice to try again (`retry`, `extend`) carries `harder` where it could help and an eligible worker can go higher. `--harder` records it with `decide` or `answer`, and the setup page shows it as a box to tick. The tries that decision allows run one level above the last one used, then the step's own level returns. `harder.py` works the level out from the run's events.
- **Differences from the plan:**
  - It is an extra on the existing choices, not a separate choice, so the owner can combine it with a number of rounds and with answers. It is not part of the request's id: a worker coming or going doesn't make an open question stale.
  - At a correction limit, only the step or group the work goes back to rises. Steps between it and the check keep their level.
  - A step that stopped because its check found the work wrong doesn't offer it: that step is the check.
  - "One level above the last one used" is never below the step's own level, for the case where the last worker offered less.
- **Tests:** an escalated step, a round limit and a correction limit, each rising and returning; the judge unchanged; the top level and the causes where it is not offered; an owner's profile; automatic and Director retries; the request and its answer.
- **Review:** self-review, clean.

### Recipes use it

- **Commit:** 2026-12-reasoning-effort: Slice 4, the shipped recipes name their levels
- **Summary:** Every AI step of the shipped recipes names a level, in new versions. Recipe builder chooses one for each AI stage it designs, says why in the design the owner reviews, and copies it into the recipe. `recipe check` warns about tier `strong` with reasoning `low`.
- **Levels, and why:**

  | Recipe | `low` | `medium` | `high` |
  |---|---|---|---|
  | `software-feature@3` | triage: a rating by written criteria | plan and its review: they cut up an approved design. implement: tests and a review follow it, up to the round limit | requirements, design and its review, code review, the project expert: later work rests on them, or they must catch what others missed |
  | `recipe-builder@23` | examples: places files the owner approved | guide, research, generate, implement: they follow an approved design or gather sources, and a review follows | profile, design, audit, guided examples, and every review: the whole process rests on them |
  | `fit-check@7` | | describe, assess: a quick look against a fixed rubric | |
  | `quick-run@3` | | produce: one document from a guide | |
  | `backyard-project@2` | triage | materials: a list worked out from the design | design |
  | `project-review@2` | | | recommend: weighs the whole project |
  | `spreadsheet-reconcile@2` | explain: puts a computed result into words | | |
  | `baton-frame@4` | | | frame: every piece of work follows from it |
  | `baton-adopt@2` | | research: matches files to a list | |

- **Differences from the plan:** The two recipes under `tools/worker-research/`, which Baton's maintainers and `workers assess` run, keep the default (`medium`). They are not among the recipes offered to an owner.
- **Tests:** every AI step of every shipped recipe names a level; the design schema wants one for each AI stage and refuses it on others; the prompts and rubrics carry it; the warning; earlier versions still load. The owner check is `tests/test_live_reasoning.py` (`BATON_LIVE=1`).
- **Owner check (criterion 9), 2026-12-21:** on the owner's machine and logins, one small step at `low` and one at `high` passed on Claude Code 2.1.353, Codex 0.179.0, Grok Build 1.0.116 and Antigravity 1.6.1, and each record shows the level given. Codex's first tries failed before any model call, because the test's profile did not look for `node` where nvm keeps it; the test now finds each CLI as setup does.
- **Review:** self-review, clean.
- **Repair:** the full run on slice 4's commit (`dc6734e4d4dd`) failed two slow tests that still expected `fit-check@6`'s text (`test_check.py`, and the golden output of `explain`). Only the tests changed.

### Owner acceptance

- **Accepted:** yes, 2026-12-22, all slices, the owner: "I have seen these in action and find them acceptable at this point". Status `done`.
