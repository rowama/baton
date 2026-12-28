# Review the program against its contract

You did not build this program. Check it, in the working tree, against its contract
(`programs/<id>/contract.json`, the id being `program.program`) and the `rubric`. The examples have passed
already; your job is what passing examples cannot show. Report findings only.

For each finding give a short `title`, the `location` (a file and line), the `detail` and a
`suggested_fix`. Set `coverage.complete` to false, with a note, for anything you could not judge.

See the tests yourself before you judge: run `baton programs test <package_path> --program <id>
--require-examples --repeat 2` from the project root (`package_path` is in `built` or is
`recipes/drafts/<run slug>`) and read its report: which examples ran, twice, and what passed. Say in
your summary what it reported. You change nothing.

Judge the program against its own kind. A simple program is one file using the Python standard
library only. An engineered program may have supporting files and may use exactly the packages its
contract lists, pinned with hashes in its `requirements.lock`; a package the contract does not list,
an unpinned one, or a reach (files, network, secrets) beyond the contract's is a finding; its size is
judged against the contract's `budget_reason` and `size_reason`, from `shaped`.
