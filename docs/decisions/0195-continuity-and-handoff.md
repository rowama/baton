---
id: "0195"
title: "A process is terminal, a feeder or continuing; Baton enforces the shape of what a run hands to the next, and the recipe enforces its truth where that matters"
status: accepted
date: 2026-12-05
source: 'Owner, 2026-12-05, in a design discussion prompted by run r_20261205_c5e1 (sw-dev, recipe-builder@12) asking how an existing project is brought in and how one job hands over to the next: "I very much like your change to the terminology, so let''s keep terminal feeder and continuing." On enforcement: "Would I be correct in assuming that baton level shape check of the handoff provides a low cost layer to avoid the big weakness of light A which is staleness. Recipe builder would have to recognize whether more than just shape is necessary to ensure truth is also enforced." (confirmed in the discussion). On concurrent updates: "Would it be reasonable to keep all three options and if it''s not obvious to the recipe builder which one to use then make it an owner decision but with a very good executive brief." On living documents at a fixed path and on role names across recipes: "Concur." Direction to write the change proposals: "Go ahead up and write the necessary change proposals".'
sections: ["§5.1", "§5.7", "§8.6", "§10.4", "§11"]
---

# 0195. A process is terminal, a feeder or continuing; Baton enforces the shape of what a run hands to the next, and the recipe enforces its truth where that matters

## Context

The software recipe's new recipe-builder run (`r_20261205_c5e1` in `sw-dev`) asked how an existing project is brought in and how one job hands over to the next. The owner chose a light version: a first-contact record proportional to the job's ratings, then standing records that every job updates. He then raised the question one level: handing over between runs is not unique to software, so it belongs in Baton and in recipe-builder, not only in one recipe.

Baton today has only the consuming half of a handoff. A recipe declares the project documents it reads, by role (Decision [0142](0142-project-documents-bound-by-role.md)). Nothing declares what a run must leave behind. Publishing a standing record to a fixed path from a second run is treated as a conflict for the owner to decide (§10.4). Nothing detects a lost update between two concurrent runs. Adoption (§11) runs only for a project new to Baton, and it records Baton facts, not a process's own records.

## Decision

*Item 1 amended by [0205](0205-records-selected-per-workstream.md): continuity is a property of a workstream's use of a recipe, selected per workstream and derived from its active records, not declared by the recipe. Producer and consumer replace feeder ([0204](0204-workstreams.md)).*

1. **Continuity is a characterization of a process, separate from how it iterates inside a run.**
   - **Terminal:** the output is used and done.
   - **Feeder:** the output is input to other processes.
   - **Continuing:** each run evolves a standing body of work that the next run of the same process builds on.

   One-shot, iterative and incremental describe a run's internal shape, which loops and groups already handle. They do not decide whether a handoff is needed.
2. **Baton enforces the handoff's shape, generically, at low cost.** By the end of a run, each record it must hand on is either updated or explicitly declared unchanged, with a reason. The record has its declared form. The next run is offered it. A run can't silently overwrite an update it never saw (no lost update). This is the guard against the main weakness of standing records, which is staleness by omission.
3. **The recipe enforces truth where shape is not enough.** Recipe-builder decides, per record, whether truth needs enforcing (nothing more, an independent review, or a program that checks the record against the work), and asks the owner where that choice is consequential.
4. **Concurrent updates: all three strategies stay available** (serialize, append-only, reconcile). Recipe-builder chooses where the choice is obvious. Otherwise it is an owner decision, backed by a very good executive brief.
5. **Standing records are living documents at a fixed path,** each run adding a version, not a new file per run.
6. **Role names must meet across recipes.** A feeder's output role and a consumer's input role are matched by name, or bound with the owner's confirmation.
7. **Adoption stays generic in Baton.** Recipe-builder decides whether a recipe needs a more specific first-contact or adoption activity. Establishing a continuing recipe's records when they are missing is the same contract as handing over, with no predecessor.

The mechanics are changes [2026-12-handoff-contract](../changes/2026-12-handoff-contract.md) (Baton) and [2026-12-builder-continuity](../changes/2026-12-builder-continuity.md) (recipe-builder). Their open questions are settled in later records.
