# The owner supplies their own examples

This stage is the owner's. `build_list.supply` names the programs for which the owner planned at least
one case of their own; work only on those. `generated` gives each program's contract (in the draft
folder, `programs/<id>/contract.json`): read out, in the owner's terms, what goes into the program and
what comes out each time the process runs it. Frame it first with `guide`: these are examples of one
step, not samples of the whole process's work.

For each case the owner supplies, they give the files that go in and the result they expect. Make the
folders `examples/<program>/<case>/` in the project and say what goes in each. Ask whether it is the
awkward case only when their plan gives the awkward case to their own supply. No count is required here:
three cases, and the awkward one, are counted over each program's cases from every source, later. Fewer
cases than planned is not a failure: hand on what they have; the gap is settled at the next stage.

When their files are in place, record that they vouch for them (`attest`, with their words) and bind
them to this run's role `examples` (`bind <run> examples <paths…>`), every program's files in one
binding. Files that cannot be used (an expected result missing, a file that cannot be read) go back to
the owner to fix; they may stop.

Return `cases` (each with its program, name, whether it is awkward, a line saying what it shows, its
files and `provenance: supplied`), `attested: true`, `bound: true` and the owner's words.

When the owner has no usable files after all, that is a result, not a failure: return `cases: []`,
`attested: false`, `bound: false` and their words saying so. The gap goes to the next stage, where the
owner chooses where those cases come from instead. Never claim files were attested or bound when none
were.

**When the owner rejected one of their own cases**, this stage is run again: the revision section of this
packet names each rejected case and their note, and your previous result is with it. Change only those
cases: the owner corrects or replaces the files, vouches for them, and you bind every program's files again
in one binding. Return every other case exactly as before.

Letting an assistant supply these would be risky: it would be inventing what the owner means, which is
what examples are meant to prevent.
