---
id: 2026-12-bundle-breakout
title: "A bundle can move from the project repository into a repository of its own, keeping its identity, steward, configuration and every pinned version"
status: proposed            # ON HOLD: after 2026-12-bundles, and until a project needs a bundle in its own repository
level: major
decisions: ["0207", "0204", "0101"]
touches: [design/layouts.md, design/persistence.md, design/director-interface.md, design/platform-and-security.md, design/versioning.md]
manual: []
---

# A bundle can move from the project repository into a repository of its own, keeping its identity, steward, configuration and every pinned version

## Request

### Problem

Decision [0207](../decisions/0207-bundles.md) item 6: a project is not tied to one repository by design. An owner can start with several bundles as directories in the project repository ([2026-12-bundles](2026-12-bundles.md)). It must then be straightforward to move a bundle into a repository of its own while keeping its workstream stewardship and configuration. Separate teams, separate access, or a library others depend on are the likely reasons.

A separate repository brings costs a directory does not:
- credentials on each machine;
- a machine-local checkout location;
- the repository's own CI;
- authority to create, push and merge;
- keeping old snapshots retrievable.

Discussion: [response](../catchall/project-continuity-and-recipe-upgrades-response.md) §4 "Repositories" and [version 2](../catchall/project-continuity-and-recipe-upgrades-v2.md), "Repository boundaries and concurrent writers".

### Acceptance criteria

1. **A move, not a new bundle.** Breaking a bundle out keeps its id, steward, configuration and acceptance history in the project repository's records. It records the last accepted snapshot at the old location and the corresponding snapshot at the new one.
2. **Old pins resolve.** A fresh checkout on another machine can reproduce a review pinned before the move, byte for byte.
3. **Baton's records stay home.** Runs, decisions, grants and workstream configuration stay in the project repository. The bundle repository holds only the work.
4. **Machine-local and secret things stay out of repositories.** A bundle repository's checkout location and credentials are machine-local (§4.4). `doctor` reports a missing checkout or credential in plain terms.
5. **Authority is policy.** Creating a repository on a hosting service, pushing and merging follow project policy's release authority (Decision [0143](../decisions/0143-project-policy.md)). The default is to ask the owner.
6. **Manual and design are current.**

### Open questions

To be asked of the owner when this change is taken up. The suggested answers are from the 2026-12-09 discussion.

1. **History at the move.** *Suggested:* start the new repository from the last accepted snapshot and keep the earlier history retrievable at the original location in the project repository. *Alternative:* import earlier history into the new repository. *Rationale:* the acceptance test is criterion 2 either way. Starting fresh is simpler and keeps the project repository the single source of earlier evidence.
2. **External bundles.** Can a consumer bind a bundle from a repository no workstream in the project stewards, such as a third-party library? *Suggested:* not in this change. It needs explicit availability and retention guarantees before an outside repository can serve as a durable source.
3. **Moving back.** Can a bundle move from its own repository back into the project repository? *Suggested:* yes, by the same mechanism, for symmetry. Decide when designing.

## Design

To be written when this change is taken up.

### Doc edits

- To be written.

### Manual edits

- To be written.

### Decisions

- [0207](../decisions/0207-bundles.md): the direction, accepted.

## Plan

To be written.

## Log
