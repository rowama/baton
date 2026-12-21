---
id: 2026-12-runner-harness
title: "Baton's built-in worker for API models reads selectively, works within a budget it can see, keeps its history small, and can hand reading to cheaper models"
status: proposed
level: major
decisions: ["0009", "0075", "0085", "0168", "0177", "0181"]
touches: [design/workers.md, design/recipes.md, design/runtime.md, design/platform-and-security.md]
manual: [admin/network-and-security.md, admin/accounts-and-costs.md, admin/machine-settings.md]
---

# Baton's built-in worker for API models reads selectively, works within a budget it can see, keeps its history small, and can hand reading to cheaper models

## Request

### Problem

Baton's own tool loop for API models (the `litellm_api` runner, §6.3; Decision: [0168](../decisions/0168-step-tool-harness-details.md)) is what makes free, cheap and pay-per-token models usable for steps that read and research. It was built as a minimal, safe loop. First real use shows it is too thin for steps of any size.

**Evidence (2026-12-19).** With the owner's Codex plan out of credits until Dec 22, routing sent a package review step to standard Gemini 4 Hydrogen through OpenRouter. The model connected cleanly, worked for about a minute, and the attempt ended `failed` at the 40-call limit before it called `finish`. The Director then held off falling back to standard Gemini 4 Carbon, because the same runner and the same limit apply to every API model. The attempt's `tool_calls.jsonl` and its transcript (`~/.baton/logs/<run>/<step_path>/attempt-<n>.transcript.json`) are the evidence. *Owner: link the run and step here.*

Running a strong model through OpenRouter is therefore not a straightforward substitute for a harness route when a subscription runs out. The model is the same, but the harness around it is not. The gap is in Baton's runner, not in the model or the route.

### Checked against the code (2026-12-19, `3b52029`)

- **The limit.** `runner_tools.DEFAULT_TOOL_CALLS = 40`; a step may set `tool_calls: <n>`. There is no machine or profile override. Reaching the limit without `finish` is a `failed` result (0168, item 5). The model is never told how many calls it has left.
- **Reading is whole-file only.** `read_file(path)` returns a whole file, up to 1 MiB. There are no line ranges, no search across files and no outline, so a review costs at least one call per file plus listings.
- **The history only grows.** Every tool result stays in `messages`, and every call resends all of it. On a tool route, `build_messages` still inlines every input as well. Cost per call therefore rises through the attempt, and a run that dies at call 40 costs far more than 40 small calls.
- **Caching is not measured.** `usage.json` records `{calls, input_tokens, output_tokens, cost_usd, seconds}`, with no cached-token count. The runner sends no session hint. OpenRouter documents automatic caching for most providers, reports `prompt_tokens_details.cached_tokens`, and keeps requests on one provider when a `session_id` is passed. A manual `provider.order` turns that off.
- **One model does everything.** Every tool result, including whole fetched pages, is read by the step's own model, at its price.

### What this change is, and is not

The runner becomes a capable worker for **cognitive steps**: read, research, summarize and write a result. It stays read-only: no file writing, no shell, no code execution. Coding work stays with vendor harnesses (Codex, Claude Code, Grok Build and others), which are tuned for it. Hermes Agent (MIT) is a source of ideas for tool design and context management. Its code is not imported: its `AIAgent` is assembled from about fifteen mixins, its agent and tool code is some 286k lines, and its dependencies are exact-pinned for Python 3.14.

Mixing models follows one rule. Work whose split is known at design time belongs in the recipe, as steps that recipe builder designs. Work that only appears at run time, such as a page the model chooses to fetch or a file too large to read whole, may be handed to a cheaper helper inside the step. Helpers are chosen by Baton's routing and recorded like any worker.

### Acceptance criteria

