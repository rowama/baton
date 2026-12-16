---
id: "0232"
title: "How to handle incomplete inspection and exceptions to a program verdict"
status: accepted
date: 2026-12-16
source: "Owner, 2026-12-16, “Agree with all nine”, approving the recommendations for questions 5 through 6."
sections: ["§5.9", "§9.1", "§9.3"]
---

# 0232. How to handle incomplete inspection and exceptions to a program verdict

## Context

A check can identify a defect, identify a question it cannot settle, or fail to supply evidence at all. These outcomes require different answers from Baton.

See [the change proposal](../changes/2026-12-program-verdicts.md).

## Decision

**Q5. May a program leave named items for review?** Allow explicit unresolved items. Require a recorded outcome for every item before work depending on clearance can proceed. Keep confirmed defects blocking. Some obligations need judgment. A reviewer reporting no findings cannot prove that every outstanding item was covered.

**Q6. Can the owner waive a negative verdict?** Only where the recipe explicitly allows it, for one identified result and a recorded reason. Missing or malformed evidence never becomes a passing verdict. This preserves a deliberate exception without silently approving a replacement version or treating an unavailable check as proof.
