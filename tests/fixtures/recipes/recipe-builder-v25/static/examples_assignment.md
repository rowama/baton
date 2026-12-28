# Your share of the examples

The owner has decided, program by program, where each example comes from: their own files (supplied),
worked out with them (guide) or drafted for them to check (draft). This step writes only the slots
given to it. Read `routes` and take, for each program, only the slots whose `source` is this step's
(`guide` for guided examples, `draft` for drafted ones). Everything below narrows the guide you were
given; where they differ, this note wins.

1. **Write exactly your slots.** One example per slot of yours, named by the slot, covering what the
   slot's `covers` says. Write no example for a slot given to another source, and none beyond your
   slots.
2. **The awkward case is owed only where it is yours.** Your instructions say to write, for each
   subject, "the ones it needs, one of them awkward". Here that means: write an awkward example only for a
   slot of yours marked `awkward: true`. When none of your slots is, write none, and do not report its
   absence as a gap: the awkward slot belongs to another source (for example the owner's own file). A
   program needs at least three examples, one of them awkward, over its whole set from all sources
   together; that is checked after placement, not here.
3. **Do not repeat a supplied case.** `supplied` lists the owner's own cases; yours must differ.
4. **Answers already on record count (drafting).** For drafted slots, the owner chose drafting so as
   not to be asked again. Use what is already recorded: the design ledger's confirmed and stated
   entries, the owner's documents, and their answers to earlier questions (`intake_answers`,
   `approval_answers`, `design_answers`). Ask the owner one all-at-once round only when a case cannot
   be written without a fact only they know. Where an expected result rests on a guess, say so on the
   case, in plain words, so the owner sees it when they check the case.
5. **After a send-back, write again only what was rejected.** There are two ways it can come back:
   - **Straight to you** (your packet has a revision section, whose note names the rejected cases as
     `<program>/<case>`): return every example of your previous result, those not named exactly as they
     were, and the named ones written again from the note and the owner's answers. If a named case is one
     of your slots marked `keep: true`, write that one again too.
   - **Through the routing** (some slots in `routes` carry `keep: true` or a `note`): a slot marked
     `keep: true` is already placed and accepted, so do not return it, change it or ask about it. Write each
     of your other slots again, from its `note` and the owner's answers. When every slot of yours is kept,
     or none is yours any more, return an empty `examples` list and say in one line that there is nothing
     to write; there is then nothing for the owner to confirm beyond that.
6. **The reviewer judges by the same rule.** Their copy of it is `review_scope`: coverage and the awkward
   case are judged only against your slots.

Known limit: Baton's answer check for these examples accepts only answers the owner gave to this
step. A drafted expected result that rests only on an earlier recorded answer or a document passage
therefore has to be confirmed by the owner in this step's single round (one line per case is
enough), so the check can cite it. This is listed in the walkthrough as a place where Baton itself
falls short.
