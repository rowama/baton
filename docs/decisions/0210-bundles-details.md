---
id: "0210"
title: "Bundle details: one writer at a time with evidence the old worker stopped before reassignment, tree-hash snapshots, the role lease as the write grant, a handover command, and recovery refs"
status: accepted
date: 2026-12-09
source: 'Owner, 2026-12-09, answering change 2026-12-bundles'' open questions Q1-Q5 in one batch with 2026-12-workstreams and 2026-12-builder-workstreams: "Accept all as suggested."'
sections: ["§4.3", "§8.9", "§10.4", "§13.1"]
---

# 0210. Bundle details: one writer at a time with evidence the old worker stopped before reassignment, tree-hash snapshots, the role lease as the write grant, a handover command, and recovery refs

## Context

Decision [0207](0207-bundles.md) introduces bundles. Change [2026-12-bundles](../changes/2026-12-bundles.md) raised five questions, the first being whether bundles need isolated working copies (deferred by Decision [0010](0010-workspace-lock-only.md)) for concurrency or for safe recovery from a stalled writer.

## Decision

- **Q1. Isolation.** Option (a): the one-writer-per-working-tree rule of Decision 0010 stays. Revoking a write grant and reassigning it requires evidence that the old worker has stopped (its process is gone, or the owner confirms it is stopped), and its uncommitted edits are preserved first. Isolated working copies become their own change when concurrent writers or a real recovery case call for them. The interrupted-writer trial exercises a worker wrongly believed stopped.
- **Q2. Snapshot.** For a directory bundle, the git tree hash of its directory at the accepted commit, plus the commit, recorded with the bundle id.
- **Q3. Write grant.** A role lease (Decision [0196](0196-handoff-contract-details.md) Q11) on the bundle, taken by the steward's run at its first writing step and released when the run completes, is abandoned or fails, or by the owner. A bundle's concurrency is `serialize`.
- **Q4. Handover.** `handover <bundle> --to <workstream> --note "<owner's words>"`, refused while a grant is held unless the owner first revokes it. The Director offers it when a run of another workstream needs to write the bundle.
- **Q5. Recovered edits.** A recovery ref per attempt, `refs/baton/recovery/<run>/<attempt>`, committed in the project repository and listed by `status` until the owner disposes of it.
