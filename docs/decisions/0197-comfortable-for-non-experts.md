---
id: "0197"
title: "Baton, recipe-builder and every recipe run are as comfortable and intuitive as possible for non-expert owners: a principle"
status: accepted
date: 2026-12-06
source: 'Owner, 2026-12-06, after finding in run r_20261205_c5e1 (sw-dev, recipe-builder@12) that he could not tell what an engineered program''s examples were for: "My whole direction right now is to work patiently through a complex recipe iteratively finding issues like this. I need baton and recipe-builder and any custom recipe run to be as comfortable and intuitive as possible to non-expert users. In fact, if it''s not already documented, that last sentence should go in the guiding principles list."'
sections: ["§1.1"]
---

# 0197. Baton, recipe-builder and every recipe run are as comfortable and intuitive as possible for non-expert owners: a principle

## Context

Principle 5 (§1.1) already says the owner may be a layperson and that nothing in the owner's path assumes otherwise. That is an assumption the design must not break. It does not state the goal: that the owner's experience should be comfortable and intuitive, and it says nothing about requests whose purpose the owner cannot see. The owner's first engineered-rated recipe-builder run showed the gap: he was asked for three examples per program, one awkward, and could not tell what they were for, how detailed they should be, or what "awkward" meant (change [2026-12-example-guidance](../changes/2026-12-example-guidance.md)).

## Decision

1. A sixth principle is added to §1.1, **Comfortable for non-experts**: Baton, recipe-builder and every recipe run, including recipes the builder makes for an owner, are as comfortable and intuitive as possible for an owner who is not an expert in Baton, in the process, or in the methods the work uses.
2. Where an owner must decide or supply something whose purpose they may not see, the process says what it is for at that moment, in their terms, and offers guided help that leaves the decision theirs.
3. A request the owner cannot answer with confidence is treated as a defect of the process, to be found and fixed (the owner's own runs are the current way of finding them), not as a gap in the owner.
4. It complements Principle 5 (the owner may be a layperson) and Principle 2 (friction must pay for itself); it does not override them: guided help is offered, not imposed, and an expert owner can go straight to the answer.
