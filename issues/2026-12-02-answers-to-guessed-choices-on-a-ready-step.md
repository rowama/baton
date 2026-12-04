# Baton bug: once a design round is ready, the owner has no way to give Baton answers to choices the design guessed

- Reported: 2026-12-02 (America/Chicago) by the Director for Rob Martin
- Baton: 0.1.0 at `3e7147d` (installed code identical to the repo), recipe `recipe-builder@7`
- Run: `r_20261119_ee96` (Software recipe), group `shape/x5b12127`, `i5/design` ready, round 2 of 3
- Severity: blocking for this run. The owner answered all seven choices and the Director cannot record them.
- Status: the run is held at `shape/x5b12127/i5/design`. Nothing was dispatched. The seven answers are written out, verbatim, in `/tmp/ee96-note-i5.txt` on Merkle and in the Director's hand-off, waiting for a route.
- Related: `2026-11-answers-between-rounds` (Decision 0184, done) fixed the case where the worker asked questions. This is the case where it did not.

## What happened
1. `shape/x5b12127/i4/design` passed as `completed` with no `questions_for_human`, with six `kind: decision`, `status: inferred` ledger entries (E26, I-TESTS-MED, I-HOLD, I-SAFETY-CHECK, I-MINOR-FINDINGS, I-BREAKING-0X). `i4/audit` then raised open findings, including F33 (choices unconfirmed), F35 and F40.
2. The group is not at its iteration limit (round 2 of 3), so there is no pending decision. `baton status` shows `pending_decisions: []`, `open_questions: null`, `needs_owner: false`, and `ready: [shape/x5b12127/i5/design]`.
3. The owner then answered all seven choices. Every sanctioned recording route refuses:
   - `baton decide r_20261119_ee96 shape/x5b12127 retry --note "<answers>"` returns `decide.nothing_pending`: "shape/x5b12127 has no open owner decision". `_decide_iteration_limit` needs a pending limit (`engine.py` ~2237). Nothing was recorded; only a `lease_claimed` event (seq 282).
   - `decide ... answer --answers` needs open questions (`_decide_open_answers`, `decide.nothing_pending` when there are none). The i4 design asked none.
   - `decide ... retry|reject --answers` on a ready step: same, it matches only open questions at or under the ref.
   - `baton dispatch` has no note or answers option.
   - `accept-risk` on a finding records a risk acceptance, not an answer to a choice.
4. The only things left are `owner_note` (set once, on `iteration_started`, so it can only be written at an iteration limit) and writing events by hand. The Director rule forbids writing under `.baton/`, so the Director stopped.

## Root cause
Decision 0184 let answers in at "any decision that retries the work", but only for steps that asked. A design that guesses (as `recipe-builder@7` allows, and as the audit then flags as F33) leaves nothing to answer, and a loop whose round ends below its limit has no decision either. The owner's reply to the audit's "choices unconfirmed" finding has no door. The same shape will recur for every run on a recipe version older than `recipe-builder@10`, and for any worker that guesses even on @10 (smaller guesses pass the gate).

## Expected
The owner's confirmed answers can be recorded against a ready step, or a ready round of a loop, without a prior question, and reach that step's next attempt and its review as owner answers (`answers_earlier`), with ids and `owner_words`.

## Suggested fixes (any one)
1. Let `decide <run> <ready step or loop instance> retry|answer --note/--answers` record answers for a step that is ready, with free ids, `owner_words` required, written as `human_decision {kind: answers}` against the step so `packet.answers_earlier` carries them.
2. Raise a pending owner decision when an audit leaves a finding about unconfirmed choices (F33-type), so the owner's reply goes through `retry --answers`.
3. When a design's ledger holds an inferred decision, record those as open questions on intake even from a `completed` result, so they are answerable under Decision 0184.

## Evidence (baton-recipes)
- `decide` refusal: `decide.nothing_pending` for `shape/x5b12127`, 2026-12-02 10:3x (America/Chicago).
- State: `baton status r_20261119_ee96 --json` (`last_seq` 282, `ready: i5/design`, `open_questions: null`).
- i4 design: `.baton/runs/r_20261119_ee96/steps/shape/x5b12127/i4/design/attempt-1/result/result.json` (six inferred `decision` entries, empty `questions_for_human`).
- The seven answers: `/tmp/ee96-note-i5.txt`.

## Update 2026-12-03: the internals route was used once, with the owner's approval

Rob approved it explicitly (card t39s330): "Option 2: I approve using the internals route one more time to record my answers, then run design and review." It was used exactly once, as a one-time exception.

- Decision `d284` (event seq 284), `human_decision {kind: answers, decision: recorded}` on `shape/x5b12127/i5/design`, `attempt: null`, `recorded_by: director:rob@Merkle`, written through `Api._mutate` (script `/tmp/ee96-record-i5.py` on Merkle). It holds the seven answers with Rob's exact words (`owner_words`): I-TESTS-MED, I-HOLD, I-SAFETY-CHECK, I-MINOR-FINDINGS, I-BREAKING-0X, F35 and F40, and the full note in `note`.
- It worked as the earlier d193 and d229 did: the i5 design packet lists them under "The owner's earlier answers", and the i5 audit packet carries them too (`answers_earlier`).
- Nothing else was written by hand. Everything after it (dispatch, wait, ingest) went through Baton's own commands.
- The gap in this report is unchanged and still needs a sanctioned route.
