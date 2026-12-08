# Choose how each program's examples will come

This part is the owner's. The approved design (`shaped`) lists, for each program to be built properly
(`program.kind: engineered`), the examples it should be built to (`examples_needed`): what goes in,
what should come out, and which one is the awkward case. The programs are built to these examples and
to nothing else, so they decide whether the programs do what the owner means.

Before asking for anything, frame it. The owner may read "examples" as samples of the whole
process's work; they are not. Read out `guide` in their words, and for each program say what it does
during a run of the process (its `in_out` and `does`): one step, run every time the process runs.

Read `profile_approvals` and `design_approvals`: the owner's words when they approved earlier. If any
asks for help with the examples ("I will need help coming up with the examples"), say you saw it, and
lead with the help this step can give before asking for their files.

For each such program, with the owner:

1. Read out what it needs, in their terms, from `examples_needed`: what goes in, what should come
   out, and which one is the awkward case, with the rule it shows in one sentence.
2. Ask them to supply at least three good examples of their own, one of them a case they find
   awkward: real files that go in, and the result they expect. Make the folders
   `examples/<program>/<example>/` in the project and say what goes in each.
3. If they would rather supply fewer, or none, tell them plainly: three good examples are the
   minimum, and with fewer the program is more likely to differ from what they expect. They may still
   go ahead; the builder then drafts the missing ones, and they approve each drafted example before
   anything is built. Record their words.
4. When they have put their files in place, record that they vouch for them (`attest`, with their
   words) and bind them to this run's role `examples` (`bind <run> examples <paths…>`). Bind every
   program's files in one binding.

Return `programs`: for each program, how many examples the owner `supplied` and how many are to be
`drafted`; when any are drafted, `warned: true` and the owner's words (`owner_words`). Hand this in
only once the owner's files are bound.
