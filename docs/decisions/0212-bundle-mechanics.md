---
id: "0212"
title: "Bundle mechanics: a bundle is a directory below the root, its steward a named workstream, edits outside a grant decided by the owner, stray writes set aside, handover leaves records alone, refs keep versions retrievable, and the effort band marks a grant stalled"
status: accepted
date: 2026-12-10
source: 'Raised while writing the Design of change 2026-12-bundles, 2026-12-10 (questions B1-B8). Owner, 2026-12-10: "Approved and concur with all suggestions."'
sections: ["§4.3", "§8.7", "§8.9", "§9", "§10.4", "§13.1"]
---

# 0212. Bundle mechanics: a bundle is a directory below the root, its steward a named workstream, edits outside a grant decided by the owner, stray writes set aside, handover leaves records alone, refs keep versions retrievable, and the effort band marks a grant stalled

## Context

Decisions [0207](0207-bundles.md) and [0210](0210-bundles-details.md) settle what a bundle is, how a version is identified, what a write grant is, the handover command and where recovered edits go. Writing the Design of change [2026-12-bundles](../changes/2026-12-bundles.md) against the built workstream mechanics raised eight more questions, B1 to B8. The change doc lists each with its suggested answer and rationale.

## Decision

Accepted as suggested:

- **B1.** A bundle is a directory below the project root; the root is not a bundle in this change.
- **B2.** A bundle's steward is a named workstream; an unnamed run that would establish or write one is refused at `start`, and the Director offers to name the work.
- **B3.** A bundle's id is its role's name, or `<workstream>-<role>` when taken; fixed at establishment and never shown to the owner.
- **B4.** Edits found in a bundle with no grant covering them make dispatch wait on the owner: accept them as a version, or set them aside under a recovery ref and restore the accepted tree.
- **B5.** A step that writes into a bundle it holds no grant for fails the implicit `bundle` gate and escalates; its change is preserved under a recovery ref and the directory restored.
- **B6.** A handover changes nothing in the previous steward's workstream; its runs can no longer write, and the Director offers to switch the record off or bind the bundle read-only.
- **B7.** Baton keeps accepted versions reachable with `refs/baton/bundles/<id>/v<n>`, never pushes, and `doctor`/`check` warn when the remote lacks bundle or recovery refs.
- **B8.** A grant is stalled when its writer is known to have exited with the attempt open, or when nothing has happened for longer than the step's effort band; being stalled is only shown, never acted on without the owner.
