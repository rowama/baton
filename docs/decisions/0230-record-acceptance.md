---
id: "0230"
title: "Production, verification and acceptance for handoff can occur at different points in a run"
status: accepted
date: 2026-12-16
source: "Owner, 2026-12-16. Owner confirmed that acceptance means eligibility for consumer and continuing runs and concurred on separating production, verification and acceptance."
sections: ["§5.1", "§8.6", "§8.9", "§10.4"]
---

# 0230. Production, verification and acceptance for handoff can occur at different points in a run

## Context

A draft may be committed before its programs exist. The draft can then be revised, checked and shown to the owner. Treating the first successful write as acceptance can expose unfinished work to a consumer or make it the starting point of the next run.

See [the change proposal](../changes/2026-12-record-acceptance.md).

## Decision

A recipe can declare when a version becomes eligible for handoff. Work can be produced and recovered before verification. Verification establishes that the required checks have been satisfied for the relevant content. Acceptance authorizes that version for subsequent use, including any required owner decision.

Before acceptance, a consumer and a subsequent run inheriting the record see the prior accepted version, or no accepted version if there has never been one. The version handed on must be the one checked and approved. A later edit cannot inherit the earlier approval. Existing readers retain their pins. [0206](0206-coordination-stops-at-reporting.md) continues to exclude automatic propagation.
