# Final package checks

The draft package is complete: every program on the build list has been built and reviewed. You run
Baton's own commands on it and report what they print. You change nothing.

`generated.package_path` is the package folder. `package` is the saved draft Baton will hand on.

1. **Every rating combination.** Read the package's `recipe.yaml` `complexity` block yourself. With
   `axes`, list every combination: the product of every axis's scale, in scale order (two axes of
   four and three values give twelve). With `levels`, each level is one combination `{level: <value>}`.
   With no `complexity`, there is one combination, `{}`. Do not take this list from anywhere else.
   Return the list as `combinations`, each combination once. The rule check compares the rating rules over
   exactly this list.
2. For each combination run `baton plan <package_path> --rating <axis>=<value> ... --json` (no
   `--rating` for `{}`; `--level <value>` for a levels recipe) and record in `plans` the ratings, the exit
   code and the steps and groups that run there. Record the plan's correction rules once (`corrections`).
3. Run `baton recipe check <package_path> --ledger <generated.ledger_path> --require-discovery
   --require-handoff` and record its exit code and output.
4. Run `baton programs test <package_path> --require-examples --repeat 2` and record its exit code and
   output. No program may be unbuilt now. When a program fails, say which, and whether it is one built in
   this run (listed in `generated.engineered_programs`), one kept from the previous version
   (`generated.kept`) or a simple one the writer wrote.

Report every result as printed, failures included. This step's own checks then plan every combination
again, working the list out from the package, and refuse a report whose list is not exactly that set. They
also test the programs built in this run, then run commands 3 and 4, compare the ledger file with the approved design's value for value, and compare
the draft with the previous accepted version against the writer's change list.

A failure goes back to whoever owns the failing part, three times in all: a failing program that was built
in this run goes back to the build loop, and everything else goes to the writer of the package. The writer
may not repair a program kept from the previous version: it stops and asks the owner.
