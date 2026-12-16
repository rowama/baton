---
id: "0225"
title: "A Director can register a webhook that Baton calls itself to wake it: signed, approved once by the owner entering its key, per Director, retried, and dropped from the wake path when it fails"
status: accepted
date: 2026-12-15
source: 'Owner, 2026-12-15, change 2026-12-webhook-wake, answering "Shall I write this up as a proposed change doc, record these six decisions with my suggested answers, and add its row to the change register?": "Write it up. On the open question, leave it open."'
sections: ["§8.7", "§13.1", "§13.3", "§13.4", "§15.2"]
---

# 0225. A Director can register a webhook that Baton calls itself to wake it

## Context

A Director whose turn ends while work runs is woken only by a completion hook (§8.7). Today that hook is a shell command the owner writes into `~/.baton/hooks.yaml` by hand, so in practice Directors fall back to telling the owner when to check back ([0059](0059-warn-owner-before-unwoken-dispatch.md)).

Some harnesses can create an inbound wake endpoint themselves. On 2026-12-15 a Grok Bot Director (running on Cursor's background agents) created a routine with a webhook trigger, `https://api2.cursor.sh/automations/webhook/<uuid>`, with no approval card. An authenticated POST from the owner's computer returned `200 {"success":true,"runUuid":…}` in 0.3 s. The routine fired about a second later and forwarded the body, verbatim, into the agent's chat. Unauthenticated calls got 401, and after the routine was deleted the same key got 401. The routine supports `Authorization: Bearer <key>`, GitHub-style `X-Hub-Signature-256` and Standard Webhooks signatures. The agent cannot read its own key: the owner copies it from the platform's Routines panel, and the machine running Baton needs its own copy.

## Decision

1. **Baton makes the call itself.** A registered endpoint is a structured entry, not a shell hook: Baton sends the HTTP POST from the supervisor, with a JSON body. No `curl`, no shell quoting, the same on every operating system, and the key is never on a command line.
2. **Auth:** a Bearer token and Standard Webhooks signatures, both in this change.
3. **Approval:** once per endpoint, and the owner entering its key on the machine is that approval. A Director registering the same endpoint again, or the owner replacing its key, asks nothing more.
4. **Scope:** an endpoint belongs to one Director identity (`BATON_DIRECTOR`) on the machine and serves every run that Director holds. Each payload names the run, step, outcome, dispatch id and Director, so the receiving side can route it.
5. **Failures:** a delivery is retried three times with backoff. An endpoint whose deliveries keep failing leaves the wake path, so `eligible` gives the owner notice again, and `doctor` warns.
6. **Its own change**, carved out of item 7 of `2026-11-zero-friction-setup`, which stays on hold.
