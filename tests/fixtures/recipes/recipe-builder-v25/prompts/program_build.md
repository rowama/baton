# Build the program to its examples

You build one program, `program` (its id in `program.program`), for the process drafted in
`recipes/drafts/<run slug>/` (`generated` says where). Its contract is in
`programs/<id>/contract.json` and in the approved design (`shaped`): what it does, its inputs file and
its `output.json` (the schemas), what it may touch, and the packages it may use. Its examples are in
`programs/<id>/examples/`: the owner's own, guided or drafted, every one approved by the owner
(`approvals`). They are what the
program must do. You may not change them: a changed example fails your attempt.

1. Write the program named in `programs/<id>/program.yaml`'s `entry` (`programs/<id>/<id>.py`, and other files
   in the program's folder if it needs them). It reads the inputs file named by its first argument (one
   JSON object keyed by input name; a file input is `{"path", "media_type"}`), writes `output.json`
   (a JSON object) and any declared artifacts into the folder named by its second argument, and
   nothing else. On input it cannot handle it prints a plain reason on stderr and exits 1. It starts
   nothing that keeps running, keeps no state between runs and gives the same result every time.
2. Use only the packages the contract names. Pin them in `programs/<id>/requirements.lock` with exact
   versions and hashes: `uv pip compile --generate-hashes`, which needs the network. If you cannot
   reach the network, return `blocked` and say so. A program with no packages keeps the lock empty.
3. Handle the awkward example for the reason it is awkward, by a rule that covers every case like
   it, never by recognising the example.
4. You may add tests of your own in `programs/<id>/tests/`. They help you; only the examples decide.
5. Run `baton programs test recipes/drafts/<run slug> --program <id> --repeat 2 --require-examples` and
   fix the program until every example passes twice. The runtime runs it again as a gate, then checks this
   program's budget: every package its contract names pinned in the lock, and at most 600 lines of code
   unless the contract says why it is more. What it may touch is settled in `contract.json` and
   `program.yaml`, which you may not change.
6. **When the program is already there** (its code exists as you start), an earlier round built it and a
   later check, or a change to the package, brought the programs round again. Run its tests first, with
   `--repeat 10` so that a result that varies shows itself. If every example passes and nothing in its
   contract, examples or `open_findings` has changed, leave the code as it is and report it; otherwise fix
   what failed.

`open_findings`, when given, are the reviewer's findings and the failures of the last round, and
the owner's note when they asked for another try: fix each one. Commit your work. Return the commit,
the program, each example it passes with what it `says` in the owner's terms, what it `needs`
installed and what it `touches`, in the owner's terms, and a short summary.

You, the program test and the independent review share three rounds for each program. When they run out,
Baton asks the owner, who has three choices; other programs' finished work is kept in every case:

- **another attempt with their guidance:** one more round, or up to three, with their note;
- **simplification:** the package is revised so that this program does less, or its stage is done another
  way. Baton's own question at this limit offers only more rounds or stopping, so the assistant running
  the process must name this choice too. To carry it out, it sends the writing of the package back with the
  owner's words (`baton revise <run> package_generation --reason "<their words>"`); the examples and the
  build then follow from the revised package. A simplification that changes what the approved design says
  goes back to the design first, because only the owner's approval can change it: the assistant
  reopens the design approval (`baton revise <run> design_approval --reason "<their words>"`) and records the
  owner's no there, which returns the design with their note;
- **stopping.**

You build only the programs on the build list the owner confirmed at the design approval; a
kept program was copied as it was and is not yours to change. Return `failed` only when you cannot do
this work at all: it goes to the owner at once and is not retried.
