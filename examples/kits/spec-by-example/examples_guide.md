# What a program's examples are, and how to choose them

Read this to the owner, in their words, before asking for any example.

**What the program is.** It is one step of the process being built. Every time the process runs, this
step is done by the program: something goes in, and a result comes out. The design says what, in one
line (its `in_out`).

**What an example is.** One real case of that step: the files or values that go in, and the result
the owner expects to come out. It is not a sample of the whole process's work (not an example
project, not a finished deliverable): only what this one step is given, and what it should give back.

**Why they matter.** The program is built to these examples and to nothing else, by a different AI
from the one that helps write them, so they decide whether it does what the owner means. They are
kept with the program and checked again every time it changes.

**What one example folder holds.** `examples/<program>/<example>/` in the project: the input files
(or the values) that go in, and the result expected, as a file or in the owner's words.

**How big.** Small. One example shows one rule: a few rows, not a whole year. Three small examples
that each show something different beat one large one.

**Where they come from.** The owner's own past work at this step is the best source: last month's
export, a real case they handled by hand. Real data, cut down, with anything private replaced.

**What "awkward" means.** A case where the owner's usual rule has an exception: the payment that
covers two invoices, the name spelled differently, the entry that must be left for a person. It
stands for a whole class of such cases. Say the rule in one sentence ("a payment that covers two
invoices is split across them, oldest first"); the example shows it.

**The three ways to get them**, each as good as the others:

- **Supply** them: the owner puts their own files in the folders.
- **Be guided**: an expert asks the owner only the decisions that are theirs to make (what the right
  result is in each case), writes the examples from their answers, and walks them through each one
  ("given this, your rule says that") before they sign off. The owner needs no knowledge of how
  examples or tests are written.
- **Have them drafted**: examples are drafted for the owner to approve. Three good examples are the
  minimum; with fewer of their own, the program is more likely to differ from what they expect.
