---
id: "0234"
title: "How a program verdict identifies its subject and resolves adverse evidence"
status: accepted
date: 2026-12-16
source: "Owner, 2026-12-16: “Concur with the recommendations.”"
sections: ["§5.9", "§8.10", "§9.1"]
---

# 0234. How a program verdict identifies its subject and resolves adverse evidence

## Context

Decisions [0229](0229-program-verdicts.md) and [0232](0232-verdict-choices.md) require a valid negative report to block clearance and every open obligation to receive a disposition before acceptance. Three choices affect who does work next and what evidence can clear a version. See the [change proposal](../changes/2026-12-program-verdicts.md).

## Decision

1. **Correct a confirmed defect first.** If a report also lists unanswered items, keep both lists on that report and send the evidence through the declared correction route as soon as the defect is known. Escalate when there is no route. Inspect the replacement and review the items still open on that version. If the owner elects a permitted exception for the original version, resolve its open items before releasing it.
2. **A reviewer-confirmed defect blocks clearance.** Record the item, evidence and who found the defect. Apply the same correction and waiver rules as for a defect found by the program. A permitted exception must cover the identified defect on the held result.
3. **Inspect pinned inputs.** In the first version, both the subject and the comparison data must come from pinned packet inputs. Capture a file set or package when the comparison requires one. These pins identify the bytes covered by the verdict.
