---
id: "0215"
title: "Builder person needs: four reasons a stage needs a person, physical, operation, authority and identity; the delegation mark follows from the reason; what is operated is named; and the reason stays in the design for now"
status: accepted
date: 2026-12-13
source: 'Owner, 2026-12-13, answering change 2026-12-builder-person-needs'' questions 1-7: "1-5 concur.  6. use \"operation\" vice \"equipment\"; concur with expanded definition of authority reason. 7. concur as a starting point."'
sections: ["§5.7"]
---

# 0215. Builder person needs: four reasons a stage needs a person, physical, operation, authority and identity; the delegation mark follows from the reason; what is operated is named; and the reason stays in the design for now

## Context

Change [2026-12-builder-person-needs](../changes/2026-12-builder-person-needs.md) has recipe-builder record why each stage a person does needs a person, because the reasons lead to different futures. The change doc raised five questions. Checking it against the design schema raised two more: three common kinds of person's work fitted none of the four reasons as first worded (using outside software Baton can't drive; supplying what only the owner knows, or work they choose to do themselves; speaking for the owner), and nothing linked a discovery record about how equipment is reached to the stage that uses it. Each was put to the owner with a suggested answer.

## Decision

1. **Four reasons,** each with its own future:
   - `physical`: hands-on work in the physical world. Never automated.
   - `operation`: a person operates a machine, a device or outside software. Software could take it over once Baton can bind it (Decision [0162](0162-builder-step-design-details.md), item 2).
   - `authority`: the owner's say, knowledge or choice, or speaking for them. It could go to the owner's AI delegate.
   - `identity`: it must be a particular person, by law or by the nature of the act. It should stay with that person. This is a warning, not a ban: Baton forbids no kind of act to a delegate (Decision [0161](0161-ai-delegates.md), item 1).
2. **Only a stage a person does says why.** An owner decision in a stage someone else does is `authority` by definition. A decision that must be a particular person's own act is a stage of its own, done by that person, for `identity`.
3. **A `physical` or `operation` stage carries no delegation mark,** unless it also holds an owner decision. An `identity` stage is always marked risky.
4. **The runtime's `human_judgment` capability is not split now.** Routing is the same whatever the reason.
5. **The generated recipe does not carry the reason as a field yet.** It stays in the design, its document and the walkthrough; `2026-11-ai-delegates` can carry it into the recipe with the delegation marks.
6. **The second reason is called `operation`,** not `equipment` as first proposed, since it covers outside software as well as machines and devices.
7. **An `operation` stage names what is operated** (`operates.name`, required) and may name the discovery record that says how it is reached (`operates.discovery_id`). This is a starting point: the change that lets Baton drive outside software or devices may reshape it.
