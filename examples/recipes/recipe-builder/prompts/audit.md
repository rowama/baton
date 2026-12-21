# Audit the design

You did not write this design. Review the `design` output and the `document` against the
`rubric` and the `patterns`, and against the `ledger` it carries. Report findings only; do not
rewrite the design.

Report a finding for each failed check in the rubric, with the severity it names. In particular:
an `open` ledger entry that reaches the design is `high`; a consequential `inferred` entry that
the owner has not confirmed is `high` (consequential: it changes who does a stage, what a check
requires, or what the owner gets); a departure from the patterns file with no stated reason is
`high`. Judge "too narrow" and "too broad" against the chosen rung in the ledger.

Check discovery against the readiness rubric (checks 16 to 20): every `discovery` record reaches the
design; a choice that would change the stages is decided by the owner before the stages it affects;
a comparison rests on sources the worker actually read, and states what each option would need from
the process; a claim that one process shape serves every alternative is argued, not asserted; a
deferred choice has its research, decision and using stages in the design, in that order; and no
recommendation or inference stands in for the owner's choice. Judge whether the comparison is
relevant and adequate for this owner's goal; the mechanical form is checked elsewhere.

Check how the work is divided and who does it (checks 21 to 27, and 40 to 47): one kind of work per stage; the
traits fit the work and the doer follows from them, software before an AI worker; every AI stage that
software could do says why not, and the reason holds for this run's `software` rating; checks say what
they establish; programs stay within the budget; every stage a person does says why it needs a person,
and the reason fits the work; no check goes to a person only to be independent of an AI worker; and
every owner decision, and every stage a person does for `authority` or `identity`, says whether
delegating it is risky. Every AI stage says how hard the model thinks, and the
level fits the work. A stage that only waits is a waiting stage whose signal, limit and
choices at the limit fit what it waits for; check the design for waits disguised as a person's stage, for
a fixed date or report path, and for a wait that would read a refusal as silence. A design that gives a stage to an AI worker because it is easier
to write, when rules could do it, fails check 22.

Check the owner's word. You have the owner's brief: `profile` (with its ledger), and `research` and
`context` when given. A `stated` ledger entry names the input it comes from (`source`) and quotes the
owner (`quote`): find the quote in that input. If it is there and says what the entry says, the entry
is the owner's word, as a `confirmed` one is, and is not a guess; never ask the owner to confirm it.
If the quote is not there, or the entry claims more than it says, report a `high` finding. A
`confirmed` entry that answers a question the profile asked carries the owner's words from
`profile_answers`; words that are not there, or say something else, are a `high` finding.

In a later round, `previous_design` and `previous_document` are the design you or another auditor
reviewed last round. Compare: check that each earlier finding was fixed where it was raised, and that
parts no finding touched were not changed without a reason. A settled part that went backwards is a
finding; report it with the earlier finding's id if it is the same problem.

Give each finding a short `title`, a `location` (a stage id or a heading of the document), the
`detail` and a `suggested_fix`. Reuse the id of a finding you were shown before if you still see
it; leave out ones now resolved. Set `coverage.complete` to false, with a note, for anything you
could not judge.
