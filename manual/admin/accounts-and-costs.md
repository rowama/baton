---
id: admin.accounts-and-costs
title: Accounts, subscriptions and who pays
audience: admin
order: 60
summary: How subscription and API accounts differ, how billing is kept separate, and how Baton prefers cheaper models.
related: [user.connect-an-account, user.connect-a-subscription, admin.secrets]
---

## Here, now {#here-now}

Baton uses two kinds of paid access, and keeps them apart so a job is always billed to the one you intended.

| | Subscription | API account |
|---|---|---|
| What | A coding assistant on its own login (Claude Code, Codex, Grok Build, Antigravity) | A key for a provider's model API, such as OpenRouter |
| Billed | By the plan | Per use, to the provider |
| Where it lives | The program's own stored login | A key on this machine: keyring or `~/.baton/secrets/` |
| Set up | Log in once; the setup page checks it | `baton workers connect` or the setup page |

## Keeping billing separate {#billing}

Helpers run in a constructed environment, not the caller's. A subscription profile removes the provider's API-key variables (`env_deny`), so a stray key in your environment cannot switch a login's billing to the API. `baton doctor` reports what each helper would really bill, and flags a login profile that would pick up a key. Baton cannot see a key written into an assistant's own settings file: remove it there if the subscription should be used.

## Connecting and removing accounts {#connecting}

```baton
baton workers connect openrouter
baton workers disconnect openrouter-main --forget-key
baton workers status
```

Connecting checks the key with one read of the provider's model list, stores it, declares the account and generates a helper for each model it lists. Disconnecting removes the account; its helpers stay recorded and flagged as no longer used. `baton workers disable` and `enable` stop and resume routing to an account's helpers without removing it. See [where keys are kept](admin.secrets#where-keys-are-kept).

## Price, free models and quota {#price-and-quota}

Each listed model carries the provider's price, and **free** and **subscription** are shown as such. By default routing is by cost: a subscription with quota left first (its use is included), then free, then priced models, cheapest first, then any without a known price; `baton workers prefs --verified-first` chooses the most proven first instead, and `--cheapest-first` turns cost back on. A model whose provider's own web search Baton uses is billed by that provider for each search as well as for tokens; the setup page says so beside its price, and each step's record counts its searches. When a route's quota is used up, Baton routes around it until it resets (`~/.baton/quota.yaml`). When Grok Build reports that its model is at capacity, Baton leaves that helper out for 15 minutes and uses the next one that can do the work; your assistant asks you only when there is none. Baton shows an account's credit or free allowance on the setup page when the provider reports one. Checking what a model can do (**Check abilities** on the setup page, or `baton workers check`) costs a few short requests per model: Baton shows an estimate from list prices before it starts, and afterwards the real cost, where the provider reports it, and how long it took. Free models cost nothing to check, and a subscription's are included in it. See [checking what a model can do](user.choose-models#check-abilities). Trying cheaper models on real steps, and shadowing strong steps with a candidate (both off until you turn them on), spends at most the daily limit you set, $0 by default, which allows free models only; Baton reserves a cautious estimate before each paid try and keeps the real cost afterwards in `~/.baton/assessment-spend.yaml`, but a provider can charge more than the estimate. See [trying cheaper models](user.choose-models#try-cheaper-models).

## Thinking harder costs more {#reasoning-cost}

Each part of a process names how hard its model should think: low, medium, high or max (medium when it names none). More thinking takes longer and uses a subscription's allowance or an API budget faster. Baton sets the level itself on every kind of account, whatever default the assistant's own settings have, so the same process asks for the same amount of thinking on every machine. To hold a model to one level, set `reasoning` in its [profile](admin.machine-settings). An owner who allows another try may ask for one level more for that try; see [think harder this time](user.answer-questions-and-decide#think-harder).

## Reviewer independence {#independence}

Some recipes require a reviewer from a different maker than the author. Baton knows a profile's `vendor`, so that rule needs models from at least two makers; with only one, no reviewer is eligible and the owner is asked how to proceed.
