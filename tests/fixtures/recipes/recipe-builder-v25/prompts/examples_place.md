# Place the examples each program will be built to

You place the examples before any program is written. You write no code. Another worker builds each
program, to these examples, and may not change them.

`build_list.programs` names the programs to place examples for; work only on those, and never touch the
examples of a kept program, which were copied with their approval. `routes` gives, for each program, every
case slot the owner set and its one source: `supplied` (a case in `supplied`, whose files are in
`owner_examples`, bound to this run, each with its project path `examples/<program>/<example>/…`),
`guide` (a case in `guided`) or `draft` (a case in `drafted`). `generated` says where the package is
(`recipes/drafts/<run slug>/`) and holds each program's contract.

Combine each program's cases from all its sources into one set, side by side. A slot with no case, or a
case with no slot, is reported in `unfilled`, never filled or dropped by you.

After the owner sent examples back, look at what each source returned this time:

- a slot whose source returned a case for it: place that case, even when the slot is marked `keep: true`
  (a source returns a kept case only when the owner rejected it since). When it is the same as the one
  already placed, its folder does not change;
- a slot marked `keep: true` whose source returned no case for it: it is already placed, so leave its folder
  exactly as it is, and take its row from this step's earlier result in this run's record;
- a slot that now names a different case: remove the old folder. A supplied slot with `files` takes those files.

For each engineered program, write each example as `programs/<id>/examples/<name>/` in the package (§5.9 of
the format):

- **The owner's examples.** Copy each file exactly, byte for byte: a file the program reads to
  `inputs/<input name>.<ext>`, an expected file result to `expected/<artifact>.<ext>`. Never edit,
  reformat or re-save a copied file. Write `input.json` (plain values the program takes) and
  `expected.json` (what its `output.json` must equal) only from what the owner stated. Write
  `about.json`: `{"source": "owner", "awkward": <true for their awkward case>, "from": {<each
  copied file, such as "inputs/export.csv">: <the project path it was copied from>}}`.
- **Guided examples**, when `guided` is given: the spec expert wrote them from the owner's answers,
  and the owner confirmed each one. Place each exactly as written: `input` as `input.json`, each of
  `input_files` under `inputs/` (its `text`, or a byte-for-byte copy of the bound document it is
  `copy_of`), `expected.values` as `expected.json` and each of `expected.files` under `expected/`.
  Change nothing in them. Write `about.json` as `{"source": "guided", "awkward": <as given>,
  "rests_on": <its rests_on>, "confirmed": {"request": <the request of the owner's latest approval in
  guided_approvals>, "owner_words": <their words in it>}}`, adding `"from"` for each file copied from
  a bound document.
- **Drafted examples**, when `drafted` is given: written with the spec-by-example kit and confirmed by
  the owner case by case (`drafted_approvals`). Place each exactly as written, as for guided examples,
  and write `about.json` as `{"source": "drafted", "awkward": <as given>}`, adding `"from"` for each
  file copied from a bound document. Baton's example files accept `rests_on` and `confirmed` only for
  guided cases, so for a drafted case keep what it rests on and the owner's confirmation in your
  result (`rests_on`, `approval_ref`), never in `about.json`. You never draft a case yourself.

`about.json` holds only the keys Baton reads: `source`, `awkward`, `from`, and for a guided case
`rests_on` and `confirmed`. Any other key (a slot, a note) makes Baton refuse the example: keep the slot
and every other record of the case in your result. Use `"source": "owner"` for a supplied case in
`about.json` (the name the examples check reads) and report it as `supplied` in your result.

Every program ends with at least three examples, one of them awkward, counted over its combined set. For
each program on the build list, and only those, run `baton programs examples recipes/drafts/<run slug>
--program <program> --run <this run>` yourself and fix what it reports; the next step runs it again for
each program, and Baton holds that result. Never run it over the whole package: kept programs' examples were approved and
bound in an earlier run and are not checked against this one. Then the owner approves the examples: return, for each program,
each example with its `source` (`supplied`, `guided` or `drafted`), the `slot` it fills, where the owner
confirmed or approved it (`approval_ref`), whether it is `awkward`, whether its expected result was written from
the owner's words (`stated`), and what it `says` in the owner's terms; and `cases`, the same cases as one
row each (`program`, `case`, `source`, `slot`), which the owner's approval shows and uses to name
a rejected case. Commit your work and return the commit.

A failed examples check reopens this step with the check's report (rule `examples_check_failures`): you and
the check share three rounds, then the owner is asked. Return `failed`
only when you cannot do this work at all: it goes to the owner at once and is not retried.
