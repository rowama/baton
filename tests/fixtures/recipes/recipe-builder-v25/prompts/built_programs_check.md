# Test every built program together

Each program on the build list (`build_list.programs`) has been built and reviewed on its own. Now test
them all in the finished package and report what you see. You change nothing.

For each program on the list, in order, and no other:

1. Run, from the project root:
   `baton programs test <package_path> --program <program> --require-examples --repeat 2`
   where `package_path` is in `generated`. Record the `command`, its `exit_code` and its `output`.
2. List the `examples` that passed twice, by name. From the program's own contract
   (`programs/<program>/contract.json`), say in the owner's terms what it `needs` installed and what it
   `touches`.

Report a failure as it is. Baton then runs the same tests itself; if one fails, the programs go round the
build loop again, three times in all, counting the first. Return `failed` only when you cannot run the
tests at all.
