---
id: 2026-12-harness-landscape
title: "Research, list, discover and run every popular harness CLI, starting with Grok Build and Antigravity"
status: done
level: standard
decisions: ["0074", "0075", "0083", "0084", "0085", "0089", "0090", "0091", "0114", "0239", "0240", "0241"]
touches: [design/workers.md, design/runtime.md, design/layouts.md]
manual: [user/connect-a-subscription.md, reference/commands.md, reference/diagnostics.md, admin/machine-settings.md, admin/accounts-and-costs.md]
---

# Research, list, discover and run every popular harness CLI, starting with Grok Build and Antigravity

## Request

### Problem

The owner's direction for worker research was comprehensive coverage, not the first supported harnesses. Change `2026-11-worker-setup` (acceptance criterion 1 and *Research coverage and model inclusion*) says so, and Decision 0089's context names further harness CLIs ("Gemini, Grok…") and says nothing in the format is specific to two. Yet `defaults/known-workers.yaml` (HEAD `3b52029`) has exactly two providers of kind `harness`, `claude_code` and `codex`. Grok Build and Google's CLI are popular and are missing, so an owner logged in to either gets nothing from Baton: not listed, not discovered, not usable.

Why, found 2026-12-20:

1. **The researcher is never asked to find harnesses.** In `tools/worker-research/.../prompts/research.md`, *Scope* lists creators, hosting platforms and model categories, but not harness CLIs. *Harnesses* works only "for each harness provider" already in the data, and the `harness_docs` input (`tools/worker-research/harness-docs.yaml`) is seeded with `claude_code` and `codex` only. So a run refines the two it has and never looks for a third.
2. **Nothing checks that the set of harnesses is complete.** The 0089 check works within a harness: every model of its `creators` must be routed or named as a gap. Nothing checks across harnesses.
3. **The research is old and its last run was narrow.** The last full run was 2026-11-06. The 2026-11-08 run re-researched only the two harnesses. Its own report says LiteLLM was not installed, so no capability has a `catalog` basis, and that the worker could not run the validator itself (its session denied the command). The tool still validated the proposal afterwards, as it always does.
4. **Discovery can't see a harness Baton can't run.** `resources.discover` probes only harness providers with a `supported` route and an adapter in code. So even a researched `supported: false` harness would never be reported as installed on this machine.

5. **Harness facts are scattered through the code.** Login and install hints and default executables for `claude_code` and `codex` are hardcoded in four places (`doctor.py`, `resources.py`, `ui.py`, `profiles.py`), so each new CLI means editing all four.
6. **xAI has two creator names in the data.** Models and routes use both `xai` and `x-ai` (`x-ai/grok-4.7-20260916`, and every id that comes from an OpenRouter listing). `routing.same_at` compares the names as text, so today a review by one Grok route of work done by another can count as a **different vendor**. Adding Grok Build makes that far more likely.
7. **No subscription CLI reports a used-up plan.** Decision 0114 covers subscription limits, but neither `ClaudeCodeAdapter` nor `CodexAdapter` has a `quota_exhausted` signal. Only the API runner raises it.

**The landscape as of 2026-12-20.** *Installed* facts were read on the owner's machine (WSL) from the CLI's own help, its shipped docs, and commands that call no model. *Documented* facts come from web pages. No headless model run has been made yet.

