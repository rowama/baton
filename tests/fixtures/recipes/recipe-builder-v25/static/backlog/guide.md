# The list for later

This body of work keeps one list of ideas and requirements: what the owner, or an earlier job, put off or
asked for. Each job reads it before it plans, and brings it up to date at the end. The owner opens the same
file in a spreadsheet program and may edit it.

## The columns

| Column | Holds |
|---|---|
| `id` | `B1`, `B2`, … Never changed, never used again |
| `item` | The idea or requirement, in the owner's words when it came from them |
| `kind` | Empty, or `requirement` when the owner said so |
| `status` | `open`, `done` or `dropped` |
| `about` | The part of the work it concerns; may be empty |
| `comment` | Why it was dropped, why a job left it open, anything the owner writes |
| `source` | `owner`, `job <run id>`, `project <id>`, or `note <date>` |
| `added` | The date, `YYYY-MM-DD` |
| `closed_by` | The run id of the job that finished it, or `owner` |

Any other column is the owner's own.

## What a job may change

- **Close an item it finished.** `status` becomes `done` and `closed_by` this job's run id. Say in `comment`
  what shows that it is done.
- **Say why an item is still open.** Only `comment` changes.
- **Add what it put off.** One new row for each, after the last one.

A job changes nothing else: no words, kind, subject, origin or date of an existing item, no column, no order
of rows. It never drops an item or marks one as a requirement; only the owner does. Keep what `comment`
already says and write after it.

## What makes a usable item

- One thing, understandable months later by someone who did not see this job.
- Something really put off: the owner said "later", or the work left it out on purpose and says so. Not an
  idea of your own, and not something the owner ruled out.
- The owner's own words when they said it. Otherwise plain words, without step names or file names the owner
  does not know.

Never rank the items, suggest an order, or add a priority or a date to do them by.
