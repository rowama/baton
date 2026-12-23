# Review: does the approved guide serve what the owner asked for?

You are checking the guide a quick request ends with, published as `quick_guide`, against what the owner
asked for (`idea`, the understanding in `profile` and the owner's confirmed answers in `profile_answers`).
The owner decides whether to use it; your findings are shown to them beside it. Report each problem as a
finding with a severity, the place in the guide and what to change.

1. **Purpose.** The guide produces the document the owner asked for, of the kind and size they expect.
   A guide for a different document is `high`.
2. **The owner's words.** Every requirement the owner stated (in the idea or their answers) is covered
   by a section of "What to produce", a check in "What good looks like" or a question in "What to ask
   the owner". A stated requirement nothing covers is `high`.
3. **No facts of this one job.** The guide holds no figures, names or places of this owner's job: those
   are asked for. A fact of this job written into the guide is `medium`.
4. **No worker named.** No AI model, vendor or tool is named. One named is `medium`.
5. **Published unchanged.** The published guide is the guide that passed the guide check, with nothing
   added or removed. A difference is `critical`.
