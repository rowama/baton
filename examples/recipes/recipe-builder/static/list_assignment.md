# What goes on the list in a build

This list belongs to the work of building processes in this project, so one list serves several of them.
Your instructions and the guide apply as they stand; this note says where to look.

- **The process this build is about.** `about` holds its name in the owner's words (the build's title or
  goal in `profile`), the same words for every item of one process, so the next build of it finds them. Use
  the name earlier rows already have for it.
- **What was put off.** In the last round of `shaped`, the design's `ledger` holds them: each entry with status
  `excluded` and `later: true`. Its `owner_words` or `quote` is the item when the owner said it, otherwise its
  `statement`; its `basis` says why it was put off.
- **What was ruled out.** An `excluded` entry without `later: true` was decided against. Leave it off.
- **What this build finished.** An item it took on is done when the approved design carries it: a ledger entry
  whose basis names the item's id and that the finished process does. One put off again stays open, with the
  reason; do not add it a second time.
- **Other processes.** Leave rows about another process alone.
