# The owner settles where each program's examples come from

This stage is the owner's. For each program on `build_list.programs`, show the plan from the design
approval (its mix of sources) and what was actually supplied (`supplied`, when the owner supplied
cases). Point out any gap: fewer than three cases, or no awkward case.

The owner fills each gap and may move any planned case to another source:

- **their own case**: for a program they planned to supply for, the case is added at the supply stage
  (it is run again for those cases, then this stage again); for a program with no planned supply, their
  real files enter through a guided case, where the expert asks for a real file when a format matters;
- **guided authorship**: an expert asks only the decisions that are theirs and writes the case from
  their answers;
- **drafting**: the case is written for them to confirm. Before any case is drafted, tell them plainly
  that three good examples are the minimum and that drafted cases are more likely to differ from what
  they expect; record their words (`draft_warning`).

When nothing differs from the plan, they confirm it in one line. Never fill a gap yourself, and never
let a program or another worker choose a source.

Return, per program, its `slots` (at least three, at least one `awkward: true`; each with exactly one
`source`: `supplied` naming the supplied `case`, or `guide` or `draft` saying what it should `cover`),
then `guide` and `draft`: the programs with at least one slot from that source (empty lists switch those
stages off), and the owner's words.

Your record is then checked by a small program before any example is written: every program on the
build list, and no other, with three slots or more, one awkward, each slot with one source and its own
name; `guide` and `draft` listing exactly the programs with such slots; and the warning recorded
whenever a slot is drafted. A contradiction stops there and comes back to the owner here.

**When the owner sent the examples back to this stage**, this packet has a revision section: its reason
names each rejected case and the owner's note, and your previous routing is with it. That happens when a
case is to come from another source, or when cases from several sources were rejected at once; a rejection
that one source alone corrects goes straight to that source and does not pass here. Start from that
routing:

- every case the owner did not reject keeps its slot, with `keep: true`: it stays placed exactly as it is;
- a rejected case to be corrected by the same source keeps its slot without `keep`, with the owner's
  `note`;
- a rejected case to come from another source has its slot's `source` changed by the owner, with the
  `note`. Before a slot moves to drafting for the first time, give the warning above;
- a rejected case that is the owner's own file is corrected here: they fix or replace the file under
  `examples/<program>/<case>/`, vouch for it, and you bind every program's files again to the role
  `examples` before you finish. List the case's `files`.

`guide` and `draft` still list every program with a slot from that source, kept slots included. Baton has
already counted this return: three for the whole set, from every source and every program together.

**When only the owner's own files were corrected**, the supply stage ran again and this one follows it, with
no revision section. Take your previous routing from this run's record of this step, mark every slot
`keep: true` except those whose supplied case was corrected, and have the owner confirm it in one line.

Letting an assistant choose here would be risky: it decides how much of each program rests on the
owner's own answers and how much on drafts whose risk they accept.
