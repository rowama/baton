---
id: "0243"
title: "Grok Build read steps approve every call inside Grok's own sandbox; a model at capacity is left out for 15 minutes"
status: accepted
date: 2026-12-21
source: "change 2026-12-grok-read-steps (owner, 2026-12-21: yes to the proposed read-step permissions and the 15-minute capacity rule)"
sections: ["§6.3", "§8.4", "§8.8"]
---

# 0243. Grok Build read steps approve every call inside Grok's own sandbox; a model at capacity is left out for 15 minutes

## Context

[0239](0239-harness-landscape-choices.md), item 3, gave read steps file edits only and left the CLIs' own sandboxes off. For Grok Build that meant a list of read-only commands, and a headless Grok ends the whole run at any other command. On 2026-12-21 a review was lost at turn 34 to `git diff …; echo LEDGER_EXIT:$?`. Tests on `grok` 1.0.116 showed that allowing `echo` or using `dontAsk` mode does not help, that a call refused by a `--deny` rule does not end the run, and that the `workspace` sandbox blocks writes outside the project, on a Windows drive in WSL too.

The same day a review stopped on xAI's "The model is currently at capacity due to high demand", which Baton did not recognize, so it asked the owner.

## Decision

1. **A Grok Build read step approves every call and runs in Grok's `workspace` sandbox**, with `git push` and `git commit` denied. This amends 0239, item 3, for Grok Build. The network stays on. The runtime's tree check covers the step as before. None and write steps are unchanged.
2. **A model at capacity is not the owner's problem.** The attempt is not counted, the worker is left out of routing for 15 minutes, and the step goes to the next eligible worker. With none left it escalates at once. This follows [0114](0114-quota-exhausted-reroutes.md) with a shorter wait.
