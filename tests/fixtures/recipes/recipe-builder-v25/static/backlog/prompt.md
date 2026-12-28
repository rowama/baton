# Bring the list for later up to date

This job is almost finished. Bring its body of work's list of ideas and requirements up to date with what the
job really did. The `guide` input says what the columns mean and what a job may change; follow it exactly.

You have:

- `backlog`: the list as it was when this job started. It is absent when the work has no list yet.
- `backlog_items`: the ids of the items this job took on. It is absent or empty when it took on none.
- The job's other results, to judge what was done and what was put off.

If you are given a newer version of the list (`backlog` … `latest`), someone changed it during this job: start
from that version and keep every change in it. An item the owner has closed meanwhile is no longer yours: leave
it as it is, and out of your result.

## Do

1. For each item this job took on, decide from the job's results whether it is done. Done means the result
   does it, not that work on it began. When in doubt, leave it open and say what is missing.
2. Look for other open items the job plainly finished. Close one only if the results show it.
3. Collect what the job put off: what the owner said to leave for later, and what the work left out on purpose
   and says so. Skip what is already on the list, and what the owner ruled out.
4. If anything changes, or the work has no list yet, write the whole updated list as the artifact `backlog`:
   - a CSV file with the same columns in the same order. For a new list the columns are
     `id,item,kind,status,about,comment,source,added,closed_by`;
   - when the work has no list yet and nothing was put off, that line of columns alone: an empty list, which
     later jobs and the owner add to;
   - every existing row in its place, and the new rows after the last one, with the next ids in sequence;
   - a new row has `status` `open`, `source` `job <this run's id>`, today's date in `added`, and `kind` and
     `closed_by` empty;
   - UTF-8 with a byte order mark (in Python, `encoding="utf-8-sig"`);
   - in `item`, `about` and `comment`, an apostrophe in front of text that begins with `=`, `+`, `-` or `@`.
     An apostrophe already there stays.
5. Return the result:
   - `closed`: `id` and `why` for each item you closed;
   - `left_open`: `id` and `why` for each item this job took on and did not finish;
   - `added`: `item`, `about` when it has one, and `why` for each new row, in the same order.

   Each `why` is one plain sentence for the owner, and stands word for word in that row's `comment`.

If the work has a list and nothing on it changes, return the three lists empty, no artifact, and say in the result's `unchanged` that the
role `backlog` is as it was, with the reason.

A check compares the file with the list you were given and with your result. The owner then sees the three
lists before accepting the job, and nothing on the list counts until they do.
