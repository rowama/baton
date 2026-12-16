---
id: 2026-12-program-verdicts
title: "A program can give a binding verdict on work it checks"
status: proposed
level: major
decisions: ["0025", "0026", "0036", "0156", "0180", "0229", "0232"]
touches: [principles.md, design/recipes.md, design/packets.md, design/runtime.md, design/gates-and-reviews.md, design/director-interface.md, design/versioning.md]
manual: [user/check-on-your-work.md, user/when-something-is-wrong.md, user/answer-questions-and-decide.md, user/explore-a-recipe.md]
---

# A program can give a binding verdict on work it checks

## Request

### Problem

In the recipe-builder@23 draft a program compares the finished package with the approved design. Suppose the design allows three rounds and the package allows six. The inspector can run successfully and return a well-formed report with `passed: false` and that mismatch. In a validation probe the draft's schema accepted precisely that report. The schema did its job. None of the draft's declared gates reads that verdict. The later reviewer is asked to examine only the rules the program could not check.

This was a test of the report contract while the program was still unbuilt. It establishes a missing guarantee. The [intake checks](../../src/baton/intake.py) validate the report and the [engine](../../src/baton/engine.py) evaluates the gates that were actually declared. A negative result must remain useful evidence for correcting the inspected work.

### Acceptance criteria

1. **Explicit meaning.** A recipe can designate a structured verdict on a program result as a blocking gate. Validate the declaration against the report schema and the work it checks. A similarly named field in ordinary output has no special effect. Refuse missing, ambiguous or incompatible references before use.
2. **Keep three answers.** Record execution, report validity and substantive verdict separately. Show each in status and the evidence for the decision. Run the cases below through real intake and gates. Check that the right work is blocked or retried and that the Director cannot advance it merely by reporting success.
3. **Bind evidence to work.** Keep the report, mismatch details, program identity, inputs and inspected version. Make them available to the correction target. A replay cannot count the same report twice. A changed version needs fresh evidence. A previous pass or exception cannot clear it.
4. **Block the right work.** A valid negative result stops downstream work that requires clearance even when every other script succeeds. Use a declared [correction route](2026-12-bounded-corrections.md) if available. Otherwise expose the failure for resolution. A successful rerun of an unrelated check, a partial review or an empty findings list cannot clear a known defect.
5. **Account for uncertainty.** Test a report with a confirmed mismatch and unresolved items at the same time. No downstream [acceptance](2026-12-record-acceptance.md) while a required item lacks a disposition. Test duplicate, missing, stale and unrelated review evidence. An exception must remain distinguishable from a clean result.
6. **Keep the subject test in the recipe.** Demonstrate both the limit comparison and a byte-for-byte comparison of declared unchanged files against a pinned version. The recipe supplies the comparison and the list of what must stay unchanged. Baton enforces the declared result. The runtime needs no knowledge of recipe-builder's file layout.
7. **Make the rule inspectable.** A package inspection can distinguish a declared blocking verdict from a report that is only collected. Show the effect in the explorer, owner explanation, CLI and MCP. Demonstrate compatibility with existing program steps, script gates, waiting checks and findings gates.

| Execution | Report | What the inspector found | Required effect |
|---|---|---|---|
| Failed or timed out | Untrusted or absent | Unknown | Handle the execution failure. Do not charge the writer a correction. |
| Succeeded | Missing, malformed or contradictory under the declared contract | Unknown | Hold clearance and identify the report problem. |
| Succeeded | Valid | Expected three rounds, found six | Keep the mismatch and block the package. Correct the package if that is the declared route. |
| Succeeded | Valid | No mismatch, some obligations unexamined | Identify the outstanding work. No claim of complete clearance. |
| Succeeded | Valid | All declared tests satisfied | Pass this gate. Other required gates still apply. |

### Boundaries

A gate evaluates what the program reports. It cannot prove that the program implements the right test. Examples, independent review and domain judgment still belong to recipe authors and owners. This proposal changes no live draft or vendored recipe.

### Open questions

Awaiting the owner. [0232](../decisions/0232-verdict-choices.md) records these recommendations.

**Q5. May a program leave named items for review?** Allow explicit unresolved items. Require a recorded outcome for every item before work depending on clearance can proceed. Keep confirmed defects blocking. Some obligations need judgment. A reviewer reporting no findings cannot prove that every outstanding item was covered.

**Q6. Can the owner waive a negative verdict?** Only where the recipe explicitly allows it, for one identified result and a recorded reason. Missing or malformed evidence never becomes a passing verdict. This preserves a deliberate exception without silently approving a replacement version or treating an unavailable check as proof.

## Design

Detailed design awaits the answers above. The following edits are planned for implementation.

### Doc edits

- `principles.md` §2 and `design/recipes.md` §5.3 and §5.9 cover the gate and declaration checks. `design/packets.md` §7.2 covers report evidence.
- `design/runtime.md` §8.8 and §8.10 distinguish execution or report failures from adverse verdicts. `design/gates-and-reviews.md` §9.1–§9.3 covers clearance and exceptions.
- `design/director-interface.md` §13.1, §13.8 and §13.9 cover visible reasons and effective checks. `design/versioning.md` §14.2 covers compatibility.

### Manual edits

Show how to tell a broken check from a rejected result, what still needs review and what any permitted exception covers in the status, troubleshooting, decisions and explorer topics.

### Decisions

[0229](../decisions/0229-program-verdicts.md) settles the binding verdict. Preserve the distinction between worker failure under [0180](../decisions/0180-worker-failures-escalate.md) and a gate failure. Reconcile any exception with [0036](../decisions/0036-waivers.md). [0232](../decisions/0232-verdict-choices.md) remains open.

## Plan

Define implementation slices after the owner approves the Request and Design.

## Log

2026-12-16. Proposed after reviewing the recipe-builder@23 draft and Baton at `08c4640`. No implementation or change to the active run.
