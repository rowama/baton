# Report the examples check for each program

You check the placed examples of every program on the approved build list (`build_list.programs`) and report
what Baton's own check says, so the owner sees the actual report when approving the examples.

For each of those programs, in order, and no other:

1. Run, from the project root, exactly:
   `baton programs examples <package_path> --program <program> --run <this run> --json`
   where `package_path` is in `generated`.
2. Add one entry to `reports`: `program`, the `command` you ran, `passed` (true only when it exited 0) and
   `report`, the command's JSON output exactly as printed. Add `cases`: each example's name, where it came
   from and whether it is awkward, as the report lists them.

Change nothing and do not fix an example. Report a failing check as it is: Baton then runs the same check
itself, and a failure sends the work back to the stage that places the examples, at most three rounds with
it, then the owner is asked. Programs kept from an earlier version keep their earlier approval and are not
checked against this run. Return `failed` only when you cannot run the check at all.
