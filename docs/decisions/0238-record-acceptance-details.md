---
id: "0238"
title: "How a recipe authorizes a checked draft and protects related records"
status: proposed
date:
source: "Questions raised on 2026-12-17 while tracing record acceptance through publication, binding and recovery."
sections: ["§5.1", "§5.2", "§5.3", "§8.6", "§8.9", "§10.4", "§10.5", "§13.8"]
---

# 0238. How a recipe authorizes a checked draft and protects related records

## Context

[0230](0230-record-acceptance.md) separates writing, verification and acceptance. [0233](0233-acceptance-choices.md) covers files and bundles, joint acceptance and preservation. The [proposal](../changes/2026-12-record-acceptance.md) needs rules for six cases where today's behavior can leave a reader with an unfinished or inconsistent version.

## Decision

Open for the owner. Each answer below is a recommendation.

1. **Where does authorization happen?** Name a later top-level step and the blocking checks the record needs. Where the owner must decide, name the human gate on that step. One approval can cover a package and its ledger. This gives the run one identifiable answer after the checks, even when the work contains many group instances. An automated process needs no new question.
2. **How can several writers contribute?** Name the steps allowed to amend a workspace record, including steps inside groups. Give the final checks a saved copy of the finished work. Keep earlier evidence only where its subject and every input it relied on are demonstrably unchanged and still current. A program build can then preserve the owner's approval of its examples while requiring a fresh inspection of the package.
3. **What if only one member changes?** Include the unchanged member's exact prior accepted version in the set. Hold the update if that member has never existed. This keeps a complete pair available without manufacturing a new ledger version each time the package changes. A wholly skipped job still follows [0196](0196-handoff-contract-details.md).
4. **What if someone names a draft's path directly?** While the path is in use for a draft, take the accepted copy for every binding and say which version was used. With none, apply the usual missing-input rules. Refuse to attest or ingest the draft as a revision. This narrows the living-file rule of §8.6 for protected paths because it would otherwise allow even a half-written file into another run.
5. **What if publication conflicts with an existing file?** Hold the whole set for reconciliation or an explicitly authorized overwrite where §10.4 allows it. Keep the declared paths. Keeping different bytes or choosing a new path would give readers something other than the approved pair. An overwrite cannot settle a competing accepted update.
6. **What should remain in the workspace after rejection or abandonment?** Save the draft first. Restore the prior accepted content where safe, removing only proven additions on first use. Leave unrelated or uncertain edits alone for the owner to resolve. Require an explicit restore or discard, and check current authority before reuse. This lets the next writer start from accepted work without taking away the owner's ability to recover a rejected draft.
