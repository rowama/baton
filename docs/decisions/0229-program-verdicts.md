---
id: "0229"
title: "A recipe can make a structured program verdict binding independently of execution and report validity"
status: accepted
date: 2026-12-16
source: "Owner, 2026-12-16. Owner concurred with the distinction between a failed inspection and a malfunctioning inspector and with a binding verdict gate."
sections: ["§5.9", "§7.2", "§8.10", "§9.1"]
---

# 0229. A recipe can make a structured program verdict binding independently of execution and report validity

## Context

A program can run correctly and issue a well-formed report that the package violates the agreed limit. A schema can verify the report's shape while accepting either verdict. Rejecting every negative report as malformed would lose the distinction and could retry the inspector instead of correcting the work.

See [the change proposal](../changes/2026-12-program-verdicts.md).

## Decision

A recipe may designate a structured program verdict as a blocking gate. The recipe defines the subject test. Baton separately determines whether execution succeeded, whether the report is valid and whether the inspected work satisfied the declared test.

A valid negative verdict retains the report as evidence, blocks the affected work and follows the declared correction or escalation path. A broken check supplies no trustworthy verdict. The Director need not read the report to make enforcement happen. Ordinary program data keeps its existing meaning unless the recipe declares a verdict.
