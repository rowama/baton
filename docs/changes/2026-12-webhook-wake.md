---
id: 2026-12-webhook-wake
title: "A Director can register its own webhook, and Baton calls it to wake the Director when a step finishes"
status: done
level: standard
decisions: ["0225", "0058", "0059", "0060", "0061"]
touches: [principles.md, design/runtime.md, design/director-interface.md, design/platform-and-security.md]
manual: [admin/directors.md, admin/director-commands.md, admin/troubleshooting.md, context.yaml]
---

# A Director can register its own webhook, and Baton calls it to wake the Director when a step finishes

## Request

### Problem

A Director whose turn ends while a worker runs is woken only by a completion hook (§8.7). A hook is a shell command line the owner writes into `~/.baton/hooks.yaml` by hand. Nobody does that, so detached Directors fall back to the notice from [2026-11-director-wake](2026-11-director-wake.md): "I might not notice when this finishes; ask me if you haven't heard in about 2 hours". The owner then has to remember to check back.

Some harnesses can make their own inbound wake endpoint. On 2026-12-15 the owner's Grok Bot Director, which runs on Cursor's background agents, showed this (Decision [0225](../decisions/0225-director-webhook-wake.md), Context):

- It created a routine with a webhook trigger without asking anyone.
- An authenticated POST returned 200 in 0.3 s.
- The routine fired about a second later and forwarded the body, verbatim, into the agent's chat.
- The agent cannot read the routine's key. The owner copies it from the platform's panel, and the machine running Baton needs its own copy.

What's missing is on Baton's side. A Director has no way to register such an endpoint, Baton cannot call one without a hand-written `curl` hook, and nothing proves the wake works before the Director relies on it.

### Acceptance criteria

