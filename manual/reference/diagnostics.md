---
id: reference.diagnostics
title: Diagnostic codes
audience: admin
summary: Every condition Baton records in ~/.baton/diag, and what it means.
order: 40
generated: true
---

## Here, now {#here-now}

Read them with `baton diag`. Each is something Baton worked around instead of failing; most are harmless once, and worth a look when they recur.

| Code | What happened |
|---|---|
| `accounts.check_failed` | Checking an account's key with its provider failed for a network or decoding reason. The page shows the reason without the key. |
| `assessment.record_invalid` | `~/.baton/track-record.yaml` could not be read, so no model's record from real work is used: none is proven or put back, and the step's own outcome is not affected. The next outcome Baton records rewrites it. |
| `assessment.settings_unreadable` | `~/.baton/preferences.yaml` could not be read, so trying cheaper models stays off until it is fixed. |
| `assessment.shadow_not_planned` | A shadow attempt could not be prepared (for example, its task could not be built), so the step went ahead without one. |
| `assessment.shadow_not_started` | A shadow attempt could not be started; it is recorded as no evidence and the step goes on as chosen. |
| `assessment.spend_invalid` | `~/.baton/assessment-spend.yaml` could not be read, so no paid try is made today (free models may still be tried) and a finished try keeps its estimate. |
| `baselines.preferences_unreadable` | `preferences.yaml` could not be read when a run finished, so the default thresholds were used to compare it with its recipe's expected figures. |
| `baselines.unreadable` | A recipe's `baselines.json` could not be read, so its finished runs are not compared with expected figures. Write it again with `baton recipe baselines`. |
| `cache.replay` | The cache of a run's record was out of step with its log and was rebuilt by replaying the log. Harmless; recurring means something edits the cache or the log. |
| `capability.version_check_skipped` | A helper's version could not be read, so its observed capability states were not reset after an upgrade. |
| `capability_check.record_invalid` | `~/.baton/track-record.yaml` could not be read, so no model's last capability check is shown. Checking a model again rewrites it. |
| `catalog.summaries_unavailable` | A recipe in the project would not load, so its summary was left out of the list offered to a part that wants the catalog. |
| `docs.record_unreadable` | A stored result could not be read when writing a step record; the record is left out. |
| `frame.hints_unavailable` | The processes that could provide a part's documents could not be listed, so its choice gives no suggestions for them; nothing else changes. |
| `frame.profiles_unreadable` | Profiles could not be read while checking whether the work will need web search, so no advice about it was given. |
| `harness.login_check_failed` | Asking a coding assistant whether it is logged in failed or took too long, so its login is unknown. |
| `harness.model_list_failed` | Asking a coding assistant which models the account has failed, so no model was left out for that reason. |
| `harness.owner_rules_unreadable` | Your own Antigravity settings file could not be read, so its permission rules were not added to a step's. |
| `harness.version_probe_failed` | Running a coding assistant to read its version failed, so its version is unknown. |
| `harness.version_stat_failed` | A coding assistant's file could not be inspected, so its version is unknown. |
| `hooks.config_invalid` | `~/.baton/hooks.yaml` could not be loaded, so it counts as no wake path. |
| `incident.resolve_run_unreadable` | A run could not be read when resolving a platform incident, so the incident was not matched to it. |
| `known_workers.load_failed` | Baton's shipped known-workers data, or your overlay, failed validation. Run `baton workers check-overlay`. |
| `listings.fetch_failed` | A provider's model list could not be read; the last good list, if any, is kept. |
| `listings.key_failed` | A provider's remaining quota could not be read; the last figures, if any, are kept. |
| `listings.user_failed` | A user-chosen model source could not be read; it is skipped. |
| `notes.held_unreadable` | Notes held until the owner answered the notes-file offer could not be read. The file was moved to `.baton/cache/notes-held.unreadable.json`, so the words can be recovered by hand; new notes are held afresh. |
| `permissions.output_unreadable` | A passed step's output could not be read when deciding whether a commit was vouched for; it counts as not vouched for. |
| `permissions.run_unreadable` | A run could not be read when deciding whether commits were vouched for; it vouches for nothing. |
| `profiles.keyring_failed` | The OS keyring failed or is missing, so the secret file store was used instead. |
| `queue.dequeue_run_unreadable` | A queued dispatch belonged to a run that is gone or unreadable, so there was nothing to record the drop in. |
| `resources.search_invalid` | The search service under `search:` in `~/.baton/resources.yaml` could not be read, so API models have no declared search. Declare it again with `baton workers declare --search`. |
| `resources.unreadable` | `~/.baton/resources.yaml` or the directory data could not be read when listing switched-off accounts. |
| `resources.yaml_invalid` | A machine resources file is not valid YAML; its declarations are ignored until fixed. |
| `sme.profiles_unreadable` | Profiles could not be read when listing experts. |
| `sme.run_unreadable` | A run could not be read when indexing or counting expert consultations. |
| `supervisor.late_completion` | A supervisor finished a dispatch that Baton had already recorded (for example, judged its supervisor dead), so its result was not taken in. The step's record shows what was recorded instead; try that part again if it was cut short. |
| `supervisor.marker_unreadable` | A running marker could not be read at first look, often for a moment while its supervisor rewrites it. Baton looks again; while the marker still cannot be read, that dispatch is treated as still running and is checked again next time. |
| `tool_evidence.log_unreadable` | A helper's log could not be read to observe which tools it used; capability states are not updated from it. |
| `tool_evidence.tree_unreadable` | The project's working tree could not be read after a dispatch, so file changes were not observed. |
| `ui.route_failed` | A request to the setup page failed on a bug; the page answered with a generic error and no request detail was recorded. |
| `waits.cache_unreadable` | The record of when waiting parts were last checked could not be read; it starts again empty. Harmless: the next check fills it in. |
| `waits.check_failed` | A waiting part's check failed to run or to report (the site was down, the script crashed), or files in the project changed while it ran. Counted: the third failure in a row hands the part to the owner. |
| `waits.not_met` | A waiting part was checked and what it waits for has not happened yet. Routine; kept only here, not in the work's record. |
| `wake.config_invalid` | `~/.baton/wake.yaml` could not be loaded, so no wake endpoint counts as a wake path or is called. |
