---
id: 2026-12-director-skill-breakout
title: "The Director's skill keeps what every session needs, and the rules for special cases move to topics that Baton names when they come up"
status: proposed
level: standard
decisions: ["0197", "0251", "0253"]
touches: [design/director-interface.md, design/roles-and-topology.md, design/layouts.md, design/testing.md]
manual: [admin/directors.md, admin/director-commands.md, reference/commands.md]
---

# The Director's skill keeps what every session needs, and the rules for special cases move to topics that Baton names when they come up

## Request

### Problem

`skills/baton-director/SKILL.md` is 62,134 bytes (`4897a26`), and a Director reads all of it in every session. More than half covers cases most sessions never meet. The owner's concern (2026-12-27) is that its size "caused attention context to overload".

That is a plausible risk, not a measured fault. In the session that raised it (run `r_20261227_1779`), three rules that were in the skill may have been missed: the owner's real words were not kept, his confusion was not recorded, and a question about Baton did not go to an expert. One session can't show why. Published tests on other tasks found that models follow a smaller share of instructions as the number grows ([IFScale](https://arxiv.org/abs/2507.11538)), and become less reliable as input grows ([Chroma](https://research.trychroma.com/context-rot)). Neither tested anything like a Director.

Rewording the skill tersely was considered and dropped (owner, 2026-12-27). It makes the text shorter but leaves as many rules to follow. Moving special cases out leaves fewer rules in front of the Director at any moment, with their wording unchanged.

### What moves

Sizes are from `4897a26`.

| Topic | From today's skill | Bytes | Comes up when |
|---|---|---|---|
| `helpers` | *This machine's workers* | 3,289 | `worker_setup.offer_setup`, `web_advice`, `trial`, `notices`, `programs_not_ready`, a `program` flag |
| `policy` | *Project policy* | 1,686 | `people`, `policy` in a result, `governs`; the owner asks to change a rule |
| `baton-problems` | *When Baton itself goes wrong* | 2,045 | `repeated_failure`; the Director suspects a fault in Baton |
| `check-verdicts` | *A check's verdict* | 1,821 | `checks`, `verdict_missing`, `verdict_failed`, `verdict_items` |
| `documents` | *Documents the work builds on* | 2,920 | `project_inputs`, `waiting_on_binding`, `upstream_changes`, `output_held`, `waiting_on_lease`, `handoff_missing` |
| `bodies-of-work` | *Bodies of work* | 2,246 | `workstreams`, `workstream.*` refusals; the owner names one |
| `file-sets` | *Sets of files kept together* | 3,095 | `bundles`, `bundle_*`, `grant`, `handover.*`, `recovery` |
| `new-versions` | *New versions of a process* | 2,316 | `obligations`, `record_format_older`, `*.bundle_moved`; before vendoring a new version |
| `quick-runs` | *Quick runs* | 1,601 | an `approach` rating of `quick` or above; the owner wants one document |
| `program-examples` | *Examples for a program the builder builds* | 5,715 | `software: engineered`, and the builder's steps it names |
| `builder-and-adoption` | *Each session* 4a and 5 | 2,529 | the owner names a process that ships with Baton, or wants an existing project brought in; `recipe_needed` |
| `waits` | *Per run* 5a and 5b | 1,168 | `waiting`, `waits_notice`, `wait_expired` |
| `wake-address` | *Work that outlives your turn*, the wake address | 1,045 | the harness can make its own wake address |
| `limits` | *Answering requests*: at a limit, a late problem, starting a review over | 2,384 | `iteration_limit`, `correction_limit`, `late_finding`; the owner wants a review to start over |
| `lists` | *Ideas and lists*: a body of work's list, moving items, edits and held items | 2,716 | `move_offer`, `list_update`, `raised`, `edited`, `held`, `old_notes`, open items before a job |
| **Total** | | **36,576** | |

About 25.6 KB stays. With an index of topics (an estimated 2.5 KB), a session starts at **about 28 KB, less than half of today**.

What stays: the hard rules, starting a session, running work, framing, capturing ideas, questions and requests, and how to talk to the owner.

### Acceptance criteria

1. **Rules move; they do not change.** Each topic's text is today's text. Edits are limited to what the move needs, such as a cross-reference. A test shows that every line of the old skill is in the core or in exactly one topic, or is listed as edited or dropped, with the reason.
2. **Baton names the topic.** `status`, `board`, `doctor`, `detect`, `start`, `vendor`, `dispatch`, `wait`, `interaction` and refusals carry `guidance: [<topic>, …]` when their content calls for one. The mapping from fields, request kinds and error codes to topics is one table in code. The Director doesn't have to notice.
3. **The index covers the rest.** Some cases start with something the owner says, which no result can flag. The core lists every topic on one line: its name, and when to load it.
4. **One call, everywhere.** `guidance <topic>` (CLI, and MCP `guidance`) returns the text. It works with MCP alone and needs nothing from the harness.
5. **Load before acting.** The core's rule: when a result names a topic not loaded in this session, or not loaded since the conversation was compacted, load it before acting on that result or speaking to the owner about it.
6. **Protective rules don't depend on loading.** A *never* or *ask first* that guards against something hard to undo, or done without the owner's say, stays in the core as one line, even when its details move. Examples are vendoring a program, binding, attesting, handing over, revoking and waiving.
7. **A missed load is visible.** The run's record shows which topics were named and which were loaded. `doctor` reports a topic that was named and acted on without being loaded.
8. **Coverage is tested.** Every field, request kind and error code a topic explains maps to that topic, or appears in its index line. Adding one to a topic without mapping it fails the test.
9. **The core has a limit:** 30 KB, held by a test.
10. **Existing projects** get the new skill through `upgrade`, as today.
11. **No worse in use.** The live conversation review runs the old and new skills on the same cases with a strong Director and a modest one, including at least four cases that need a topic. The new skill ships if the Director loads the right topic every time and breaks no more rules than before.

### Out of scope

- Rewording for length.
- `baton-worker`'s skill (3.6 KB), the recipes' prompts and `communication.md`.
- Changing any rule. One that looks wrong is reported to the owner.

### Open questions

Each has a suggested answer.

1. **Order.** *Suggested:* after `2026-12-informed-decisions`. That change edits only parts that stay in the core, so the two don't collide, and the resale restart doesn't wait for this one.
2. **Where topics live.** *Suggested:* shipped with the runtime and returned by the call, as `backlog talk` returns its guide (Decision [0253](../decisions/0253-idea-elicitation-details.md), item 1). No copy goes stale in a project. *Alternative:* files beside `SKILL.md`. Some harnesses would load them, and others never would.
3. **Name the topic, or send its text.** *Suggested:* name it. Sending the text with each result would repeat it many times in a session.
4. **The second copy in the design.** §13.3 holds the whole skill again, and a test keeps the two identical. *Suggested:* the design keeps the structure and the reasons, and links to the files.
5. **Tests that quote the skill.** Many tests look for exact phrases in `SKILL.md`. *Suggested:* since the wording doesn't change, they read the core and topics together, and each also checks that the phrase is where it belongs.

## Design

*To be written once the open questions are answered.* Expected edits:

### Doc edits

- `design/director-interface.md` §13.1: `guidance` on results, and the call. §13.3: the structure, the size limit, and links in place of the copy. §13.4: what `doctor` reports.
- `design/roles-and-topology.md` §3: where the Director's guidance comes from.
- `design/layouts.md`: the topic files.
- `design/testing.md` §17: the coverage test and the old-against-new review.

### Manual edits

- `manual/admin/directors.md`: what a Director loads, and when.
- `manual/admin/director-commands.md`, `manual/reference/commands.md`: `guidance`.

### Decisions

- A new decision record, numbered when Design is approved: special cases are broken out, wording is kept, and the answers to the open questions.

## Plan

*Draft; settled when Design is approved.*

### 1. Topics and the call

- **Outcome:** a Director can load any topic, and results name the ones they call for. The skill is still whole, so nothing depends on it yet.
- **Criteria:** 2, 4, 7, 8.
- **Effort:** M

### 2. The breakout

- **Outcome:** a session starts with the core and the index.
- **Criteria:** 1, 3, 5, 6, 9, 10.
- **Effort:** M

### 3. Old against new

- **Outcome:** the live review shows that topics get loaded and rules are followed at least as well.
- **Criteria:** 11.
- **Effort:** S

## Log

None yet.