1. **A repeatable benchmark.** A benchmark task reviews a package of at least 20 files and writes a report. It runs through the real runner on chosen profiles and records, per run: whether `finish` was called, the calls made by tool, input, output and cached tokens, cost, seconds, and the report's mechanical checks. Today's runner is measured on it before any other slice lands, on at least two API profiles.
2. **Selective reading.** The runner offers `read_file` with a line range, `search_files` (a regular expression over the read scope, with capped matches) and `outline` (a file's headings or top-level definitions). `list_files` shows each file's size and line count. Every 0168 read boundary still holds: no `.git` or `.baton`, no path or link leading out, the same byte caps.
3. **A budget the model can see.** Each attempt has a call limit and an input-token budget. The model is told what remains: at three quarters of either, and on each of its last three calls. When either runs out, the model gets one more turn with only `finish` offered. The result is recorded with a `budget_reached` note, so gates and review judge it. This amends 0168, item 5.
4. **A history that stays small.** Once the history passes a threshold, the runner replaces older tool results with short stubs: the tool, its arguments, the size and hash, and "call again if you need it". It does this in batches, not on every call, so a provider's cache stays warm between batches. The transcript in `~/.baton/logs/` keeps everything. `tool_calls.jsonl` is unchanged.
5. **Caching is used and measured.** On OpenRouter routes, each attempt sends one `session_id`. `usage.json` gains `cached_tokens` when the provider reports it. No route pins provider order for a tool attempt unless its profile says so.
6. **Cheap helpers.** A step's runner may offer `digest(source, question)`. The source is a file in scope, or a URL already fetched in this attempt. The runner reads or fetches the source itself, under the same rules as `read_file` and `fetch`. A helper model chosen by routing answers in a short, bounded digest, which goes back to the step's model marked as outside data. Each digest is a row in `tool_calls.jsonl` naming the helper profile, and `usage.json` gains a `helpers` section with its calls, tokens, cost and seconds. When no helper profile is eligible, `digest` is not offered.
7. **The benchmark improves.** After slices 1 to 3, the benchmark task finishes within the default budget on at least two API profiles, using fewer input tokens than its baseline. After slice 4, the report with helpers is compared with the report without them, by the mechanical checks and by the owner.
8. **Nothing else changes.** A step that needs no tools still makes one call, byte for byte as today. Harness routes are untouched. Routing is unchanged (0168, item 7).

### Open questions

Suggested answers are marked. The owner decides each before Design is approved.

1. **Scope of the runner.** *Suggested:* read-only, for cognitive steps only, as above. No `file_write`, `shell` or `code_exec`, now or as a later slice of this change. *Rationale:* vendor harnesses are tuned for coding, and a write-capable runner would need its own sandbox and security review (§15.2).
2. **The benchmark's package, and privacy.** `rowama/baton` is public. *Suggested:* two tasks. One is a **synthetic package** of the same shape (about 25 files of mixed size and kind), committed with its instructions, schema and checks. The other is the **owner's real stalled package**, kept machine-local in `~/.baton/bench/<task>/` and never committed, its results reported only as numbers. *Alternative:* the synthetic task only.
3. **Where the benchmark lives.** *Suggested:* a developer tool, `tools/runner_bench.py`. It reuses the capability checks' packet runner (`capability_check.py`: tiny packets, read-only working tree, runner tools, `usage.json`), so no new owner command and no manual edit are needed. *Alternative:* `baton workers bench`, owner-facing, with a manual topic.
4. **How reports are judged.** *Suggested:* mechanical checks only (`finish` called, schema valid, every file in the package named, required headings present), plus the owner reading reports side by side. No model grader until the owner asks for one. *Rationale:* a model grader adds a second variable and its own cost.
5. **What happens at the limit.** *Suggested:* one wrap-up turn with only `finish` offered, and the result recorded `completed` with a `budget_reached` note. Gates and review then judge it. A model that still does not call `finish` is `failed`, as today. *Alternative:* keep 0168 as it is (`failed` at the limit), with the remaining-budget notices only.
6. **Default budgets.** *Suggested, as starting guesses to tune from the benchmark:* the call limit becomes `max(40, 2 × files in the read scope)`, capped at 200, and a step's `tool_calls` still overrides it. The input-token budget is 1M for effort `S`, 3M for `M` and 6M for `L` (0009's bands), and a recipe may set `tool_tokens: <n>`. No cost budget in this change: price varies too much by route, and `usage.json` already records it.
7. **Document formats.** *Suggested:* no PDF or Office extraction in this change. Text files only, as today. *Rationale:* it needs a new dependency with its own supply-chain risk. A later change can add it if a step needs it.
8. **When the history is compacted.** *Suggested:* when it passes half of the profile's `context_tokens` (200k when unknown), or a quarter of the step's token budget, every tool result except the last six is replaced by its stub, all at once. Inputs inlined by `build_messages` are never stubbed.
9. **Which model a helper is.** *Suggested:* routing picks it as for a step that requires `structured_output` and tier `basic`, with the machine's routing preferences (0124) and cost-aware order (0181), so free and cheap routes come first. A helper must also be a route the step itself could use: any provider the project excludes is excluded for helpers too. The step's own model is never its own helper. *Alternative:* the owner names a helper profile in machine settings.
10. **What a helper sees.** *Suggested:* only the one source and the question, never the step's instructions, inputs or history. Its digest is at most 2,000 characters and goes back marked as outside data. A failed helper is refused back to the model (`refused: helper failed (<class>)`), and the model may read the source itself instead.
11. **Runner and harness routes for the same model.** This came up with this change: a frontier model through OpenRouter runs in this runner, not in its vendor's harness. *Suggested:* out of scope. 0168, item 7 stands (no routing preference). Revisit with the benchmark's numbers.
12. **Later changes, not this one.** *Suggested:* (a) a plan pass, where a strong model plans, helpers read and the strong model writes, to be proposed only if slice 4 shows a gain; (b) recipe builder preferring steps that fan out over files or pages when the split is known at design time.
13. **`session_id` through LiteLLM.** *To verify when building slice 3:* how LiteLLM 1.108.3 passes OpenRouter's `session_id` (an extra body field or the `x-session-id` header), and whether any shipped or generated profile sets `provider.order`.

