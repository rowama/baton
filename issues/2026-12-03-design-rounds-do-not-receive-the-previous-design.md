# Baton bug: a design round does not receive the previous design, so each round rebuilds it and reopens settled findings

- Reported: 2026-12-03 (America/Chicago) by the Director for Rob Martin
- Baton: 0.1.0 at `3e7147d`; recipe `recipe-builder@7` (the same wiring is in `examples/recipes/recipe-builder` version 11)
- Run: `r_20261119_ee96`, group `shape/x5b12127`, `i5/design` (attempt 1, claude-code-claude-opus-5-5) and `i5/audit` (attempt 1, codex-gpt-6-1-terra)
- Severity: wasteful and quality-reducing for every shape loop. It is not a hard stop.
- Related: `2026-11-20-design-evidence-and-lost-answers.md` (owner answers across rounds; fixed). This is about the design itself.

## What happened
1. The design step's inputs are `profile`, `research`, `context`, `open_findings` (= `group.previous_iteration.findings`) and `patterns`. The previous round's design is not among them (`recipe.yaml`, step `design`; `i5/design/attempt-1/packet/inputs/` holds exactly those five).
2. The round-5 worker said so in its own result notes: "Earlier attempts' designs were not in this packet, so the stage graph was rebuilt from the profile, research, context and findings; stage names follow the findings' names where they exist." Its process feedback adds: "the worker had to rebuild the graph, which risks reopening settled points. Including the previous design (or its stage list) as an input would make fixes targeted."
3. The audit of that rebuilt design (`i5/audit`, 112 s) reported 11 open high findings. Four of them are earlier findings "reported again after it was marked fixed" (F33, F35, F36, F43), and seven are new (F45 to F51) in stages the previous round had not been faulted on. Rob's seven answers did reach both packets (d284), and the findings they settled (F02, F28, F34, F40, F41, F42, F44) closed. A rebuild from scratch still lost ground on settled points.
4. Each such round costs about 22 minutes of the designer plus the audit, and the loop has three rounds.

## Root cause
The loop passes the audit's findings forward but not the artifact they are about. A worker asked to "fix these findings" has nothing to fix, so it regenerates the whole design. Findings refer to stage names and section numbers it cannot see.

## Expected
In round N the design worker receives the round N-1 design (its structured output and its document), marked as the base to amend, plus the open findings.

## Suggested fixes (any one)
1. Add an input `previous_design` (`group.previous_iteration.steps.design.output` and its artifact, `required: false`) to the design step in `recipe-builder`, and a prompt line: "amend the previous design; change only what a finding or an owner answer requires".
2. Make `group.previous_iteration` carry each step's final output, not only findings.

## Secondary: the audit cannot check evidence it is told about
- The audit's process feedback: "Prior disposition evidence points outside the packet, while the packet forbids reading the project working tree; direct inspection of those cited files is unavailable." Its coverage is `complete: false` for the same reason.
- The designer also could not run a schema validator in its sandbox (Python and jq needed approval) and checked its JSON by hand. A post-submission schema check by the harness would catch slips.

## Evidence
- `.baton/runs/r_20261119_ee96/steps/shape/x5b12127/i5/design/attempt-1/result/result.json` (`notes`, `process_feedback`).
- `.baton/runs/r_20261119_ee96/steps/shape/x5b12127/i5/audit/attempt-1/result/result.json` (findings, `coverage`, `process_feedback`).
- Dispatch outputs: `/tmp/ee96-design-i5.json`, `/tmp/ee96-audit-i5.json`.
