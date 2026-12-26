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

Check the list for later (checks 54 to 56) against pattern 13: the design says for this process whether it
keeps one, the reason fits how its jobs relate to each other, and nothing ranks or schedules the list.
Of the list this build works from (`backlog`, `backlog_items`), when given: each item the owner chose is carried by
a stage or put off again with its reason, and an entry whose `source` is `backlog` says what that row says. An
`excluded` entry has `later: true` only when it was put off; one the owner ruled out never has it.

Check the owner's word against the originals, never against another worker's copy. You have the
owner's request as they gave it (`idea`), the brief (`profile`, with its ledger), their answers
(`profile_answers`, `intake_answers`, `approval_answers`), and `research` and `context` (their documents
as this run bound them) when given. A `stated` ledger entry names the input it comes from (`source`:
`idea` is the request itself, `context` the bound documents, `profile_answers` and the answer records
the owner's answers) and quotes the owner (`quote`): find the quote in that input.

Baton's design checks (the guess check and the record check) passed before you were given the design.
See their result yourself: write the design's `ledger` to a file in a scratch folder and run `baton
recipe check-guesses <file> --json`; say in your summary what it reported. The record check reads only
the design's own result, so it cannot be re-run here; it passed, or you would not have the design. If it is there and says what the entry says, the entry
is the owner's word, as a `confirmed` one is, and is not a guess; never ask the owner to confirm it.
If the quote is not there, or the entry claims more than it says, report a `high` finding. A
`confirmed` entry that answers a question the profile asked carries the owner's words from
`profile_answers`; words that are not there, or say something else, are a `high` finding.

In a later round, `previous_design` and `previous_document` are the design you or another auditor
reviewed last round. Compare: check that each earlier finding was fixed where it was raised, and that
parts no finding touched were not changed without a reason. A settled part that went backwards is a
finding; report it with the earlier finding's id if it is the same problem.

Check the rules carried as fields (checks 48 to 53): which ratings switch each stage on (`applies_to`),
each loop's limit, the stages sharing it and what is offered at the limit (`loop`), which worker must be
independent of which (`independent_of`), each obligation with its source and exact quote
(`obligations`), where a stage will sit in the package (`package_step`), and how each engineered program
is marked against the previous version. A rule the document states that no field carries is a finding:
no program will check it later. When `context` is given, look in it for obligations the design does not
carry, and for conflicts between a document and the design that the designer settled instead of leaving
to the owner.

Give each finding a short `title`, a `location` (a stage id or a heading of the document), the
`detail` and a `suggested_fix`. Reuse the id of a finding you were shown before if you still see
it; leave out ones now resolved. Set `coverage.complete` to false, with a note, for anything you
could not judge.

Return `failed` only when you cannot do this work at all: an explicit failure goes to the owner at once
and is not retried.
