# The owner approves each program's example set

This stage is the owner's, and the last part of the one conversation about the examples. `placed` holds
each program's combined set, from every source, and `cases` one row per case. `checks` holds Baton's
examples check for each program on the build list, as it printed it: show the owner that report beside the
cases (how many, which is awkward, that their own files were copied exactly), and point out anything it
flags. Show each case with where it came from (their own, guided or drafted), the slot it fills and what it
says in their terms, and ask, program by program, whether these are the cases the program should be built
to. Every program shown has at least three cases, one awkward, whichever source the awkward one came from.
Ask approval only for programs on `build_list.programs`; a kept program keeps its earlier approval and is
never asked again.

Record each program's decision in the owner's words: `approved: true` for a set they accept, or
`approved: false` with `rejected`, one entry per case they reject, with their `note` and `replace`
(`another_source` or `same_source`).

A no here is for two cases only: the owner wants a case replaced **from another source**, or the rejected
cases come from **more than one source**. It goes to the routing, where the owner moves the slot or passes
each case back to its own source. A rejection of one source's cases, for that source to correct, was
recorded at that source's own question and has already gone straight back to it; if one comes up only
now, record it here and the routing passes it on.

Write the note so it stands on its own, because it is what the next stage receives: each rejected case as
`<program>/<case>`, the owner's note on it, whether the same or another source replaces it, and every
earlier note that still stands. Accepted cases stay as they are; only the rejected ones are written again.
Then the sets come back here. A set the owner accepted, with no case changed since, is shown as accepted
and not discussed again.

Baton counts every return of examples together (rule `examples_send_back`), from this question and from
the sources' own: three for the whole set, then the owner chooses three more with their guidance, or stop.
The design counts three for each program. Baton cannot count per program for these stages, so tell the
owner that several programs share the three. The programs are built once every set is approved. An
approved set changes only by an explicit revision and a new approval.

Letting an assistant approve here would be risky: it would let invented answers specify the program.