1. **A Director registers its endpoint.** `baton wake register --url <url> [--auth bearer|standard-webhooks] [--name <name>]` (MCP `wake_register`) records the endpoint for the calling Director's identity (`BATON_DIRECTOR`, and `BATON_HARNESS` when set) in `~/.baton/wake.yaml`. It does not hold the key. Only `https` URLs are accepted, plus `http` to a loopback address. Registering the same URL again updates the entry and asks nothing.
2. **The owner gives the key once.** Until the key is stored, `register` answers `needs_owner`. The answer carries a plain message for the Director to relay: where to copy the key from (in the Director's own words) and the one command to run. `baton wake key <name>` reads the key without echoing it and puts it in Baton's secret store (§15.2). It is never written to the project, a log, an event or any output. The owner entering the key is the approval for that endpoint (Decision 0225, item 3).
3. **The wake is proved before it counts.** `baton wake test <name>` (MCP `wake_test`) sends a test event carrying a one-time code. The endpoint becomes `verified` only when the Director, woken by that event, calls `baton wake confirm <name> <code>` (MCP `wake_confirm`). The code reaches the Director only through the wake, so a confirmed endpoint is one that really woke it.
4. **Baton wakes the Director.** For every outcome a completion hook fires on (§8.7), the supervisor POSTs a `baton-wake/1` JSON body to the verified endpoint of the Director holding the run. The body carries `run`, `step`, `outcome`, `classification`, `step_state`, `dispatch_id`, `director`, `project` (its name) and `sent`. It never carries step content, paths or secrets. Shell hooks still fire as before. Each delivery is recorded as `completion_hook_fired` or `completion_hook_failed` with source `webhook:<name>`, never with the URL.
5. **Auth works as the platform expects.** `bearer` sends `Authorization: Bearer <key>`. `standard-webhooks` sends `webhook-id`, `webhook-timestamp` and `webhook-signature` per the Standard Webhooks specification **[VERIFY]**. The tests check both against a local receiver.
6. **The wake path counts it.** `supervisor.wake_path` counts a verified, healthy endpoint for the calling Director as a wake path. `eligible` and `sme_eligible` then report `wake {configured: true, webhook: <name>}`, and the "check back" notice is left out.
7. **Failures fall back.** A delivery that fails (a network error, a timeout or a non-2xx status) is retried three times with backoff, and the outcome is never changed. After three outcomes in a row whose deliveries all failed, the endpoint is `failing`: it leaves the wake path, so `eligible` gives the owner the notice again, and `doctor` warns, naming the endpoint and the last error. One successful delivery, or a new `wake test` and `wake confirm`, makes it healthy again.
8. **The owner can see and remove endpoints.** `baton wake list` shows each endpoint: its name, Director, host (never the full URL), state and last delivery. `baton wake remove <name>` deletes the entry and its stored key.
9. **The Director skill uses it.** §13.3: a Director that can create an inbound wake endpoint registers it, relays the key message, tests and confirms it before detaching, and removes it when it deletes the endpoint on its side.
10. **Manual and design are current.**

### Open questions

- **For the platform, not the owner, and left open:** when a routine forwards an event "to me", which chat does it reach if the agent has more than one open? Does the body's `director` field let the routine's prompt choose? The owner runs each Grok Bot in a single conversation and believes it cannot hold several, so this does not block the design. Each payload names its Director (Decision 0225, item 4), so routing can be added on the receiving side later without changing Baton.

### Out of scope

- **Creating the endpoint.** The Director does that with its own platform's tools. Baton only registers, calls and checks it.
- **Collecting the key in a dialog box.** That is [2026-12-owner-input-dialogs](2026-12-owner-input-dialogs.md). This change uses the terminal prompt.
- **Inbound endpoints on Baton's side.** Baton runs no server (§0 rule 3).

## Design

### Doc edits

- `principles.md` §2: the wake endpoint goes into the concept budget as part of the completion-hook concept ("a hook may be a shell command or a registered webhook"), not as a new concept.
- `design/runtime.md` §8.7:
  - a registered webhook is a kind of completion hook, and it fires on the same outcomes;
  - the `baton-wake/1` body, retries and the `failing` state;
  - the wake path counts a verified, healthy endpoint for the calling Director;
  - delivery records use source `webhook:<name>`.
- `design/director-interface.md`:
  - §13.1: `wake_register`, `wake_test`, `wake_confirm`, `wake_list`, `wake_remove`, and `wake.webhook` in `eligible` and `sme_eligible`;
  - §13.2: `baton wake key` is CLI only, since the owner runs it;
  - §13.3: the skill's wake rules (criterion 9);
  - §13.4: `doctor` reports endpoints that are failing, unverified or missing a key.
- `design/platform-and-security.md` §15.2:
  - the key is a machine secret, and so is the URL, since it is half of a credential;
  - `wake.yaml` is machine-only and never committed;
  - `https` only, except to loopback;
  - the payload carries no content.

### Manual edits

- `manual/admin/directors.md`: "Let your AI assistant be woken when work finishes": what to expect, the one key to paste, and how to remove it.
- `manual/admin/machine-settings.md` and `manual/admin/files-and-paths.md`: `~/.baton/wake.yaml`.
- `manual/admin/troubleshooting.md`: "Your assistant stopped being woken" (the `failing` state, and what `doctor` says).

### Decisions

- [0225](../decisions/0225-director-webhook-wake.md) (new, accepted): Baton makes the call; Bearer and Standard Webhooks; the key is the approval; one endpoint per Director; retries and the fallback; its own change.
- [0058](../decisions/0058-detached-director-warned-not-refused.md), [0059](../decisions/0059-warn-owner-before-unwoken-dispatch.md), [0060](../decisions/0060-wake-notice-skips-manual-workers.md), [0061](../decisions/0061-wake-warning-in-doctor-not-detect.md): unchanged. A verified webhook is one more way to have a wake path.

## Plan

### Endpoints and delivery

- **Outcome:** a registered endpoint with a key is called by the supervisor on every outcome, as a hook would be, and failed deliveries are retried and recorded.
- **Criteria:**
  - `register` and `key` write `wake.yaml` and the secret. The key never appears in any output, log or event (tests use a sentinel secret). A non-https URL is refused.
  - A local receiver gets the `baton-wake/1` body with Bearer auth, and with a valid Standard Webhooks signature.
  - Three retries with backoff; `completion_hook_fired` or `completion_hook_failed` is recorded with source `webhook:<name>`; outcomes are unchanged.
  - Only the endpoint of the Director holding the run fires.
- **Effort:** M

### Proved, counted and falling back

- **Outcome:** an endpoint counts as a wake path only once it has woken the Director, and leaves it when it stops working.
- **Criteria:**
  - `test` and `confirm` with the right code make the endpoint `verified`. A wrong code, or a code from an older test, does not.
  - `eligible` gives `wake.webhook` with no notice for a verified endpoint, and the notice for one that is unverified, failing or missing its key.
  - Three outcomes in a row with failed deliveries make the endpoint `failing`. `doctor` warns, and one success makes it healthy again.
  - `list` shows only the host, and `remove` deletes the entry and its secret.
- **Effort:** M

### The Director's side

- **Outcome:** a Director can set it all up through MCP or the CLI, and the skill and manual tell it and the owner how.
- **Criteria:**
  - The MCP tools exist, and their results match the CLI's.
  - A scenario test with a fake detached Director: it registers, the owner stores the key, it tests and confirms, detaches, and is woken by a local receiver when a step needs the owner, with no notice given.
  - The skill text (§13.3) and the manual topics pass `tests/test_manual.py` and `tests/test_docs.py`.
- **Effort:** M

## Log

### Slice 1: Endpoints and delivery

- **Commit:** `2026-12-webhook-wake: Slice 1, endpoints and delivery`
- **Summary:** new module `wake.py`. `baton wake register` records the calling Director's endpoint in `~/.baton/wake.yaml`, one per Director, `https` only (or `http` to loopback), and answers `needs_owner` with the words to relay until `baton wake key <name>` (CLI only, hidden prompt or `--key-stdin`) has put the key in the secret store as `wake-<name>`. `supervisor.fire_hooks` then POSTs the `baton-wake/1` body to the verified endpoint of the Director holding the run (the lease's last holder, else the Director recording the outcome; the engine passes it in the hook info), with Bearer or Standard Webhooks auth, tried again three times after 2, 4 and 8 s, recorded as `completion_hook_fired`/`_failed` with `source: webhook:<name>`, never the URL or key. `supervisor.wake_path` and `wake_info` already take the calling Director, so a verified endpoint counts as a wake path; Slice 2 makes it reachable (`test`, `confirm`) and adds the `failing` state's effects.
- **Checked:** the Standard Webhooks specification 1.0.0 (headers, `id.timestamp.body`, `v1,` base64 HMAC-SHA256, the key decoded from after `whsec_`, the id unchanged on retries), against its text.
- **Tests:** `tests/test_wake.py`: registering (needs the owner, no key in the file, plain words), https or loopback only, the same URL again asks nothing and a new URL needs a new key, one endpoint per Director, the key only in the secret store, the CLI's hidden key prompt; a local receiver gets the body with Bearer auth and with a Standard Webhooks signature checked independently; three retries with growing pauses and the same message id; a network error recorded without the URL; only the holding Director's endpoint fires; and, end to end, a dispatched step wakes the registered Director and the run's events hold no URL or key.
- **Docs:** `runtime.md` §8.7, `platform-and-security.md` §15.2, `director-interface.md` §13.2, `principles.md` §2. **Manual:** `admin/directors.md` (*Let your assistant be woken when work finishes*), `context.yaml` (`wake`).

