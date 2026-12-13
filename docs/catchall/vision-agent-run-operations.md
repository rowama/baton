# Vision: agent-run operations under human oversight

> **Vision only.** This note is not a change, a decision or a requirement. It records a direction the owner has named so that today's work does not close it off. Nothing here is authorized to build. Baseline: the repository at `39f8b22` (2026-12-11). Where it names a mechanism, it says whether that mechanism is **current** (built or accepted), **proposed** (a change doc not yet approved) or **future** (this vision).

## The vision

A business owner, or a head of department, runs a swarm of AI agents that carry out the routine but important processes of the business. The human sets direction and oversees; the agents act. A recipe that has matured through many runs with a person at its gates can be **promoted** to run under an agent with very little oversight, the way a seasoned professional works on their own and reports up through briefings. Reporting itself may be done by other agents (a clerical assistant that writes the executive briefing), so a recipe never has to concern itself with it.

## How it maps onto Baton

The governing idea: **the human stays the owner; agents act under authority the owner grants.** Agent-run operation grows out of the AI delegate, not out of redefining the owner.

| Part of the vision | Baton mechanism | State |
|---|---|---|
| The human is sovereign and accountable | Owner (§2); Decision [0161](../decisions/0161-ai-delegates.md), item 1 | current |
| An agent acts for the human | The AI delegate: a distinct agent, never the Director, every act recorded as its own (0161, items 4 and 5) | accepted; built by [2026-11-ai-delegates](../changes/2026-11-ai-delegates.md) (proposed) |
| Authority the human grants | Project policy, changed only by the owner's recorded decision and pinned per run (Decision [0143](../decisions/0143-project-policy.md)); standing waivers live there (0161, item 3) | current; standing waivers proposed |
| An agent can be asked anything a person can | Interaction requests: everything Baton asks is renderer-neutral data with one answer path (Decision [0169](../decisions/0169-interaction-requests.md)) | current |
| Evidence that a recipe has matured | Process stats (cost, owner burden, accepted first time), model assessment, the self-improvement digest | current |
| Who did what | The event log's actor on every decision; a delegate's acts are `delegate:<name>`, never `human` | current; delegate actor proposed |
| Executive briefings | A reading of event logs and stats by a client or a run: "everything else is bookkeeping over the event log" (Principle 3) | future |
| A swarm or department manager | A client over many projects, like the UI: it changes state only through the core and adds no runtime concept (Decision [0121](../decisions/0121-optional-ui-is-a-client.md)) | future |

## Promotion

A recipe heavy with human gates becomes eligible for agent operation through a **promotion decision**: a rigorous review, then the owner's authorization to hand over all, or named, gates that were the owner's. Shape it so that:

1. **Promotion is the owner's decision, recorded in project policy,** backed by evidence from the recipe's runs (process stats, the track record, the digest). The review itself could be a run of a review recipe, as the project review is (Decision [0152](../decisions/0152-project-review-details.md)).
2. **Handing a gate to the delegate is preferred to removing it.** A promoted gate is still judged, by the owner's agent, and recorded as its act. Removing judgment entirely (waiving the gate) is a further, separate choice.
3. **Promotion is per gate and pinned to the recipe's version.** A new recipe version is not promoted until reviewed again. (0161's standing waivers are per recipe today; per gate and per version is a refinement for the delegate change.)
4. **Promotion can be withdrawn,** by the owner at any time, and later perhaps on evidence (a run of failures returns the gates to the owner).
5. **Some acts stay the human's whatever is promoted:** naming the delegate and what it handles, granting waivers, changing policy (2026-11-ai-delegates, open question 2). These are how the human keeps oversight.

## Guardrails for today's work

Four questions for every proposal and recipe review:

1. **Does it add an owner act outside the structured request-and-answer path?** Every owner act should be reachable by any client, an agent included, and not only through the Director's conversation.
2. **Does it assume a human is in the conversation,** rather than only that the owner holds the authority? Conversation features (layered questions, confirm-back) are right for the human layer; they must not be the only way to act.
3. **Does it record who acted?**
4. **Could a policy setting, rather than a recipe edit, later relax its oversight?**

And these specifics:

- **Say why a person is needed.** "A person" covers physical work, operating equipment, the owner's authority or judgment, and acts that must legally be a particular person. Only some of these can ever pass to an agent or a machine; recipes should record which.
- **Require a person for independence only when the reason needs a person.** A delegate never counts as a person for independence (0161, item 5); a recipe that makes "a person reviews" its default cannot be run by an agent-run department.
- **Keep the delegate change's first-version limits as scope, not principle:** one delegate, run-level acts only, a deadline that returns requests to the owner. A department will want a delegate per workstream or recipe and escalation to a supervising agent before the human.
- **Keep recipes free of reporting.** Briefings read the records; recipes produce structured results and leave reporting to readers.

## Open questions for later

- **Run volume and git.** Routine operations may mean many small runs, each with checkpoint commits and event logs in the repository. The limit will be found by gathering real use. Directions to weigh then: keeping run records on their own ref or outside the project's main history, and archiving completed runs as a summary plus a hash anchor. Deleting records from the tree does not shrink git's history, and an agent-run business needs its audit trail more, not less, so archive rather than drop. Runs as unpushed branches conflict with resuming on any machine (§1.2) and with deliverables published to the project's branch.
- **Machine work.** Steps that drive equipment (a 3D printer, IoT devices) need the deferred external-software binding change and recipe-builder designing waiting stages (2026-11-waiting-steps, "later").
- **More than one delegate,** delegates for people other than the run's owner, and project-level acts by a delegate (all out of scope of 2026-11-ai-delegates).
- **Identity and authorization in an organization.** Baton proves nothing about who decided and models no roles (0161, item 7); the platform does. A business deployment will lean on that boundary.
- **Escalation upward:** where a delegate sends what it cannot or should not decide, before the human.

## Not now

None of the above is to be designed or built until the owner says so. This note is read when reviewing proposals and recipes, as the guardrails above say.
