---
id: "0239"
title: "Further harness CLIs: Gemini CLI is only listed, an account's own model list narrows its routes, permissions match Claude Code, and xAI is x-ai"
status: accepted
date: 2026-12-20
source: "change 2026-12-harness-landscape (owner, 2026-12-20: answers to its open questions 1, 2, 4, 6, 7 and 8)"
sections: ["§6.2", "§6.3", "§6.4", "§8.4", "§8.8"]
---

# 0239. Further harness CLIs: Gemini CLI is only listed, an account's own model list narrows its routes, permissions match Claude Code, and xAI is x-ai

## Context

Change 2026-12-harness-landscape adds Grok Build and Antigravity beside Claude Code and Codex. Six of its questions were the owner's to settle. Facts were read from `grok` 1.0.116 and `agy` 1.6.1 on the owner's machine.

## Decision

1. **Gemini CLI is listed and discovered, not run.** It gets no adapter preset. Google no longer serves it on personal subscriptions, and the owner's `agy` already reaches Gemini Hydrogen. The owner may revisit this with a higher Gemini plan.
2. **`workers setup` may ask a CLI which models the account has**, with a command that calls no model, where the known-workers data names one. The list only leaves out researched routes the account does not have; it never adds a model research has not covered. This amends [0091](0091-researcher-inputs-and-model-listing.md), which assumed no CLI offered such a list. A CLI with no such command keeps 0091's rule: availability is verified by use.
3. **Each CLI may do without asking what Claude Code may.** Write steps approve everything. Read and none steps approve file edits only, plus the web tools when the step requires them. The runtime's tree check (§6.3) covers read and none steps as before. The CLIs' own sandboxes are not turned on: Antigravity's cuts commands off from the network by default.
4. **Claude Code and Codex get used-up-plan detection too**, so all four subscription CLIs follow [0114](0114-quota-exhausted-reroutes.md). A signal is added only from real error text or the vendor's documentation.
5. **xAI's creator name is `x-ai`**, as OpenRouter listings give it. `xai` in existing profiles and past runs counts as the same creator when independence is judged.
6. **Discovery looks where Baton runs.** Baton in WSL does not look for CLIs installed on Windows. Baton running in Windows itself finds the CLIs installed there.
