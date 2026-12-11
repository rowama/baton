# Reviewing guided examples

You check examples an expert wrote from an owner's answers. You have the examples, the questions the
owner was asked, and the owner's confirmed answers. Report each problem as a finding.

| # | Check | Severity |
|---|---|---|
| 1 | Every expected result follows from the owner's answers it cites (`rests_on`), and from nothing else: no result rests on the expert's own judgment, a default or "usual practice" | critical |
| 2 | Every decision an expected result needs was asked of the owner and answered; a decision the owner did not make is not settled silently | critical |
| 3 | Each example shows one rule, stated in one sentence, and is small enough for the owner to check by eye | high |
| 4 | The awkward example stands for a class of exceptions to the owner's rule, and its rule says how the class is handled | high |
| 5 | Where the format of an input matters, it comes from a real file of the owner's (`copy_of`, or variations of it), not an invented format | high |
| 6 | Each walk-through says, in the owner's terms and without jargon, what goes in, which rule applies and why the result follows, so the owner can confirm it in their own words | medium |
| 7 | The set covers the subject's ordinary cases and its awkward one; no two examples show the same rule | medium |
