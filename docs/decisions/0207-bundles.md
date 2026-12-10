---
id: "0207"
title: "A bundle is a set of files accepted together as one record; it has one steward workstream at a time and changes hands only by an owner-confirmed handover; a project is not tied to one repository"
status: accepted
date: 2026-12-09
source: 'Owner, 2026-12-08, opening the topic: "I want to explore using a repo as the bundling entity for things like codebase in software.  It can literally be passed in, inherited, or passed out. ... So, a project has no limit to the number of repo''s necessary, but owning process is managed closely like any other hand-off role." Owner, 2026-12-09, answering the four bundle questions: "1. I meant repo.  2. I agree.  I just don''t want a project tied to one repo by design.  If a project-level repo can deal with more than one codebase bundle, then that is something a user could start with.  However, it should be relatively straighfoward to break out a repo from the project/baton repo while still maintaining its workstream ownership and configuration.  3. yes. 4. yes." Owner, 2026-12-09, on the review of version 2: one steward with grants beneath it, "concur"; a document inside a bundle has no producer of its own, "concur".'
sections: ["§2", "§4.3", "§5.1", "§8.9", "§10.4"]
---

# 0207. A bundle is a set of files accepted together as one record; it has one steward workstream at a time and changes hands only by an owner-confirmed handover; a project is not tied to one repository

## Context

A project document is one file with its own version history (§10.4). A codebase, a book's outline and chapters, or a campaign's assets are sets of files that must be accepted together: an editor reading chapter two against the outline needs the outline approved with that draft, not the newest outline. Today a Baton project is one repository (§2), the codebase is simply where the project lives, and workspace steps share one working tree with one writer (Decision [0010](0010-workspace-lock-only.md)). Nothing hands a codebase from one body of work to another, records who may change it, or lets a project hold several.

## Decision

1. **Bundle.** A bundle is a set of files accepted and versioned together as one record, handled like any handoff role: passed in (consumed read-only at an accepted version), inherited (a workstream's standing record), or passed out (supplied to another workstream). A consumer binds a whole bundle at a version or one identified file from it.
2. **One steward at a time.** A bundle has at most one steward workstream (Decision [0204](0204-workstreams.md)). Only the steward's runs write it, under short **write grants** recorded beneath the stewardship. Others read pinned versions, which stay usable while a later version is written.
3. **Handover is explicit.** Stewardship changes only by an owner-confirmed, recorded handover. Afterwards the previous steward no longer writes the bundle.
4. **A document inside a bundle has no producer of its own.** Only the bundle's steward publishes it, so no other write grant can cover its bytes.
5. **Content stays with the work.** Briefs and other project content live in a bundle or the project repository, never in a recipe.
6. **Not tied to one repository.** A project repository can hold several bundles as directories; an owner can start there. Moving a bundle into a repository of its own must be straightforward and keep its identity, its steward and its configuration. Baton's own records (runs, decisions, workstream configuration) stay in the project repository.
7. **Recovery is the owner's.** When a writer stalls or is lost, the owner can let it resume, recover its edits for review, or revoke and reassign the grant. A revoked writer can never publish over its successor.

The mechanics are change [2026-12-bundles](../changes/2026-12-bundles.md); moving a bundle into its own repository is change [2026-12-bundle-breakout](../changes/2026-12-bundle-breakout.md).
