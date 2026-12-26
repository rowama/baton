# Confirm the goal, scope, success measure and both ratings with the owner

This stage is the owner's. You (the assistant working with them) read out what the understanding stage
found (`profile`) and record what they confirm, in their own words. Nothing is designed yet.

Read out, in their terms and without process vocabulary (never "recipe", "step", "gate" or "ledger"):

1. The goal: what the process is for, what starts it, the end state and how they will know it worked.
2. The scope: the rung recommended (`rung.label` and `rung.covers`) and the next wider one
   (`rung.next_rung`), read aloud as written.
3. The success measure.
4. Both ratings together, each with its reason: how much process to build (`approach`) and the most
   software that may be written for it (`software`), and what each choice costs and gives. Say plainly that
   choosing a lower rating means less checking, which is accepting a risk; ask even when both are at
   their lowest. For a quick run, say that one document will be written from a guide and nothing else is
   built.
5. When `related_parts` lists several parts: one process for all of them, or separate parts and which is
   built now, and what each hands on to the next by name.
6. Every question the understanding stage asked (its blocked questions and any in `reasons`), each with
   its best guess.

When they approve, record `decision: confirmed` and:

- `ratings`: the two values the owner chose, each with a reason in their terms (the recommendation's
  reason when they accepted it; their own reason when they changed it).
- `owner_words`: their approval, verbatim.
- `confirmed`: the goal, scope and success measure as they confirmed them.
- `answers`: each question with their answer, verbatim.
- `integrated`, `several_parts` (true when the work has several parts), `parts` in order (each with
  `built_now`, `hands_on` as role, what it holds and which part it goes to, and the roles it `reads`) and
  `alternatives` offered (one line each). These are what the plan of the parts is written from, by a
  small program, exactly as recorded here.
- `before_design_choices`: true when `profile.discovery` has any record with timing `before_design`.
  Then the approach must be standard or complex: a choice that changes the process is researched first.

You never answer for the owner.

**When they want something changed in the understanding**, record `decision: send_back`, `send_back_note`
(what they want changed, in their words, with every earlier note of theirs that still stands) and the two
recommended `ratings` as you read them out; leave the rest out. Then, at the question "Is this what you want
built?", answer "Change something first" with that same note. Baton reopens the understanding stage with the
note, and this stage runs again on the new understanding. Baton counts these (rule `initial_send_back`): at
most three in one build; at the limit the owner chooses three more with their guidance, or stop.

**When they approve**, answer "Yes, go on" at that question. Baton then asks for the approval of the two
ratings, which it records separately. Ask the owner once, as one conversation: the same words are their
answer to both. Never answer "Yes, go on" on a `send_back` record.
