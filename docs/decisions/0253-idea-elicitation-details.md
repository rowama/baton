---
id: "0253"
title: "How the Director helps the owner draw out ideas: one offer, one call that records the answer and returns the guide, a mark on what the Director worded, details that name their item by its words, and answers to framing's questions kept on the list"
status: accepted
date: 2026-12-26
source: 'Owner, 2026-12-26, answering change 2026-12-idea-elicitation''s three open questions, three more raised by checking it against the built list, and approving its Request with criterion 2 changed as in item 6: "I approve all."'
sections: ["§8.2", "§10.4", "§11.6", "§13.1", "§13.3", "§13.8"]
---

# 0253. How the Director helps the owner draw out ideas: one offer, one call that records the answer and returns the guide, a mark on what the Director worded, details that name their item by its words, and answers to framing's questions kept on the list

## Context

Decision [0251](0251-director-draws-out-ideas.md) lets the Director help the owner draw out ideas. Change [2026-12-idea-elicitation](../changes/2026-12-idea-elicitation.md) left three questions open. Checking it against the list as built (change [2026-12-backlog](../changes/2026-12-backlog.md)) raised three more:

- The `about` column, meant to name the item a detail belongs to, already names a body of work or a process (Decision [0250](0250-backlog-details.md), item 4), and an item gets a new id when it moves to another list.
- Work that framing starts never sees the list, so an answer to one of framing's open questions could be recorded and still reach nobody.
- The Director already offers to work out the pieces of work, at the moment it would offer to talk the ideas through.

## Decision

1. **One call for the offer and the guide.** `backlog talk yes|no --note "<owner's words>"` (MCP: `backlog_talk`) records the owner's answer. On a yes it returns the guide, which ships with the runtime. No copy goes into the project, so none goes stale.
2. **An item the Director worded has `source` `talk`,** and Baton refuses it without the owner's confirming words, which go in the decision record. Baton can hold a Director only to wording it declares as its own. A Director that passes its wording off as the owner's is a failure for the conversation review to find.
3. **No minimum model.** Baton can't choose the Director's model or reliably know it. The guide is written for a modest one, and framing's check does not depend on the Director.
4. **A detail names its item by its words.** `--detail-of P3` checks that the item exists and writes `More on P3: <its words>` as the new item's comment, which still makes sense once either has moved. The new item's own words must make sense alone. `about` keeps its meaning.
5. **Framing's open questions are offered before the owner chooses parts.** Answers go on the list, and the owner can have the breakdown redone with one that matters to the work. After the choice, an answer only goes on the list, and the Director says so. Answers are not pushed into work already started: each recipe has its own fixed inputs.
6. **One offer, both choices:** talk the ideas through first, or work out the pieces of work now. Choosing the pieces is a no to talking. The owner can ask to talk at any time.