- **Grok Build** (xAI, now SpaceXAI). Installed: `grok` 1.0.116, logged in.
  - **Login and models:** `grok models` prints `You are logged in with grok.com.`, `You are not authenticated.` or `You are using XAI_API_KEY.`, then the account's models. It exits 0 in all three cases, so the text must be read, not the exit code. This account lists `grok-4.7` (default), `grok-4.7-build-fast`, `grok-4.6` and `grok-4.5`.
  - **Headless:** `-p`, `-m/--model`, `--permission-mode default|acceptEdits|auto|dontAsk|bypassPermissions|plan`, `--allow`/`--deny`, `--sandbox`, `--disable-web-search`. A tool call that needs approval is refused, named on stderr as `permission required: …`, and the run still exits 0. Exit codes: 0, 1 (any error), 130, 143.
  - **Stream:** of its five output formats, `streaming-messages-json` uses the Messages format Baton already reads from Claude Code. Two differences: web search arrives as `server_tool_use` and `web_search_tool_result` blocks, and there is no `permission_denials`.
  - **Auth order:** a key set for a model in the owner's `~/.grok/config.toml`, then the login, then `XAI_API_KEY`. `GROK_CODE_XAI_API_KEY` is also accepted. `GROK_HOME` relocates its config.
  - **Carried-over state:** it has cross-session memory (`--no-memory` turns it off), and by default loads Claude Code's and Cursor's hooks, MCP servers and rules (`GROK_CLAUDE_HOOKS_ENABLED` and similar turn each off).
  - **Not known:** the text of a used-up-plan error. `grok usage` does not show the plan here yet.
  Sources: `grok --help`; `~/.grok/docs/user-guide/` (02, 05, 10, 14, 26), shipped with 1.0.116; https://docs.grok.com/build/overview, https://docs.grok.com/build/cli/reference, https://docs.grok.com/build/cli/headless-scripting, https://x.ai/cli.
