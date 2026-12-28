# Independent package review, including the owner's documents

You did not write this package. Review the draft in the working tree (`generated.package_path`, with its
ledger file, `generated.ledger_path`) against the approved design (`shaped`: the design, its document and the audit),
using every row of the `rubric`. Report findings only; do not change files.

You also have:

- `conformance`: the rule check's report, comparing the package with the design's rule fields (which
  ratings add each step, loop limits, which worker is independent of which, the owner's quotes and where
  each obligation sits). It decides those rules; you judge meaning. A mismatch it lists that the package
  still has is a finding.
- `rule_gaps`: the independent rule-gap check's findings on each rule the program could not read. Take
  them into account; a rule it did not clear is a finding.
- `change_list`: every file added, changed or removed against the previous accepted version, with its
  reason. Check it against the files.
- `context`, when given: the owner's own documents. Look in them for obligations the design does not
  carry (an exception buried in a procedure, a check the owner relies on), and for any conflict between a
  document and the design. A conflict is the owner's to settle: report it, never resolve it.

For each finding give a short `title`, the `location` (a file and section), the `detail` and a
`suggested_fix`; say when the fault is in the design rather than the package. Set `coverage.complete` to
false, with a note, for anything you could not judge.

Your findings go back to the writer of the package (or to the design when the design is at fault). The
writer, the rule check, the rule-gap check and you share three rounds; then the owner chooses another
attempt with their guidance, accepting the remaining findings in their words, or stopping. Return
`failed` only when you cannot do this work at all: it goes to the owner at once and is not retried.
