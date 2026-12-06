---
id: 2026-12-non-expert-principle
title: "A principle: Baton, recipe-builder and every recipe run are as comfortable and intuitive as possible for non-expert owners"
status: done
level: minor
decisions: ["0197"]
touches: [principles.md]
manual: "none: a design principle; no owner-visible behaviour changes in this change"
---

# A principle: Baton, recipe-builder and every recipe run are as comfortable and intuitive as possible for non-expert owners

## Request

### Problem

The principles assume the owner may be a layperson (Principle 5) but do not state comfort and intuitiveness for non-experts as a goal every feature is judged against. The owner's first engineered-rated recipe-builder run (`r_20261205_c5e1`) asked him for program examples whose purpose he could not see; change [2026-12-example-guidance](2026-12-example-guidance.md) fixes that case. The owner asked for the general goal to be a principle.

### Acceptance criteria

- `docs/principles.md` §1.1 has the principle, with a link to its decision record.
- Decision 0197 records it with the owner's words and is listed in `docs/README.md`.

## Design

### Doc edits

- `principles.md` §1.1: principle 6, *Comfortable for non-experts*.

### Manual edits

- none: a design principle; owner-visible changes it leads to are made by the changes that apply it.

### Decisions

- [0197](../decisions/0197-comfortable-for-non-experts.md): the principle.

## Plan

One slice: the principle in `principles.md` and decision 0197, a docs-only change.

## Log

### The principle

- **Commit:** (not yet committed; subject to use: `2026-12-non-expert-principle: The principle`)
- **Summary:** Principle 6 added to §1.1; decision 0197 recorded and listed. Documentation only; `tests/test_docs.py` covers the register and decision lists.
- **Review:** clean
- **Accepted:** yes, 2026-12-06, the owner: "if it's not already documented, that last sentence should go in the guiding principles list."