- **Antigravity CLI** (Google, Gemini CLI's successor). Installed: `agy` 1.6.1, logged in.
  - **Login and models:** `agy login --status` exits 0 when signed in and 1 otherwise. `agy models` lists slugs, one per model **and effort** (`gemini-4-hydrogen-low` to `-xhigh`). This account lists only Gemini Helium and Gemini Hydrogen. The Models page also lists Claude Sonnet 5.5 and Opus 5.5 on paid AI Pro and Ultra plans.
  - **Headless:** `-p`, `--model`, `--effort`, `--mode accept-edits|auto|plan`, `--dangerously-skip-permissions`, `--sandbox`, and `--settings <json>` for one session's permission rules. A tool call that needs approval is refused with a notice on stderr, and the run exits 0.
  - **Stream:** `--output-format stream-json` gives `init`, `step_update` and `result`, named by an `event` field. A tool call has `step_type: tool`, `tool_name`, and `tool_info` with `output` or `error`.
  - **Auth:** `GEMINI_API_KEY` has no effect unless the owner's settings select `modelProvider: gemini`. `AGY_ADC_AUTH=true` switches to Google Cloud credentials. No `ANTIGRAVITY_API_KEY` is documented.
  - **Shared server:** it can attach to a server that outlives the command. `--no-server` runs without one.
  - **Quota:** `agy usage` prints the weekly limit remaining and its reset time, with no model call.
  - **Not known:** the stream's web-search and page-fetch tool names, and the text of a used-up-plan error.
  Sources: `agy --help` and its subcommands' help; https://antigravity.google/docs/cli/headless, https://antigravity.google/docs/cli/reference, https://antigravity.google/docs/models/, https://antigravity.google/docs/install/, https://antigravity.google/docs/permissions?tab=cli.
- **Gemini CLI** (Google). Not installed here. Headless mode is `gemini -p`, with `--output-format json|stream-json`. **Google stopped serving it** for AI Pro/Ultra and free Code Assist individuals on 2026-06-18. It remains for paid Gemini API keys and for Code Assist Standard/Enterprise licences.
  Sources: https://geminicli.com/docs/cli/headless/, https://developers.googleblog.com/an-important-update-transitioning-gemini-cli-to-antigravity-cli/.

All web pages retrieved 2026-12-20.

### Acceptance criteria

**Research and listing**

1. **Scope covers harness CLIs.** The research prompt's *Scope* names coding-agent harness CLIs as part of the landscape: the frontier creators' own CLIs and popular independent ones. For each popular CLI it finds, the proposal does one of two things:
   - adds a harness provider with its `creators`, one pinned route per documented model, its tools map (including tool-evidence names), its machine-readable-events flag and its discovery facts (criterion 4), with routes `supported: false` until a preset exists; or
   - names it in the report under `harnesses_considered`, saying why it is left out.
2. **The tool guards the known set.** The report schema gains `harnesses_considered`: every CLI looked at, `included: true|false`, and the reason. `baton-worker-research`:
   - refuses a run whose report has no entry for a harness provider in the current data or in `harness-docs.yaml`, or whose proposal drops a harness provider (as it refuses an invalid proposal: saved beside the report, repository untouched);
   - does not start when LiteLLM is not installed, and says how to install it.

   Code can only check CLIs somebody has named. Finding new ones rests on the prompt and the owner's review of `harnesses_considered`.
3. **Seeded starting pages.** `harness-docs.yaml` has entries for `grok_build`, `antigravity_cli` and `gemini_cli` (the pages above), an entry for each other CLI the maintainer wants accounted for, and the CLI-reference and headless pages for `claude_code` and `codex`, which its header already asks for.
4. **Discovery facts are data.** A harness provider may carry an optional `discovery` block, researched like tool flags (0090) and carrying sources:
   - `executables`: names to look for;
   - `version_args`;
   - `login_check` (optional): a non-model command, and the exit code or output pattern that shows `cli_login`, `api_key` or `none`;
   - `models_command` (optional): a non-model command that lists the account's models, used only to leave out routes the account does not have (0239);
   - `search` (optional): where the CLI's installer puts it, per platform, when that is not already searched;
   - `install` and `login`: the steps the owner is shown.

   `claude_code` and `codex` get the block too, and the four hardcoded tables are removed. The format stays `baton-known-workers/1`. The validator checks the block's shape and refuses one with no source.
5. **One creator name per creator.** xAI is spelled one way throughout the data. Independence treats both spellings as the same creator, so existing profiles and past runs are judged correctly too (0239). The validator refuses a creator recorded under a known second spelling.

**Discovery**

6. **Discovery covers every harness in the data.** `baton workers status`, `workers setup` and the setup page's **Subscriptions on this computer** cover every harness provider with a `discovery` block, supported or not. They use the same PATH rules (§6.2: minimal PATH, `nvm`, `~/.local/bin`), and still make no model call.
   - A CLI found with no adapter preset shows as **found, not yet usable by Baton**, with its version and its login state (`logged in`, `not logged in`, or `login not checked` when the data has no `login_check`). It never yields a profile and is never eligible.
   - A CLI with no `login_check` is never assumed to be logged in. (Today `doctor._effective_auth` returns the declared mode when an adapter has no status command.)
   - `--json` gives `found_not_runnable: [{provider, executable, version, login}]`.

   This keeps future harnesses visible between their research and their preset.

**Running Grok Build and Antigravity**

7. **Each has an adapter preset** under `subprocess_harness`, named `grok_build` and `antigravity_cli`, built like `claude_code` and `codex`. Each preset gives:
   - the headless argv: prompt, `--model` from the profile, and the stream args (`--output-format streaming-messages-json` for `grok`, `--output-format stream-json` for `agy`);
   - built-in args per workspace mode, matching Claude Code's permissions (0239), with the same runtime before-and-after tree check for `read` and `none` (§6.3);
   - the args and variables that keep one step's state out of another: `--no-memory` for `grok`, `--no-server` for `agy`;
   - `failure_signals` for `auth_failed`, `network` and `harness_flag_rejected`.

   The login check, version and hints come from the `discovery` block. Every flag is checked against a named installed version, recorded in the preset's docstring and in §6.3, as the existing presets are.
8. **Tool evidence reads their streams.** `tool_evidence.scan` understands `server_tool_use` and `web_search_tool_result` blocks (Grok Build) and `step_update` tool steps (Antigravity). A web search or fetch is then recorded `verified` or `absent` (0084, 0085), using the tool-evidence names the data gives. Refusals that appear only on stderr count as denials. This is tested on streams recorded from the real CLIs and saved as fixtures.
9. **A subscription login never becomes a hidden API bill.** The data's `env_deny` for each provider names every variable that could switch it to per-use billing: at least `XAI_API_KEY` and `GROK_CODE_XAI_API_KEY`; and `GEMINI_API_KEY`, `GOOGLE_API_KEY` and `AGY_ADC_AUTH`. A login check that reports an API key never yields a `cli_login` profile. The manual says what Baton cannot see: a key the owner wrote into the CLI's own settings file.
10. **A used-up plan re-routes** (0114). Each new preset has a `quota_exhausted` signal, so the step goes to the next eligible worker without spending the attempt. Claude Code and Codex get the signal too (0239). A signal is added only from real error text or the vendor's documentation, with its source. Where none can be found, the Log says so and the signal is left out.
11. **Their routes are switched on.** Every pinned route whose preset passes its flag check is set `supported: true` in `defaults/known-workers.yaml`.
    - `workers setup` then makes a profile for each model reachable through a logged-in `grok` or `agy`, with tier, price basis `subscription`, and tooling capabilities from the tool map, `likely` until used (0084).
    - Routing treats them like any subscription profile (§8.4). Claude models run through Antigravity keep `anthropic` as creator and their own `model_id`, so independence is unaffected.
12. **The real run lands the data.** A maintainer run of the updated tool, with LiteLLM installed, adds Grok Build, Antigravity and Gemini CLI to `defaults/known-workers.yaml`. Its report goes to `tools/worker-research/reports/`, and the owner reviews the `git diff`.
13. **It works on the owner's machine.** With `grok` and `agy` installed and logged in where Baton runs:
    - `baton workers status` lists both as connected, with their models;
    - a `read` step pinned to each finishes with a valid `result.json`;
    - a step requiring `web_access` records the capability `verified`.

### Owner's answers

The owner settled every open question on 2026-12-20: Decisions [0239](../decisions/0239-harness-landscape-choices.md), [0240](../decisions/0240-model-reasoning-effort.md) (Antigravity uses the `-high` model names until 2026-12-reasoning-effort is built) and [0241](../decisions/0241-grok-loads-claude-setup.md) (Grok Build loads Claude Code's and Cursor's setup).

## Design

### Doc edits

- `design/workers.md` §6.2, environment construction: the billing variables each provider's `env_deny` names (criterion 9).
- `design/workers.md` §6.3: the `subprocess_harness` presets list adds `grok_build` and `antigravity_cli`, with their command shapes, mode args, isolation args and checked versions. *Event stream and evidence* adds their formats. *Failure signals* adds `quota_exhausted` (criteria 7, 8, 10).
- `design/workers.md` §6.4, *Known-workers data*: the `providers` row adds the optional `discovery` block; one name per creator (criteria 4, 5).
- `design/workers.md` §6.4, *Research*: harness CLIs are in scope; `harnesses_considered`; the tool's refusal rules (criteria 1, 2, 12).
- `design/workers.md` §6.4, *The worker resource manager*, item 2 (Discovery): every harness provider with a `discovery` block is probed; a found CLI with no preset is reported as not yet usable, with no profile; the account's model list narrows the routes (criterion 6; 0239).
- `design/runtime.md` §8.4: creators are compared by one name (criterion 5).
- `design/runtime.md` §8.8: subscription CLIs report `quota_exhausted`; the rule itself does not change (criterion 10).
- Outside the design docs:
  - `tools/worker-research/`: prompt, report schema, `cli.py` checks, `harness-docs.yaml`;
  - `src/baton/known_workers.py`: format and validator;
  - `src/baton/resources.py`, `doctor.py`, `profiles.py`, `ui.py`: discovery, and hints read from the data;
  - `src/baton/routing.py`: creator comparison;
  - `src/baton/adapters/harness.py`: presets and signals;
  - `src/baton/tool_evidence.py`.

### Manual edits

- `manual/user/connect-a-subscription.md`:
  - Grok Build and Antigravity are named beside Claude Code and Codex;
  - a fourth state, **found, not yet usable by Baton**, and what it means;
  - for Windows owners, install the CLI where Baton runs;
  - a key written into a CLI's own settings file is outside what Baton can check.
- `manual/admin/accounts-and-costs.md`: the same limit, beside `env_deny`.
- `manual/reference/diagnostics.md`: `harness.login_check_failed`.
- `manual/reference/commands.md`: `workers status --json` field `found_not_runnable`.
- `manual/admin/machine-settings.md`: the two new presets beside `claude_code` and `codex`.
- `manual/providers/`: regenerated by `tools/build_manual.py` if the provider directory changes.

### Decisions

- New: [0239](../decisions/0239-harness-landscape-choices.md), the owner's answers (amends 0091).
- New: [0240](../decisions/0240-model-reasoning-effort.md), reasoning effort; [0241](../decisions/0241-grok-loads-claude-setup.md), Claude Code's and Cursor's setup in Grok steps.
- Relies on:
  - 0074: research, resources and readiness kept separate;
  - 0075: a model's identity is separate from its route;
  - 0083 and 0091: researcher inputs;
  - 0084: capability verification states;
  - 0085 and 0090: CLI flags are researched data;
  - 0089: the harness coverage check;
  - 0114: quota re-routing.

## Plan

Slices are ordered so each preset is built on researched, then live-checked, facts. The last two slices make a few small model calls on the owner's `grok` and `agy` plans, to record streams and run the owner check.

### One name per creator

- **Outcome:** Two Grok routes never count as different vendors.
- **Criteria:**
  - The data uses one spelling. A test shows a `xai` identity and an `x-ai` identity are the same vendor, in new profiles and in recorded runs. The validator refuses the second spelling (criterion 5).
- **Effort:** S

### Researcher looks for harnesses and accounts for each

- **Outcome:** A research run must survey harness CLIs and account for every one it knows of.
- **Criteria:**
  - The prompt's *Scope* and *Harnesses* sections ask for the harness landscape, `discovery` facts and tool-evidence names (criterion 1).
  - The report schema has `harnesses_considered`. The tool refuses a report missing a known harness and a proposal dropping one, and does not start without LiteLLM (criterion 2). Tested with fixture proposals.
  - `harness-docs.yaml` is seeded (criterion 3).
  - The format and validator accept the `discovery` block and refuse a malformed one. `claude_code` and `codex` use it, and the hardcoded tables are gone with no change to what the owner sees (criterion 4).
- **Effort:** M

### Research run adds Grok Build, Antigravity and Gemini CLI

- **Outcome:** `defaults/known-workers.yaml` carries the three harness providers, their discovery facts and their pinned routes, all `supported: false`. The owner has reviewed the diff.
- **Criteria:**
  - The maintainer runs `baton-worker-research --profile <researcher>` with LiteLLM installed. The tool accepts the proposal, and the report is committed (criterion 12).
- **Effort:** M (the run itself; reviewing the diff is the owner's)

### Discovery sees CLIs Baton can't run yet

- **Outcome:** An installed `grok` or `agy` shows up in `workers status` and on the setup page, as found and not yet usable.
- **Criteria:**
  - With fake `grok`, `agy` and `gemini` executables on PATH in a test home, discovery reports each as found, with its version and login state (or `login not checked`). No profile is written, and routing never lists one (criterion 6).
  - A fake `grok` that exits 0 while printing `You are not authenticated.` is reported as not logged in.
  - The manual edits for the new state land.
- **Effort:** M

### Grok Build runs steps

- **Outcome:** A logged-in `grok` yields profiles, and steps dispatch to it.
- **Criteria:**
  - The `grok_build` preset's argv, mode args, isolation args and failure signals are tested against a fake CLI that replays recorded streams; flags are checked against a named `grok` version (criterion 7).
  - Tool evidence reads its stream (criterion 8).
  - No billing variable reaches a `cli_login` environment (criterion 9).
  - Quota signals, for Claude Code and Codex too (criterion 10).
  - Setup leaves out routes the account's model list does not have (0239).
  - Its routes are `supported: true`, and setup makes their profiles (criterion 11).
  - The owner check for Grok Build passes (criterion 13).
- **Effort:** L

### Antigravity runs steps

- **Outcome:** A logged-in `agy` yields profiles, and steps dispatch to it.
- **Criteria:** the same as the previous slice, for `antigravity_cli`, including its `step_update` stream and its Claude routes, which setup leaves out on an account that lists none (criteria 7 to 11, 13).
- **Effort:** L

## Log

### One name per creator

- **Commit:** 2026-12-harness-landscape: Slice 1, one name per creator
- **Summary:** `defaults/creator-names.yaml` maps other spellings of a creator to its one name; `creators.py` reads it, and `routing.same_at` compares creators and model ids by it. Recorded identities are not rewritten. The known-workers data now says `x-ai`, `z-ai` and `mistralai`. `baton-worker-research` refuses a proposal with a second spelling; an owner's overlay with an old one still loads.
- **Found while building:** xAI was not the only case. The data's `zai` and `mistral` did not match the listings' `z-ai` and `mistralai`, and listings themselves use both `meta` and `meta-llama`, and `bytedance` and `bytedance-seed`. All five pairs are mapped.
- **Tests:** each pair at both independence levels, with an identity recorded before Decision 0075; the shipped data has no second spelling; the researcher's refusal; an old overlay loads.
- **Review:** self-review, clean.

### Researcher looks for harnesses and accounts for each

- **Commit:** 2026-12-harness-landscape: Slice 2, the researcher accounts for every harness CLI
- **Summary:** The research prompt surveys harness CLIs, and the report's `harnesses_considered` accounts for each. `baton-worker-research` refuses a run that leaves out a known one, drops one, disagrees with its own proposal or gives one no `discovery` block, and does not start without LiteLLM. `harness-docs.yaml` names twelve CLIs, each page checked to answer. Known-workers harness providers have a validated `discovery` block; Claude Code and Codex use it, and the hardcoded tables in `doctor.py`, `resources.py`, `ui.py` and `profiles.py` are gone.
- **Differences from the plan:**
  - Two messages in `workers status` changed slightly, because each fact is now kept once: "run `claude auth login`" (was "run `claude` once and log in"), which is what the setup page and `doctor` already said, and "install Codex (the `codex` command)" (was "install the Codex CLI …").
  - Claude Code and Codex have no `login_check`: their adapters keep reading the CLI's own answer, which also names the plan.
  - Cursor's CLI pages now lead to Grok Build's, so it has no entry of its own.
- **Tests:** the refusals, the block's shape and its malformed forms, the list covering the data, no start without LiteLLM.
- **Review:** self-review, clean.

### Research run adds Grok Build, Antigravity and Gemini CLI

- **Commit:** 2026-12-harness-landscape: Slice 3, the research run of 2026-12-20
- **Summary:** `baton-worker-research` ran with the `claude-code-research` profile and LiteLLM 1.108.4, and its proposal was accepted. The data gains the `antigravity_cli`, `grok_build`, `gemini_cli` and `kimi_code` harnesses, all `supported: false` until they have adapters, 21 models, and more routes. Claude Code's `env_deny` now names every variable its docs rank above the subscription login. The report is `tools/worker-research/reports/2026-12-20.md`.
- **Differences from the plan:**
  - The researcher left Gemini CLI out, against Decision 0239 item 1; it was added by hand, with the other corrections the report lists under *Maintainer corrections after the run*.
  - Kimi Code was not asked for: the run found that it replaced `kimi-cli`.
  - The worker could not run the validator (its profile allows no commands on such a step); the tool validated the proposal at the end.
  - Artificial Analysis now publishes Index v5.1 and the tier mapping covers only v5.0.1, so the new models have judgment tiers.
- **Tests:** the data tests no longer assume that Claude Code and Codex are the only harnesses, that a harness slug is the model's own name, or which route comes last.
- **Review:** the owner reviewed and approved the data changes, Kimi Code included, on 2026-12-21.

### Discovery sees CLIs Baton can't run yet

- **Commit:** 2026-12-harness-landscape: Slice 4, discovery sees CLIs Baton can't run yet
- **Summary:** `workers status`, `workers setup` and the setup page show an installed CLI that has no adapter as found, not yet usable by Baton, with its version and login, from the `discovery` block alone. It gets no profile. The login check runs with the provider's `env_deny` applied, and its output, which can name the account, is never logged or shown. On the owner's machine `grok` 1.0.116 and `agy` 1.6.1 are both found and logged in.
- **Differences from the plan:**
  - A CLI that Baton cannot run and that is not installed is not mentioned, so nobody is told to install something Baton cannot use.
  - `found_not_runnable` rows also carry the display `name`, and `login` has two more values: `using an API key` and `login unknown` (the check ran and showed no known sign).
- **Tests:** fake `grok`, `agy` and `gemini`: version and login, a `grok` that exits 0 while not logged in, a denied key kept from the check, no profile written, no account name in the output.
- **Review:** self-review, clean.

### Grok Build runs steps

- **Commit:** 2026-12-harness-landscape: Slice 5, Grok Build runs steps
- **Summary:** New preset `grok_build`, checked against `grok` 1.0.116, with a `web_access` tool map, evidence read from its stream and stderr, and its two routes supported. Claude Code, Codex and Grok Build all report a used-up plan. Setup leaves out a model the account's own list does not have.
- **Owner check (criterion 13):** on 2026-12-21, in throwaway projects on the owner's machine and Grok plan, a `read` step (`git log`), a `write` step (a file and a shell command) and a `web_access` step each passed, and `web_access` was recorded `verified`.
- **Differences from the plan:**
  - Two facts about headless Grok were not in the draft. `acceptEdits` alone refuses edits, so the preset adds `--allow Edit`. A call that needs approval ends the whole run, where Claude Code only refuses the call. So none steps get no shell, and read steps keep it for commands like `git show` (the `code_review` step needs that) and are told that any other command ends the run. If one is tried anyway, the attempt has no result and is classified `tool_refused`.
  - The used-up-plan patterns are the message texts found in the installed programs (`claude` 2.1.353, `codex-cli` 0.179.0, `grok` 1.0.116). No real used-up plan was met, so none has been seen in use. A route is then left out until the next UTC midnight, as 0114 has it, whatever the plan's real reset time.
- **Tests:** commands per mode, recorded streams (`tests/fixtures/harness-streams/`), each CLI's messages, account model lists, an API-key login never yielding a `cli_login` profile.
- **Review:** self-review, clean.

### Antigravity runs steps

- **Commit:** 2026-12-harness-landscape: Slice 6, Antigravity runs steps
- **Summary:** New preset `antigravity_cli`, checked against `agy` 1.6.1, with a `web_access` tool map, evidence read from its stream, its used-up-plan messages, and its six Gemini routes supported. Setup makes workers only for the models the account lists (Gemini Helium and Gemini Hydrogen on the owner's).
- **Owner check (criterion 13):** on 2026-12-21, in throwaway projects on the owner's machine and plan, a `read` step (`git log`), a `write` step (a file and a shell command) and a `web_access` step each passed, and `web_access` was recorded `verified`.
- **Differences from the plan:**
  - Headless `agy` ends the run at a call that needs approval, even `git status`. Read steps allow a list of read-only commands by session rule; none steps deny the shell. The owner's own `deny` and `ask` rules are kept, both as `deny`.
  - Web search cannot be turned off, so least privilege (0085) does not fully hold on this CLI. This version offers no tool that opens a page.
  - No Claude route: Antigravity's docs name no slug for its Claude models, and the owner's account lists none. A research run can add them when they are documented.
  - As for the other CLIs, the used-up-plan messages come from the installed program (`agy` 1.6.1); none has been seen in use.
- **Tests:** commands per mode, the owner's rules kept, recorded streams, its messages, account model list.
- **Found on the way:** the manual's check of diagnostic codes read only the top-level modules; it now reads the subpackages too (`manual_gen.py`).
- **Review:** self-review, clean.

### Owner acceptance

- **Accepted:** yes, 2026-12-22, all slices, the owner: "I have seen these in action and find them acceptable at this point". Status `done`.
