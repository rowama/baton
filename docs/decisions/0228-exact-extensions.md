---
id: "0228"
title: "An extension allows exactly the number of additional rounds the owner approves"
status: accepted
date: 2026-12-16
source: "Owner, 2026-12-16. Owner on the live design loop, “what I expected which was literally one more try, not three”, followed by concurrence on explicit quantities."
sections: ["§8.5", "§9.3", "§13.8"]
---

# 0228. An extension allows exactly the number of additional rounds the owner approves

## Context

After three design rounds in run `r_20261215_e9b8`, the choice “Give it another round” granted a fresh allowance of three. The fourth and fifth audits failed. Round six started under the same decision.

See [the change proposal](../changes/2026-12-bounded-corrections.md).

## Decision

The quantity is part of the owner's decision. The owner sees how much work is being authorized before confirming it. One more round after round three permits round four alone. If the fourth round still fails, Baton holds round five for a new decision. A larger extension must say how many rounds it grants.

An extension grants further work within its stated scope. It leaves the original rule, prior history, other limits and outstanding checks intact. Accepting risk on a particular gate is a separate decision under [0036](0036-waivers.md).