### Slice 2: Proved, counted and falling back

- **Commit:** `2026-12-webhook-wake: Slice 2, proved, counted and falling back`
- **Summary:** `baton wake test` sends a test event with a one-time code (only its hash is kept) and `wake confirm` with that code verifies the endpoint; a wrong, older or used code is refused. A verified, healthy endpoint of the calling Director is its wake path: `eligible` and `sme_eligible` give `wake {configured: true, webhook}` and no notice; one waiting for its key, not proved or failing gives the notice again. Three outcomes in a row whose deliveries all failed make it `failing`; it is still called, and one success, or a new test and confirm, heals it. `doctor` (and `detect`, which passes its Director on) lists `wake_endpoints` and warns for each failing, unproved or keyless one; the no-wake-path fix now names registering an endpoint first. `wake list` shows the host only; `wake remove` deletes the entry and its key.
- **Found on the way:** `wake key --json` printed its hidden prompt on stdout, before the JSON. The prompt now goes to stderr.
- **Tests:** `tests/test_wake.py`: test and confirm (right, wrong, older and reused codes; no key); the wake path and `wake_info` for each state, for another Director, and beside a shell hook; failing after three outcomes, the doctor warning naming the last error, healing by one success and by test and confirm, a failed test counting nothing; doctor's warnings for keyless and unproved endpoints and an unreadable `wake.yaml`; the CLI's test, confirm, list (host only) and remove; and, through the CLI on a real project, `eligible` and `doctor` for a verified and then a failing endpoint.
- **Docs:** `runtime.md` §8.7, `director-interface.md` §13.4. **Manual:** `admin/directors.md` (proving it, `wake list` and `remove`, *Your assistant stopped being woken*), `admin/troubleshooting.md` (the two doctor findings).

### Slice 3: The Director's side

- **Commit:** `2026-12-webhook-wake: Slice 3, the Director's side`
- **Summary:** MCP tools `wake_register`, `wake_test`, `wake_confirm`, `wake_list` and `wake_remove`, calling the same functions as the CLI (`wake key` stays CLI-only, §13.2). A test event that is not delivered is now a refusal, `wake.not_delivered`, in both, instead of a result with `sent: false`. The `baton-director` skill (and §13.3) tells a Director that can make its own wake address to register it before detaching, relay the key message after saying where the key is, never take the key, test and confirm, read `status` when a wake arrives, and `wake remove` when it deletes the address.
- **Tests:** `tests/test_wake.py`: the MCP tools give the CLI's results, refusals included; the scenario, through the CLI on a real project: a Director that takes the run over registers with Standard Webhooks, the owner gives the key, it tests and confirms, `eligible` reports the webhook, a detached dispatch gives no wake warning, and the step that needs the owner wakes it through a local receiver. `tests/test_director_surface.py`: the five new tools.
- **Docs:** `director-interface.md` §13.1 (the wake calls, `wake.webhook` in `eligible`), §13.3 (the skill's wake rules). **Manual:** `admin/director-commands.md`. Skill: `skills/baton-director/SKILL.md`.

### Done

- **Full suite:** green on later commits that contain every slice of this change (for example `cfab246`, recorded in 2026-12-program-verdicts' Log); this Log had still said it was pending.
- **Owner decision:** 2026-12-17, tried and accepted, with 2026-12-owner-input-dialogs: "Both work well at this point."
- **Accepted:** Yes. Status `done`.
