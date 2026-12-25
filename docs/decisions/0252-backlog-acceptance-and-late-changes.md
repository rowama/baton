---
id: "0252"
title: "A job's update to its backlog counts only once the job is accepted; an addition that cannot be written yet waits in the project log and the board shows it; the owner may change an item at any time, and a change to one a job has started or finished is raised, holding only the work that depends on it"
status: accepted
date: 2026-12-25
source: 'Owner, 2026-12-25, answering four points raised while checking change 2026-12-backlog''s Request and Design against the code, and approving both with them: "1 concur. 2. fine as long as a future status board know to read the log for those waiting entries.  3 find but a user can manual change this at any time: before a job has it to work on this is ok, but changing after a job starts or after completion, raises the issue to the user.  I don''t think it should block all work for this, only if the work depends on the completed/started item.  4 concur"'
sections: ["§8.2", "§8.6", "§8.9", "§10.4", "§11.6", "§13.1", "§13.3"]
---

# 0252. A job's update to its backlog counts only once the job is accepted; an addition that cannot be written yet waits in the project log and the board shows it; the owner may change an item at any time, and a change to one a job has started or finished is raised, holding only the work that depends on it

## Context

Change [2026-12-backlog](../changes/2026-12-backlog.md) was checked against the code before it was approved. Four places did not hold:

- A published record becomes the accepted version when its step passes, so a job the owner then rejects would leave its items marked done.
- Baton refuses to attest a file a job is drafting (Decision [0238](0238-record-acceptance-details.md), item 4). An addition made meanwhile had only a local cache to wait in.
- The owner corrects which items are requirements when they see framing's breakdown, but the selection records only the chosen parts.
- `baton-proposals/1` refuses a part with a field it does not know.

## Decision

1. **A job's update waits for the job.** The backlog is a deferred record (Decision [0230](0230-record-acceptance.md)): the update is handed on when the owner accepts the job. Until then everyone sees the version before it, and an abandoned job changes nothing.
2. **A waiting addition is in the project log.** An item that cannot be written yet, because a job is drafting the list or the file is open elsewhere, is recorded in the project log at once and written when the file is free. Whatever shows the project's state reads those entries from the log and shows them: `backlog`, `board` and the project summary now, and any later status board.
3. **Requirements are corrected with the selection.** The corrected ids are recorded in the same decision as the chosen parts. With no correction, framing's reading stands as shown.
4. **The owner may change an item at any time.**
   - Before a job has taken it on, the change just applies.
   - Once a job has taken it on, or has finished it, the change is recorded and raised with the owner, who says what it means for that work.
   - Until they answer, only work that depends on the item waits. Everything else goes on.
5. **A part may list the items it covers.** `baton-proposals/1` gains an optional `ideas` on a part. Nothing that is valid today becomes invalid.
