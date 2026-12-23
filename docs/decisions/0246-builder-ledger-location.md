---
id: "0246"
title: "A build's requirements ledger is published at recipes/ledgers/<run slug>.ledger.json"
status: accepted
date: 2026-12-22
source: 'Owner, 2026-12-22, answering question 2 of change 2026-12-builder-successor: "concur."'
sections: ["§5.7", "§15.3"]
---

# 0246. A build's requirements ledger is published at recipes/ledgers/<run slug>.ledger.json

## Context

The builder published its ledger beside the package, as `recipes/drafts/<run slug>.ledger.json`. `recipe-builder@24` keeps `recipes/drafts/` as a bundle, and Baton refuses to start a job that would write another record inside one. The accepted draft of `@24` could therefore not start.

## Decision

From `recipe-builder@24` the ledger is published at `recipes/ledgers/<run slug>.ledger.json`. It stays a record of its own, handed on together with the draft it describes. Packages stay in `recipes/drafts/<run slug>/` ([0095](0095-drafts-location.md)). Ledgers that earlier versions published stay where they are.
