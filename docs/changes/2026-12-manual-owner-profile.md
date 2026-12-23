---
id: 2026-12-manual-owner-profile
title: "The manual no longer shows a hand-written profile for the owner, which replaced Baton's own and was refused the owner's steps"
status: done
level: minor
decisions: ["0174"]
touches: []
manual: [admin/machine-settings.md]
---

# The manual no longer shows a hand-written profile for the owner, which replaced Baton's own and was refused the owner's steps

## Request

### Problem

The manual's example of `~/.baton/workers.yaml` (`admin/machine-settings.md`, *Worker profiles*) ended with an `owner:` profile that had no `person`. Decision [0174](../decisions/0174-first-use-feedback-people.md) made that profile built in: nobody writes one, and one in `workers.yaml` replaces Baton's own. Copied as written, the example is refused every step for a person once `policy.people.person_steps` is `owner`, because its `person` is empty. The owner's run stopped on that refusal on 2026-12-22, with an `owner:` block lacking `person: owner`; whether the block was copied from the manual is not known.

### Acceptance criteria

- The manual's example holds no profile for a person, and still loads as written.
- The manual says that Baton makes the profiles for people, what an `owner:` block in `workers.yaml` does, and how to go back to Baton's own.

## Design

### Doc edits

- None: `design/workers.md` §6.1 already says it.

### Manual edits

- `manual/admin/machine-settings.md`: the `owner:` example is gone; a paragraph says not to write a profile for a person, and to remove an old one.

### Decisions

- None new. [0174](../decisions/0174-first-use-feedback-people.md), item 4, stands: an owner's own profile of the same name still replaces the built-in one.

## Plan

One slice: remove the example.

## Log

### Remove the example

- **Commit:** `a03ff04`, "Fixed owner profile issue"
- **Summary:** The example and its explanation in `admin/machine-settings.md`; `test_the_manuals_profile_example_is_valid` now also fails if the example holds a `manual` profile.
- **Review:** the paragraph checked against the code (2026-12-23); one correction, in the finish commit: `baton workers status` shows `builtin: true` only with `--json`, and otherwise says "Baton's own profile for you"
- **Full suite:** green on `797a980`, which contains this commit
- **Accepted:** yes (owner, 2026-12-23), who asked for the change to be finished
