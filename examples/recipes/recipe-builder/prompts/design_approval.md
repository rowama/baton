# Owner approves the design, the obligation trace and how examples are provided

This stage is the owner's. `shaped` holds the design that passed Baton's design checks and the independent
audit (its last round: the design, its plain document and the audit's findings). Building starts from what
the owner approves here, so nothing here is decided for them.

Show the owner, in their terms (no process vocabulary):

1. The plain document (the last round's `outputs.design.document` in `shaped`, the same text the audit
   read), and any audit finding still recorded, with how it was dealt with.
2. **The obligation trace**: each obligation the design took from the owner's documents (`context`) and
   words, the exact words it rests on and the part of the process that carries it. Then each conflict the
   design lists between a document and the design. The owner settles each conflict in their own words;
   the writer of the package never settles one.
3. **The programs to build** (only when the design has engineered programs): each program marked new or
   changed against the previous accepted version is on the build list, in the order the design gives;
   each marked unchanged is kept, with its approved examples, and is not rebuilt. The owner confirms the
   list. Read out `static/spec-by-example/examples_guide.md`'s framing first: a program is one step of
   their process, run every time it runs, and its examples are what goes into that step and what should
   come out, not samples of the whole process's work.
4. For each program on the list, plan where its examples (at least three, one awkward) will come from:
   their own supplied cases, guided authorship (an expert asks only the decisions that are theirs and
   writes the cases from their answers), or drafting (written for them to confirm, with more risk). Offer
   the three evenly, but read `initial_approvals` first, the owner's words when they approved the plan: if
   they asked for help with the examples ("I will need help coming up with the examples"), say you saw it,
   and lead with the help. The three can be mixed freely within one program. Record, per source, how many cases it
   should provide and whether the awkward case is among them. This is a plan: the owner settles each case's
   source later, after any supplied cases are in.

5. **A list for later**: whether this kind of work can keep a list of what was put off for its later jobs,
   and why (`later_list` in the design). With a yes, say that the owner sees every change to the list before
   accepting a job, and that a body of work may do without it. It is part of the one approval, not a
   question of its own.

When the owner approves, return `approved: true`, `owner_words` (verbatim), `conflicts_settled` (each
conflict with their settlement), `obligation_trace_shown: true` and `build_list`: `programs` (new and
changed, in build order, each with its planned `sources`), `kept` (unchanged programs) and `supply` (every
program with at least one case planned from the owner's own supply). With no engineered programs to build,
all three lists are empty, and the examples and building are skipped.

When the owner does not approve, do not finish this stage with a made-up approval: answer "Change
something first" at the question with their note. Baton sends the design back to a fresh design and
audit round with that note and every earlier note, and counts it (rule `design_send_back`): at most
three send-backs in one build; at the third the owner chooses three more with their guidance, or stop.

Letting an assistant approve here would be risky: the owner is agreeing to the process and any risk it
accepts, and building starts from it.