## Design

*To be written once the open questions are answered.* Expected edits:

### Doc edits

- `design/workers.md` §6.3: the tool loop's new tools (`read_file` ranges, `search_files`, `outline`, `digest`), budgets and remaining-budget notices, the wrap-up turn, history compaction, `session_id`, and the helper rules. §6.1: unchanged unless Q9's alternative is chosen.
- `design/recipes.md` §5.6: `tool_calls` gets its new default, and the step key `tool_tokens` is added (Q6).
- `design/runtime.md` §8.2: `dispatched.tools` gains `budget {calls, tokens}`; `result_submitted` gains `budget_reached`, `helpers` and `cached_tokens`.
- `design/platform-and-security.md` §15.2: a helper sends one source to a second route; the step's provider exclusions apply to it; `digest(url)` reaches only URLs `fetch` may open.

### Manual edits

- `manual/admin/network-and-security.md`: what a helper model may read.
- `manual/admin/accounts-and-costs.md`: helper costs, cached tokens and the token budget.
- `manual/admin/machine-settings.md`: only if Q9's alternative (a named helper profile) is chosen.

### Decisions

- A new decision record, numbered when Design is approved: the answers to Q1–Q13. It amends 0168, item 5 (the default limit and what happens at it), and adds the helper rules.
- Existing: 0168 (the tool loop), 0177 (`usage.json`), 0181 (cost-aware routing, for helpers), 0085 (tooling belongs to the harness), 0075 (a model's identity is separate from its route), 0009 (effort bands, for the token budget).

## Plan

*Draft; settled when Design is approved.* Slices 1 to 3 alone should let the stalled review finish. Slice 4 is the first mix of models inside the runner.

### Benchmark and baseline

- **Outcome:** the benchmark task(s) of Q2 run through the real runner on chosen profiles, and today's numbers are recorded in this Log.
- **Criteria:**
  - `tools/runner_bench.py` runs a task on named profiles and writes a report per run (criterion 1).
  - The synthetic task and its checks are tested offline with LiteLLM's mock tool calls.
- **Effort:** M

### Selective reading

- **Outcome:** the runner offers ranged reads, search and outline, and the benchmark needs fewer calls and tokens per file.
- **Criteria:**
  - Each tool's limits and every 0168 read boundary are tested (criterion 2).
  - The benchmark is re-run and the numbers are recorded.
- **Effort:** M

### Budgets the model can see

- **Outcome:** call and token budgets with notices and one wrap-up turn; defaults per Q6.
- **Criteria:**
  - Notices at three quarters and on the last three calls; the wrap-up turn offers only `finish`; `budget_reached` is recorded (criterion 3).
  - `tool_tokens` validates on worker steps only, as `tool_calls` does.
- **Effort:** M

### Small history and caching

- **Outcome:** compaction in batches, `session_id` on OpenRouter routes, and `cached_tokens` in `usage.json`.
- **Criteria:**
  - Stubs replace older results at the threshold; the transcript keeps everything; `tool_calls.jsonl` is unchanged (criterion 4).
  - `session_id` is sent and `cached_tokens` is recorded when the provider reports it (criterion 5).
  - The benchmark finishes within the default budget on two API profiles with fewer input tokens than its baseline (criterion 7).
- **Effort:** M

### Cheap helpers

- **Outcome:** `digest(source, question)` on a routed helper, recorded per call.
- **Criteria:**
  - Helper selection, exclusions, the bounded digest, refusals and records are tested (criterion 6).
  - The benchmark compares runs with and without helpers; the owner reads both reports.
- **Effort:** L

## Log

*Nothing built yet.*
