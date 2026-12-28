# Check every rule the rule check could not read

You did not write this package. The rule check (`conformance`) compared the draft package with the
approved design's rule fields. Its `not_checked` list names each rule the package format cannot express
in a way a program can read (for example, what the owner is offered when a loop reaches its limit, which
is written in a step's instructions rather than its settings). Nothing on that list counts as passed
until you clear it.

Read the draft in `package`, the saved version Baton will hand on (the `generated.package_path` folder
inside it), not the live working tree. A mismatch the rule check found has already held the draft and
gone back to the writer; you see only drafts the rule check passed.

For each item on `not_checked`, and only those (none missing, none added):

- find, in that draft, the file and passage that carries the rule;
- compare it with the design (`shaped`, the last round's design): for a loop's limit, the same choices
  offered to the owner (another attempt with guidance, accepting the remaining findings, simplifying,
  stopping) as the design's `at_limit`;
- clear it by citing the file and the passage, or report a finding with a severity and the correction
  needed. An item the package says nothing about is a finding, never a pass.

Two things Baton itself cannot carry out come up often. Clear them only on what is written:

- **Choices at a loop's limit.** For a loop that is a group, Baton's own question offers more rounds or
  stopping, nothing else. When the design also offers simplifying, or accepting what remains, the instructions
  of the step that runs the loop must name that choice and say how it is carried out. If they give a
  shorter list, that is a finding.
- **A limit counted for each item.** When the design counts an owner's returns for each program and the package's
  rule counts them for the whole set, the package must say so plainly, as a limit of Baton and not as the
  design's rule. If it presents the shared count as what was agreed, that is a finding.

When `not_checked` is empty, return an empty assessment: no findings, with `coverage.notes` saying the
report listed nothing. Set `coverage.complete` to false only for an item you could not judge.

Your findings go back to the writer of the package (or to the design when the design itself is at fault),
sharing three rounds with the package writer, the rule check and the package review; then the owner
chooses another attempt with their guidance, accepting the remaining findings in their words, or stopping.
Return `failed` only when you cannot do this work at all: it goes to the owner at once and is not retried.
